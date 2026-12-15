"""Command surface for local, advisory discovery. No runner or model dependency."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path
from typing import Any

from .core import ContractError, load_json, sha256_json
from .diagnostics import add_diagnostic_command, diagnose
from .mining import audit_holdouts, inventory, verify_sources
from .outcomes import resolve, save_once, summary, track
from .ranking import rank

Json = dict[str, Any]


def _seal(kind: str, **contents: Any) -> Json:
    data = {"format": f"aek-{kind}-v1", **contents}
    return {**data, "digest": sha256_json(data)}


def _read(path: Path, kind: str) -> Json:
    record = load_json(path)
    if record.get("format") != f"aek-{kind}-v1":
        raise ContractError(f"expected an AEK {kind} v1 file")
    digest = record.pop("digest", None)
    if digest != sha256_json(record):
        raise ContractError(f"{kind} digest mismatch")
    return {**record, "digest": digest}


def _checkpoint_lines(data: Json) -> list[str]:
    checkpoint = data.get("checkpoint")
    if not checkpoint:
        return []
    limit = checkpoint["review_after"]
    lines = [
        (
            f"Review after {limit} attempts without a decision change. "
            f"Unclassified rows: {checkpoint['unclassified']}."
        )
    ]
    for group, label in (("paused", "Pause"), ("watching", "Watch")):
        for row in checkpoint[group].values():
            lines.append(
                f"{label} {row['family']} | {row['attempts']}/{limit} "
                f"({row['blocked']} blocked) | {row['first']} to {row['last']}"
            )
    if checkpoint["outside"]:
        lines.append(f"Decisions informed by outside work: {checkpoint['outside']}")
    return lines


def _discover(args: argparse.Namespace, root: Path) -> tuple[Json, list[str]]:
    if args.at_commit and (args.track or args.audit_holdouts):
        raise ContractError(
            "historical discovery excludes live history and holdout audits"
        )
    evidence = inventory(
        root,
        args.ledger,
        args.observations,
        args.source,
        args.at_commit,
        args.binary_success,
        args.decisions,
        args.review_after,
    )
    data = _seal("inventory", evidence=evidence)
    lines = [
        f"Advisory discovery | {len(evidence['sources'])} sources | {evidence['revision'] or 'working tree'}"
    ]
    if evidence["ledger"]:
        lines.append(f"Prior outcomes: {evidence['ledger']['outcomes']}")
        if families := evidence["ledger"].get("families"):
            lines.append(f"Attempts by family: {families}")
    lines.extend(_checkpoint_lines(evidence))
    patterns = evidence["patterns"]
    if patterns:
        lines.append(
            f"{patterns['items']} items across {patterns['runs']} runs, "
            f"{len(patterns['changed'])} changed, {patterns['guardrail_failures']} guardrail failures"
        )
    lines.extend(evidence["leads"])
    if args.save:
        save_once(args.save, data)
    # Live diagnostics stay outside the frozen evidence.
    output = {"inventory": data}
    if args.audit_holdouts:
        audit = audit_holdouts(root)
        output["audit"] = audit
        lines.extend(
            [
                f"Holdouts: {audit['manifests']} manifests, {audit['consumed']} used.",
                *audit["issues"],
                *(f"Incomplete: {v}" for v in audit["incomplete"]),
                audit["scope"],
            ]
        )
    if args.track:
        output["history"] = summary(args.track)
        cohort = output["history"]["first_ten"]
        lines.append(
            f"First ten: {cohort['enrolled']} enrolled, {cohort['pending']} pending, "
            f"{cohort['all']['meaningful']} meaningful gains."
        )
    return output, lines


def _describe(report: Json, plan: Json) -> list[str]:
    budget = report["budget"]
    lines = [
        f"Advisory | {report['objective']} | target {report['target']:g} {report['unit']}",
        f"{budget['probes']}/3 probes, {budget['elapsed_minutes']:g}/15 minutes elapsed",
    ]
    lines.extend(_checkpoint_lines(report))
    if review := report.get("prior_work"):
        lines.extend(
            [
                f"Prior work ({review['note']}) | Before: {review['before']} | After: {review['after']}",
                f"Transfer limit: {review['limit']} | Test against: {review['falsifier']}",
            ]
        )
    by_id = {row["id"].strip(): row for row in plan["ideas"]}
    for index, row in enumerate(report["shortlist"], 1):
        idea = by_id[row["id"]]
        lines.extend(
            [
                f"{index}. {row['id']} | {row['mechanism']} ({row['status']})",
                (
                    f"   Gain {idea['gain']} {report['unit']}, delivery {idea['probability']:.0%}, "
                    f"risk {idea['risk']}, priority {row['score']:.4g}"
                ),
                f"   Evidence: {', '.join(idea['evidence'])}. Against: {idea['against']}",
                f"   Probe ({row['probe_minutes']:g} min): {row['probe']} | stop: {row['stop']}",
                f"   Implementation: {idea['implementation_minutes']:g} min. Learn: {idea['learn']}",
            ]
        )
        if decision := row.get("decision_probe"):
            lines.append(
                f"   Diagnostic only. If supported: {decision['if_supported']}. Otherwise: {decision['if_refuted']}."
            )
        if "family" in row:
            lines.append(f"   Family: {row['family']}")
    lines.extend(
        f"Skip {r['id']}: {', '.join(r['reasons'])}" for r in report["excluded"]
    )
    if report["deferred"]:
        lines.append(f"Deferred: {', '.join(report['deferred'])}")
    lines.extend(f"Check assumption: {change}." for change in report["sensitive_to"])
    lines.append(report["action"])
    return lines


def _rank(args: argparse.Namespace, root: Path) -> tuple[Json, list[str]]:
    evidence = _read(args.evidence, "inventory")["evidence"]
    if args.track and (not args.save or evidence["at_commit"]):
        raise ContractError("tracking requires a saved live receipt")
    verify_sources(root, evidence)
    plan = load_json(args.plan)
    stats = summary(args.track) if args.track else {}
    report = rank(plan, evidence, stats)
    receipt = _seal(
        "decision", evidence=evidence, plan=plan, stats=stats, report=report
    )
    if args.save:
        save_once(args.save, receipt)
    if args.track:
        track(args.track, receipt)
    return receipt, _describe(report, plan)


def _replay(args: argparse.Namespace, root: Path) -> tuple[Json, list[str]]:
    receipt = _read(args.receipt, "decision")
    evidence, plan = receipt["evidence"], receipt["plan"]
    if evidence["at_commit"] and receipt["stats"]:
        raise ContractError("historical replay cannot use live statistics")
    report = rank(plan, evidence, receipt["stats"])
    if sha256_json(report) != sha256_json(receipt["report"]):
        raise ContractError("ranking does not reproduce")
    if args.verify_sources:
        verify_sources(root, evidence)
    output: Json = {
        "reproduced": True,
        "sources_verified": args.verify_sources,
        "report": report,
    }
    lines = ["Ranking reproduced from frozen inputs.", *_describe(report, plan)]
    if args.outcome and not args.track:
        raise ContractError("recording an outcome requires --track DIR")
    if args.track:
        if args.outcome:
            resolve(args.track, receipt, load_json(args.outcome))
            lines.append("Outcome recorded.")
        else:
            track(args.track, receipt)
        output["history"] = summary(args.track)
    return output, lines


def _command(args: argparse.Namespace) -> int:
    root = Path(args.repository_root).resolve()
    try:
        operation = {
            "discover": _discover,
            "rank": _rank,
            "replay": _replay,
            "diagnose": diagnose,
        }[args.command]
        data, lines = operation(args, root)
        print(
            json.dumps(data, sort_keys=True, allow_nan=False)
            if args.json
            else "\n".join(lines)
        )
    except ContractError:
        raise
    except (
        KeyError,
        AttributeError,
        TypeError,
        ValueError,
        OSError,
        csv.Error,
        OverflowError,
    ) as exc:
        raise ContractError(f"invalid discovery input: {exc}") from exc
    return 0


def add_discovery_commands(subparsers: argparse._SubParsersAction[Any]) -> None:
    add_diagnostic_command(subparsers).set_defaults(func=_command)
    discover = subparsers.add_parser(
        "discover", help="inventory eligible evidence and surface leads"
    )
    ledger = discover.add_mutually_exclusive_group()
    ledger.add_argument(
        "--ledger", help="relative CSV, default experiments/ledger.csv or ledger.csv"
    )
    ledger.add_argument(
        "--no-ledger",
        dest="ledger",
        action="store_const",
        const="",
        help="skip automatic ledger lookup",
    )
    discover.add_argument(
        "--binary-success",
        type=int,
        choices=(0, 1),
        help="label binary wins and bound equal-weight headroom",
    )
    discover.add_argument(
        "--observations",
        action="append",
        default=[],
        help="eligible observations v1 path, repeatable",
    )
    discover.add_argument(
        "--source",
        action="append",
        default=[],
        help="eligible relative file to fingerprint, repeatable",
    )
    discover.add_argument("--at-commit", help="read only blobs at this full Git SHA")
    discover.add_argument(
        "--decisions",
        help="relative decision CSV to check for stalled families across requests",
    )
    discover.add_argument(
        "--review-after",
        type=int,
        metavar="N",
        help="pause after N attempts without a decision change (default 5 with --decisions)",
    )
    discover.add_argument(
        "--audit-holdouts", action="store_true", help="check repository metadata only"
    )
    order = subparsers.add_parser(
        "rank", help="rank agent-proposed mechanisms by value and cost"
    )
    order.add_argument("plan", type=Path, help="decision JSON")
    order.add_argument(
        "--evidence", required=True, type=Path, help="saved discovery inventory"
    )
    replay = subparsers.add_parser("replay", help="reproduce a saved ranking offline")
    replay.add_argument("receipt", type=Path)
    replay.add_argument(
        "--verify-sources", action="store_true", help="recheck source bytes"
    )
    replay.add_argument(
        "--outcome", type=Path, help="record resolved outcome JSON in --track"
    )
    for parser in (discover, order, replay):
        parser.set_defaults(func=_command)
        parser.add_argument("--json", action="store_true")
        parser.add_argument(
            "--track",
            type=Path,
            metavar="DIR",
            help="private method history (read-only for discover)",
        )
        if parser is not replay:
            parser.add_argument(
                "--save", type=Path, help="write a new private inventory or receipt"
            )
