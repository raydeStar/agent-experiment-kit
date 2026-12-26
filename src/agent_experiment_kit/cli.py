from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path
from typing import Any

from . import __version__
from .choosing import choose
from .core import (
    DECISION_RULES,
    EVERY_PHASE,
    HOLDOUT,
    PAIRED_PHASES,
    ContractError,
    decision_rule,
    load_json,
    manifest_digest,
    parse_time,
    run_git,
    sha256_file,
    sha256_json,
    utc_now,
    write_json,
)
from .discovery import add_discovery_commands
from .item_sets import KEY, check_items, declarations, read_item_set, shared_items
from .planning import (
    count_screen,
    observation_noise,
    plan,
    runs_needed,
    score_spread,
)
from .validation import (
    DEFAULT_POLICY,
    accepted_runtime_frontier,
    frontier_candidates,
    holdout_rule_errors,
    load_policy,
    load_policy_at,
    rule_error,
    validate_changed_runtime,
    validate_manifest,
    validate_manifest_schema,
    validate_schema,
)


def _manifest_path(root: Path, experiment_id: str) -> Path:
    return root / "experiments" / experiment_id / "manifest.json"


PLACEHOLDER_PREFIX = "replace-with"
SMALL_SAMPLE = 30
FEW_REPEATS = 5
EVIDENCE_ATTRIBUTES = (
    "# Evidence is hashed byte for byte. Never let git convert its line endings.\n"
    "* -text\n"
)


def _placeholders(value: Any, trail: str = "") -> list[str]:
    """Paths of string values that still carry a template placeholder."""
    found: list[str] = []
    if isinstance(value, dict):
        for key, item in value.items():
            found.extend(_placeholders(item, f"{trail}.{key}" if trail else str(key)))
    elif isinstance(value, list):
        for index, item in enumerate(value):
            found.extend(_placeholders(item, f"{trail}[{index}]"))
    elif isinstance(value, str) and value.startswith(PLACEHOLDER_PREFIX):
        found.append(trail)
    return found


def command_init(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    path = _manifest_path(root, args.id)
    if path.exists():
        raise ContractError(f"experiment already exists: {path}")
    configuration_snapshot = load_json(Path(args.configuration_file).resolve())
    item_sets = {
        phase: read_item_set(value)
        for phase, value in (
            ("development", args.development_item_set),
            ("validation", args.validation_item_set),
        )
        if value is not None
    }
    declared = {phase: digest for phase, (digest, _) in item_sets.items()}
    if len(item_sets) == 2 and shared_items(*(rows for _, rows in item_sets.values())):
        raise ContractError("development and validation item sets share an item")
    for phase, (_, rows) in item_sets.items():
        if rows and len(rows) < args.minimum_sample_size:
            raise ContractError(
                f"the {phase} item set has {len(rows)} items, below the minimum "
                f"sample size of {args.minimum_sample_size}: it could never pass"
            )
    if declared:
        if KEY in configuration_snapshot:
            raise ContractError(
                "declare item sets in the configuration or via flags only"
            )
        configuration_snapshot[KEY] = declared
    declarations(configuration_snapshot)
    if args.sealed_at:
        parse_time(args.sealed_at)
    if args.claim_scope == "benchmark-uplift" and args.minimum_delta <= 0:
        raise ContractError("benchmark-uplift requires a positive --minimum-delta")
    if args.minimum_sample_size < SMALL_SAMPLE:
        print(
            f"WARNING the bootstrap bound is optimistic below about {SMALL_SAMPLE} "
            f"paired items: at {args.minimum_sample_size} it passes a gain equal to "
            "the minimum delta more often than the confidence level implies.",
            file=sys.stderr,
        )
    placeholders = _placeholders(configuration_snapshot)
    if placeholders:
        raise ContractError(
            "configuration still contains template placeholders: "
            + ", ".join(placeholders)
        )
    schema_version, method = DECISION_RULES[args.decision_rule]
    manifest = {
        "schema_version": schema_version,
        "id": args.id,
        "revision": 1,
        "status": "planned",
        "claim_scope": args.claim_scope,
        "lane": args.lane,
        "hypothesis": args.hypothesis,
        "mechanism": args.mechanism,
        "non_goals": args.non_goal,
        "repository": {"baseline_sha": args.baseline_sha, "branch": args.branch},
        "candidate": {"runtime_paths": sorted(set(args.runtime_path))},
        "configuration": {
            "fingerprint": sha256_json(configuration_snapshot),
            "snapshot": configuration_snapshot,
        },
        "evaluation": {
            "development_slice": args.development_slice,
            "primary_metric": {
                "name": args.metric,
                "direction": args.direction,
                "minimum_delta": args.minimum_delta,
                "analysis": {
                    "method": method,
                    "confidence_level": args.confidence_level,
                    "minimum_sample_size": args.minimum_sample_size,
                    "bootstrap_samples": args.bootstrap_samples,
                    "seed": args.analysis_seed,
                },
            },
            "controls": sorted(set(args.control)),
            "exact_repeat_required": True,
            "holdout": {
                "id": args.holdout_id,
                "dataset_fingerprint": args.holdout_fingerprint,
                "consumed": False,
                "expected_answers_exposed": False,
            },
            "rollback": args.rollback,
        },
        "preregistration": {"sealed_at": args.sealed_at or utc_now(), "digest": ""},
        "evidence": {"runs": []},
        "verdict": None,
    }
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    if disallowed := rule_error(manifest, load_policy(root)):
        raise ContractError(disallowed)
    # Refuse to seal what `validate` would reject a moment later.
    schema_errors = validate_manifest_schema(manifest)
    if schema_errors:
        raise ContractError(
            "refusing to seal an invalid manifest: " + "; ".join(schema_errors)
        )
    if weak := holdout_rule_errors(manifest):
        raise ContractError("; ".join(weak))
    if (root / ".git").exists():
        try:
            run_git(root, "cat-file", "-e", f"{args.baseline_sha}^{{commit}}")
        except ContractError as exc:
            raise ContractError(
                f"baseline SHA is not a commit in this repository: {args.baseline_sha}"
            ) from exc
    attributes = root / "experiments" / ".gitattributes"
    if not attributes.exists():
        attributes.parent.mkdir(parents=True, exist_ok=True)
        attributes.write_text(EVIDENCE_ATTRIBUTES, encoding="utf-8", newline="\n")
    write_json(path, manifest)
    print(path)
    return 0


def command_record(args: argparse.Namespace) -> int:
    """Write one run file from an observations artifact and list it in the manifest."""
    root = Path(args.repository_root).resolve()
    manifest_path = _manifest_path(root, args.id)
    manifest = load_json(manifest_path)
    experiment_dir = manifest_path.parent.resolve()
    observations_path = Path(args.observations).resolve()
    try:
        artifact = observations_path.relative_to(experiment_dir).as_posix()
    except ValueError as exc:
        raise ContractError(
            f"observations must be stored inside {experiment_dir}, "
            "for example under raw/"
        ) from exc
    document = load_json(observations_path)
    errors = validate_schema(document, "observations-v1.schema.json")
    if errors:
        raise ContractError(f"{args.observations}: {errors[0]}")
    if document["experiment_id"] != manifest["id"]:
        raise ContractError("observations belong to a different experiment")
    metric = manifest["evaluation"]["primary_metric"]["name"]
    if document["metric_name"] != metric:
        raise ContractError(
            f"observations measure {document['metric_name']}, "
            f"but the sealed metric is {metric}"
        )

    run_id = document["run_id"]
    reference = f"runs/{run_id}.json"
    run_path = experiment_dir / reference
    if run_path.exists() or reference in manifest["evidence"]["runs"]:
        raise ContractError(
            f"run already recorded: {reference}. Run files are immutable; "
            "a correction is a new run with a new id."
        )
    rows = document["observations"]
    identities = sorted(
        (
            {"item_id": row["item_id"], "input_fingerprint": row["input_fingerprint"]}
            for row in rows
        ),
        key=lambda identity: identity["item_id"],
    )
    values = [float(row["value"]) for row in rows]
    item_set_fingerprint = sha256_json(identities)
    check_items(manifest["configuration"]["snapshot"], args.phase, item_set_fingerprint)
    holdout = manifest["evaluation"]["holdout"]
    if args.phase == "validation":
        dataset_id = args.dataset_id or holdout["id"]
        dataset_fingerprint = args.dataset_fingerprint or holdout["dataset_fingerprint"]
    else:
        dataset_id = args.dataset_id or (
            manifest["evaluation"]["development_slice"]
            if args.phase in {"development", "exact-repeat"}
            else args.phase
        )
        dataset_fingerprint = args.dataset_fingerprint or item_set_fingerprint
    source_sha = args.source_sha
    if source_sha is None:
        if args.arm != "baseline":
            raise ContractError("--source-sha is required for the candidate arm")
        source_sha = manifest["repository"]["baseline_sha"]
    started_at = args.started_at or utc_now()
    run = {
        "schema_version": "2.0",
        "id": run_id,
        "experiment_id": manifest["id"],
        "phase": args.phase,
        "arm": args.arm,
        "manifest_digest": manifest["preregistration"]["digest"],
        "configuration_fingerprint": manifest["configuration"]["fingerprint"],
        "source_sha": source_sha,
        "dataset_id": dataset_id,
        "dataset_fingerprint": dataset_fingerprint,
        "item_set_fingerprint": item_set_fingerprint,
        "runner": {
            "name": args.runner_name,
            "version": args.runner_version,
            "command": args.runner_command,
        },
        "started_at": started_at,
        "ended_at": args.ended_at or started_at,
        "sample_size": len(values),
        "primary_value": math.fsum(values) / len(values),
        "guardrails_passed": all(bool(row["guardrails_passed"]) for row in rows),
        "artifacts": [
            {
                "role": "observations",
                "path": artifact,
                "sha256": sha256_file(observations_path),
            }
        ],
    }
    errors = validate_schema(run, "run-result-v2.schema.json")
    if errors:
        raise ContractError(
            "refusing to write an invalid run file: " + "; ".join(errors)
        )
    write_json(run_path, run)
    manifest["evidence"]["runs"].append(reference)
    if manifest["status"] == "planned":
        manifest["status"] = "running"
    write_json(manifest_path, manifest)
    print(run_path)
    return 0


def _find_manifests(root: Path, requested: str | None) -> list[Path]:
    if requested:
        return [_manifest_path(root, requested)]
    return sorted(root.glob("experiments/*/manifest.json"))


def command_validate(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    if not root.is_dir():
        raise ContractError(f"repository root is not a directory: {root}")
    policy = load_policy(root)
    manifests = _find_manifests(root, args.id)
    # A pull request is judged by the policy of the branch it targets, so it
    # cannot remove its own protection. A repository adopting a policy for the
    # first time has none at the base, and the new one applies, except that no
    # pull request may allow itself an easier decision rule.
    base_policy = None
    if args.changed_base:
        base_policy = load_policy_at(root, args.changed_base) or {
            **policy,
            "allowed_decision_rules": DEFAULT_POLICY["allowed_decision_rules"],
        }
    failures = 0
    loaded = []
    for path in manifests:
        try:
            loaded.append((path, load_json(path)))
        except ContractError as exc:
            failures += 1
            print(f"FAIL {path}")
            print(f"  - {exc}")
    repository_wide = bool(args.git_provenance) and not args.id
    frontier = accepted_runtime_frontier(root, loaded) if repository_wide else {}
    superseding = frontier_candidates(root, loaded) if repository_wide else None
    for path, manifest in loaded:
        errors = validate_manifest(
            path,
            repository_root=root,
            git_provenance=args.git_provenance,
            policy=policy,
            accepted_runtime_head_paths=(
                frontier.get(path.resolve(), set()) if repository_wide else None
            ),
            superseding_candidates=superseding,
        )
        if base_policy and not errors and (early := rule_error(manifest, base_policy)):
            errors = [f"at the pull request's base: {early}. Merge that change first"]
        if errors:
            failures += 1
            print(f"FAIL {path}")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"PASS {path}")
    if base_policy:
        changed_errors = validate_changed_runtime(
            root, loaded, args.changed_base, base_policy
        )
        if changed_errors:
            failures += 1
            print("FAIL protected runtime changes")
            for error in changed_errors:
                print(f"  - {error}")
    if not manifests and not failures:
        print(
            "No experiment manifests found; no ungoverned protected runtime changes detected."
        )
    return 1 if failures else 0


def command_compare(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    path = _manifest_path(root, args.id)
    # Validation already paid for the bootstrap. Don't buy the same ticket twice.
    report: dict[str, Any] = {}
    errors = validate_manifest(path, repository_root=root, comparison=report)
    if errors:
        for error in sorted(set(errors)):
            print(f"ERROR {error}", file=sys.stderr)
        return 1
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
    if args.require_pass:
        for phase in PAIRED_PHASES:
            if report["phases"][phase]["passed"] is not True:
                print(f"STOP {phase} is incomplete or did not pass.", file=sys.stderr)
                return 1
            if phase == args.require_pass:
                break
    return 0


def command_finalize(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    path = _manifest_path(root, args.id)
    manifest = load_json(path)
    manifest["status"] = args.decision
    manifest["verdict"] = {
        "decision": args.decision,
        "claim_lane": args.claim_lane or manifest["lane"],
        "reason": args.reason,
        "decided_at": args.decided_at or utc_now(),
    }
    # Validate the proposed state before writing it; the frozen digest deliberately excludes verdict/status.
    temporary = path.with_suffix(".proposed.json")
    write_json(temporary, manifest)
    try:
        errors = validate_manifest(temporary, repository_root=root)
    finally:
        temporary.unlink(missing_ok=True)
    if errors:
        for error in errors:
            print(f"ERROR {error}", file=sys.stderr)
        return 1
    write_json(path, manifest)
    verdict_path = path.parent / "verdict.json"
    write_json(verdict_path, manifest["verdict"])
    print(verdict_path)
    return 0


def _emit(report: dict, lines: list[str], as_json: bool) -> None:
    if as_json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        print("\n".join(lines))


def command_screen(args: argparse.Namespace) -> int:
    result = count_screen(args.total, args.required, args.completed, args.successes)
    lines = [
        (
            f"{result['status']} | at most {result['maximum']} of {args.total} successes "
            f"with {result['remaining']} left and {args.required} required."
        ),
        "Exploration only. Keep required controls and finish sealed phases.",
    ]
    if result["status"] == "unreachable":
        lines.append("The arithmetic has called time. Honor the predeclared stop rule.")
    _emit(result, lines, args.json)
    return 0


def command_noise(args: argparse.Namespace) -> int:
    if not args.scores and not args.observations:
        raise ContractError("noise needs --scores, --observations, or both")
    if args.gain is not None and not args.scores:
        raise ContractError("--gain needs --scores")
    report: dict = {}
    lines: list[str] = []
    if args.scores:
        spread = score_spread(args.scores)
        report["scores"] = spread
        lines.append(
            f"{spread['runs']} runs of one version: mean {spread['mean']:.2f}, "
            f"lowest {spread['min']:g}, highest {spread['max']:g}."
        )
        if spread["sd"] == 0:
            lines.append(
                "Every run matched. The instrument is steady, or there are too few "
                "runs to see it move; add runs before relying on this."
            )
        else:
            lines.append(
                f"Run-to-run spread (sd): {spread['sd']:.2f}. With this few runs the "
                f"true spread is plausibly {spread['sd_low']:.2f} to "
                f"{spread['sd_high']:.2f}."
            )
            lines.append(
                f"Two runs of the same version differ by less than "
                f"{spread['typical_gap']:.1f} half the time, and by less than "
                f"{spread['rare_gap']:.1f} nineteen times in twenty."
            )
            if args.gain is not None:
                needed = runs_needed(spread["sd"], args.gain)
                needed_high = runs_needed(spread["sd_high"], args.gain)
                spread["gain"] = args.gain
                spread["runs_needed"] = needed
                spread["runs_needed_high"] = needed_high
                lines.append(
                    f"Where only totals are visible, catching a true gain of "
                    f"{args.gain:g} takes {needed} run(s) of each version "
                    f"(80 times in 100, false alarms 5 in 100), "
                    f"or {needed_high} if the true spread is at the top of its range."
                )
    if args.observations:
        documents = []
        for name in args.observations:
            document = load_json(Path(name).resolve())
            errors = validate_schema(document, "observations-v1.schema.json")
            if errors:
                raise ContractError(f"{name}: {errors[0]}")
            documents.append(document)
        noise = observation_noise(documents)
        report["observations"] = noise
        means = ", ".join(f"{value:.3f}" for value in noise["run_means"])
        lines.append(
            f"{noise['runs']} baseline runs on {noise['items']} items; "
            f"run means {means}."
        )
        lines.append(
            f"{noise['unsteady_items']} of {noise['items']} items changed value "
            f"between runs."
        )
        if noise["difference_sd"] == 0:
            lines.append(
                "The runs agree on every item. Uncertainty then comes from which "
                "items the slice contains, which the gate's bootstrap already covers."
            )
        else:
            lines.append(
                f"Two identical runs disagree on {100 * noise['flip_rate']:.1f}% of "
                f"items; the paired difference has sd {noise['difference_sd']:.3f}."
            )
        if noise["never_solved"]:
            lines.append(
                f"{len(noise['never_solved'])} items failed every run. After "
                f"{noise['runs']} runs such an item could still be solved up to "
                f"{100 * noise['never_solved_ceiling']:.0f}% of the time. "
                "See docs/PLANNING.md before leaving any out."
            )
        if noise["binary_values"]:
            lines.append(
                f"For a pass/fail metric use: aek plan --flip-rate {noise['flip_rate']:.8g} "
                "--expected-gain GAIN --items ITEMS --minimum-delta DELTA"
            )
        elif noise["difference_sd"] > 0:
            lines.append(
                f"Plan with: aek plan --difference-sd {noise['difference_sd']:.8g}"
            )
    _emit(report, lines, args.json)
    return 0


def command_choose(args: argparse.Namespace) -> int:
    scores: dict[str, list[float]] = {}
    for name, *values in args.scores:
        if name in scores:
            raise ContractError(f"{name}: give all its scores after one --scores")
        try:
            scores[name] = [float(value) for value in values]
        except ValueError as exc:
            raise ContractError(f"{name}: scores must be numbers: {exc}") from exc
    result = choose(scores, args.baseline, args.direction)
    width = max(len("version"), *map(len, scores))
    lines = [f"{'version':{width}}  runs     mean     lead  lead - 1 standard error"]
    lines += [
        f"{row['version']:{width}}  {row['runs']:4}  {row['mean']:7.4g}  "
        + (
            "   (baseline)"
            if row["version"] == args.baseline
            else f"{row['lead']:+7.3g}  {row['cautious_lead']:+7.3g}"
        )
        for row in result["versions"]
    ]
    lines.append(
        f"One version varies by {result['run_sd']:.3g} (sd) from run to run. If all "
        "versions were equal, scores this far apart would come up "
        f"{100 * result['chance_if_all_equal']:.0f}% of the time."
    )
    if result["carry_forward"] == args.baseline:
        lines.append(
            f"Keep {args.baseline}: nothing leads it by more than one standard error. "
            "If a part was measured to work better, that may still decide."
        )
    else:
        lines.append(
            f"Carry forward {result['carry_forward']}. Expect less than its measured "
            f"{result['lead']:+.3g}: the best of several is partly luck. Proving "
            f"{result['cautious_lead']:+.3g} takes about "
            f"{result['runs_each_to_prove']} new run(s) of each."
        )
    if result["repeats"] < FEW_REPEATS:
        lines.append(
            f"The run-to-run spread rests on only {result['repeats']} repeated run(s), "
            "so all of this is rough. Repeat a version before relying on it."
        )
    lines.append("This is a choice for the next step. It is not evidence of a gain.")
    _emit(result, lines, args.json)
    return 0


def command_plan(args: argparse.Namespace) -> int:
    minimum_delta = args.minimum_delta
    confidence_level = args.confidence_level
    items = args.items
    rule = args.decision_rule
    if args.id:
        root = Path(args.repository_root).resolve()
        manifest = load_json(_manifest_path(root, args.id))
        metric = manifest["evaluation"]["primary_metric"]
        if rule is None:
            rule = decision_rule(manifest)
        if minimum_delta is None:
            minimum_delta = float(metric["minimum_delta"])
        if confidence_level is None:
            confidence_level = float(metric["analysis"]["confidence_level"])
        if items is None:
            items = int(metric["analysis"]["minimum_sample_size"])
    if minimum_delta is None or items is None:
        raise ContractError("plan needs --id, or both --minimum-delta and --items")
    if confidence_level is None:
        confidence_level = 0.95
    result = plan(
        minimum_delta,
        confidence_level,
        items,
        args.difference_sd,
        expected_gain=args.expected_gain,
        target=args.target,
        flip_rate=args.flip_rate,
        rule=rule or EVERY_PHASE,
        validation_items=args.validation_items,
    )
    times = round(100 * args.target)
    holdout = rule == HOLDOUT
    one_phase = "Validation" if holdout else "One phase"
    lines = [
        (
            f"Rule: lower {100 * confidence_level:g}% bound of the paired difference "
            f">= {minimum_delta:g}, on {items} items "
            f"(difference sd {result['difference_sd']:.3f})."
        ),
        (
            f"{one_phase} passes {times} times in 100 only if the true gain is at "
            f"least {result['smallest_gain_one_phase']:.3f}."
        ),
        (
            f"All {result['phases']} gated phases pass {times} times in 100 only if "
            f"the true gain is at least {result['smallest_gain_all_phases']:.3f}."
        ),
        (
            f"With no true gain, {one_phase.lower()} passes "
            f"{100 * result['false_pass_if_no_gain']:.2f}% of the time."
        ),
    ]
    if holdout:
        lines.insert(
            1,
            (
                f"Holdout rule: development and its repeat must show that delta; "
                f"{result['validation_items']} unseen items must prove it with the bound."
            ),
        )
    if args.expected_gain is not None:
        lines.append(
            f"Expected gain {args.expected_gain:g}: {one_phase.lower()} passes "
            f"{100 * result['phase_pass']:.1f}% of the time, all "
            f"{result['phases']} about {100 * result['all_phases_pass']:.1f}%."
        )
        if result["items_needed_one_phase"] is None:
            lines.append(
                "A true gain at or below the minimum delta cannot pass reliably at "
                "any sample size. Shelve it or look for a larger effect."
            )
        else:
            lines.append(
                f"To pass {times} times in 100 at that gain, plan "
                f"{result['items_needed_one_phase']} items for {one_phase.lower()}, or "
                f"{result['items_needed_all_phases']} for all {result['phases']}."
            )
    lines.append(
        f"At this size, budget {result['development_evaluations']} item evaluations "
        f"for development and {result['full_evaluations']} total through validation, "
        "excluding calibration and product checks."
    )
    if args.flip_rate is not None:
        lines.append("Pass/fail model. The spread varies with the assumed gain.")
    else:
        lines.append(
            "Fixed spread. For pass/fail baseline repeats, use --flip-rate with --expected-gain."
        )
    lines.append(
        "Power assumes the stated effect and independent phases. It does not estimate whether the effect is real."
    )
    _emit(result, lines, args.json)
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="aek", description="Evidence-first agent experiment gate"
    )
    parser.add_argument("--version", action="version", version=f"aek {__version__}")
    parser.add_argument("--repository-root", default=".")
    subparsers = parser.add_subparsers(dest="command", required=True)

    lanes = ["model-capacity", "harness-capability", "product-quality"]
    shown = argparse.ArgumentDefaultsHelpFormatter

    init = subparsers.add_parser(
        "init", help="predeclare and seal one candidate", formatter_class=shown
    )
    init.add_argument("--id", required=True, help="experiment id, exp-<name>")
    init.add_argument(
        "--development-item-set",
        help="development and exact repeat items: a JSON file or an item-set "
        "SHA-256. Required by the holdout rule",
    )
    init.add_argument(
        "--validation-item-set",
        help="unseen items: a JSON file of ids and input fingerprints, or an "
        "item-set SHA-256. Required by the holdout rule, which also needs item ids "
        "that no earlier run used",
    )
    init.add_argument(
        "--claim-scope",
        choices=["benchmark-uplift", "contract-hardening"],
        required=True,
        help="what an acceptance would claim",
    )
    init.add_argument(
        "--lane", choices=lanes, required=True, help="the one lane the claim is about"
    )
    init.add_argument("--hypothesis", required=True, help="one falsifiable sentence")
    init.add_argument("--mechanism", required=True, help="short name of the mechanism")
    init.add_argument(
        "--non-goal", action="append", default=[], help="out of scope; repeatable"
    )
    init.add_argument(
        "--baseline-sha",
        required=True,
        help="full commit SHA the candidate starts from",
    )
    init.add_argument("--branch", required=True, help="branch the candidate lives on")
    init.add_argument(
        "--runtime-path",
        action="append",
        required=True,
        help="path the candidate may add or change; repeatable",
    )
    init.add_argument(
        "--configuration-file",
        required=True,
        help="JSON snapshot of model, prompt, tools, settings, and environment",
    )
    init.add_argument(
        "--development-slice", required=True, help="name of the development item set"
    )
    init.add_argument("--metric", required=True, help="name of the primary metric")
    init.add_argument(
        "--direction",
        choices=["higher", "lower"],
        default="higher",
        help="which direction is better",
    )
    init.add_argument(
        "--minimum-delta",
        type=float,
        required=True,
        help="smallest improvement worth accepting, in the metric's units",
    )
    init.add_argument(
        "--decision-rule",
        choices=list(DECISION_RULES),
        default=EVERY_PHASE,
        help="every-phase: each paired phase must prove the gain. holdout: "
        "development and its repeat must show it, unseen items must prove it",
    )
    init.add_argument(
        "--confidence-level",
        type=float,
        default=0.95,
        help="one-sided confidence of the lower bound",
    )
    init.add_argument(
        "--minimum-sample-size",
        type=int,
        required=True,
        help="paired items each phase must have; take it from `aek plan`",
    )
    init.add_argument(
        "--bootstrap-samples", type=int, default=10000, help="bootstrap resamples"
    )
    init.add_argument(
        "--analysis-seed", type=int, default=20260903, help="seed for the bootstrap"
    )
    init.add_argument(
        "--control", action="append", required=True, help="paired control; repeatable"
    )
    init.add_argument("--holdout-id", required=True, help="opaque name of the holdout")
    init.add_argument(
        "--holdout-fingerprint",
        required=True,
        help="SHA-256 identifying the holdout, without its answers",
    )
    init.add_argument(
        "--rollback", required=True, help="how the candidate is removed if rejected"
    )
    init.add_argument(
        "--sealed-at", help="ISO timestamp of the seal; defaults to the current time"
    )
    init.set_defaults(func=command_init)

    record = subparsers.add_parser(
        "record",
        help="write a run file from an observations artifact",
        formatter_class=shown,
    )
    record.add_argument("--id", required=True, help="experiment id")
    record.add_argument(
        "--phase",
        choices=["development", "exact-repeat", "validation", "product-guardrail"],
        required=True,
    )
    record.add_argument("--arm", choices=["baseline", "candidate"], required=True)
    record.add_argument(
        "--observations",
        required=True,
        help="observations file inside the experiment directory, e.g. raw/<run>.json",
    )
    record.add_argument(
        "--source-sha",
        help="commit the arm was measured at; the baseline arm defaults to the "
        "sealed baseline",
    )
    record.add_argument(
        "--dataset-id",
        help="defaults to the development slice, or the sealed holdout for validation",
    )
    record.add_argument(
        "--dataset-fingerprint",
        help="defaults to the item-set fingerprint, or the sealed holdout fingerprint",
    )
    record.add_argument("--runner-name", required=True, help="what produced the run")
    record.add_argument("--runner-version", required=True)
    record.add_argument("--runner-command", required=True, help="the command that ran")
    record.add_argument("--started-at", help="ISO timestamp; defaults to now")
    record.add_argument("--ended-at", help="ISO timestamp; defaults to the start time")
    record.set_defaults(func=command_record)

    validate = subparsers.add_parser(
        "validate", help="validate declarations, evidence, and verdicts"
    )
    validate.add_argument("--id")
    validate.add_argument("--git-provenance", action="store_true")
    validate.add_argument(
        "--changed-base",
        help="git base ref used to reject protected runtime changes without an accepted experiment",
    )
    validate.set_defaults(func=command_validate)

    compare = subparsers.add_parser(
        "compare", help="emit deterministic paired phase comparisons"
    )
    compare.add_argument("--id", required=True)
    compare.add_argument("--output")
    compare.add_argument(
        "--require-pass",
        choices=PAIRED_PHASES,
        help="also exit 1 unless this phase and all preceding phases passed",
    )
    compare.set_defaults(func=command_compare)

    finalize = subparsers.add_parser(
        "finalize", help="write a verdict only when its evidence is supported"
    )
    finalize.add_argument("--id", required=True)
    finalize.add_argument(
        "--decision",
        choices=[
            "benchmark-qualified",
            "contract-verified",
            "rejected",
            "inconclusive",
            "blocked",
        ],
        required=True,
    )
    finalize.add_argument(
        "--claim-lane",
        choices=["model-capacity", "harness-capability", "product-quality"],
    )
    finalize.add_argument("--reason", required=True)
    finalize.add_argument("--decided-at")
    finalize.set_defaults(func=command_finalize)

    screen = subparsers.add_parser(
        "screen", help="check whether a diagnostic success count is still reachable"
    )
    screen.add_argument(
        "--total", type=int, required=True, help="fixed eligible attempts"
    )
    screen.add_argument("--required", type=int, required=True, help="minimum successes")
    screen.add_argument(
        "--completed", type=int, required=True, help="eligible attempts finished"
    )
    screen.add_argument("--successes", type=int, required=True, help="successes so far")
    screen.add_argument("--json", action="store_true")
    screen.set_defaults(func=command_screen)

    noise = subparsers.add_parser(
        "noise", help="measure how much an unchanged version varies between runs"
    )
    noise.add_argument(
        "--scores",
        type=float,
        nargs="+",
        help="totals from repeated runs of one unchanged version",
    )
    noise.add_argument(
        "--gain",
        type=float,
        help="with --scores: a gain in the same units, to size a totals-only test",
    )
    noise.add_argument(
        "--observations",
        nargs="+",
        help="observation files from repeated baseline runs on identical items",
    )
    noise.add_argument("--json", action="store_true")
    noise.set_defaults(func=command_noise)

    chooser = subparsers.add_parser(
        "choose", help="pick the version to carry forward when nothing is proven"
    )
    chooser.add_argument(
        "--scores",
        nargs="+",
        action="append",
        required=True,
        metavar=("VERSION", "SCORE"),
        help="a version and all its scores; repeat for each version",
    )
    chooser.add_argument("--baseline", required=True, help="the version you have now")
    chooser.add_argument("--direction", choices=["higher", "lower"], default="higher")
    chooser.add_argument("--json", action="store_true")
    chooser.set_defaults(func=command_choose)

    planner = subparsers.add_parser(
        "plan", help="check whether a planned test can pass the lower-bound rule"
    )
    planner.add_argument(
        "--id", help="read minimum delta, confidence and sample size from a manifest"
    )
    planner.add_argument("--minimum-delta", type=float)
    planner.add_argument("--confidence-level", type=float)
    planner.add_argument("--items", type=int, help="paired items per phase")
    planner.add_argument(
        "--decision-rule",
        choices=list(DECISION_RULES),
        help="defaults to the manifest's rule, or every-phase",
    )
    planner.add_argument(
        "--validation-items",
        type=int,
        help="with the holdout rule: unseen items, if more than --items",
    )
    planner.add_argument(
        "--difference-sd",
        type=float,
        help="fixed paired SD at the forecast effect. Prefer --flip-rate for pass/fail baseline repeats",
    )
    planner.add_argument(
        "--flip-rate",
        type=float,
        help="for pass/fail metrics: share of items on which two runs disagree",
    )
    planner.add_argument(
        "--expected-gain",
        type=float,
        help="the true gain you predict, in the metric's units",
    )
    planner.add_argument("--target", type=float, default=0.8)
    planner.add_argument("--json", action="store_true")
    planner.set_defaults(func=command_plan)
    add_discovery_commands(subparsers)
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(errors="backslashreplace")
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ContractError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
