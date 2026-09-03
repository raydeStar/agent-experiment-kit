from __future__ import annotations

from pathlib import Path
import sys
import json
from typing import Any

from jsonschema import Draft202012Validator

from .core import (
    ContractError,
    LANES,
    added_in_commit,
    load_json,
    manifest_digest,
    parse_time,
    run_git,
    sha256_json,
)


def schema_path(name: str) -> Path:
    candidates = [
        Path(__file__).resolve().parents[2] / "schemas" / name,
        Path(sys.prefix) / "share" / "agent-experiment-kit" / "schemas" / name,
    ]
    for candidate in candidates:
        if candidate.exists():
            return candidate
    raise ContractError(f"installed schema is missing: {name}")


def validate_schema(instance: dict[str, Any], name: str) -> list[str]:
    schema = load_json(schema_path(name))
    validator = Draft202012Validator(schema)
    return [
        f"schema {'.'.join(str(part) for part in error.absolute_path) or '<root>'}: {error.message}"
        for error in sorted(validator.iter_errors(instance), key=lambda item: list(item.absolute_path))
    ]


def load_runs(manifest_path: Path, manifest: dict[str, Any]) -> list[tuple[Path, dict[str, Any]]]:
    experiment_dir = manifest_path.parent
    entries: list[tuple[Path, dict[str, Any]]] = []
    for reference in manifest.get("evidence", {}).get("runs", []):
        run_path = (experiment_dir / reference).resolve()
        if experiment_dir.resolve() not in run_path.parents:
            raise ContractError(f"run reference escapes experiment directory: {reference}")
        entries.append((run_path, load_json(run_path)))
    return entries


def _pairs(runs: list[dict[str, Any]], phase: str) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    selected = [run for run in runs if run.get("phase") == phase]
    baseline = next((run for run in selected if run.get("arm") == "baseline"), None)
    candidate = next((run for run in selected if run.get("arm") == "candidate"), None)
    return baseline, candidate


def phase_delta(manifest: dict[str, Any], runs: list[dict[str, Any]], phase: str) -> float | None:
    baseline, candidate = _pairs(runs, phase)
    if not baseline or not candidate:
        return None
    direction = manifest["evaluation"]["primary_metric"]["direction"]
    raw = float(candidate["primary_value"]) - float(baseline["primary_value"])
    return raw if direction == "higher" else -raw


def phase_passes(manifest: dict[str, Any], runs: list[dict[str, Any]], phase: str) -> bool:
    baseline, candidate = _pairs(runs, phase)
    if not baseline or not candidate:
        return False
    if not baseline["guardrails_passed"] or not candidate["guardrails_passed"]:
        return False
    delta = phase_delta(manifest, runs, phase)
    threshold = float(manifest["evaluation"]["primary_metric"]["minimum_delta"])
    return delta is not None and delta >= threshold


def validate_manifest(
    manifest_path: Path,
    *,
    repository_root: Path | None = None,
    git_provenance: bool = False,
) -> list[str]:
    errors: list[str] = []
    manifest = load_json(manifest_path)
    errors.extend(validate_schema(manifest, "experiment-manifest-v1.schema.json"))
    if errors:
        return errors

    expected_digest = manifest_digest(manifest)
    actual_digest = manifest["preregistration"]["digest"]
    if actual_digest != expected_digest:
        errors.append("post-hoc manifest mutation: frozen declaration digest does not match")
    if manifest["configuration"]["fingerprint"] != sha256_json(manifest["configuration"]["snapshot"]):
        errors.append("configuration fingerprint does not match its frozen snapshot")

    if manifest["lane"] not in LANES:
        errors.append(f"unsupported lane: {manifest['lane']}")

    try:
        run_entries = load_runs(manifest_path, manifest)
    except ContractError as exc:
        return errors + [str(exc)]

    runs = [run for _, run in run_entries]
    sealed_at = parse_time(manifest["preregistration"]["sealed_at"])
    seen_ids: set[str] = set()
    seen_phase_arms: set[tuple[str, str]] = set()
    for run_path, run in run_entries:
        errors.extend(f"{run_path.name}: {item}" for item in validate_schema(run, "run-result-v1.schema.json"))
        if run.get("id") in seen_ids:
            errors.append(f"duplicate run id: {run.get('id')}")
        seen_ids.add(run.get("id", ""))
        phase_arm = (run.get("phase", ""), run.get("arm", ""))
        if phase_arm in seen_phase_arms:
            errors.append(f"ambiguous repeated phase/arm evidence: {phase_arm[0]} {phase_arm[1]}")
        seen_phase_arms.add(phase_arm)
        if run.get("experiment_id") != manifest["id"]:
            errors.append(f"{run_path.name}: experiment id mismatch")
        if run.get("manifest_digest") != actual_digest:
            errors.append(f"{run_path.name}: manifest digest mismatch")
        if run.get("configuration_fingerprint") != manifest["configuration"]["fingerprint"]:
            errors.append(f"{run_path.name}: configuration mismatch")
        try:
            started_at = parse_time(run["started_at"])
            ended_at = parse_time(run["ended_at"])
            if started_at <= sealed_at:
                errors.append(f"{run_path.name}: post-hoc evidence predates manifest seal")
            if ended_at < started_at:
                errors.append(f"{run_path.name}: run ended before it started")
        except (ContractError, KeyError) as exc:
            errors.append(f"{run_path.name}: {exc}")

    phases = {run.get("phase") for run in runs}
    if "validation" in phases:
        if not phase_passes(manifest, runs, "exact-repeat"):
            errors.append("holdout misuse: validation was consumed before an exact repeat passed")
        holdout = manifest["evaluation"]["holdout"]
        for run in (item for item in runs if item.get("phase") == "validation"):
            if run.get("dataset_id") != holdout["id"] or run.get("dataset_fingerprint") != holdout["dataset_fingerprint"]:
                errors.append(f"{run['id']}: holdout identity or fingerprint mismatch")

    holdout = manifest["evaluation"]["holdout"]
    if holdout["expected_answers_exposed"]:
        errors.append("holdout misuse: expected answers or scorer internals were exposed")

    verdict = manifest.get("verdict")
    if verdict:
        decision = verdict["decision"]
        if decision == "promoted":
            if verdict["claim_lane"] != manifest["lane"]:
                errors.append("unsupported promotion claim: verdict lane differs from experiment lane")
            if holdout["consumed"]:
                errors.append("unsupported promotion claim: the declared holdout was already consumed")
            for phase in ("development", "exact-repeat", "validation"):
                if not phase_passes(manifest, runs, phase):
                    errors.append(f"unsupported promotion claim: {phase} did not pass")
            if manifest["lane"] != "product-quality":
                product_runs = [run for run in runs if run.get("phase") == "product-guardrail"]
                if not product_runs or not all(run["guardrails_passed"] for run in product_runs):
                    errors.append("unsupported promotion claim: product guardrail evidence is missing or failed")
        if decision == "rejected":
            root = repository_root or manifest_path.parents[2]
            for relative in manifest["candidate"]["runtime_paths"]:
                if (root / relative).exists():
                    errors.append(f"rejected candidate left runtime code behind: {relative}")

    if git_provenance:
        if repository_root is None:
            errors.append("git provenance requires a repository root")
        else:
            try:
                manifest_commit = added_in_commit(repository_root, manifest_path)
                manifest_relative = manifest_path.resolve().relative_to(repository_root.resolve()).as_posix()
                original_text = run_git(repository_root, "show", f"{manifest_commit}:{manifest_relative}")
                original_manifest = json.loads(original_text)
                if (
                    original_manifest.get("preregistration", {}).get("digest") != actual_digest
                    or manifest_digest(original_manifest) != actual_digest
                ):
                    errors.append("post-hoc git provenance: the frozen declaration changed after its first commit")
                for run_path, _ in run_entries:
                    run_commit = added_in_commit(repository_root, run_path)
                    if run_commit == manifest_commit:
                        errors.append(f"post-hoc git provenance: {run_path.name} was committed with its manifest")
                    else:
                        # Silent success proves the declaration commit precedes the evidence commit.
                        run_git(repository_root, "merge-base", "--is-ancestor", manifest_commit, run_commit)
            except ContractError as exc:
                errors.append(str(exc))
    return errors
