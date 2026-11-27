"""Each case corrupts otherwise-acceptable evidence in one way.

The gate must name the defect. A gate that accepts good evidence proves little;
these tests show it refusing bad evidence, one refusal at a time.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest
from test_evidence_gate import (
    base_manifest,
    complete_runs,
    messages,
    promote,
    write_case,
)

from agent_experiment_kit.core import (
    ContractError,
    load_json,
    manifest_digest,
    write_json,
)
from agent_experiment_kit.validation import load_policy

Corruption = Callable[[dict, list[dict]], None]


def case_named(cases: list[dict], run_id: str) -> dict:
    return next(case for case in cases if case["result"]["id"] == run_id)


def reseal(manifest: dict) -> None:
    manifest["preregistration"]["digest"] = manifest_digest(manifest)


def observations_for_another_experiment(manifest: dict, cases: list[dict]) -> None:
    case_named(cases, "development-candidate-3")["observations"]["experiment_id"] = (
        "exp-someone-else"
    )


def observations_for_another_run(manifest: dict, cases: list[dict]) -> None:
    case_named(cases, "development-candidate-3")["observations"]["run_id"] = "other"


def observations_of_another_metric(manifest: dict, cases: list[dict]) -> None:
    case_named(cases, "development-candidate-3")["observations"]["metric_name"] = (
        "latency"
    )


def duplicated_item(manifest: dict, cases: list[dict]) -> None:
    rows = case_named(cases, "development-candidate-3")["observations"]["observations"]
    rows[1] = dict(rows[0])


def overstated_sample_size(manifest: dict, cases: list[dict]) -> None:
    case_named(cases, "development-candidate-3")["result"]["sample_size"] = 21


def hidden_guardrail_failure(manifest: dict, cases: list[dict]) -> None:
    rows = case_named(cases, "development-candidate-3")["observations"]["observations"]
    rows[0]["guardrails_passed"] = False


def too_few_items(manifest: dict, cases: list[dict]) -> None:
    manifest["evaluation"]["primary_metric"]["analysis"]["minimum_sample_size"] = 50
    reseal(manifest)


def status_without_matching_verdict(manifest: dict, cases: list[dict]) -> None:
    manifest["status"] = "rejected"


def terminal_status_without_verdict(manifest: dict, cases: list[dict]) -> None:
    manifest["verdict"] = None


def run_for_another_experiment(manifest: dict, cases: list[dict]) -> None:
    case_named(cases, "development-baseline-2")["result"]["experiment_id"] = (
        "exp-someone-else"
    )


def baseline_measured_at_the_wrong_commit(manifest: dict, cases: list[dict]) -> None:
    case_named(cases, "development-baseline-2")["result"]["source_sha"] = "e" * 40


def evidence_older_than_the_seal(manifest: dict, cases: list[dict]) -> None:
    result = case_named(cases, "development-baseline-2")["result"]
    result["started_at"] = "2026-09-03T11:00:00Z"
    result["ended_at"] = "2026-09-03T11:01:00Z"


def run_that_ended_before_it_started(manifest: dict, cases: list[dict]) -> None:
    result = case_named(cases, "development-baseline-2")["result"]
    result["ended_at"] = "2026-09-03T12:00:30Z"


def repeat_started_before_development_finished(
    manifest: dict, cases: list[dict]
) -> None:
    result = case_named(cases, "exact-repeat-baseline-4")["result"]
    result["started_at"] = "2026-09-03T12:12:30Z"


def validation_on_an_undeclared_dataset(manifest: dict, cases: list[dict]) -> None:
    for run_id in ("validation-baseline-6", "validation-candidate-7"):
        case_named(cases, run_id)["result"]["dataset_id"] = "another-holdout"


def holdout_already_consumed(manifest: dict, cases: list[dict]) -> None:
    manifest["evaluation"]["holdout"]["consumed"] = True
    reseal(manifest)


def failed_product_guardrail(manifest: dict, cases: list[dict]) -> None:
    case = case_named(cases, "product-guardrail-candidate-8")
    case["result"]["guardrails_passed"] = False
    for row in case["observations"]["observations"]:
        row["guardrails_passed"] = False


def missing_product_guardrail(manifest: dict, cases: list[dict]) -> None:
    cases.remove(case_named(cases, "product-guardrail-candidate-8"))


@pytest.mark.parametrize(
    ("corrupt", "expected"),
    [
        (observations_for_another_experiment, "observations experiment id mismatch"),
        (observations_for_another_run, "observations run id mismatch"),
        (observations_of_another_metric, "observations metric mismatch"),
        (duplicated_item, "duplicate observation item id"),
        (overstated_sample_size, "sample size does not match raw observations"),
        (hidden_guardrail_failure, "guardrail result was not derived"),
        (too_few_items, "is below predeclared minimum"),
        (status_without_matching_verdict, "status and verdict decision differ"),
        (terminal_status_without_verdict, "terminal experiment status requires"),
        (run_for_another_experiment, "experiment id mismatch"),
        (baseline_measured_at_the_wrong_commit, "baseline source SHA mismatch"),
        (evidence_older_than_the_seal, "post-hoc evidence predates manifest seal"),
        (run_that_ended_before_it_started, "run ended before it started"),
        (repeat_started_before_development_finished, "phase order violation"),
        (validation_on_an_undeclared_dataset, "holdout identity or fingerprint"),
        (holdout_already_consumed, "holdout was already consumed"),
        (failed_product_guardrail, "product guardrail evidence is missing or failed"),
        (missing_product_guardrail, "product guardrail evidence is missing or failed"),
    ],
    ids=lambda value: value.__name__ if callable(value) else None,
)
def test_gate_names_each_defect(
    tmp_path: Path, corrupt: Corruption, expected: str
) -> None:
    manifest = base_manifest()
    promote(manifest)
    cases = complete_runs(manifest)
    corrupt(manifest, cases)
    path = write_case(tmp_path, manifest, cases)
    assert expected in messages(path, tmp_path)


def test_untouched_evidence_still_passes(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest)
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    assert messages(path, tmp_path) == ""


def test_the_same_run_cannot_be_counted_twice(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest)
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    original = path.parent / "runs" / "development-baseline-2.json"
    write_json(path.parent / "runs" / "copy.json", load_json(original))
    manifest["evidence"]["runs"].append("runs/copy.json")
    write_json(path, manifest)
    report = messages(path, tmp_path)
    assert "duplicate run id: development-baseline-2" in report
    assert "ambiguous repeated phase/arm evidence: development baseline" in report


def test_run_reference_cannot_leave_the_experiment_directory(tmp_path: Path) -> None:
    manifest = base_manifest()
    path = write_case(tmp_path, manifest, [])
    write_json(tmp_path / "experiments" / "outside.json", {"id": "outside"})
    manifest["evidence"]["runs"] = ["../outside.json"]
    write_json(path, manifest)
    assert "schema evidence.runs.0" in messages(path, tmp_path)


def test_artifact_reference_cannot_leave_the_experiment_directory(
    tmp_path: Path,
) -> None:
    manifest = base_manifest()
    promote(manifest)
    cases = complete_runs(manifest)
    path = write_case(tmp_path, manifest, cases)
    run_path = path.parent / "runs" / "development-baseline-2.json"
    run = load_json(run_path)
    # The schema allows dots and slashes inside an artifact path, so this
    # traversal reaches the directory check in the gate itself.
    run["artifacts"][0]["path"] = "raw/../../outside.json"
    write_json(run_path, run)
    assert "artifact reference escapes experiment directory" in messages(path, tmp_path)


def test_policy_restricts_lanes(tmp_path: Path) -> None:
    write_json(
        tmp_path / "experiments" / "policy.json",
        {"schema_version": "1.0", "allowed_claim_lanes": ["model-capacity"]},
    )
    manifest = base_manifest()
    path = write_case(tmp_path, manifest, [])
    assert "unsupported lane under repository policy" in messages(path, tmp_path)


def test_policy_defaults_apply_without_a_policy_file(tmp_path: Path) -> None:
    policy = load_policy(tmp_path)
    assert policy["protected_runtime_paths"] == []
    assert "harness-capability" in policy["allowed_claim_lanes"]


@pytest.mark.parametrize(
    "policy",
    [
        {"unexpected": True},
        {"protected_runtime_paths": "src/**"},
        {"allowed_claim_lanes": ["not-a-lane"]},
        {"allowed_claim_lanes": "model-capacity"},
    ],
)
def test_malformed_policy_is_refused(tmp_path: Path, policy: dict) -> None:
    write_json(tmp_path / "experiments" / "policy.json", policy)
    with pytest.raises(ContractError):
        load_policy(tmp_path)
