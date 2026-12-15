"""Cost-sensitive triage. A priority is a heuristic, never an acceptance probability."""

from __future__ import annotations

import math
import re
from typing import Any

from .core import ContractError

Json = dict[str, Any]
METHODS = (
    "failure",
    "success",
    "anomaly",
    "oracle",
    "bottleneck",
    "simplification",
    "research",
    "reversal",
)
MIX = {"evidence": 0.60, "information": 0.25, "exploration": 0.15}
RISK = {"low": 1.0, "medium": 0.75, "high": 0.5}
MAX_MINUTES = 15
MAX_PROBES = 3


def number(
    value: Any, field: str, *, minimum: float = 0, maximum: float = 1e12
) -> float:
    if (
        type(value) not in (int, float)
        or not minimum <= value <= maximum
        or not math.isfinite(value)
    ):
        raise ContractError(
            f"{field} must be a finite number in [{minimum}, {maximum}]"
        )
    return float(value)


def label(entry: Json, key: str) -> str:
    value = entry.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ContractError(f"expected nonempty text for {key}")
    return value.strip()


def _entries(data: Json, key: str) -> list[Json]:
    entries = data.get(key)
    if not isinstance(entries, list) or any(
        not isinstance(row, dict) for row in entries
    ):
        raise ContractError(f"expected a list of objects for {key}")
    return entries


def _key(value: str) -> str:
    return " ".join(re.findall(r"\w+", value.casefold().replace("_", " ")))


def family_key(name: str) -> str:
    key = _key(name)
    if not key:
        raise ContractError("expected a named family")
    return key


def _budget(plan: Json, ids: set[str], sources: Json) -> tuple[Json, dict[str, str]]:
    elapsed = number(
        plan.get("elapsed_minutes"), "elapsed_minutes", maximum=MAX_MINUTES
    )
    probes = _entries(plan, "probes")
    if len(probes) > MAX_PROBES:
        raise ContractError("at most three CPU probes per request, including fallback")
    results: dict[str, str] = {}
    spent = 0.0
    for probe in probes:
        key = label(probe, "idea")
        status = label(probe, "status")
        label(probe, "result")
        if (
            key not in ids
            or status not in ("supported", "disproved", "inconclusive", "blocked")
            or label(probe, "source") not in sources
        ):
            raise ContractError(f"unknown probe idea, status or source: {key}")
        if results.get(key) == "disproved":
            raise ContractError("stop after disproof")
        results[key] = status
        spent += number(probe.get("minutes"), "probe minutes", maximum=MAX_MINUTES)
    if spent > elapsed + 1e-9:
        raise ContractError("probe time exceeds total elapsed time")
    for entry in [plan, *probes]:
        for field in ("model_calls", "gpu_minutes"):
            number(entry.get(field, 0), field, maximum=0)
    return {
        "elapsed_minutes": elapsed,
        "probes": len(probes),
        "remaining_minutes": round(MAX_MINUTES - elapsed, 6),
        "remaining_probes": MAX_PROBES - len(probes),
    }, results


def _weight(method: str, track: str, stats: Json) -> tuple[float, float]:
    counts = stats.get("mix", {})
    total = sum(counts.values())
    deficit = MIX[track] - counts.get(track, 0) / total if total else 0.0
    record = stats.get("methods", {}).get(method, {})
    n = record.get("resolved", 0)
    # A lucky afternoon is a poor reason to spend next month's budget.
    prior = (record["meaningful"] - 0.5 * n) / (n + 10) if n >= 5 else 0
    return 1 + 0.10 * deficit, 1 + 0.10 * prior


def _candidate(
    idea: Json,
    target: float,
    evidence: Json,
    stats: Json,
    status: str,
    review_hash: str | None,
) -> Json:
    key = label(idea, "id")
    for field in ("mechanism", "basis", "against", "rival", "probe", "stop", "learn"):
        label(idea, field)
    method, track, risk = (label(idea, key) for key in ("method", "track", "risk"))
    if method not in METHODS or track not in MIX or risk not in RISK:
        raise ContractError(f"{key}: unknown method, track or risk")
    bounds = idea.get("gain")
    if not isinstance(bounds, list) or len(bounds) != 3:
        raise ContractError(f"{key}: gain needs [low, likely, high]")
    low, likely, high = (number(x, "gain", minimum=-1e12) for x in bounds)
    ceiling = number(idea.get("ceiling"), "ceiling")
    if not low <= likely <= high <= ceiling:
        raise ContractError(f"{key}: gain range out of order or exceeds ceiling")
    p = number(idea.get("probability"), "delivery probability", maximum=1)
    probe = number(idea.get("probe_minutes"), "probe_minutes", minimum=0.01)
    effort = number(idea.get("implementation_minutes"), "implementation_minutes")
    refs = idea.get("evidence")
    if not isinstance(refs, list) or any(
        not isinstance(x, str) or x not in evidence["sources"] for x in refs
    ):
        raise ContractError(f"{key}: cite only inventoried evidence paths")
    exclusions = []
    if not refs:
        exclusions.append("no cited evidence")
    if status == "disproved":
        exclusions.append("probe disproved mechanism")
    if status == "blocked":
        exclusions.append("blocked probe, underlying hypothesis unresolved")
    # A small effect can distinguish two explanations even when a score test cannot.
    decision = idea.get("decision_probe")
    if "decision_probe" in idea:
        if track != "information" or not isinstance(decision, dict):
            raise ContractError("decision_probe is only for information probes")
        yes, no = label(decision, "if_supported"), label(decision, "if_refuted")
        if not _key(yes) or not _key(no) or _key(yes) == _key(no):
            raise ContractError("a decision probe needs two distinct next actions")
    if ceiling < target and decision is None:
        exclusions.append("ceiling below minimum meaningful gain")
    if high < target and track != "information":
        exclusions.append("even optimistic estimate below target")
    previous = evidence.get("ledger", {}).get("attempts", [])
    for old in previous:
        if _key(old["mechanism"]) != _key(idea["mechanism"]) and _key(
            old["id"]
        ) != _key(key):
            continue
        if old["outcome"] in (
            "rejected",
            "reject",
            "parked",
            "shelved",
            "failed",
            "not delivered",
            "abandoned",
        ):
            new = idea.get("new_evidence")
            reason = idea.get("reopen_reason")
            if (
                not isinstance(reason, str)
                or not reason.strip()
                or new not in refs
                or (review_hash is not None and evidence["sources"][new] == review_hash)
                or new == old["evidence"]
                or new in old["evidence"].split()
            ):
                exclusions.append(
                    f"previously {old['outcome']}: {old['id']} needs new evidence"
                )
    mix, prior = _weight(method, track, stats)
    estimate = (low + 4 * likely + high) / 6
    # Learning has a small, explicit ceiling so long shots cannot win on adjectives alone.
    learning = min(1.0, (high - low) / target) * (
        0.25 if track == "information" else 0.05
    )
    benefit = max(0.0, estimate / target) * p * RISK[risk]
    value = benefit + learning
    cost = probe + p * effort
    score = value * mix * prior / cost
    if not p or score <= 0:
        exclusions.append("no plausible positive value")
    return {
        **({"decision_probe": decision} if decision else {}),
        "id": key,
        "mechanism": idea["mechanism"],
        "score": score,
        "at_double_effort": value * mix * prior / (probe + 2 * p * effort),
        "at_half_delivery": (benefit * 0.5 + learning)
        * mix
        * prior
        / (probe + 0.5 * p * effort),
        "estimate": estimate,
        "expected_minutes": cost,
        "learning_credit": learning,
        "mix_weight": mix,
        "method_weight": prior,
        "status": status,
        "probe": idea["probe"],
        "probe_minutes": probe,
        "stop": idea["stop"],
        "reasons": exclusions,
    }


def _prior_work(plan: Json, sources: Json) -> Json:
    if "prior_work" not in plan:
        return {}
    review = plan["prior_work"]
    if not isinstance(review, dict):
        raise ContractError("expected a prior_work object")
    if label(review, "note") not in sources:
        raise ContractError("prior_work needs an inventoried local note")
    return {
        k: label(review, k) for k in ("note", "before", "after", "limit", "falsifier")
    }


def rank(plan: Json, evidence: Json, stats: Json) -> Json:
    objective, unit = label(plan, "objective"), label(plan, "unit")
    target = number(plan.get("target"), "target", minimum=1e-12)
    ideas = _entries(plan, "ideas")
    ids = {label(row, "id") for row in ideas}
    if len(ids) != len(ideas):
        raise ContractError("idea IDs must be unique")
    budget, results = _budget(plan, ids, evidence["sources"])
    review = _prior_work(plan, evidence["sources"])
    review_hash = evidence["sources"][review["note"]] if review else None
    candidates = [
        _candidate(
            idea,
            target,
            evidence,
            stats,
            results.get(idea["id"].strip(), "untried"),
            review_hash,
        )
        for idea in ideas
    ]
    checkpoint = evidence.get("checkpoint")
    diverse = plan.get("diverse_shortlist", False)
    if not isinstance(diverse, bool):
        raise ContractError("diverse_shortlist must be boolean")
    if checkpoint or diverse:
        paused = checkpoint["paused"] if checkpoint else {}
        for idea, row in zip(ideas, candidates):
            family = label(idea, "family")
            row["family"] = family
            if checkpoint and (key := family_key(family)) in paused:
                row["reasons"].append(
                    f"paused family {family} after {paused[key]['attempts']} "
                    "attempts without a decision change"
                )
    candidates.sort(key=lambda row: (-row["score"], row["id"]))
    disproved = {
        _key(row["mechanism"]) for row in candidates if row["status"] == "disproved"
    }
    ranked: list[Json] = []
    excluded = []
    seen: set[str] = set()
    for row in candidates:
        signature = _key(row["mechanism"])
        if signature in disproved and row["status"] != "disproved":
            row["reasons"].append("duplicate of disproved mechanism")
        if signature in seen:
            row["reasons"].append("duplicate mechanism")
        if row["reasons"]:
            excluded.append({"id": row["id"], "reasons": row["reasons"]})
        else:
            seen.add(signature)
            ranked.append(row)
    if diverse:
        leaders: dict[str, Json] = {}
        siblings = []
        for candidate in ranked:
            signature = family_key(candidate["family"])
            if signature in leaders:
                siblings.append(candidate)
            else:
                leaders[signature] = candidate
        ranked = [*leaders.values(), *siblings]
    affordable = [
        row
        for row in ranked[:3]
        if row["status"] == "untried"
        and row["probe_minutes"] <= budget["remaining_minutes"]
    ]
    next_id = affordable[0]["id"] if affordable and budget["remaining_probes"] else None
    sensitive = []
    if len(ranked) > 1:
        first, second = ranked[:2]
        for field, assumption in (
            ("at_double_effort", "implementation cost doubles"),
            ("at_half_delivery", "delivery probability halves"),
        ):
            if first[field] < second["score"]:
                sensitive.append(f"{second['id']} leads if {first['id']} {assumption}")
    if not ranked:
        action = "Stop. No supported opportunity clears the constraints."
    elif ranked[0]["status"] == "supported" and "decision_probe" in ranked[0]:
        next_id = None
        action = (
            "Stop. Diagnostic support only. "
            + ranked[0]["decision_probe"]["if_supported"]
        )
    elif ranked[0]["status"] == "supported":
        next_id = None
        action = (
            "Stop. Leading mechanism has probe support. Qualification remains separate."
        )
    elif next_id is None:
        action = "Stop. No further untried probe fits this request. Unresolved ideas stay open."
    else:
        action = f"Probe {next_id} if it can change the decision."
    report: Json = {
        "objective": objective,
        "unit": unit,
        "target": target,
        "budget": budget,
        "shortlist": ranked[:3],
        "sensitive_to": sensitive,
        "deferred": [r["id"] for r in ranked[3:]],
        "excluded": excluded,
        "next_probe": next_id,
        "action": action,
        "advisory": True,
    }
    if checkpoint:
        report["checkpoint"] = checkpoint
        if not ranked and checkpoint["paused"]:
            report["action"] = (
                "Stop. Review the paused families and prior work. "
                "Name the missing observation before spending again."
            )
    if review:
        report["prior_work"] = review
    return report
