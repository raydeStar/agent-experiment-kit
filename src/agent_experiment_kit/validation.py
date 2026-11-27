from __future__ import annotations

import fnmatch
import json
import math
import random
import sys
from pathlib import Path
from typing import Any

from jsonschema import Draft202012Validator

from .core import (
    LANES,
    ContractError,
    added_in_commit,
    load_json,
    manifest_digest,
    parse_time,
    run_git,
    sha256_file,
    sha256_json,
)

DEFAULT_POLICY: dict[str, Any] = {
    "allowed_claim_lanes": sorted(LANES),
    "protected_runtime_paths": [],
}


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
        for error in sorted(
            validator.iter_errors(instance), key=lambda item: list(item.absolute_path)
        )
    ]


def load_policy(repository_root: Path) -> dict[str, Any]:
    path = repository_root / "experiments" / "policy.json"
    if not path.exists():
        return dict(DEFAULT_POLICY)
    policy = load_json(path)
    unknown = set(policy) - (
        {"schema_version", "experiments_root"} | set(DEFAULT_POLICY)
    )
    if unknown:
        raise ContractError(
            f"unknown experiment policy keys: {', '.join(sorted(unknown))}"
        )
    merged = dict(DEFAULT_POLICY)
    merged.update(
        {key: value for key, value in policy.items() if key in DEFAULT_POLICY}
    )
    if not isinstance(merged["protected_runtime_paths"], list):
        raise ContractError("experiment policy protected_runtime_paths must be a list")
    if not isinstance(merged["allowed_claim_lanes"], list) or not set(
        merged["allowed_claim_lanes"]
    ).issubset(LANES):
        raise ContractError(
            "experiment policy allowed_claim_lanes contains an invalid lane"
        )
    return merged


def load_runs(
    manifest_path: Path, manifest: dict[str, Any]
) -> list[tuple[Path, dict[str, Any]]]:
    experiment_dir = manifest_path.parent.resolve()
    entries: list[tuple[Path, dict[str, Any]]] = []
    for reference in manifest.get("evidence", {}).get("runs", []):
        run_path = (experiment_dir / reference).resolve()
        if experiment_dir not in run_path.parents:
            raise ContractError(
                f"run reference escapes experiment directory: {reference}"
            )
        entries.append((run_path, load_json(run_path)))
    return entries


def _artifact_path(experiment_dir: Path, reference: str) -> Path:
    path = (experiment_dir / reference).resolve()
    if experiment_dir.resolve() not in path.parents:
        raise ContractError(
            f"artifact reference escapes experiment directory: {reference}"
        )
    return path


def _observation_map(
    manifest: dict[str, Any],
    experiment_dir: Path,
    run: dict[str, Any],
) -> tuple[dict[str, tuple[str, float]], list[str]]:
    errors: list[str] = []
    artifacts = run.get("artifacts", [])
    primary = next(
        (item for item in artifacts if item.get("role") == "observations"), None
    )
    for artifact in artifacts:
        try:
            path = _artifact_path(experiment_dir, artifact.get("path", ""))
            actual_hash = sha256_file(path)
            if actual_hash != artifact.get("sha256"):
                errors.append(
                    f"{run.get('id')}: artifact hash mismatch: {artifact.get('path')}"
                )
        except ContractError as exc:
            errors.append(f"{run.get('id')}: {exc}")
    if primary is None:
        return {}, errors

    try:
        document = load_json(_artifact_path(experiment_dir, primary["path"]))
    except (ContractError, KeyError) as exc:
        return {}, errors + [f"{run.get('id')}: {exc}"]
    errors.extend(
        f"{run.get('id')} observations: {item}"
        for item in validate_schema(document, "observations-v1.schema.json")
    )
    if errors:
        return {}, errors
    if document["experiment_id"] != manifest["id"]:
        errors.append(f"{run['id']}: observations experiment id mismatch")
    if document["run_id"] != run["id"]:
        errors.append(f"{run['id']}: observations run id mismatch")
    if document["metric_name"] != manifest["evaluation"]["primary_metric"]["name"]:
        errors.append(f"{run['id']}: observations metric mismatch")

    observations: dict[str, tuple[str, float]] = {}
    identities: list[dict[str, str]] = []
    guardrails: list[bool] = []
    values: list[float] = []
    for item in document["observations"]:
        item_id = item["item_id"]
        value = float(item["value"])
        if item_id in observations:
            errors.append(f"{run['id']}: duplicate observation item id: {item_id}")
        if not math.isfinite(value):
            errors.append(f"{run['id']}: non-finite observation value: {item_id}")
        observations[item_id] = (item["input_fingerprint"], value)
        identities.append(
            {"item_id": item_id, "input_fingerprint": item["input_fingerprint"]}
        )
        values.append(value)
        guardrails.append(bool(item["guardrails_passed"]))

    fingerprint = sha256_json(sorted(identities, key=lambda item: item["item_id"]))
    if run["item_set_fingerprint"] != fingerprint:
        errors.append(
            f"{run['id']}: item-set fingerprint does not match raw observations"
        )
    if run["sample_size"] != len(values):
        errors.append(f"{run['id']}: sample size does not match raw observations")
    computed_value = math.fsum(values) / len(values)
    if not math.isfinite(float(run["primary_value"])) or not math.isclose(
        float(run["primary_value"]), computed_value, rel_tol=0.0, abs_tol=1e-12
    ):
        errors.append(
            f"{run['id']}: primary value was not derived from raw observations"
        )
    if bool(run["guardrails_passed"]) != all(guardrails):
        errors.append(
            f"{run['id']}: guardrail result was not derived from raw observations"
        )
    return observations, errors


def _pairs(
    runs: list[dict[str, Any]], phase: str
) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    selected = [run for run in runs if run.get("phase") == phase]
    baseline = next((run for run in selected if run.get("arm") == "baseline"), None)
    candidate = next((run for run in selected if run.get("arm") == "candidate"), None)
    return baseline, candidate


def _paired_statistics(
    manifest: dict[str, Any],
    runs: list[dict[str, Any]],
    observations: dict[str, dict[str, tuple[str, float]]],
    phase: str,
) -> tuple[dict[str, Any], list[str]]:
    result: dict[str, Any] = {
        "delta": None,
        "lower_confidence_bound": None,
        "sample_size": 0,
        "passed": False,
    }
    errors: list[str] = []
    baseline, candidate = _pairs(runs, phase)
    if not baseline or not candidate:
        return result, errors
    if (
        baseline["dataset_id"] != candidate["dataset_id"]
        or baseline["dataset_fingerprint"] != candidate["dataset_fingerprint"]
    ):
        errors.append(f"{phase}: baseline and candidate dataset identities differ")
    baseline_items = observations.get(baseline["id"], {})
    candidate_items = observations.get(candidate["id"], {})
    if set(baseline_items) != set(candidate_items):
        errors.append(f"{phase}: baseline and candidate item sets differ")
        return result, errors
    for item_id in baseline_items:
        if baseline_items[item_id][0] != candidate_items[item_id][0]:
            errors.append(f"{phase}: paired input differs for item {item_id}")
    if errors:
        return result, errors

    direction = manifest["evaluation"]["primary_metric"]["direction"]
    differences = []
    for item_id in sorted(baseline_items):
        raw = candidate_items[item_id][1] - baseline_items[item_id][1]
        differences.append(raw if direction == "higher" else -raw)
    result["sample_size"] = len(differences)
    if not differences:
        return result, errors
    result["delta"] = math.fsum(differences) / len(differences)

    analysis = manifest["evaluation"]["primary_metric"]["analysis"]
    if len(differences) < int(analysis["minimum_sample_size"]):
        errors.append(
            f"{phase}: sample size {len(differences)} is below predeclared minimum {analysis['minimum_sample_size']}"
        )
        return result, errors
    generator = random.Random(int(analysis["seed"]))
    samples = []
    for _ in range(int(analysis["bootstrap_samples"])):
        samples.append(
            math.fsum(
                differences[generator.randrange(len(differences))] for _ in differences
            )
            / len(differences)
        )
    samples.sort()
    tail = 1.0 - float(analysis["confidence_level"])
    index = max(0, min(len(samples) - 1, math.floor(tail * len(samples))))
    result["lower_confidence_bound"] = samples[index]
    threshold = float(manifest["evaluation"]["primary_metric"]["minimum_delta"])
    result["passed"] = (
        baseline["guardrails_passed"]
        and candidate["guardrails_passed"]
        and result["lower_confidence_bound"] >= threshold
    )
    return result, errors


def analyze_phases(
    manifest: dict[str, Any],
    runs: list[dict[str, Any]],
    observations: dict[str, dict[str, tuple[str, float]]],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    reports: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for phase in ("development", "exact-repeat", "validation"):
        reports[phase], phase_errors = _paired_statistics(
            manifest, runs, observations, phase
        )
        errors.extend(phase_errors)
    return reports, errors


def validate_manifest(
    manifest_path: Path,
    *,
    repository_root: Path | None = None,
    git_provenance: bool = False,
    policy: dict[str, Any] | None = None,
    accepted_runtime_head_paths: set[str] | None = None,
) -> list[str]:
    errors: list[str] = []
    manifest = load_json(manifest_path)
    errors.extend(validate_schema(manifest, "experiment-manifest-v2.schema.json"))
    if errors:
        return errors
    root = repository_root or manifest_path.parents[2]
    active_policy = policy or load_policy(root)

    expected_digest = manifest_digest(manifest)
    actual_digest = manifest["preregistration"]["digest"]
    if actual_digest != expected_digest:
        errors.append(
            "post-hoc manifest mutation: frozen declaration digest does not match"
        )
    if manifest["configuration"]["fingerprint"] != sha256_json(
        manifest["configuration"]["snapshot"]
    ):
        errors.append("configuration fingerprint does not match its frozen snapshot")
    if manifest["lane"] not in active_policy["allowed_claim_lanes"]:
        errors.append(f"unsupported lane under repository policy: {manifest['lane']}")

    verdict = manifest.get("verdict")
    if verdict is None and manifest["status"] not in {"planned", "running"}:
        errors.append("terminal experiment status requires a verdict")
    if verdict and manifest["status"] != verdict["decision"]:
        errors.append("experiment status and verdict decision differ")

    try:
        run_entries = load_runs(manifest_path, manifest)
    except ContractError as exc:
        return errors + [str(exc)]
    run_schema_errors = [
        f"{run_path.name}: {item}"
        for run_path, run in run_entries
        for item in validate_schema(run, "run-result-v2.schema.json")
    ]
    if run_schema_errors:
        return errors + run_schema_errors
    runs = [run for _, run in run_entries]
    sealed_at = parse_time(manifest["preregistration"]["sealed_at"])
    seen_ids: set[str] = set()
    seen_phase_arms: set[tuple[str, str]] = set()
    observations: dict[str, dict[str, tuple[str, float]]] = {}
    experiment_dir = manifest_path.parent.resolve()

    for run_path, run in run_entries:
        if run["id"] in seen_ids:
            errors.append(f"duplicate run id: {run['id']}")
        seen_ids.add(run["id"])
        phase_arm = (run["phase"], run["arm"])
        if phase_arm in seen_phase_arms:
            errors.append(
                f"ambiguous repeated phase/arm evidence: {phase_arm[0]} {phase_arm[1]}"
            )
        seen_phase_arms.add(phase_arm)
        if run["experiment_id"] != manifest["id"]:
            errors.append(f"{run_path.name}: experiment id mismatch")
        if run["manifest_digest"] != actual_digest:
            errors.append(f"{run_path.name}: manifest digest mismatch")
        if run["configuration_fingerprint"] != manifest["configuration"]["fingerprint"]:
            errors.append(f"{run_path.name}: configuration mismatch")
        if (
            run["arm"] == "baseline"
            and run["source_sha"] != manifest["repository"]["baseline_sha"]
        ):
            errors.append(f"{run_path.name}: baseline source SHA mismatch")
        try:
            started_at = parse_time(run["started_at"])
            ended_at = parse_time(run["ended_at"])
            if started_at <= sealed_at:
                errors.append(
                    f"{run_path.name}: post-hoc evidence predates manifest seal"
                )
            if ended_at < started_at:
                errors.append(f"{run_path.name}: run ended before it started")
        except ContractError as exc:
            errors.append(f"{run_path.name}: {exc}")
        observation_map, artifact_errors = _observation_map(
            manifest, experiment_dir, run
        )
        observations[run["id"]] = observation_map
        errors.extend(artifact_errors)

    candidate_shas = {
        run["source_sha"] for run in runs if run.get("arm") == "candidate"
    }
    if len(candidate_shas) > 1:
        errors.append(
            "exact-repeat violation: candidate source SHA changed between runs"
        )

    reports, analysis_errors = analyze_phases(manifest, runs, observations)
    errors.extend(analysis_errors)

    phase_windows: dict[str, tuple[Any, Any]] = {}
    for phase in ("development", "exact-repeat", "validation"):
        phase_runs = [run for run in runs if run.get("phase") == phase]
        if phase_runs:
            phase_windows[phase] = (
                min(parse_time(run["started_at"]) for run in phase_runs),
                max(parse_time(run["ended_at"]) for run in phase_runs),
            )
    for earlier, later in (
        ("development", "exact-repeat"),
        ("exact-repeat", "validation"),
    ):
        if (
            earlier in phase_windows
            and later in phase_windows
            and phase_windows[later][0] < phase_windows[earlier][1]
        ):
            errors.append(
                f"phase order violation: {later} began before {earlier} completed"
            )

    development_pair = _pairs(runs, "development")
    repeat_pair = _pairs(runs, "exact-repeat")
    if all(development_pair) and all(repeat_pair):
        for arm_index, arm in enumerate(("baseline", "candidate")):
            development = development_pair[arm_index]
            repeat = repeat_pair[arm_index]
            if development is None or repeat is None:
                continue
            if (
                development["dataset_id"] != repeat["dataset_id"]
                or development["dataset_fingerprint"] != repeat["dataset_fingerprint"]
                or development["item_set_fingerprint"] != repeat["item_set_fingerprint"]
            ):
                errors.append(
                    f"exact-repeat violation: {arm} did not repeat the development item set"
                )

    validation_runs = [run for run in runs if run.get("phase") == "validation"]
    holdout = manifest["evaluation"]["holdout"]
    if validation_runs:
        if not reports["exact-repeat"]["passed"]:
            errors.append(
                "holdout misuse: validation was consumed before an exact repeat passed"
            )
        for run in validation_runs:
            if (
                run["dataset_id"] != holdout["id"]
                or run["dataset_fingerprint"] != holdout["dataset_fingerprint"]
            ):
                errors.append(f"{run['id']}: holdout identity or fingerprint mismatch")
        development_fingerprints = {
            fingerprint
            for run in runs
            if run.get("phase") == "development"
            for fingerprint, _ in observations.get(run.get("id", ""), {}).values()
        }
        validation_fingerprints = {
            fingerprint
            for run in validation_runs
            for fingerprint, _ in observations.get(run.get("id", ""), {}).values()
        }
        if development_fingerprints & validation_fingerprints:
            errors.append(
                "holdout misuse: validation inputs overlap development inputs"
            )
    if holdout["expected_answers_exposed"]:
        errors.append(
            "holdout misuse: expected answers or scorer internals were exposed"
        )

    if verdict:
        decision = verdict["decision"]
        if decision in {"benchmark-qualified", "contract-verified"}:
            expected_scope = (
                "benchmark-uplift"
                if decision == "benchmark-qualified"
                else "contract-hardening"
            )
            if manifest["claim_scope"] != expected_scope:
                errors.append(
                    "unsupported acceptance claim: verdict decision and claim scope differ"
                )
            if verdict["claim_lane"] != manifest["lane"]:
                errors.append(
                    "unsupported acceptance claim: verdict lane differs from experiment lane"
                )
            if holdout["consumed"]:
                errors.append(
                    "unsupported acceptance claim: the declared holdout was already consumed"
                )
            for phase in ("development", "exact-repeat", "validation"):
                if not reports[phase]["passed"]:
                    errors.append(f"unsupported acceptance claim: {phase} did not pass")
            product_runs = [
                run for run in runs if run.get("phase") == "product-guardrail"
            ]
            if not product_runs or not all(
                run["guardrails_passed"] for run in product_runs
            ):
                errors.append(
                    "unsupported acceptance claim: product guardrail evidence is missing or failed"
                )

    if git_provenance:
        try:
            manifest_commit = added_in_commit(root, manifest_path)
            manifest_relative = (
                manifest_path.resolve().relative_to(root.resolve()).as_posix()
            )
            original_manifest = json.loads(
                run_git(root, "show", f"{manifest_commit}:{manifest_relative}")
            )
            if (
                original_manifest.get("preregistration", {}).get("digest")
                != actual_digest
                or manifest_digest(original_manifest) != actual_digest
            ):
                errors.append(
                    "post-hoc git provenance: the frozen declaration changed after its first commit"
                )
            for run_path, run in run_entries:
                run_commit = added_in_commit(root, run_path)
                if run_commit == manifest_commit:
                    errors.append(
                        f"post-hoc git provenance: {run_path.name} was committed with its manifest"
                    )
                else:
                    run_git(
                        root, "merge-base", "--is-ancestor", manifest_commit, run_commit
                    )
                run_relative = run_path.resolve().relative_to(root.resolve()).as_posix()
                if run_git(root, "hash-object", run_relative) != run_git(
                    root, "rev-parse", f"{run_commit}:{run_relative}"
                ):
                    errors.append(
                        f"post-hoc git provenance: {run_path.name} changed after first commit"
                    )
                for artifact in run.get("artifacts", []):
                    artifact_path = _artifact_path(experiment_dir, artifact["path"])
                    artifact_commit = added_in_commit(root, artifact_path)
                    if artifact_commit == manifest_commit:
                        errors.append(
                            f"post-hoc git provenance: {artifact_path.name} was committed with its manifest"
                        )
                    else:
                        run_git(
                            root,
                            "merge-base",
                            "--is-ancestor",
                            manifest_commit,
                            artifact_commit,
                        )
                    artifact_relative = (
                        artifact_path.resolve().relative_to(root.resolve()).as_posix()
                    )
                    if run_git(root, "hash-object", artifact_relative) != run_git(
                        root, "rev-parse", f"{artifact_commit}:{artifact_relative}"
                    ):
                        errors.append(
                            f"post-hoc git provenance: {artifact_path.name} changed after first commit"
                        )

            baseline_sha = manifest["repository"]["baseline_sha"]
            run_git(root, "cat-file", "-e", f"{baseline_sha}^{{commit}}")
            run_git(root, "merge-base", "--is-ancestor", baseline_sha, manifest_commit)
            if candidate_shas:
                candidate_sha = next(iter(candidate_shas))
                run_git(root, "cat-file", "-e", f"{candidate_sha}^{{commit}}")
                run_git(
                    root, "merge-base", "--is-ancestor", baseline_sha, candidate_sha
                )
                run_git(
                    root, "merge-base", "--is-ancestor", manifest_commit, candidate_sha
                )
                run_git(root, "merge-base", "--is-ancestor", candidate_sha, "HEAD")
                if verdict and verdict["decision"] in {
                    "benchmark-qualified",
                    "contract-verified",
                }:
                    for relative in manifest["candidate"]["runtime_paths"]:
                        normalized = relative.replace("\\", "/")
                        if (
                            accepted_runtime_head_paths is not None
                            and normalized not in accepted_runtime_head_paths
                        ):
                            continue
                        try:
                            run_git(
                                root,
                                "diff",
                                "--quiet",
                                candidate_sha,
                                "HEAD",
                                "--",
                                normalized,
                            )
                        except ContractError:
                            errors.append(
                                f"candidate runtime changed after measured source SHA: {normalized}"
                            )

            for run_path, run in run_entries:
                run_commit = added_in_commit(root, run_path)
                if run_commit == run["source_sha"]:
                    errors.append(
                        f"post-hoc git provenance: {run_path.name} was committed with its measured source"
                    )
                else:
                    run_git(
                        root,
                        "merge-base",
                        "--is-ancestor",
                        run["source_sha"],
                        run_commit,
                    )

            if verdict and verdict["decision"] == "rejected":
                for relative in manifest["candidate"]["runtime_paths"]:
                    try:
                        run_git(
                            root,
                            "diff",
                            "--quiet",
                            baseline_sha,
                            "HEAD",
                            "--",
                            relative,
                        )
                    except ContractError:
                        errors.append(
                            f"rejected candidate was not restored to baseline: {relative}"
                        )
        except (ContractError, json.JSONDecodeError) as exc:
            errors.append(str(exc))
    return errors


def accepted_runtime_frontier(
    repository_root: Path,
    manifests: list[tuple[Path, dict[str, Any]]],
) -> dict[Path, set[str]]:
    """Return the newest accepted manifest(s) responsible for each runtime path.

    An accepted experiment may deliberately supersede an earlier accepted candidate on the
    same path. Repository-wide provenance therefore enforces only ancestry-frontier candidates;
    validating one experiment directly still checks all of that experiment's declared paths.
    Divergent accepted candidates both remain on the frontier and cannot silently authorize one
    another.
    """

    candidates: dict[str, list[tuple[Path, str]]] = {}
    for manifest_path, manifest in manifests:
        verdict = manifest.get("verdict") or {}
        if verdict.get("decision") not in {
            "benchmark-qualified",
            "contract-verified",
        }:
            continue
        runs = [run for _, run in load_runs(manifest_path, manifest)]
        candidate_shas = {
            run["source_sha"] for run in runs if run.get("arm") == "candidate"
        }
        if len(candidate_shas) != 1:
            continue
        candidate_sha = next(iter(candidate_shas))
        for relative in manifest["candidate"]["runtime_paths"]:
            normalized = relative.replace("\\", "/")
            candidates.setdefault(normalized, []).append(
                (manifest_path.resolve(), candidate_sha)
            )

    frontier: dict[Path, set[str]] = {}
    for relative, declarations in candidates.items():
        for manifest_path, candidate_sha in declarations:
            superseded = False
            for other_path, other_sha in declarations:
                if other_path == manifest_path and other_sha == candidate_sha:
                    continue
                try:
                    run_git(
                        repository_root,
                        "merge-base",
                        "--is-ancestor",
                        candidate_sha,
                        other_sha,
                    )
                except ContractError:
                    continue
                superseded = True
                break
            if not superseded:
                frontier.setdefault(manifest_path, set()).add(relative)
    return frontier


def validate_changed_runtime(
    repository_root: Path,
    manifests: list[tuple[Path, dict[str, Any]]],
    base_ref: str,
    policy: dict[str, Any],
) -> list[str]:
    patterns = policy.get("protected_runtime_paths", [])
    if not patterns:
        return []
    changed = {
        line.strip()
        for line in run_git(
            repository_root, "diff", "--name-only", f"{base_ref}...HEAD"
        ).splitlines()
        if line.strip()
    }
    protected = {
        path
        for path in changed
        if any(fnmatch.fnmatch(path, pattern) for pattern in patterns)
    }
    if not protected:
        return []
    accepted_paths: set[str] = set()
    merge_base = run_git(repository_root, "merge-base", base_ref, "HEAD")
    for manifest_path, manifest in manifests:
        verdict = manifest.get("verdict")
        if not verdict or verdict.get("decision") not in {
            "benchmark-qualified",
            "contract-verified",
        }:
            continue
        if manifest["repository"]["baseline_sha"] != merge_base:
            continue
        runs = [run for _, run in load_runs(manifest_path, manifest)]
        candidate_shas = {
            run["source_sha"] for run in runs if run.get("arm") == "candidate"
        }
        if len(candidate_shas) != 1:
            continue
        candidate_sha = next(iter(candidate_shas))
        for relative in manifest["candidate"]["runtime_paths"]:
            normalized = relative.replace("\\", "/")
            try:
                run_git(
                    repository_root,
                    "diff",
                    "--quiet",
                    candidate_sha,
                    "HEAD",
                    "--",
                    normalized,
                )
            except ContractError:
                continue
            accepted_paths.add(normalized)
    return [
        "protected runtime change lacks an accepted experiment: " + path
        for path in sorted(protected - accepted_paths)
    ]
