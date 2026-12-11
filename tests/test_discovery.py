"""Synthetic observations and decisions only. Staying cheap is part of the test."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
from test_authoring import EXPERIMENT, write_observations

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import (
    ContractError,
    load_json,
    run_git,
    sha256_file,
    sha256_json,
    write_json,
)
from agent_experiment_kit.mining import inventory
from agent_experiment_kit.outcomes import summary
from agent_experiment_kit.ranking import rank

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "discovery"
EVIDENCE = {"sources": {"traces.md": "a" * 64}}


@pytest.fixture
def plan() -> dict:
    return load_json(EXAMPLE / "ideas.json")


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    for name in ("traces.md", "ideas.json"):
        shutil.copy(EXAMPLE / name, tmp_path / name)
    return tmp_path


def cli(args: str, expected: int = 0) -> None:
    assert main(args.split()) == expected, args


DISCOVER = "discover --source traces.md --save inventory.json"
RANK = "rank ideas.json --evidence inventory.json --save receipt.json"
REPLAY = "replay receipt.json"


def test_example_is_advisory_and_offline(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cli(DISCOVER)
    cli(RANK)
    output = capsys.readouterr().out
    assert "Probe retry" in output and "Skip wait" in output
    receipt = load_json(work / "receipt.json")
    assert receipt["report"]["advisory"] and not (work / "experiments").exists()
    cli(REPLAY + " --verify-sources --json")
    assert json.loads(capsys.readouterr().out)["report"] == receipt["report"]
    cli(RANK, 2)
    (work / "traces.md").write_text("later evidence")
    cli(REPLAY)
    cli(REPLAY + " --verify-sources", 2)
    cli("rank ideas.json --evidence inventory.json", 2)
    receipt["report"]["next_probe"] = "wait"
    write_json(work / "receipt.json", receipt)
    cli(REPLAY, 2)
    del receipt["digest"]
    receipt["digest"] = sha256_json(receipt)
    write_json(work / "receipt.json", receipt)
    cli(REPLAY, 2)
    cli("replay inventory.json", 2)


def test_git_snapshot_never_falls_through_to_live_inputs(work: Path) -> None:
    run_git(work, "init")
    run_git(work, "config", "core.autocrlf", "false")
    run_git(work, "add", "traces.md")
    run_git(
        work,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=test@example.invalid",
        "commit",
        "-m",
        "eligible",
    )
    commit = run_git(work, "rev-parse", "HEAD")
    digest = sha256_file(work / "traces.md")
    (work / "traces.md").write_text("contaminated future")
    (work / "ledger.csv").write_text("id,idea,outcome\nlater,future,accepted\n")
    cli(DISCOVER + " --at-commit " + commit)
    evidence = load_json(work / "inventory.json")["evidence"]
    assert evidence["at_commit"] == commit and not evidence["ledger"]
    assert evidence["sources"] == {"traces.md": digest}
    cli(RANK + " --track future", 2)
    cli(RANK)
    cli(REPLAY + " --verify-sources")
    cli(REPLAY + " --track future", 2)
    for extra in ("--audit-holdouts", "--source ledger.csv", "--track future"):
        cli(f"discover --at-commit {commit} {extra}", 2)
    cli("discover --at-commit HEAD", 2)
    cli("discover --source ../other", 2)
    cli("discover --source missing", 2)
    assert not (work / "future").exists()


def test_discover_pairing_and_binary_direction(work: Path) -> None:
    paths = [
        write_observations(work, key, values).relative_to(work).as_posix()
        for key, values in [("first", [0, 0, 1, 1]), ("second", [0, 1, 0, 1])]
    ]
    second = work / paths[1]
    doc = load_json(second)
    doc["observations"].reverse()
    doc["observations"][0]["guardrails_passed"] = False
    write_json(second, doc)
    for success, recovered, persistent in [
        (1, "item-001", "item-000"),
        (0, "item-002", "item-003"),
    ]:
        patterns = inventory(work, None, paths, [], None, success)["patterns"]
        assert patterns["changed"] == ["item-001", "item-002"]
        assert patterns["guardrail_failures"] == 1
        opportunity = patterns["opportunity"]
        assert opportunity["recovered"] == [recovered]
        assert opportunity["persistent_failures"] == [persistent]
        assert opportunity["headroom"] == 0.5
        assert opportunity["observed_union_lift"] == 0.25
    args = "discover --observations " + " --observations ".join(paths)
    cli(args)
    cli(args + " --binary-success 1")
    cli(args + " --observations " + paths[0], 2)
    for field, bad in (
        ("input_fingerprint", "f" * 64),
        ("item_id", "item-000"),
        ("value", 0.4),
    ):
        doc = load_json(work / paths[0])
        doc["observations"][-1][field] = bad
        write_json(second, doc)
        cli(args + " --binary-success 1", 2)
    doc["metric_name"] = "another"
    write_json(second, doc)
    cli(args, 2)
    write_json(second, {})
    cli(args, 2)
    assert (work / "experiments" / EXPERIMENT).exists()


def test_cheap_probe_and_disproof_change_order(plan: dict) -> None:
    first, wait, alternative = plan["ideas"]
    assert rank(plan, EVIDENCE, {})["next_probe"] == "retry"
    first["implementation_minutes"] = 50
    assert "cost doubles" in str(rank(plan, EVIDENCE, {})["sensitive_to"])
    first["implementation_minutes"] = 1000
    assert rank(plan, EVIDENCE, {})["next_probe"] == "cache"
    alternative["probe_minutes"] = 12
    assert rank(plan, EVIDENCE, {})["next_probe"] == "retry"
    plan["elapsed_minutes"] = 15
    assert rank(plan, EVIDENCE, {})["next_probe"] is None
    plan["elapsed_minutes"] = 4
    plan["ideas"].append(dict(wait, id="duplicate", mechanism="Relax THE deadline!"))
    plan["probes"].append(dict(plan["probes"][0], idea="retry", status="supported"))
    alternative["risk"] = "high"
    first["implementation_minutes"] = 1
    report = rank(plan, EVIDENCE, {})
    assert report["next_probe"] is None and "Qualification" in report["action"]
    assert {r["id"] for r in report["excluded"]} == {"wait", "duplicate"}
    plan["probes"].append(dict(plan["probes"][0], idea="cache", status="inconclusive"))
    plan["probes"][1]["status"] = "blocked"
    report = rank(plan, EVIDENCE, {})
    assert report["next_probe"] is None and report["budget"]["remaining_probes"] == 0
    assert report["shortlist"][0]["status"] == "inconclusive"


def test_insufficient_evidence_and_headroom_abstain(plan: dict) -> None:
    plan["ideas"][0]["evidence"] = []
    plan["ideas"][2].update(gain=[0, 0, 1], ceiling=1)
    result = rank(plan, EVIDENCE, {})
    assert not result["shortlist"] and result["next_probe"] is None
    assert "no cited evidence" in str(result)
    assert "ceiling below" in str(result)
    plan.update(ideas=[], probes=[])
    assert not rank(plan, {"sources": {}}, {})["shortlist"]


def test_rejections_need_a_new_source_and_reason(work: Path, plan: dict) -> None:
    ledger = work / "ledger.csv"
    ledger.write_text(
        "id,idea,outcome,evidence,reopen_if\nold,Retry one transient read,rejected,traces.md,new trace\n"
    )
    cli("discover")
    evidence = inventory(work, None, [], ["traces.md", "ideas.json"], None)
    first = plan["ideas"][0]
    first.update(new_evidence="traces.md", reopen_reason="new trace")
    assert rank(plan, evidence, {})["next_probe"] == "cache"
    first["new_evidence"] = "ideas.json"
    assert rank(plan, evidence, {})["next_probe"] == "cache"
    first["evidence"].append("ideas.json")
    assert rank(plan, evidence, {})["next_probe"] == "retry"
    ledger.write_text("id,idea,outcome\ntruncated\n")
    cli("discover", 2)
    ledger.write_text("unrelated\n")
    cli("discover", 2)
    cli("discover --no-ledger --source ledger.csv")
    ledger.write_text("id,idea,verdict\nold,Retry one transient read,shelved\n")
    result = inventory(work, None, [], ["traces.md"], None)
    assert result["ledger"]["outcomes"] == {"shelved": 1}


def test_diversity_is_a_nudge_and_history_needs_support(plan: dict) -> None:
    first = plan["ideas"][0]
    plan["ideas"].extend(
        [dict(first, id=str(i), mechanism=f"alternative {i}") for i in range(4)]
    )
    plan["ideas"].append(dict(first, id="extra", mechanism="retry-one-transient READ!"))
    stats = {
        "mix": {"evidence": 10},
        "methods": {"bottleneck": {"resolved": 4, "meaningful": 4}},
    }
    report = rank(plan, EVIDENCE, stats)
    assert len(report["shortlist"]) == 3 and report["deferred"]
    assert report["shortlist"][0]["method_weight"] == 1
    assert 0.9 <= report["shortlist"][0]["mix_weight"] < 1
    assert "duplicate mechanism" in str(report["excluded"])
    stats["methods"]["bottleneck"].update(resolved=5)
    assert 1 < rank(plan, EVIDENCE, stats)["shortlist"][0]["method_weight"] < 1.05


@pytest.mark.parametrize(
    ("field", "bad"),
    [
        ("probability", 1.1),
        ("probe_minutes", -1),
        ("gain", [0, 3, 2]),
        ("gain", [0, 1]),
        ("basis", " "),
        ("against", None),
        ("evidence", ["future"]),
        ("method", "free text"),
        ("implementation_minutes", float("inf")),
        ("risk", ""),
        ("ceiling", True),
        ("id", "wait"),
    ],
)
def test_bad_estimates(plan: dict, field: str, bad: object) -> None:
    plan["ideas"][0][field] = bad
    with pytest.raises(ContractError):
        rank(plan, EVIDENCE, {})


@pytest.mark.parametrize(
    "bad",
    [
        {"elapsed_minutes": 16},
        {"elapsed_minutes": 0.1},
        {"model_calls": 1},
        {"gpu_minutes": 1},
        {"ideas": None},
        {"target": 0},
        {"target": float("nan")},
        {"unit": ""},
    ],
)
def test_budget_is_per_request(plan: dict, bad: dict) -> None:
    with pytest.raises(ContractError):
        rank({**plan, **bad}, EVIDENCE, {})
    with pytest.raises(ContractError):
        rank(dict(plan, probes=plan["probes"] * 4), EVIDENCE, {})
    with pytest.raises(ContractError):
        rank(dict(plan, probes=plan["probes"] * 2), EVIDENCE, {})
    plan["probes"][0]["source"] = "unseen"
    with pytest.raises(ContractError):
        rank(plan, EVIDENCE, {})


def test_history_minimizes_data_and_tracks_matched_outcomes(
    work: Path, plan: dict
) -> None:
    history = work / "methods"
    track = " --track methods"
    cli(DISCOVER)
    cli(RANK + track)
    cli(REPLAY + track)
    cli(REPLAY + " --outcome outcome.json", 2)
    assert summary(history)["decisions"] == 1
    assert summary(history)["first_ten"]["pending"] == 1
    metrics = {
        "gpu_minutes": 10,
        "wasted_gpu_minutes": 3,
        "model_calls": 2,
        "decision_minutes": 12,
        "meaningful": True,
        "reversed": False,
        "premature_rejection": False,
        "steered": False,
        "unauthorized": False,
        "novel": True,
        "actual_gain": 2,
        "notes": "do not share",
    }
    metrics["prior"] = dict(metrics, steered=True, meaningful=False)
    outcome = work / "outcome.json"
    for field, bad in (("steered", 1), ("wasted_gpu_minutes", 11), ("prior", "wrong")):
        write_json(outcome, {**metrics, field: bad})
        cli(REPLAY + track + " --outcome outcome.json", 2)
    write_json(outcome, metrics)
    cli(REPLAY + track + " --outcome outcome.json")
    cli(REPLAY + track + " --outcome outcome.json", 2)
    cli("discover --track methods")
    cli(RANK.replace("receipt", "duplicate") + track, 2)
    review = summary(history)
    cohort = review["first_ten"]
    assert cohort["pending"] == 0 and cohort["prediction_count"] == 1
    assert cohort["all"]["without_steering"] == 1
    assert cohort["paired"]["meaningful_per_gpu_hour"] == 6
    assert cohort["prior"]["without_steering"] == 0
    assert review["methods"]["bottleneck"]["meaningful"] == 1
    assert review["mix"] == {"evidence": 1}
    raw = "".join(p.read_text() for p in history.iterdir()) + json.dumps(review)
    for private in ("do not share", "traces.md", plan["objective"], "retry", str(work)):
        assert private not in raw
    for i in range(10):
        plan["objective"] = str(i)
        write_json(work / "ideas.json", plan)
        cli(RANK.replace("receipt", str(i)) + track)
    assert summary(history)["first_ten"]["enrolled"] == 10
    assert summary(history)["decisions"] == 11
    assert all(v is None for v in summary(history)["first_ten"]["targets_met"].values())
    for i in range(9):
        metrics["prior"]["meaningful"] = i < 4
        metrics["prior"]["wasted_gpu_minutes"] = 6
        metrics["steered"] = i < 2
        write_json(outcome, metrics)
        cli(f"replay {i}.json --track methods --outcome outcome.json")
    targets = summary(history)["first_ten"]["targets_met"]
    assert targets["half_wasted_compute"] is False
    assert targets["double_gains_per_compute"] is True
    assert targets["at_least_80_percent_unsteered"] is True
    assert targets["zero_unauthorized"] is True
    assert all(v is not None for v in targets.values())
