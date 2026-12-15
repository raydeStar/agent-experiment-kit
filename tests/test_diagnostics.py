"""Synthetic probes only. No scoring or online work belongs in discovery."""

import json
from pathlib import Path

import pytest
from test_authoring import write_observations

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import (
    ContractError,
    load_json,
    run_git,
    sha256_file,
    write_json,
)
from agent_experiment_kit.mining import inventory
from agent_experiment_kit.ranking import rank

BASE = ["diagnose", "--baseline", "control.json", "--candidate", "both.json"]
PAIR = ["--direction", "higher", "--groups", "groups.json"]
SINGLE = ["--a-only", "a.json", "--b-only", "b.json"]
EARLY = ["--early-baseline", "start.json", "--early-candidate", "trial.json"]
EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "discovery"


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    for name, values in {
        "control": [10, 10, 10],
        "both": [13, 13, 9],
        "a": [11, 11, 9],
        "b": [10, 10, 10],
        "start": [2, 2, 2],
        "trial": [1, 2, 0],
    }.items():
        path = write_observations(tmp_path, name, values)
        path.rename(tmp_path / path.name)
    doc = load_json(tmp_path / "both.json")
    doc["observations"].reverse()
    doc["observations"][0]["guardrails_passed"] = False
    write_json(tmp_path / "both.json", doc)
    write_json(
        tmp_path / "groups.json", {"item-000": "x", "item-001": "x", "item-002": "y"}
    )
    return tmp_path


def test_group_contribution_and_interaction(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cmd = BASE + PAIR + SINGLE + EARLY
    before = {p: sha256_file(p) for p in work.rglob("*.json")}
    assert main(cmd + ["--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["advisory"] and "verdict" not in report
    assert report["guardrail_failures"] == 1 and report["groups"] == 2
    assert report["sources"]["groups"]["sha256"] == sha256_file(work / "groups.json")
    effects = report["effects"]
    assert effects["combined"]["mean"] == 1
    assert effects["combined"]["groups"]["x"] == {
        "items": 2,
        "mean": 3,
        "without": -1,
        "contribution": 1.5,
    }
    assert effects["a_alone"]["mean"] == effects["b_alone"]["mean"] == 0
    assert effects["a_given_b"]["mean"] == effects["b_given_a"]["mean"] == 1
    assert effects["interaction"]["mean"] == 1
    assert effects["interaction"]["groups"]["x"]["without"] == 0
    assert report["checkpoint"] == {
        "comparable": 2,
        "ties": 1,
        "reversed_items": ["item-000"],
    }
    assert main(cmd) == 0
    assert "1/2 comparable" in capsys.readouterr().out
    assert before == {p: sha256_file(p) for p in work.rglob("*.json")}


def test_lower_and_single_group(work: Path, capsys: pytest.CaptureFixture[str]) -> None:
    args = BASE + ["--direction", "lower"]
    assert main(args + ["--json"]) == 0
    ungrouped = json.loads(capsys.readouterr().out)
    assert ungrouped["effects"]["combined"]["mean"] == pytest.approx(-5 / 3)
    assert "checkpoint" not in ungrouped
    group = work / "groups.json"
    write_json(group, dict.fromkeys(load_json(group), "only"))
    assert main(args + SINGLE + ["--groups", "groups.json", "--json"]) == 0
    result = json.loads(capsys.readouterr().out)["effects"]["interaction"]
    assert result["mean"] == pytest.approx(-4 / 3)
    assert result["groups"]["only"]["without"] is None


@pytest.mark.parametrize(
    "change",
    [
        "missing-arm",
        "repeat",
        "metric",
        "fingerprint",
        "nonfinite",
        "early",
        "path",
        "groups",
        "duplicate",
        "empty",
    ],
)
def test_bad_inputs_fail_closed(work: Path, change: str) -> None:
    command = BASE + PAIR
    both = work / "both.json"
    doc = load_json(both)
    if change == "missing-arm":
        command += SINGLE[:2]
    elif change == "early":
        command += EARLY[2:]
    elif change == "path":
        command[-1] = "../groups.json"
    elif change == "groups":
        write_json(work / "groups.json", {"item-000": "x"})
    elif change == "duplicate":
        (work / "groups.json").write_text('{"a":1,"a":2}', encoding="utf-8")
    elif change == "empty":
        write_json(
            work / "groups.json", dict.fromkeys(load_json(work / "groups.json"), " ")
        )
    elif change == "repeat":
        command += ["--a-only", "both.json", "--b-only", "b.json"]
    elif change == "metric":
        doc["metric_name"] = "other"
    elif change == "nonfinite":
        doc["observations"][0]["value"] = float("nan")
    else:
        doc["observations"][0]["input_fingerprint"] = "a" * 64
    both.write_text(json.dumps(doc), encoding="utf-8")
    assert main(command) == 2


def test_diagnose_only_uses_pinned_inputs(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    run_git(work, "init")
    run_git(work, "add", ".")
    run_git(
        work,
        "-c",
        "user.name=Test",
        "-c",
        "user.email=tests@example.invalid",
        "commit",
        "-m",
        "eligible",
    )
    sha = run_git(work, "rev-parse", "HEAD")
    (work / "both.json").unlink()
    (work / "groups.json").write_text("future")
    assert main(BASE + PAIR + ["--at-commit", sha, "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["at_commit"] == sha
    assert main(BASE + PAIR + ["--at-commit", "HEAD"]) == 2
    assert main(BASE + PAIR) == 2


def test_ledger_family_and_rejections(work: Path) -> None:
    (work / "ledger.csv").write_text(
        "id,mechanism,hypothesis,verdict,family\n"
        "one,Retry one transient read,slow,fail,timing\n"
        "two,Remove the second remote fetch,slow,toss,timing\n"
        "three,Increase context,short,pass,\n"
    )
    evidence = inventory(work, None, [], [], None)
    assert evidence["ledger"]["families"] == {"timing": 2, "unassigned": 1}
    assert evidence["ledger"]["outcomes"]["toss"] == 1
    evidence["sources"]["traces.md"] = "a" * 64
    result = rank(load_json(EXAMPLE / "ideas.json"), evidence, {})
    assert not result["shortlist"]
    assert "previously failed" in str(result) and "previously rejected" in str(result)


def test_diversity_and_explicit_diagnostic_decisions() -> None:
    plan = load_json(EXAMPLE / "ideas.json")
    data = {"sources": {"traces.md": "a" * 64}}
    base = plan["ideas"][0]
    plan.update(
        probes=[],
        ideas=[
            dict(
                base,
                id=str(i),
                mechanism=f"strategy {i}",
                family=f,
                implementation_minutes=i + 1,
            )
            for i, f in enumerate(("read", "READ!", "cache", "format"))
        ],
    )
    assert [r["id"] for r in rank(plan, data, {})["shortlist"]] == ["0", "1", "2"]
    plan["diverse_shortlist"] = True
    result = rank(plan, data, {})
    assert [r["id"] for r in result["shortlist"]] == ["0", "2", "3"]
    assert result["deferred"] == ["1"]
    idea = plan["ideas"][0]
    plan["ideas"] = [idea]
    idea.update(track="information", gain=[0, 0.5, 1], ceiling=1)
    assert not rank(plan, data, {})["shortlist"]
    idea["decision_probe"] = {
        "if_supported": "Study timing",
        "if_refuted": "Study retrieval",
    }
    assert rank(plan, data, {})["next_probe"] == "0"
    plan["probes"] = [
        {
            "idea": "0",
            "status": "supported",
            "source": "traces.md",
            "result": "effect",
            "minutes": 1,
        }
    ]
    result = rank(plan, data, {})
    assert result["advisory"] and result["next_probe"] is None
    assert "Study timing" in result["action"]
    plan["probes"][0]["status"] = "disproved"
    assert not rank(plan, data, {})["shortlist"]
    idea["track"] = "evidence"
    with pytest.raises(ContractError):
        rank(plan, data, {})
    idea["track"] = "information"
    idea["decision_probe"]["if_refuted"] = "Study timing."
    with pytest.raises(ContractError):
        rank(plan, data, {})


def test_replay_new_options_and_prior_decisions(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plan = load_json(EXAMPLE / "ideas.json")
    (work / "traces.md").write_text("synthetic observations", encoding="utf-8")
    (work / "ledger.csv").write_text(
        "id,hypothesis,verdict,family\nold,Test indexing,continue,search\n"
    )
    assert main(["discover", "--source", "traces.md", "--save", "evidence.json"]) == 0
    assert "search" in capsys.readouterr().out
    plan.update(diverse_shortlist=True, ideas=plan["ideas"][:1], probes=[])
    plan["ideas"][0].update(
        track="information",
        family="recovery",
        ceiling=1,
        gain=[0, 0.25, 1],
        decision_probe={
            "if_supported": "Compare recovery",
            "if_refuted": "Compare controls",
        },
    )
    write_json(work / "plan.json", plan)
    assert (
        main(
            [
                "rank",
                "plan.json",
                "--evidence",
                "evidence.json",
                "--save",
                "decision.json",
            ]
        )
        == 0
    )
    assert "Compare controls" in capsys.readouterr().out
    assert main(["replay", "decision.json", "--verify-sources", "--json"]) == 0
    assert (
        json.loads(capsys.readouterr().out)["report"]["shortlist"][0]["family"]
        == "recovery"
    )
    assert not (work / "experiments" / "manifest.json").exists()


def test_bad_diversity_settings() -> None:
    plan = load_json(EXAMPLE / "ideas.json")
    plan["diverse_shortlist"] = "true"
    with pytest.raises(ContractError):
        rank(plan, {"sources": {"traces.md": "a" * 64}}, {})
    plan["diverse_shortlist"] = True
    for idea in plan["ideas"]:
        idea["family"] = "---"
    with pytest.raises(ContractError):
        rank(plan, {"sources": {"traces.md": "a" * 64}}, {})
