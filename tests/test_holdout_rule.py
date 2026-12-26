"""The holdout rule: seen items must show the gain, unseen items must prove it."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_cli import init_args
from test_evidence_gate import (
    base_manifest,
    complete_runs,
    messages,
    promote,
    write_case,
)
from test_gate_hardening import POLICY, RUNTIME, accept, commit, repository

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import (
    ContractError,
    load_json,
    manifest_digest,
    write_json,
)
from agent_experiment_kit.planning import observation_noise, plan
from agent_experiment_kit.validation import (
    load_policy,
    validate_changed_runtime,
    validate_manifest,
)

OPTED_IN = {"allowed_decision_rules": ["every-phase", "holdout"]}


def holdout_manifest() -> dict:
    manifest = base_manifest()
    manifest["schema_version"] = "3.0"
    analysis = manifest["evaluation"]["primary_metric"]["analysis"]
    analysis["method"] = "holdout-lower-bound"
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    return manifest


def opt_in(root: Path) -> None:
    write_json(root / "experiments" / "policy.json", OPTED_IN)


def set_wins(cases: list[dict], wins: dict[str, int], losses: int = 0) -> None:
    """Give the candidate `wins` solved items in a phase the baseline mostly fails."""
    for case in cases:
        result, rows = case["result"], case["observations"]["observations"]
        if result["phase"] not in wins:
            continue
        for index, row in enumerate(rows):
            if result["arm"] == "candidate":
                row["value"] = float(index < wins[result["phase"]])
            else:
                row["value"] = float(index >= len(rows) - losses)
        result["primary_value"] = sum(row["value"] for row in rows) / len(rows)


def judged(root: Path, manifest: dict, wins: dict[str, int], losses: int = 0) -> str:
    cases = complete_runs(manifest)
    set_wins(cases, wins, losses)
    promote(manifest)
    return messages(write_case(root, manifest, cases), root)


# With 20 items and a minimum delta of 0.1: three wins show the gain (0.15), but
# their lower bound does not reach it. Twelve wins prove it.
SHOWS, PROVES = 3, 12


def test_seen_items_show_the_gain_and_unseen_items_prove_it(tmp_path: Path) -> None:
    opt_in(tmp_path)
    wins = {"development": SHOWS, "exact-repeat": SHOWS, "validation": PROVES}
    assert judged(tmp_path, holdout_manifest(), wins) == ""


def test_the_strict_rule_still_rejects_the_same_evidence(tmp_path: Path) -> None:
    wins = {"development": SHOWS, "exact-repeat": SHOWS, "validation": PROVES}
    failure = judged(tmp_path, base_manifest(), wins)
    assert "development did not pass" in failure
    assert "exact-repeat did not pass" in failure


def test_a_candidate_tuned_to_its_development_items_is_rejected(tmp_path: Path) -> None:
    # Perfect on everything it was built against, unproven on anything new. Pooling
    # the phases would accept this one; that is why the rule does not pool.
    opt_in(tmp_path)
    wins = {"development": 20, "exact-repeat": 20, "validation": SHOWS}
    failure = judged(tmp_path, holdout_manifest(), wins)
    assert "validation did not pass" in failure
    assert "development did not pass" not in failure


@pytest.mark.parametrize("phase", ["development", "exact-repeat"])
def test_an_earlier_phase_that_does_not_show_the_gain_fails(
    tmp_path: Path, phase: str
) -> None:
    opt_in(tmp_path)
    wins = {"development": SHOWS, "exact-repeat": SHOWS, "validation": PROVES}
    wins[phase] = 1
    assert f"{phase} did not pass" in judged(tmp_path, holdout_manifest(), wins)


def test_losses_count_against_a_shown_gain(tmp_path: Path) -> None:
    opt_in(tmp_path)
    wins = {"development": SHOWS, "exact-repeat": SHOWS, "validation": PROVES}
    failure = judged(tmp_path, holdout_manifest(), wins, losses=2)
    assert "development did not pass" in failure


def test_the_holdout_is_not_spent_before_the_repeat_shows_the_gain(
    tmp_path: Path,
) -> None:
    opt_in(tmp_path)
    manifest = holdout_manifest()
    cases = complete_runs(manifest)
    set_wins(cases, {"exact-repeat": 0})
    path = write_case(tmp_path, manifest, cases)
    assert "validation was consumed before an exact repeat passed" in messages(
        path, tmp_path
    )


def test_the_rule_cannot_change_after_the_seal(tmp_path: Path) -> None:
    opt_in(tmp_path)
    manifest = base_manifest()
    path = write_case(tmp_path, manifest, [])
    analysis = manifest["evaluation"]["primary_metric"]["analysis"]
    analysis["method"] = "holdout-lower-bound"
    write_json(path, manifest)
    assert "'paired-bootstrap-lower-bound' was expected" in messages(path, tmp_path)
    manifest["schema_version"] = "3.0"
    write_json(path, manifest)
    assert "frozen declaration digest does not match" in messages(path, tmp_path)


def test_a_v3_manifest_cannot_claim_the_strict_method(tmp_path: Path) -> None:
    opt_in(tmp_path)
    manifest = base_manifest()
    manifest["schema_version"] = "3.0"
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    path = write_case(tmp_path, manifest, [])
    assert "'holdout-lower-bound' was expected" in messages(path, tmp_path)


# --- the repository opts in, not the author -----------------------------------------


def test_a_repository_that_has_not_opted_in_refuses_the_rule(tmp_path: Path) -> None:
    path = write_case(tmp_path, holdout_manifest(), [])
    assert "decision rule not allowed by repository policy" in messages(path, tmp_path)
    assert load_policy(tmp_path)["allowed_decision_rules"] == ["every-phase"]


@pytest.mark.parametrize("rules", [[], ["pooled"], "holdout"])
def test_an_unknown_rule_in_the_policy_is_refused(
    tmp_path: Path, rules: object
) -> None:
    write_json(
        tmp_path / "experiments" / "policy.json", {"allowed_decision_rules": rules}
    )
    with pytest.raises(ContractError):
        load_policy(tmp_path)


def test_a_pull_request_cannot_opt_itself_in(tmp_path: Path) -> None:
    baseline = repository(tmp_path, policy=POLICY)
    opted = {**POLICY, **OPTED_IN}
    write_json(tmp_path / "experiments" / "policy.json", opted)
    manifest = holdout_manifest()
    manifest["repository"]["baseline_sha"] = baseline
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    write_case(tmp_path, manifest, [])
    commit(tmp_path, "Predeclare, and allow the holdout rule in the same change")
    (tmp_path / RUNTIME).write_text("candidate = True\n", encoding="utf-8")
    candidate = commit(tmp_path, "Candidate")
    path = accept(tmp_path, manifest, baseline, candidate)
    loaded = [(path, load_json(path))]
    assert messages(path, tmp_path, git_provenance=True) == ""
    refused = validate_changed_runtime(tmp_path, loaded, baseline, POLICY)
    assert refused and "lacks an accepted experiment" in refused[0]
    assert validate_changed_runtime(tmp_path, loaded, baseline, opted) == []


def test_init_seals_the_chosen_rule(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = [*init_args(tmp_path), "--decision-rule", "holdout"]
    assert main(arguments) == 2
    assert "allowed_decision_rules" in capsys.readouterr().err
    assert not list((tmp_path / "experiments").glob("*/manifest.json"))
    opt_in(tmp_path)
    assert main(arguments) == 0
    path = next((tmp_path / "experiments").glob("*/manifest.json"))
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["schema_version"] == "3.0"
    analysis = manifest["evaluation"]["primary_metric"]["analysis"]
    assert analysis["method"] == "holdout-lower-bound"
    assert validate_manifest(path, repository_root=tmp_path) == []


def test_compare_says_what_each_phase_was_judged_on(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    opt_in(tmp_path)
    manifest = holdout_manifest()
    write_case(tmp_path, manifest, complete_runs(manifest))
    compare = ["--repository-root", str(tmp_path), "compare", "--id", manifest["id"]]
    assert main([*compare, "--require-pass", "validation"]) == 0
    phases = json.loads(capsys.readouterr().out)["phases"]
    assert phases["development"]["judged_on"] == "delta"
    assert phases["validation"]["judged_on"] == "lower_confidence_bound"


# --- planning -----------------------------------------------------------------------


def test_the_holdout_rule_needs_a_smaller_gain_for_the_same_runs() -> None:
    strict = plan(0.02, 0.95, 58, flip_rate=0.137, expected_gain=0.103)
    holdout = plan(0.02, 0.95, 58, flip_rate=0.137, expected_gain=0.103, rule="holdout")
    assert holdout["full_evaluations"] == strict["full_evaluations"]
    assert holdout["all_phases_pass"] > 4 * strict["all_phases_pass"]
    assert holdout["smallest_gain_all_phases"] < strict["smallest_gain_all_phases"]
    # The promise about new items is the same as the strict rule's last phase.
    assert holdout["false_pass_if_no_gain"] == pytest.approx(
        strict["false_pass_if_no_gain"], abs=1e-6
    )


def test_the_holdout_forecast_inverts_itself() -> None:
    base = plan(0.05, 0.95, 200, 0.5, rule="holdout")
    smallest = base["smallest_gain_all_phases"]
    again = plan(0.05, 0.95, 200, 0.5, expected_gain=smallest, rule="holdout")
    assert again["all_phases_pass"] == pytest.approx(0.8)
    assert again["items_needed_all_phases"] == pytest.approx(200, abs=1)
    assert again["items_needed_one_phase"] <= again["items_needed_all_phases"]


def test_more_unseen_items_are_what_buys_a_smaller_gain() -> None:
    even = plan(0.02, 0.95, 58, 0.37, rule="holdout")
    moved = plan(0.02, 0.95, 35, 0.37, rule="holdout", validation_items=104)
    assert moved["full_evaluations"] == even["full_evaluations"]
    assert moved["smallest_gain_all_phases"] < even["smallest_gain_all_phases"]


def test_holdout_planning_refuses_what_it_cannot_forecast() -> None:
    at_delta = plan(0.05, 0.95, 5000, 0.5, expected_gain=0.05, rule="holdout")
    assert at_delta["items_needed_all_phases"] is None
    # One pass/fail item can never prove anything; the forecast tops out at one.
    single = plan(0.02, 0.95, 1, flip_rate=0.2, rule="holdout")
    assert single["smallest_gain_all_phases"] <= 1
    for wrong in (
        {"validation_items": 60},
        {"rule": "pooled"},
        {"rule": "holdout", "validation_items": 0},
    ):
        with pytest.raises(ContractError):
            plan(0.05, 0.95, 100, 0.5, **wrong)


def test_plan_command_reads_the_rule_from_the_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    manifest = holdout_manifest()
    write_case(tmp_path, manifest, [])
    planned = ["--repository-root", str(tmp_path), "plan", "--id", manifest["id"]]
    assert main([*planned, "--flip-rate", "0.2", "--expected-gain", "0.3"]) == 0
    output = capsys.readouterr().out
    assert "Holdout rule" in output and "unseen items must prove it" in output


# --- items that never move ----------------------------------------------------------


def noise_run(run_id: str, values: list[float]) -> dict:
    return {
        "run_id": run_id,
        "metric_name": "strict-success",
        "observations": [
            {"item_id": f"item-{i}", "input_fingerprint": "a" * 64, "value": value}
            for i, value in enumerate(values)
        ],
    }


def test_noise_names_items_that_never_move_and_how_sure_that_is() -> None:
    noise = observation_noise(
        [noise_run(f"run-{r}", [0, 1, r % 2, 0]) for r in range(5)]
    )
    assert noise["never_solved"] == ["item-0", "item-3"]
    assert noise["always_solved"] == ["item-1"]
    # Five straight failures still allow a solve rate of 45%.
    assert noise["never_solved_ceiling"] == pytest.approx(0.451, abs=0.001)


def test_noise_does_not_call_a_low_score_unsolved() -> None:
    noise = observation_noise([noise_run(f"run-{r}", [0, 0.4]) for r in range(2)])
    assert noise["never_solved"] == [] and noise["always_solved"] == []
