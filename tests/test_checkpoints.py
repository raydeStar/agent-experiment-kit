"""A session boundary is a poor excuse to buy the same experiment twice."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import ContractError, load_json, run_git, write_json
from agent_experiment_kit.mining import inventory
from agent_experiment_kit.ranking import rank

ROOT = Path(__file__).resolve().parents[1]
HEADER = (ROOT / "templates/decisions.csv").read_text(encoding="utf-8").strip() + "\n"
HISTORY = (
    "one,Read retry,unchanged,log.md#1,,outside\n"
    "two,other,blocked,log.md#2,,oracle\n"
    "three,read-retry,blocked,log.md#3,,outside\n"
    "four,other,changed,log.md#4,Skip requests that require freshness,outside\n"
    "five,READ_RETRY!,unchanged,log.md#5,,failure\n"
    "unknown,,,,,\n"
)
DISCOVER = "discover --decisions history.csv --review-after 3 --source traces.md --source review.md"
RANK = "rank plan.json --evidence inventory.json --save receipt.json"


@pytest.fixture
def work(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "history.csv").write_text(HEADER + HISTORY)
    (tmp_path / "traces.md").write_text("synthetic observations")
    (tmp_path / "review.md").write_text("synthetic review")
    plan = load_json(ROOT / "examples/discovery/ideas.json")
    for row, family in zip(plan["ideas"], ("read retry", "timeout", "cache")):
        row["family"] = family
    plan["prior_work"] = {
        "note": "review.md",
        "before": "Change retry count",
        "after": "Check the need for a second read",
        "limit": "Responses may expire",
        "falsifier": "Every request needs fresh data",
    }
    write_json(tmp_path / "plan.json", plan)
    return tmp_path


def test_cross_session_pause_replay_and_privacy(
    work: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main((DISCOVER + " --save inventory.json").split()) == 0
    # No implicit file access. The references in the CSV need no corresponding file.
    assert not (work / "log.md").exists()
    evidence = load_json(work / "inventory.json")["evidence"]
    checkpoint = evidence["checkpoint"]
    assert checkpoint["paused"] == {
        "read retry": {
            "family": "Read retry",
            "attempts": 3,
            "blocked": 1,
            "first": "one",
            "last": "five",
        }
    }
    assert not checkpoint["watching"] and checkpoint["unclassified"] == 1
    assert checkpoint["outside"] == {"changed": 1, "blocked": 1, "unchanged": 1}
    assert main((RANK + " --track private").split()) == 0
    out = capsys.readouterr().out
    assert "Pause Read retry" in out and "Transfer limit" in out
    assert "Probe cache" in out
    event = next((work / "private").glob("*.decision.json")).read_text()
    for secret in ("traces.md", "review.md", "read retry", "expire", "log.md"):
        assert secret not in event
    assert main(["replay", "receipt.json", "--verify-sources", "--json"]) == 0
    report = json.loads(capsys.readouterr().out)["report"]
    assert report["next_probe"] == "cache"
    assert report["prior_work"]["note"] == "review.md"
    assert "paused family" in str(report["excluded"])
    assert report["budget"]["remaining_probes"] == 2
    (work / "review.md").write_text("different")
    assert main(["replay", "receipt.json", "--verify-sources"]) == 2
    assert main(["replay", "receipt.json"]) == 0


def test_pause_all_then_reopen_with_new_observation(work: Path) -> None:
    plan = load_json(work / "plan.json")
    plan.update(ideas=plan["ideas"][:1], probes=[], diverse_shortlist=True)
    plan["ideas"][0].update(
        id="new-version", new_evidence="review.md", reopen_reason="another paper"
    )

    def review() -> dict:
        return inventory(
            work,
            None,
            [],
            ["traces.md", "review.md"],
            None,
            decisions="history.csv",
            review_after=3,
        )

    assert (
        rank(plan, inventory(work, None, [], ["traces.md", "review.md"], None), {})[
            "next_probe"
        ]
        == "new-version"
    )
    result = rank(plan, review(), {})
    assert result["next_probe"] is None and not result["shortlist"]
    assert "Stop." in result["action"]
    history = work / "history.csv"
    history.write_text(
        HEADER
        + HISTORY
        + "six,Read retry,changed,log.md#6,Isolate first requests,failure\n"
    )
    evidence = review()
    assert not evidence["checkpoint"]["paused"]
    assert rank(plan, evidence, {})["next_probe"] == "new-version"
    # Opening a family never opens an individually rejected mechanism.
    (work / "ledger.csv").write_text(
        "id,idea,outcome,evidence\nold,Retry one transient read,rejected,traces.md\n"
    )
    del plan["ideas"][0]["new_evidence"]
    assert "previously rejected" in str(rank(plan, review(), {})["excluded"])


def test_review_and_copies_cannot_reopen_a_rejection(work: Path) -> None:
    (work / "ledger.csv").write_text("id,idea,outcome\nretry,Old,rejected\n")
    plan = load_json(work / "plan.json")
    idea = plan["ideas"][0]
    idea["reopen_reason"] = "Fresh trace distinguishes the timeouts"
    (work / "copy.md").write_bytes((work / "review.md").read_bytes())
    evidence = inventory(work, None, [], ["traces.md", "review.md", "copy.md"], None)
    idea["evidence"] = list(evidence["sources"])
    for name in ("review.md", "copy.md"):
        idea["new_evidence"] = name
        assert "previously rejected" in str(rank(plan, evidence, {})["excluded"])
    idea["new_evidence"] = "traces.md"
    assert rank(plan, evidence, {})["next_probe"] == "retry"


def test_one_ledger_and_unchanged_ranking_below_limit(work: Path) -> None:
    ledger = work / "ledger.csv"
    ledger.write_text(
        "id,idea,outcome,family,effect,evidence,change\n"
        "one,first approach,fail,read retry,unchanged,old.md,\n"
    )
    sources = ["traces.md", "review.md"]
    evidence = inventory(work, None, [], sources, None, decisions="ledger.csv")
    assert len(evidence["sources"]) == 3
    assert evidence["checkpoint"]["review_after"] == 5
    assert evidence["checkpoint"]["watching"]["read retry"]["attempts"] == 1
    assert evidence["ledger"]["attempts"][0]["outcome"] == "failed"
    plan = load_json(work / "plan.json")
    before = rank(plan, inventory(work, None, [], sources, None), {})
    after = rank(plan, evidence, {})
    assert after["next_probe"] == before["next_probe"] == "retry"
    assert after["shortlist"][0]["score"] == before["shortlist"][0]["score"]
    del plan["ideas"][1]["family"]
    with pytest.raises(ContractError, match="family"):
        rank(plan, evidence, {})


def test_decisions_use_the_historical_cutoff(work: Path) -> None:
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
        "checkpoint",
    )
    sha = run_git(work, "rev-parse", "HEAD")
    (work / "history.csv").write_text(HEADER)
    assert main((DISCOVER + f" --at-commit {sha} --save inventory.json").split()) == 0
    assert main(RANK.split()) == 0
    assert load_json(work / "receipt.json")["report"]["next_probe"] == "cache"
    assert main(["replay", "receipt.json", "--verify-sources"]) == 0
    assert main(["replay", "receipt.json", "--track", "history"]) == 2
    assert not inventory(work, None, [], [], None, decisions="history.csv")[
        "checkpoint"
    ]["paused"]


@pytest.mark.parametrize(
    "extra",
    [
        "one,x,unchanged,log,,",
        ",x,blocked,log,,",
        "z,!,blocked,log,,",
        "z,x,rejected,log,,",
        "z,x,blocked,,,",
        "z,x,changed,log,,",
        "z,x,changed,https://example.org,extra,",
        "z,x,changed,../path,extra,",
        "z,Read retry,changed,./log.md#1,reused evidence,",
        "z,x,blocked,log,extra,",
        "z,x,blocked",
        "z,x,blocked,log,,,oops",
    ],
)
def test_invalid_decisions(work: Path, extra: str) -> None:
    (work / "history.csv").write_text(HEADER + HISTORY + extra)
    assert main(DISCOVER.split()) == 2


def test_bad_options(work: Path) -> None:
    for args in (
        "--review-after 2",
        "--decisions history.csv --review-after 0",
        "--decisions traces.md",
    ):
        assert main(["discover", *args.split()]) == 2
    (work / "history.csv").write_text(HEADER.rstrip() + ",family\n")
    assert main(DISCOVER.split()) == 2


@pytest.mark.parametrize(
    "bad", [None, {}, {"note": "unseen.md"}, {"note": "review.md", "before": " "}]
)
def test_review_must_be_frozen_and_complete(work: Path, bad: object) -> None:
    plan = load_json(work / "plan.json")
    plan["prior_work"] = bad
    with pytest.raises(ContractError):
        rank(plan, inventory(work, None, [], ["traces.md", "review.md"], None), {})
