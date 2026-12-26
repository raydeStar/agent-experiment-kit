"""Planning arithmetic: instrument noise, and whether a planned test can pass.

Standard library only. Nothing here runs a workload, reads a holdout, or edits a
manifest. The gate decides from evidence; these functions say, before any
evidence exists, what its decision rule is able to see.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from itertools import combinations
from statistics import NormalDist, mean, stdev
from typing import Any

from .core import DECISION_RULES, EVERY_PHASE, HOLDOUT, PAIRED_PHASES, ContractError

_NORMAL = NormalDist()

# Phases that must each clear the bound before a benchmark-uplift acceptance.
GATED_PHASES = len(PAIRED_PHASES)


def count_screen(
    total: int, required: int, completed: int, successes: int
) -> dict[str, Any]:
    """Check a necessary count in a fixed diagnostic panel, never a score verdict."""
    if not 1 <= required <= total:
        raise ContractError("required must be between one and total")
    if not 0 <= successes <= completed <= total:
        raise ContractError("need 0 <= successes <= completed <= total")
    remaining = total - completed
    maximum = successes + remaining
    # At equality the last attempt still gets a vote.
    status = "reachable"
    if maximum < required:
        status = "unreachable"
    elif successes >= required:
        status = "met"
    return {
        "total": total,
        "required": required,
        "completed": completed,
        "successes": successes,
        "remaining": remaining,
        "maximum": maximum,
        "status": status,
    }


def chi2_quantile(probability: float, degrees: int) -> float:
    """Chi-square quantile: exact for 1 and 2 degrees, Wilson-Hilferty above."""
    if degrees == 1:
        return _NORMAL.inv_cdf((1 + probability) / 2) ** 2
    if degrees == 2:
        return -2 * math.log(1 - probability)
    z = _NORMAL.inv_cdf(probability)
    return degrees * (1 - 2 / (9 * degrees) + z * math.sqrt(2 / (9 * degrees))) ** 3


def score_spread(scores: list[float]) -> dict[str, Any]:
    """Summarize repeated runs of one unchanged version, given their totals."""
    if len(scores) < 2:
        raise ContractError("noise needs at least two runs of the same version")
    count = len(scores)
    sd = stdev(scores)
    degrees = count - 1
    return {
        "runs": count,
        "mean": mean(scores),
        "sd": sd,
        "min": min(scores),
        "max": max(scores),
        # 90% range for the true sd, given how few runs there are
        "sd_low": sd * math.sqrt(degrees / chi2_quantile(0.95, degrees)),
        "sd_high": sd * math.sqrt(degrees / chi2_quantile(0.05, degrees)),
        # two runs of one version: half the time closer than this ...
        "typical_gap": _NORMAL.inv_cdf(0.75) * math.sqrt(2) * sd,
        # ... and nineteen times in twenty closer than this
        "rare_gap": _NORMAL.inv_cdf(0.975) * math.sqrt(2) * sd,
    }


def runs_needed(
    run_sd: float, gain: float, false_alarm: float = 0.05, catch: float = 0.8
) -> int:
    """Runs of each version needed to catch `gain` when only totals are visible."""
    if run_sd <= 0:
        raise ContractError("the run-to-run sd must be positive; measure it first")
    if gain <= 0:
        raise ContractError("gain must be positive")
    z = _NORMAL.inv_cdf(1 - false_alarm) + _NORMAL.inv_cdf(catch)
    return max(1, math.ceil(2 * (z * run_sd / gain) ** 2 - 1e-9))


def observation_noise(documents: list[dict[str, Any]]) -> dict[str, Any]:
    """Compare observation documents from repeated runs of one unchanged version.

    Each document follows the observations schema. All must cover the same items
    with the same input fingerprints; otherwise the runs are not repeats.
    """
    if len(documents) < 2:
        raise ContractError("noise needs at least two baseline observation files")
    runs: list[dict[str, tuple[str, float]]] = []
    for document in documents:
        items: dict[str, tuple[str, float]] = {}
        for row in document["observations"]:
            if row["item_id"] in items:
                raise ContractError(
                    f"{document['run_id']}: duplicate item id: {row['item_id']}"
                )
            items[row["item_id"]] = (row["input_fingerprint"], float(row["value"]))
        runs.append(items)
    first = runs[0]
    for document, items in zip(documents[1:], runs[1:]):
        if set(items) != set(first):
            raise ContractError(
                f"{document['run_id']}: item set differs from {documents[0]['run_id']}"
            )
        for item_id, (fingerprint, _) in items.items():
            if fingerprint != first[item_id][0]:
                raise ContractError(
                    f"{document['run_id']}: input differs for item {item_id}"
                )
    if len({document["metric_name"] for document in documents}) != 1:
        raise ContractError("baseline observation files use different metrics")

    item_ids = sorted(first)
    squares = 0.0
    flips = 0
    gaps: list[float] = []
    pairs = list(combinations(range(len(runs)), 2))
    for left, right in pairs:
        differences = [runs[right][i][1] - runs[left][i][1] for i in item_ids]
        squares += math.fsum(d * d for d in differences)
        flips += sum(d != 0 for d in differences)
        gaps.append(abs(math.fsum(differences) / len(differences)))
    compared = len(pairs) * len(item_ids)
    binary = all(value in (0, 1) for run in runs for _, value in run.values())
    solved = {i: sum(items[i][1] for items in runs) for i in item_ids}
    return {
        "runs": len(runs),
        "items": len(item_ids),
        "metric_name": documents[0]["metric_name"],
        "binary_values": binary,
        # Items that cost runs and cannot show a small gain. Only for pass/fail.
        "never_solved": [i for i in item_ids if binary and solved[i] == 0],
        "always_solved": [i for i in item_ids if binary and solved[i] == len(runs)],
        # How often an item could still be solved after failing every run (95%)
        "never_solved_ceiling": 1 - 0.05 ** (1 / len(runs)),
        "run_means": [
            math.fsum(items[i][1] for i in item_ids) / len(item_ids) for items in runs
        ],
        "unsteady_items": sum(
            len({items[i][1] for items in runs}) > 1 for i in item_ids
        ),
        # share of item comparisons on which two identical runs disagree
        "flip_rate": flips / compared,
        # spread of the per-item paired difference between identical runs
        "difference_sd": math.sqrt(squares / compared),
        "largest_mean_gap": max(gaps),
    }


def difference_sd_from_flip_rate(flip_rate: float, gain: float = 0.0) -> float:
    """Paired-difference sd for a pass/fail metric.

    `flip_rate` is the share of items on which two runs of the same version
    disagree. A candidate with a real gain also changes items the noise leaves
    alone, so it disagrees with the baseline on more items than that. Its gain
    is assumed to land on items independently of the noise.
    """
    if not 0 <= flip_rate <= 1:
        raise ContractError("flip rate must be between 0 and 1")
    if abs(gain) > 1:
        raise ContractError("for a pass/fail metric the gain cannot exceed 1")
    disagreement = flip_rate + abs(gain) * (1 - flip_rate)
    variance = disagreement - gain * gain
    if variance <= 0:
        raise ContractError(
            "no spread to plan with: give a flip rate above 0 or an expected gain"
        )
    return math.sqrt(variance)


def plan(
    minimum_delta: float,
    confidence_level: float,
    items: int,
    difference_sd: float | None = None,
    expected_gain: float | None = None,
    target: float = 0.8,
    phases: int = GATED_PHASES,
    *,
    flip_rate: float | None = None,
    rule: str = EVERY_PHASE,
    validation_items: int | None = None,
) -> dict[str, Any]:
    """What the sealed decision rule can pass at a planned sample size.

    A phase passes when the lower confidence bound of the mean paired difference
    reaches `minimum_delta`. The bound is approximated as mean - z * sd / sqrt(n),
    which the gate's bootstrap tracks closely once n is a few dozen items.

    Under the holdout rule only validation is held to that bound. Development and
    its repeat pass when the observed difference reaches `minimum_delta`.
    """
    if rule not in DECISION_RULES:
        raise ContractError(f"unknown decision rule: {rule}")
    if validation_items is not None and rule != HOLDOUT:
        raise ContractError("--validation-items needs the holdout decision rule")
    if items < 1:
        raise ContractError("items must be at least 1")
    if (difference_sd is None) == (flip_rate is None):
        raise ContractError("plan needs exactly one of --difference-sd or --flip-rate")
    if not math.isfinite(minimum_delta) or (
        expected_gain is not None and not math.isfinite(expected_gain)
    ):
        raise ContractError("the minimum delta and expected gain must be finite")
    if flip_rate is not None:
        if not 0 <= minimum_delta < 1:
            raise ContractError(
                "pass/fail uplift planning needs a minimum delta in [0, 1)"
            )
        difference_sd = difference_sd_from_flip_rate(flip_rate, expected_gain or 0.0)
    if difference_sd is None or not math.isfinite(difference_sd) or difference_sd <= 0:
        raise ContractError(
            "the paired-difference sd must be positive; measure it with `aek noise`"
        )
    if not 0.5 < confidence_level < 1:
        raise ContractError("confidence level must be between 0.5 and 1")
    if not 0 < target < 1:
        raise ContractError("target must be between 0 and 1")
    if phases < 1:
        raise ContractError("phases must be at least 1")

    forecast_sd = difference_sd
    error = forecast_sd / math.sqrt(items)
    z_bound = _NORMAL.inv_cdf(confidence_level)
    each_phase_target = target ** (1 / phases)

    def phase_pass(gain: float) -> float:
        se = error
        if flip_rate is not None:
            if gain == 0 and flip_rate == 0:
                return float(minimum_delta == 0)
            se = difference_sd_from_flip_rate(flip_rate, gain) / math.sqrt(items)
        return _NORMAL.cdf((gain - minimum_delta) / se - z_bound)

    def smallest_gain(chance: float) -> float:
        if flip_rate is None:
            return minimum_delta + (z_bound + _NORMAL.inv_cdf(chance)) * error
        # For binary uplift the SD changes with the effect being tested.
        # Invert that same increasing power curve, not the SD at one guess.
        low, high = 0.0, 1.0
        for _ in range(50):
            middle = (low + high) / 2
            if phase_pass(middle) < chance:
                low = middle
            else:
                high = middle
        return high

    def items_for(chance: float, gain: float) -> int | None:
        if gain <= minimum_delta:
            return None
        z = z_bound + _NORMAL.inv_cdf(chance)
        return max(1, math.ceil((z * forecast_sd / (gain - minimum_delta)) ** 2))

    result: dict[str, Any] = {
        "minimum_delta": minimum_delta,
        "confidence_level": confidence_level,
        "items": items,
        "difference_sd": difference_sd,
        "standard_error": error,
        "target": target,
        "phases": phases,
        "development_evaluations": 2 * items,
        "full_evaluations": 2 * items * phases,
        "smallest_gain_one_phase": smallest_gain(target),
        "smallest_gain_all_phases": smallest_gain(each_phase_target),
        "false_pass_if_no_gain": phase_pass(0.0),
    }
    if flip_rate is not None:
        result["flip_rate"] = flip_rate
    if expected_gain is not None:
        one = phase_pass(expected_gain)
        result["expected_gain"] = expected_gain
        result["phase_pass"] = one
        # Development and repeat share items. Independence is a planning assumption.
        result["all_phases_pass"] = one**phases
        result["items_needed_one_phase"] = items_for(target, expected_gain)
        result["items_needed_all_phases"] = items_for(each_phase_target, expected_gain)
    if rule == HOLDOUT:
        result.update(
            _plan_holdout(
                minimum_delta,
                z_bound,
                items,
                items if validation_items is None else validation_items,
                (lambda gain: difference_sd_from_flip_rate(flip_rate, gain))
                if flip_rate is not None
                else (lambda gain: forecast_sd),
                target,
                expected_gain,
                # A pass/fail metric cannot gain more than one.
                ceiling=1 - 1e-9 if flip_rate is not None else math.inf,
            )
        )
    return result


def _plan_holdout(
    minimum_delta: float,
    z_bound: float,
    items: int,
    validation_items: int,
    spread: Callable[[float], float],
    target: float,
    expected_gain: float | None,
    ceiling: float,
) -> dict[str, Any]:
    """The same forecast when only unseen items have to prove the gain."""
    if validation_items < 1:
        raise ContractError("validation items must be at least 1")

    def shows(gain: float, count: int) -> float:
        """The observed difference reaches the minimum delta."""
        return _NORMAL.cdf((gain - minimum_delta) * math.sqrt(count) / spread(gain))

    def proves(gain: float, count: int) -> float:
        """The lower bound does."""
        reach = (gain - minimum_delta) * math.sqrt(count) / spread(gain)
        return _NORMAL.cdf(reach - z_bound)

    def accepted(gain: float, seen: int, unseen: int) -> float:
        # Development and its repeat, then validation.
        return shows(gain, seen) ** (GATED_PHASES - 1) * proves(gain, unseen)

    def smallest_gain(chance: Callable[[float], float]) -> float:
        low, step = minimum_delta, spread(max(minimum_delta, 1e-9)) / 8
        high = min(low + step, ceiling)
        while chance(high) < target:
            if high == ceiling:
                return high
            low, step = high, step * 2
            high = min(low + step, ceiling)
        for _ in range(50):
            middle = (low + high) / 2
            low, high = (middle, high) if chance(middle) < target else (low, middle)
        return high

    def items_for(chance: Callable[[int], float]) -> int:
        high = 1
        while chance(high) < target:
            high *= 2
        low = high // 2
        while high - low > 1:
            middle = (low + high) // 2
            low, high = (middle, high) if chance(middle) < target else (low, middle)
        return high

    result: dict[str, Any] = {
        "rule": HOLDOUT,
        "validation_items": validation_items,
        "full_evaluations": 2 * (items * (GATED_PHASES - 1) + validation_items),
        "smallest_gain_one_phase": smallest_gain(
            lambda gain: proves(gain, validation_items)
        ),
        "smallest_gain_all_phases": smallest_gain(
            lambda gain: accepted(gain, items, validation_items)
        ),
        # Whatever development showed, and however hard it was tuned.
        "false_pass_if_no_gain": proves(1e-9, validation_items),
    }
    if expected_gain is not None:
        gain = expected_gain
        plannable = gain > minimum_delta
        result["phase_pass"] = proves(gain, validation_items)
        result["all_phases_pass"] = accepted(gain, items, validation_items)
        result["items_needed_one_phase"] = (
            items_for(lambda count: proves(gain, count)) if plannable else None
        )
        result["items_needed_all_phases"] = (
            items_for(lambda count: accepted(gain, count, count)) if plannable else None
        )
    return result
