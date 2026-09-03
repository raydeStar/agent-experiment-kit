from __future__ import annotations

from pathlib import Path
import subprocess

from agent_experiment_kit.core import manifest_digest, sha256_json, write_json
from agent_experiment_kit.cli import main
from agent_experiment_kit.validation import validate_manifest

HEX_A = "a" * 64
HEX_B = "b" * 64
BASELINE_SHA = "c" * 40


def base_manifest() -> dict:
    snapshot = {
        "model": {"provider": "example", "id": "fixed-model", "temperature": 0},
        "prompt_hash": "1" * 64,
        "settings_hash": "2" * 64,
        "tool_manifest_hash": "3" * 64,
        "environment": "test",
    }
    manifest = {
        "schema_version": "1.0",
        "id": "exp-clean-contract",
        "revision": 1,
        "status": "planned",
        "lane": "harness-capability",
        "hypothesis": "A bounded verifier improves strict success by at least ten points.",
        "mechanism": "bounded-verifier",
        "non_goals": ["Improve closed-book knowledge"],
        "repository": {"baseline_sha": BASELINE_SHA, "branch": "experiment/bounded-verifier"},
        "candidate": {"runtime_paths": ["src/runtime_candidate.py"]},
        "configuration": {"fingerprint": sha256_json(snapshot), "snapshot": snapshot},
        "evaluation": {
            "development_slice": "public-dev-v1",
            "primary_metric": {"name": "strict-success", "direction": "higher", "minimum_delta": 0.1},
            "controls": ["unchanged-harness"],
            "exact_repeat_required": True,
            "holdout": {
                "id": "opaque-holdout-v1",
                "dataset_fingerprint": HEX_B,
                "consumed": False,
                "expected_answers_exposed": False,
            },
            "rollback": "Remove the declared runtime paths.",
        },
        "preregistration": {"sealed_at": "2026-09-03T12:00:00Z", "digest": ""},
        "evidence": {"runs": []},
        "verdict": None,
    }
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    return manifest


def run(manifest: dict, phase: str, arm: str, value: float, index: int, **overrides) -> dict:
    dataset_id = "opaque-holdout-v1" if phase == "validation" else f"{phase}-set"
    dataset_fingerprint = HEX_B if phase == "validation" else "d" * 64
    result = {
        "schema_version": "1.0",
        "id": f"{phase}-{arm}-{index}",
        "experiment_id": manifest["id"],
        "phase": phase,
        "arm": arm,
        "manifest_digest": manifest["preregistration"]["digest"],
        "configuration_fingerprint": manifest["configuration"]["fingerprint"],
        "dataset_id": dataset_id,
        "dataset_fingerprint": dataset_fingerprint,
        "started_at": f"2026-09-03T12:{10 + index:02d}:00Z",
        "ended_at": f"2026-09-03T12:{11 + index:02d}:00Z",
        "primary_value": value,
        "guardrails_passed": True,
        "artifacts": [{"path": f"raw/{phase}-{arm}.json", "sha256": "e" * 64}],
    }
    result.update(overrides)
    return result


def write_case(root: Path, manifest: dict, runs: list[dict]) -> Path:
    experiment = root / "experiments" / manifest["id"]
    references = []
    for item in runs:
        relative = f"runs/{item['id']}.json"
        write_json(experiment / relative, item)
        references.append(relative)
    manifest["evidence"]["runs"] = references
    path = experiment / "manifest.json"
    write_json(path, manifest)
    return path


def complete_runs(manifest: dict) -> list[dict]:
    items: list[dict] = []
    for index, phase in enumerate(("development", "exact-repeat", "validation"), start=1):
        items.append(run(manifest, phase, "baseline", 0.5, index * 2))
        items.append(run(manifest, phase, "candidate", 0.7, index * 2 + 1))
    items.append(run(manifest, "product-guardrail", "candidate", 1.0, 8))
    return items


def promote(manifest: dict, claim_lane: str | None = None) -> None:
    manifest["status"] = "promoted"
    manifest["verdict"] = {
        "decision": "promoted",
        "claim_lane": claim_lane or manifest["lane"],
        "reason": "All predeclared gates passed.",
        "decided_at": "2026-09-03T13:00:00Z",
    }


def messages(path: Path, root: Path) -> str:
    return "\n".join(validate_manifest(path, repository_root=root))


def git(root: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True)


def test_clean_promotion_passes(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest)
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    assert validate_manifest(path, repository_root=tmp_path) == []


def test_rejects_post_hoc_manifest_mutation(tmp_path: Path) -> None:
    manifest = base_manifest()
    manifest["hypothesis"] = "This hypothesis was edited after sealing, and that is forbidden."
    path = write_case(tmp_path, manifest, [])
    assert "post-hoc manifest mutation" in messages(path, tmp_path)


def test_rejects_post_hoc_manifest_sealed_after_run(tmp_path: Path) -> None:
    manifest = base_manifest()
    evidence = run(manifest, "development", "baseline", 0.5, 1, started_at="2026-09-03T11:59:00Z")
    path = write_case(tmp_path, manifest, [evidence])
    assert "post-hoc evidence predates manifest seal" in messages(path, tmp_path)


def test_rejects_configuration_mismatch(tmp_path: Path) -> None:
    manifest = base_manifest()
    evidence = run(manifest, "development", "candidate", 0.7, 1, configuration_fingerprint=HEX_B)
    path = write_case(tmp_path, manifest, [evidence])
    assert "configuration mismatch" in messages(path, tmp_path)


def test_rejects_lucky_win_when_exact_repeat_fails(tmp_path: Path) -> None:
    manifest = base_manifest()
    runs = complete_runs(manifest)
    repeat_candidate = next(item for item in runs if item["phase"] == "exact-repeat" and item["arm"] == "candidate")
    repeat_candidate["primary_value"] = 0.5
    promote(manifest)
    path = write_case(tmp_path, manifest, runs)
    assert "exact-repeat did not pass" in messages(path, tmp_path)


def test_rejects_holdout_use_before_repeat_passes(tmp_path: Path) -> None:
    manifest = base_manifest()
    validation_runs = [
        run(manifest, "validation", "baseline", 0.5, 1),
        run(manifest, "validation", "candidate", 0.7, 2),
    ]
    path = write_case(tmp_path, manifest, validation_runs)
    assert "holdout misuse: validation was consumed before an exact repeat passed" in messages(path, tmp_path)


def test_rejects_exposed_holdout_answers(tmp_path: Path) -> None:
    manifest = base_manifest()
    manifest["evaluation"]["holdout"]["expected_answers_exposed"] = True
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    path = write_case(tmp_path, manifest, [])
    assert "holdout misuse: expected answers" in messages(path, tmp_path)


def test_rejects_unsupported_cross_lane_promotion_claim(tmp_path: Path) -> None:
    manifest = base_manifest()
    promote(manifest, "model-capacity")
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    assert "verdict lane differs" in messages(path, tmp_path)


def test_rejected_candidate_must_remove_runtime_code_but_keeps_evidence(tmp_path: Path) -> None:
    manifest = base_manifest()
    manifest["status"] = "rejected"
    manifest["verdict"] = {
        "decision": "rejected",
        "claim_lane": manifest["lane"],
        "reason": "The development gate failed.",
        "decided_at": "2026-09-03T13:00:00Z",
    }
    runtime = tmp_path / "src" / "runtime_candidate.py"
    runtime.parent.mkdir(parents=True)
    runtime.write_text("candidate = True\n", encoding="utf-8")
    evidence = [run(manifest, "development", "baseline", 0.5, 1), run(manifest, "development", "candidate", 0.4, 2)]
    path = write_case(tmp_path, manifest, evidence)

    failure = messages(path, tmp_path)
    assert "rejected candidate left runtime code behind" in failure
    runtime.unlink()
    assert validate_manifest(path, repository_root=tmp_path) == []
    assert all((path.parent / reference).exists() for reference in manifest["evidence"]["runs"])


def test_git_provenance_accepts_manifest_commit_before_evidence_commit(tmp_path: Path) -> None:
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.email", "tests@example.invalid")
    git(tmp_path, "config", "user.name", "Evidence Gate Tests")
    manifest = base_manifest()
    path = write_case(tmp_path, manifest, [])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Predeclare experiment")

    evidence = run(manifest, "development", "baseline", 0.5, 1)
    path = write_case(tmp_path, manifest, [evidence])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Add evidence")

    assert validate_manifest(path, repository_root=tmp_path, git_provenance=True) == []


def test_git_provenance_rejects_manifest_committed_with_evidence(tmp_path: Path) -> None:
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.email", "tests@example.invalid")
    git(tmp_path, "config", "user.name", "Evidence Gate Tests")
    manifest = base_manifest()
    evidence = run(manifest, "development", "baseline", 0.5, 1)
    path = write_case(tmp_path, manifest, [evidence])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Post-hoc experiment")

    assert "committed with its manifest" in "\n".join(
        validate_manifest(path, repository_root=tmp_path, git_provenance=True)
    )


def test_git_provenance_rejects_frozen_declaration_edited_after_commit(tmp_path: Path) -> None:
    git(tmp_path, "init", "-b", "main")
    git(tmp_path, "config", "user.email", "tests@example.invalid")
    git(tmp_path, "config", "user.name", "Evidence Gate Tests")
    manifest = base_manifest()
    path = write_case(tmp_path, manifest, [])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Predeclare experiment")

    manifest["hypothesis"] = "A different post-hoc hypothesis improves strict success by ten points."
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    evidence = run(manifest, "development", "baseline", 0.5, 1)
    path = write_case(tmp_path, manifest, [evidence])
    git(tmp_path, "add", ".")
    git(tmp_path, "commit", "-m", "Rewrite declaration and add evidence")

    assert "frozen declaration changed after its first commit" in "\n".join(
        validate_manifest(path, repository_root=tmp_path, git_provenance=True)
    )


def test_compare_and_finalize_write_only_a_supported_promotion(tmp_path: Path) -> None:
    manifest = base_manifest()
    path = write_case(tmp_path, manifest, complete_runs(manifest))
    comparison = path.parent / "comparison.json"

    assert main([
        "--repository-root", str(tmp_path), "compare", "--id", manifest["id"], "--output", str(comparison)
    ]) == 0
    assert main([
        "--repository-root", str(tmp_path), "finalize", "--id", manifest["id"],
        "--decision", "promoted", "--reason", "All sealed gates passed.",
        "--decided-at", "2026-09-03T13:00:00Z",
    ]) == 0
    assert load_verdict(path)["decision"] == "promoted"
    assert '"passed": true' in comparison.read_text(encoding="utf-8")


def load_verdict(manifest_path: Path) -> dict:
    import json

    return json.loads((manifest_path.parent / "verdict.json").read_text(encoding="utf-8"))
