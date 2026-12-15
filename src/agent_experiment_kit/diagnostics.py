"""Matched discovery diagnostics. No significance tests or promotion decisions."""

from __future__ import annotations

import argparse
import hashlib
import json
import math
from collections import defaultdict
from pathlib import Path
from statistics import mean
from typing import Any

from .core import ContractError
from .mining import paired_values, read_source

Json = dict[str, Any]
Column = dict[str, float]


def _group_map(raw: Any, items: set[str]) -> dict[str, list[str]]:
    if not isinstance(raw, dict) or set(raw) != items:
        raise ContractError("groups must map every item ID exactly once")
    groups: dict[str, list[str]] = defaultdict(list)
    for item in sorted(items):
        name = raw[item]
        if not isinstance(name, str) or not name.strip():
            raise ContractError("expected nonempty group names")
        groups[name.strip()].append(item)
    return dict(sorted(groups.items()))


def _aggregate(values: Column, groups: dict[str, list[str]]) -> Json:
    """Give every group equal weight, even when one group has more repeats."""
    if not all(math.isfinite(x) for x in values.values()):
        raise ContractError("non-finite diagnostic contrast")
    gains = {name: mean(values[i] for i in ids) for name, ids in groups.items()}
    total = math.fsum(gains.values())
    n = len(groups)
    return {
        "mean": total / n,
        "groups": {
            name: {
                "items": len(groups[name]),
                "mean": gain,
                "contribution": gain / n,
                "without": (total - gain) / (n - 1) if n > 1 else None,
            }
            for name, gain in gains.items()
        },
    }


def _contrasts(arms: dict[str, Column], direction: str) -> dict[str, Column]:
    sign = 1 if direction == "higher" else -1

    def delta(high: str, low: str) -> Column:
        return {i: sign * (arms[high][i] - v) for i, v in arms[low].items()}

    effects = {"combined": delta("candidate", "baseline")}
    if "a_only" in arms:
        effects["a_alone"] = delta("a_only", "baseline")
        effects["b_alone"] = delta("b_only", "baseline")
        effects["a_given_b"] = delta("candidate", "b_only")
        effects["b_given_a"] = delta("candidate", "a_only")
        effects["interaction"] = {
            i: v - effects["b_alone"][i] for i, v in effects["b_given_a"].items()
        }
    if "early_baseline" in arms:
        effects["early"] = delta("early_candidate", "early_baseline")
    return effects


def _unique_keys(pairs: list[tuple[str, Any]]) -> Json:
    data = dict(pairs)
    if len(data) != len(pairs):
        raise ContractError("duplicate key in diagnostic input")
    return data


def diagnose(args: argparse.Namespace, root: Path) -> tuple[Json, list[str]]:
    paths = {"baseline": args.baseline, "candidate": args.candidate}
    for left, right in (("a_only", "b_only"), ("early_baseline", "early_candidate")):
        a, b = getattr(args, left), getattr(args, right)
        if (a is None) != (b is None):
            raise ContractError(f"provide both {left} and {right}")
        if a is not None:
            paths.update({left: a, right: b})
    sources: Json = {}

    def take(role: str, path: str) -> Any:
        raw = read_source(root, path, args.at_commit)
        sources[role] = {"path": path, "sha256": hashlib.sha256(raw).hexdigest()}
        return json.loads(raw, object_pairs_hook=_unique_keys)

    docs = [take(role, path) for role, path in paths.items()]
    columns, failures = paired_values(docs)
    if len({(d["experiment_id"], d["run_id"]) for d in docs}) != len(docs):
        raise ContractError("each diagnostic input needs a distinct run identity")
    items = set(columns[0])
    labels = (
        take("groups", args.groups)
        if args.groups is not None
        else {i: i for i in items}
    )
    groups = _group_map(labels, items)
    raw = _contrasts(dict(zip(paths, columns)), args.direction)
    effects = {key: _aggregate(values, groups) for key, values in raw.items()}
    report: Json = {
        "advisory": True,
        "metric": docs[0]["metric_name"],
        "direction": args.direction,
        "at_commit": args.at_commit,
        "sources": sources,
        "items": len(items),
        "groups": len(groups),
        "guardrail_failures": failures,
        "effects": effects,
    }
    lines = [
        f"Advisory only | {report['metric']} ({args.direction}) | {len(items)} items, {len(groups)} equal-weight groups",
        f"Guardrail failures across inputs: {failures}. All rows retained.",
    ]
    for key, effect in effects.items():
        lines.append(f"{key}: {effect['mean']:+.6g}")
        if key in ("combined", "interaction"):
            for name, row in effect["groups"].items():
                rest = row["without"]
                omitted = "undefined" if rest is None else f"{rest:+.6g}"
                lines.append(
                    f"  {name} | contribution {row['contribution']:+.6g} | without {omitted}"
                )
    if "early" in raw:
        early, final = raw["early"], raw["combined"]
        comparable = [i for i in sorted(items) if early[i] != 0 and final[i] != 0]
        reversed_items = [i for i in comparable if (early[i] > 0) != (final[i] > 0)]
        ties = len(items) - len(comparable)
        report["checkpoint"] = {
            "comparable": len(comparable),
            "ties": ties,
            "reversed_items": reversed_items,
        }
        lines.append(
            f"Leader reversals: {len(reversed_items)}/{len(comparable)} comparable pairs, {ties} tied at either checkpoint."
        )
    return report, lines


def add_diagnostic_command(
    subparsers: argparse._SubParsersAction[Any],
) -> argparse.ArgumentParser:
    parser: argparse.ArgumentParser = subparsers.add_parser(
        "diagnose",
        help="inspect paired gains, group sensitivity, checkpoint reversals and 2x2 interactions",
    )
    parser.add_argument("--baseline", required=True, help="control observations v1")
    parser.add_argument(
        "--candidate",
        required=True,
        help="candidate observations v1 (both changes for a 2x2)",
    )
    parser.add_argument("--direction", choices=("higher", "lower"), required=True)
    parser.add_argument("--a-only", help="observations with only change A")
    parser.add_argument("--b-only", help="observations with only change B")
    parser.add_argument("--early-baseline", help="earlier control observations")
    parser.add_argument("--early-candidate", help="earlier candidate observations")
    parser.add_argument(
        "--groups", help="JSON object mapping every item ID to its group"
    )
    parser.add_argument(
        "--at-commit", help="read only repository-relative inputs at this full Git SHA"
    )
    parser.add_argument("--json", action="store_true")
    return parser
