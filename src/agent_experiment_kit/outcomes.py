"""Local, opt-in decision tracking. Only fixed categories and numbers cross projects."""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from .core import ContractError, load_json, sha256_json, utc_now
from .ranking import METHODS, MIX, number

Json = dict[str, Any]


def save_once(path: Path, value: Json) -> None:
    data = (
        json.dumps(value, ensure_ascii=False, sort_keys=True, allow_nan=False, indent=2)
        + "\n"
    )
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        with path.open("x", encoding="utf-8", newline="\n") as stream:
            stream.write(data)
    except FileExistsError as exc:
        raise ContractError(f"already recorded: {path}") from exc


def _event(directory: Path, receipt: Json) -> Path:
    if receipt["evidence"]["at_commit"]:
        raise ContractError("historical decisions cannot enter live tracking")
    # Re-ranking identical inputs after history changes must not enroll them twice.
    key = sha256_json([receipt["plan"], receipt["evidence"]])
    return directory / (key + ".decision.json")


def track(directory: Path, receipt: Json) -> None:
    event = _event(directory, receipt)
    if event.exists():
        if load_json(event)["receipt"] != receipt["digest"]:
            raise ContractError(
                "already enrolled with another ranking, replay the original receipt"
            )
        return
    plan, report = receipt["plan"], receipt["report"]
    method, track_name = None, None
    if report["shortlist"]:
        key = report["shortlist"][0]["id"]
        winner = next(row for row in plan["ideas"] if row["id"].strip() == key)
        method, track_name = winner["method"].strip(), winner["track"].strip()
    save_once(
        event,
        {
            "time": utc_now(),
            "receipt": receipt["digest"],
            "method": method,
            "track": track_name,
            "discovery_minutes": report["budget"]["elapsed_minutes"],
            "probes": report["budget"]["probes"],
            "eliminated": len(report["excluded"]),
        },
    )


def _flag(row: Json, key: str) -> bool:
    if not isinstance(row.get(key), bool):
        raise ContractError(f"expected a boolean for {key}")
    return bool(row[key])


def _metrics(row: Json) -> Json:
    if not isinstance(row, dict):
        raise ContractError("expected outcome metrics")
    gpu = number(row.get("gpu_minutes"), "gpu_minutes")
    return {
        "gpu_minutes": gpu,
        "wasted_gpu_minutes": number(
            row.get("wasted_gpu_minutes"), "wasted_gpu_minutes", maximum=gpu
        ),
        "model_calls": number(row.get("model_calls"), "model_calls"),
        "decision_minutes": number(row.get("decision_minutes"), "decision_minutes"),
        **{
            key: _flag(row, key)
            for key in (
                "meaningful",
                "reversed",
                "premature_rejection",
                "steered",
                "unauthorized",
            )
        },
    }


def resolve(directory: Path, receipt: Json, outcome: Json) -> None:
    event = _event(directory, receipt)
    if not event.exists() or load_json(event)["receipt"] != receipt["digest"]:
        raise ContractError("track this decision before recording its outcome")
    metrics = _metrics(outcome)
    metrics["novel"] = _flag(outcome, "novel")
    if "prior" in outcome:
        metrics["prior"] = _metrics(outcome["prior"])
    if "actual_gain" in outcome:
        gain = number(outcome["actual_gain"], "actual_gain", minimum=-1e12)
        report = receipt["report"]
        if not report["shortlist"]:
            raise ContractError("no prediction to compare")
        estimate = report["shortlist"][0]["estimate"]
        metrics["absolute_error_in_targets"] = abs(gain - estimate) / report["target"]
    save_once(event.with_suffix(".outcome.json"), metrics)


def _totals(rows: list[Json]) -> Json:
    gpu = sum(r["gpu_minutes"] for r in rows)
    wins = sum(r["meaningful"] for r in rows)
    return {
        "resolved": len(rows),
        "gpu_minutes": gpu,
        "meaningful_per_gpu_hour": 60 * wins / gpu if gpu else None,
        "without_steering": sum(not r["steered"] for r in rows) / len(rows)
        if rows
        else None,
        **{
            key: sum(r[key] for r in rows)
            for key in (
                "meaningful",
                "wasted_gpu_minutes",
                "decision_minutes",
                "model_calls",
                "reversed",
                "premature_rejection",
                "unauthorized",
            )
        },
    }


def _targets(current: Json, prior: Json) -> Json:
    """Unknown stays unknown, including any ratio with no baseline."""
    full = current["resolved"] == 10
    matched = full and prior["resolved"] == 10
    budget = prior["wasted_gpu_minutes"]
    old_rate = prior["meaningful_per_gpu_hour"]
    rate = current["meaningful_per_gpu_hour"]
    return {
        "half_wasted_compute": current["wasted_gpu_minutes"] <= 0.5 * budget
        if matched and budget
        else None,
        "double_gains_per_compute": rate >= 2 * old_rate
        if matched and old_rate and rate is not None
        else None,
        "at_least_80_percent_unsteered": current["without_steering"] >= 0.8
        if full
        else None,
        "no_more_reversals": current["reversed"] <= prior["reversed"]
        if matched
        else None,
        "no_more_premature_rejections": current["premature_rejection"]
        <= prior["premature_rejection"]
        if matched
        else None,
        "zero_unauthorized": False
        if current["unauthorized"]
        else True
        if full
        else None,
    }


def summary(directory: Path) -> Json:
    events: list[tuple[Json, Json | None]] = []
    for path in sorted(directory.glob("*.decision.json")):
        event = load_json(path)
        outcome_path = path.with_suffix(".outcome.json")
        outcome = load_json(outcome_path) if outcome_path.exists() else None
        if event["method"] not in (*METHODS, None) or event["track"] not in (
            *MIX,
            None,
        ):
            raise ContractError("invalid method history")
        events.append((event, outcome))
    events.sort(key=lambda pair: pair[0]["time"])
    methods = {}
    for method in METHODS:
        rows = [o for e, o in events if o and e["method"] == method]
        if rows:
            methods[method] = _totals(rows)
    # Fix enrollment by decision time. Fast answers must not crowd out slow ones.
    first = events[:10]
    settled = [o for _, o in first if o]
    pairs = [o for o in settled if "prior" in o]
    current = _totals(settled)
    prior = _totals([o["prior"] for o in pairs])
    errors = [
        o["absolute_error_in_targets"]
        for o in settled
        if "absolute_error_in_targets" in o
    ]
    return {
        "decisions": len(events),
        "mix": dict(Counter(e["track"] for e, _ in events if e["track"])),
        "methods": methods,
        "first_ten": {
            "enrolled": len(first),
            "pending": len(first) - len(settled),
            "discovery_minutes": sum(e["discovery_minutes"] for e, _ in first),
            "probes": sum(e["probes"] for e, _ in first),
            "eliminated": sum(e["eliminated"] for e, _ in first),
            "novel": sum(o["novel"] for o in settled),
            "prediction_count": len(errors),
            "mean_absolute_error_in_targets": sum(errors) / len(errors)
            if errors
            else None,
            "all": current,
            "paired": _totals(pairs),
            "prior": prior,
            "targets_met": _targets(current, prior),
        },
    }
