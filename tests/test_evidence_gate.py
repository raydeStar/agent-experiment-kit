from __future__ import annotations

import json
import subprocess
from pathlib import Path

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import (
    manifest_digest,
    sha256_file,
    sha256_json,
    write_json,
)
from agent_experiment_kit.validation import validate_changed_runtime, validate_manifest

HEX_A = "a" * 64
HEX_B = "b" * 64
BASELINE_SHA = "c" * 40
CANDIDATE_SHA = "d" * 40


def base_manifest() -> dict:
    snapshot = {
        "model": {"provider": "example", "id": "fixed-model", "temperature": 0},
        "prompt_hash": "1" * 64,
        "settings_hash": "2" * 64,
        "tool_manifest_hash": "3" * 64,
        "environment": "test",
    }
    manifest = {
        "schema_version": "2.0",
        "id": "exp-clean-contract",
        "revision": 1,
        "status": "planned",
        "claim_scope": "benchmark-uplift",
        "lane": "harness-capability",
        "hypothesis": "A bounded verifier improves strict success by at least ten points.",
        "mechanism": "bounded-verifier",
        "non_goals": ["Improve closed-book knowledge"],
        "repository": {
            "baseline_sha": BASELINE_SHA,
            "branch": "experiment/bounded-verifier",
        },
        "candidate": {"runtime_paths": ["src/runtime_candidate.py"]},
        "configuration": {"fingerprint": sha256_json(snapshot), "snapshot": snapshot},
        "evaluation": {
            "development_slice": "public-dev-v1",
            "primary_metric": {
                "name": "strict-success",
                "direction": "higher",
                "minimum_delta": 0.1,
                "analysis": {
                    "method": "paired-bootstrap-lower-bound",
                    "confidence_level": 0.95,
                    "minimum_sample_size": 20,
                    "bootstrap_samples": 1000,
                    "seed": 17,
                },
            },
            "controls": ["unchanged-harness"],
            "exact_repeat_required": True,
            "holdout": {
                "id": "opaque-holdout-v1",
                "dataset_fingerprint": HEX_B,
                "consumed": False,
                "expected_answers_exposed": False,
            },
            "rollback": "Restore every declared runtime path to the baseline commit.",
        },
        "preregistration": {"sealed_at": "2026-09-03T12:00:00Z", "digest": ""},
        "evidence": {"runs": []},
        "verdict": None,
    }
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    return manifest


def run_case(
    manifest: dict,
    phase: str,
    arm: str,
    value: float,
    index: int,
    *,
    dataset_id: str | None = None,
    dataset_fingerprint: str | None = None,
    input_prefix: str | None = None,
    source_sha: str | None = None,
) -> dict:
    is_validation = phase == "validation"
    resolved_dataset_id = dataset_id or (
        "opaque-holdout-v1" if is_validation else "development-set"
    )
    resolved_dataset_fingerprint = dataset_fingerprint or (
        HEX_B if is_validation else HEX_A
    )
    resolved_prefix = input_prefix or ("holdout" if is_validation else "development")
    run_id = f"{phase}-{arm}-{index}"
    observations = [
        {
            "item_id": f"item-{item_index:03d}",
            "input_fingerprint": sha256_json(f"{resolved_prefix}-{item_index:03d}"),
            "value": value,
            "guardrails_passed": True,
        }
        for item_index in range(20)
    ]
    identities = [
        {"item_id": item["item_id"], "input_fingerprint": item["input_fingerprint"]}
        for item in observations
    ]
    return {
        "result": {
            "schema_version": "2.0",
            "id": run_id,
            "experiment_id": manifest["id"],
            "phase": phase,
            "arm": arm,
            "manifest_digest": manifest["preregistration"]["digest"],
            "configuration_fingerprint": manifest["configuration"]["fingerprint"],
            "source_sha": source_sha
            or (BASELINE_SHA if arm == "baseline" else CANDIDATE_SHA),
            "dataset_id": resolved_dataset_id,
            "dataset_fingerprint": resolved_dataset_fingerprint,
            "item_set_fingerprint": sha256_json(
                sorted(identities, key=lambda item: item["item_id"])
            ),
            "runner": {
                "name": "test-runner",
                "version": "1.0",
                "command": "test-runner --frozen",
            },
            "started_at": f"2026-09-03T12:{10 + index:02d}:00Z",
            "ended_at": f"2026-09-03T12:{11 + index:02d}:00Z",
            "sample_size": len(observations),
            "primary_value": value,
            "guardrails_passed": True,
            "artifacts": [],
        },
        "observations": {
            "schema_version": "1.0",
            "experiment_id": manifest["id"],
            "run_id": run_id,
            "metric_name": manifest["evaluation"]["primary_metric"]["name"],
            "observations": observations,
        },
    }


def complete_runs(manifest: dict) -> list[dict]:
    cases: list[dict] = []
    for index, phase in enumerate(
        ("development", "exact-repeat", "validation"), start=1
    ):
        cases.append(run_case(manifest, phase, "baseline", 0.0, index * 2))
        cases.append(run_case(manifest, phase, "candidate", 1.0, index * 2 + 1))
    cases.append(
        run_case(
            manifest,
            "product-guardrail",
            "candidate",
            1.0,
            8,
            dataset_id="product-regression-v1",
            dataset_fingerprint="f" * 64,
            input_prefix="product",
        )
    )
    return cases


def write_case(root: Path, manifest: dict, cases: list[dict]) -> Path:
    experiment = root / "experiments" / manifest["id"]
    references = []
    for case in cases:
        result = case["result"]
        result["manifest_digest"] = manifest["preregistration"]["digest"]
        raw_relative = f"raw/{result['id']}.json"
        raw_path = experiment / raw_relative
        write_json(raw_path, case["observations"])
        result["artifacts"] = [
            {
                "role": "observations",
                "path": raw_relative,
                "sha256": sha256_file(raw_path),
            }
        ]
        run_relative = f"runs/{result['id']}.json"
        write_json(experiment / run_relative, result)
        references.append(run_relative)
    manifest["evidence"]["runs"] = references
    path = experiment / "manifest.json"
    write_json(path, manifest)
    return path


def promote(manifest: dict, claim_lane: str | None = None) -> None:
    manifest["status"] = "benchmark-qualified"
    manifest["verdict"] = {
        "decision": "benchmark-qualified",
        "claim_lane": claim_lane or manifest["lane"],
        "reason": "All predeclared gates passed.",
        "decided_at": "2026-09-03T13:00:00Z",
    }


def messages(path: Path, root: Path, *, git_provenance: bool = False) -> str:
    return "\n".join(
        validate_manifest(path, repository_root=root, git_provenance=git_provenance)
    )


def git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args], cwd=root, check=True, capture_output=True, text=True
    )
    return completed.stdout.strip()


def test_clean_benchmark_qualification_passes(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest)
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    assert validate_manifest(path, repository_root=tmp_path) == []


def test_contract_verified_cannot_be_reported_as_benchmark_uplift(
    tmp_path: Path,
) -> None:
    manifest = base_manifest()
    manifest["claim_scope"] = "contract-hardening"
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    manifest["status"] = "contract-verified"
    manifest["verdict"] = {
        "decision": "contract-verified",
        "claim_lane": manifest["lane"],
        "reason": "The deterministic contract passed all declared controls.",
        "decided_at": "2026-09-03T13:00:00Z",
    }
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    assert validate_manifest(path, repository_root=tmp_path) == []

    manifest["status"] = "benchmark-qualified"
    manifest["verdict"]["decision"] = "benchmark-qualified"
    write_json(path, manifest)
    assert "verdict decision and claim scope differ" in messages(path, tmp_path)


def test_rejects_missing_or_tampered_raw_artifact(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest)
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    raw_path = path.parent / "raw/development-candidate-3.json"
    raw_path.write_text("{}\n", encoding="utf-8")
    assert "artifact hash mismatch" in messages(path, tmp_path)
    raw_path.unlink()
    assert "cannot hash artifact" in messages(path, tmp_path)


def test_rejects_primary_value_not_derived_from_observations(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    cases[1]["result"]["primary_value"] = 99.0
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    assert "primary value was not derived" in messages(path, tmp_path)


def test_rejects_unpaired_development_datasets(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    cases[1]["result"]["dataset_id"] = "cherry-picked-candidate-set"
    cases[1]["result"]["dataset_fingerprint"] = "9" * 64
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    assert "baseline and candidate dataset identities differ" in messages(
        path, tmp_path
    )


def test_rejects_repeat_on_different_item_set(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    replacement = run_case(
        manifest, "exact-repeat", "candidate", 1.0, 5, input_prefix="new-items"
    )
    cases[3] = replacement
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    failure = messages(path, tmp_path)
    assert (
        "paired input differs" in failure
        or "did not repeat the development item set" in failure
    )


def test_rejects_candidate_code_changed_between_runs(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    cases[3]["result"]["source_sha"] = "e" * 40
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    assert "candidate source SHA changed" in messages(path, tmp_path)


def test_rejects_overlap_between_development_and_holdout(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    for case in cases:
        if case["result"]["phase"] == "validation":
            for index, item in enumerate(case["observations"]["observations"]):
                item["input_fingerprint"] = sha256_json(f"development-{index:03d}")
            identities = [
                {
                    "item_id": item["item_id"],
                    "input_fingerprint": item["input_fingerprint"],
                }
                for item in case["observations"]["observations"]
            ]
            case["result"]["item_set_fingerprint"] = sha256_json(identities)
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    assert "validation inputs overlap development inputs" in messages(path, tmp_path)


def test_rejects_product_quality_acceptance_without_product_guardrail(
    tmp_path: Path,
) -> None:
    manifest = base_manifest()
    manifest["lane"] = "product-quality"
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    cases = [
        case
        for case in complete_runs(manifest)
        if case["result"]["phase"] != "product-guardrail"
    ]
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    assert "product guardrail evidence is missing" in messages(path, tmp_path)


def test_statistical_lower_bound_must_clear_minimum_effect(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    for case in cases:
        if (
            case["result"]["arm"] == "candidate"
            and case["result"]["phase"] != "product-guardrail"
        ):
            observations = case["observations"]["observations"]
            for index, item in enumerate(observations):
                item["value"] = 1.0 if index < 11 else -1.0
            case["result"]["primary_value"] = 0.1
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    assert "development did not pass" in messages(path, tmp_path)


def test_rejects_post_hoc_manifest_mutation(tmp_path: Path) -> None:
    manifest = base_manifest()
    manifest["hypothesis"] = (
        "This hypothesis was edited after sealing, and that is forbidden."
    )
    path = write_case(tmp_path, manifest, [])
    assert "post-hoc manifest mutation" in messages(path, tmp_path)


def test_rejects_configuration_mismatch(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    cases[1]["result"]["configuration_fingerprint"] = "9" * 64
    path = write_case(tmp_path, manifest, cases)
    assert "configuration mismatch" in messages(path, tmp_path)


def test_rejects_lucky_development_win_when_repeat_fails(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = complete_runs(manifest)
    for case in cases:
        if (
            case["result"]["phase"] == "exact-repeat"
            and case["result"]["arm"] == "candidate"
        ):
            for item in case["observations"]["observations"]:
                item["value"] = 0.0
            case["result"]["primary_value"] = 0.0
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    assert "exact-repeat did not pass" in messages(path, tmp_path)


def test_rejects_holdout_use_before_repeat_passes(tmp_path: Path) -> None:
    manifest = base_manifest()
    cases = [
        case
        for case in complete_runs(manifest)
        if case["result"]["phase"] in {"validation", "product-guardrail"}
    ]
    path = write_case(tmp_path, manifest, cases)
    assert "validation was consumed before an exact repeat passed" in messages(
        path, tmp_path
    )


def test_rejects_exposed_holdout_answers(tmp_path: Path) -> None:
    manifest = base_manifest()
    manifest["evaluation"]["holdout"]["expected_answers_exposed"] = True
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    path = write_case(tmp_path, manifest, [])
    assert "expected answers or scorer internals were exposed" in messages(
        path, tmp_path
    )


def test_rejects_cross_lane_acceptance_claim(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest, "model-capacity")
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    assert "verdict lane differs" in messages(path, tmp_path)


def test_protected_runtime_change_requires_accepted_manifest(tmp_path: Path) -> None:
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.email", "tests@example.invalid")
    git(tmp_path, "config", "user.name", "Evidence Gate Tests")
    runtime = tmp_path / "src/runtime.py"
    runtime.parent.mkdir(parents=True)
    runtime.write_text("value = 1\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Baseline")
    base = git(tmp_path, "rev-parse", "HEAD")
    runtime.write_text("value = 2\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Ungoverned behavior change")
    policy = {"protected_runtime_paths": ["src/**"]}
    errors = validate_changed_runtime(tmp_path, [], base, policy)
    assert errors == [
        "protected runtime change lacks an accepted experiment: src/runtime.py"
    ]

    manifest = base_manifest()
    manifest["repository"]["baseline_sha"] = base
    manifest["candidate"]["runtime_paths"] = ["src/runtime.py"]
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    candidate = git(tmp_path, "rev-parse", "HEAD")
    cases = complete_runs(manifest)
    for case in cases:
        case["result"]["source_sha"] = (
            base if case["result"]["arm"] == "baseline" else candidate
        )
    promote(manifest)
    manifest_path = write_case(tmp_path, manifest, cases)
    assert (
        validate_changed_runtime(tmp_path, [(manifest_path, manifest)], base, policy)
        == []
    )

    manifest["repository"]["baseline_sha"] = "f" * 40
    assert validate_changed_runtime(
        tmp_path, [(manifest_path, manifest)], base, policy
    ) == ["protected runtime change lacks an accepted experiment: src/runtime.py"]


def test_git_provenance_accepts_predeclared_measured_candidate(tmp_path: Path) -> None:
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.email", "tests@example.invalid")
    git(tmp_path, "config", "user.name", "Evidence Gate Tests")
    runtime = tmp_path / "src/runtime_candidate.py"
    runtime.parent.mkdir(parents=True)
    runtime.write_text("candidate = False\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Baseline")
    baseline = git(tmp_path, "rev-parse", "HEAD")

    manifest = base_manifest()
    manifest["repository"]["baseline_sha"] = baseline
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    path = write_case(tmp_path, manifest, [])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Predeclare experiment")

    runtime.write_text("candidate = True\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Implement candidate")
    candidate = git(tmp_path, "rev-parse", "HEAD")

    cases = complete_runs(manifest)
    for case in cases:
        case["result"]["source_sha"] = (
            baseline if case["result"]["arm"] == "baseline" else candidate
        )
    promote(manifest)
    path = write_case(tmp_path, manifest, cases)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Add measured evidence")
    assert validate_manifest(path, repository_root=tmp_path, git_provenance=True) == []


def test_repository_provenance_allows_sequential_accepted_experiments(
    tmp_path: Path,
) -> None:
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.email", "tests@example.invalid")
    git(tmp_path, "config", "user.name", "Evidence Gate Tests")
    runtime = tmp_path / "src/runtime_candidate.py"
    runtime.parent.mkdir(parents=True)
    runtime.write_text("candidate = 0\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Baseline")
    first_baseline = git(tmp_path, "rev-parse", "HEAD")

    first = base_manifest()
    first["id"] = "exp-first-accepted"
    first["repository"]["baseline_sha"] = first_baseline
    first["preregistration"]["digest"] = manifest_digest(first)
    first_path = write_case(tmp_path, first, [])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Predeclare first experiment")

    runtime.write_text("candidate = 1\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Implement first candidate")
    first_candidate = git(tmp_path, "rev-parse", "HEAD")
    first_cases = complete_runs(first)
    for case in first_cases:
        case["result"]["source_sha"] = (
            first_baseline
            if case["result"]["arm"] == "baseline"
            else first_candidate
        )
    promote(first)
    first_path = write_case(tmp_path, first, first_cases)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Accept first experiment")
    second_baseline = git(tmp_path, "rev-parse", "HEAD")

    second = base_manifest()
    second["id"] = "exp-second-accepted"
    second["repository"]["baseline_sha"] = second_baseline
    second["repository"]["branch"] = "experiment/second-candidate"
    second["preregistration"]["digest"] = manifest_digest(second)
    second_path = write_case(tmp_path, second, [])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Predeclare second experiment")

    runtime.write_text("candidate = 2\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Implement second candidate")
    second_candidate = git(tmp_path, "rev-parse", "HEAD")
    second_cases = complete_runs(second)
    for case in second_cases:
        case["result"]["source_sha"] = (
            second_baseline
            if case["result"]["arm"] == "baseline"
            else second_candidate
        )
    promote(second)
    second_path = write_case(tmp_path, second, second_cases)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Accept second experiment")

    assert "candidate runtime changed after measured source SHA" in messages(
        first_path, tmp_path, git_provenance=True
    )
    assert validate_manifest(
        second_path, repository_root=tmp_path, git_provenance=True
    ) == []
    assert (
        main(
            [
                "--repository-root",
                str(tmp_path),
                "validate",
                "--git-provenance",
            ]
        )
        == 0
    )


def test_rejected_candidate_must_be_restored_to_baseline(tmp_path: Path) -> None:
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.email", "tests@example.invalid")
    git(tmp_path, "config", "user.name", "Evidence Gate Tests")
    runtime = tmp_path / "src/runtime_candidate.py"
    runtime.parent.mkdir(parents=True)
    runtime.write_text("candidate = False\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Baseline")
    baseline = git(tmp_path, "rev-parse", "HEAD")

    manifest = base_manifest()
    manifest["repository"]["baseline_sha"] = baseline
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    path = write_case(tmp_path, manifest, [])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Predeclare rejected experiment")

    runtime.write_text("candidate = True\n", encoding="utf-8")
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Implement rejected candidate")
    candidate = git(tmp_path, "rev-parse", "HEAD")
    cases = [
        run_case(manifest, "development", "baseline", 1.0, 2, source_sha=baseline),
        run_case(manifest, "development", "candidate", 0.0, 3, source_sha=candidate),
    ]
    manifest["status"] = "rejected"
    manifest["verdict"] = {
        "decision": "rejected",
        "claim_lane": manifest["lane"],
        "reason": "The candidate lost its development control.",
        "decided_at": "2026-09-03T13:00:00Z",
    }
    path = write_case(tmp_path, manifest, cases)
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Record rejection evidence")
    assert "was not restored to baseline" in messages(
        path, tmp_path, git_provenance=True
    )

    runtime.write_text("candidate = False\n", encoding="utf-8")
    git(tmp_path, "add", "src/runtime_candidate.py")
    git(tmp_path, "commit", "-m", "Remove rejected behavior")
    assert validate_manifest(path, repository_root=tmp_path, git_provenance=True) == []


def test_compare_and_finalize_write_only_supported_acceptance(tmp_path: Path) -> None:
    manifest = base_manifest()
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    comparison = path.parent / "comparison.json"
    assert (
        main(
            [
                "--repository-root",
                str(tmp_path),
                "compare",
                "--id",
                manifest["id"],
                "--output",
                str(comparison),
            ]
        )
        == 0
    )
    assert (
        main(
            [
                "--repository-root",
                str(tmp_path),
                "finalize",
                "--id",
                manifest["id"],
                "--decision",
                "benchmark-qualified",
                "--reason",
                "All sealed gates passed.",
                "--decided-at",
                "2026-09-03T13:00:00Z",
            ]
        )
        == 0
    )
    verdict = json.loads((path.parent / "verdict.json").read_text(encoding="utf-8"))
    report = json.loads(comparison.read_text(encoding="utf-8"))
    assert verdict["decision"] == "benchmark-qualified"
    assert report["phases"]["development"]["lower_confidence_bound"] == 1.0
