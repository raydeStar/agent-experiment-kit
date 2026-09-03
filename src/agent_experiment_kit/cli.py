from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .core import ContractError, load_json, manifest_digest, sha256_json, utc_now, write_json
from .validation import load_runs, phase_delta, phase_passes, validate_manifest


def _manifest_path(root: Path, experiment_id: str) -> Path:
    return root / "experiments" / experiment_id / "manifest.json"


def command_init(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    path = _manifest_path(root, args.id)
    if path.exists():
        raise ContractError(f"experiment already exists: {path}")
    configuration_snapshot = load_json(Path(args.configuration_file).resolve())
    manifest = {
        "schema_version": "1.0",
        "id": args.id,
        "revision": 1,
        "status": "planned",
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
    write_json(path, manifest)
    print(path)
    return 0


def _find_manifests(root: Path, requested: str | None) -> list[Path]:
    if requested:
        return [_manifest_path(root, requested)]
    return sorted(root.glob("experiments/*/manifest.json"))


def command_validate(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    manifests = _find_manifests(root, args.id)
    if not manifests:
        print("No experiment manifests found; repository contract is valid.")
        return 0
    failures = 0
    for path in manifests:
        errors = validate_manifest(path, repository_root=root, git_provenance=args.git_provenance)
        if errors:
            failures += 1
            print(f"FAIL {path}")
            for error in errors:
                print(f"  - {error}")
        else:
            print(f"PASS {path}")
    return 1 if failures else 0


def command_compare(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    path = _manifest_path(root, args.id)
    manifest = load_json(path)
    runs = [run for _, run in load_runs(path, manifest)]
    report = {
        "experiment_id": manifest["id"],
        "manifest_digest": manifest["preregistration"]["digest"],
        "phases": {
            phase: {"delta": phase_delta(manifest, runs, phase), "passed": phase_passes(manifest, runs, phase)}
            for phase in ("development", "exact-repeat", "validation")
        },
    }
    output = json.dumps(report, indent=2, sort_keys=True) + "\n"
    if args.output:
        destination = Path(args.output)
        destination.parent.mkdir(parents=True, exist_ok=True)
        destination.write_text(output, encoding="utf-8")
    else:
        print(output, end="")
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


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="aek", description="Evidence-first agent experiment gate")
    parser.add_argument("--repository-root", default=".")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init = subparsers.add_parser("init", help="predeclare and seal one candidate")
    init.add_argument("--id", required=True)
    init.add_argument("--lane", choices=["model-capacity", "harness-capability", "product-quality"], required=True)
    init.add_argument("--hypothesis", required=True)
    init.add_argument("--mechanism", required=True)
    init.add_argument("--non-goal", action="append", default=[])
    init.add_argument("--baseline-sha", required=True)
    init.add_argument("--branch", required=True)
    init.add_argument("--runtime-path", action="append", default=[])
    init.add_argument("--configuration-file", required=True, help="JSON snapshot of model, prompt, tools, settings, and environment")
    init.add_argument("--development-slice", required=True)
    init.add_argument("--metric", required=True)
    init.add_argument("--direction", choices=["higher", "lower"], default="higher")
    init.add_argument("--minimum-delta", type=float, required=True)
    init.add_argument("--control", action="append", required=True)
    init.add_argument("--holdout-id", required=True)
    init.add_argument("--holdout-fingerprint", required=True)
    init.add_argument("--rollback", required=True)
    init.add_argument("--sealed-at")
    init.set_defaults(func=command_init)

    validate = subparsers.add_parser("validate", help="validate declarations, evidence, and verdicts")
    validate.add_argument("--id")
    validate.add_argument("--git-provenance", action="store_true")
    validate.set_defaults(func=command_validate)

    compare = subparsers.add_parser("compare", help="emit deterministic paired phase comparisons")
    compare.add_argument("--id", required=True)
    compare.add_argument("--output")
    compare.set_defaults(func=command_compare)

    finalize = subparsers.add_parser("finalize", help="write a verdict only when its evidence is supported")
    finalize.add_argument("--id", required=True)
    finalize.add_argument("--decision", choices=["promoted", "rejected", "inconclusive", "blocked"], required=True)
    finalize.add_argument("--claim-lane", choices=["model-capacity", "harness-capability", "product-quality"])
    finalize.add_argument("--reason", required=True)
    finalize.add_argument("--decided-at")
    finalize.set_defaults(func=command_finalize)
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except ContractError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
