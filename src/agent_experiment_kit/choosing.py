"""Pick a version to carry forward when no test can prove a gain. Advisory.

Choosing and claiming are different decisions. A claim needs the sealed gate. A
choice has to be made anyway, from however few noisy runs there are.

The rule is the one-standard-error rule: keep the baseline unless another version
leads it by more than one standard error of the difference. Among those that do,
take the largest lead after subtracting that standard error, so a single run needs
a larger lead than ten do. `examples/choosing/simulate.py` compares it
with picking the highest average and with demanding two standard errors.
"""

from __future__ import annotations

import math
import random
from statistics import mean
from typing import Any

from .core import ContractError
from .planning import runs_needed

SHUFFLES = 2000


def _spread_between(groups: list[list[float]]) -> float:
    """Variation between group means, weighted by runs, of values centered on zero."""
    return math.fsum(math.fsum(g) ** 2 / len(g) for g in groups)


def _chance_if_all_equal(groups: list[list[float]]) -> float:
    """How often shuffled labels put the versions at least this far apart."""
    middle = mean([value for group in groups for value in group])
    groups = [[value - middle for value in group] for group in groups]
    observed = _spread_between(groups)
    pool = [value for group in groups for value in group]
    generator = random.Random(17)
    slack = 1e-9 * observed
    as_far = 0
    for _ in range(SHUFFLES):
        generator.shuffle(pool)
        rest = iter(pool)
        shuffled = [[next(rest) for _ in group] for group in groups]
        as_far += _spread_between(shuffled) >= observed - slack
    return (as_far + 1) / (SHUFFLES + 1)


def choose(
    scores: dict[str, list[float]], baseline: str, direction: str = "higher"
) -> dict[str, Any]:
    """Each version's lead over the baseline, and the one to carry forward."""
    try:
        return _choose(scores, baseline, direction)
    except OverflowError as exc:
        raise ContractError("the scores are too large to compare") from exc


def _choose(
    scores: dict[str, list[float]], baseline: str, direction: str
) -> dict[str, Any]:
    if direction not in {"higher", "lower"}:
        raise ContractError("direction must be higher or lower")
    if baseline not in scores:
        raise ContractError(f"no scores for the baseline: {baseline}")
    if len(scores) < 2:
        raise ContractError("choosing needs the baseline and at least one version")
    for name, runs in scores.items():
        if not runs or not all(math.isfinite(value) for value in runs):
            raise ContractError(f"{name}: needs at least one finite score")
    repeats = sum(len(runs) - 1 for runs in scores.values())
    if repeats < 1:
        raise ContractError(
            "every version has one run, so the noise is unknown; repeat one of them"
        )
    sign = 1.0 if direction == "higher" else -1.0
    means = {name: mean(runs) for name, runs in scores.items()}
    run_sd = math.sqrt(
        math.fsum((x - means[name]) ** 2 for name, runs in scores.items() for x in runs)
        / repeats
    )
    if run_sd <= 0:
        raise ContractError(
            "repeated runs are identical, so there is no noise to allow for"
        )
    versions: list[dict[str, Any]] = []
    for name, runs in scores.items():
        row: dict[str, Any] = {
            "version": name,
            "runs": len(runs),
            "mean": means[name],
            "lead": 0.0,
            "standard_error": 0.0,
            "cautious_lead": 0.0,
        }
        if name != baseline:
            row["lead"] = sign * (means[name] - means[baseline])
            row["standard_error"] = run_sd * math.sqrt(
                1 / len(runs) + 1 / len(scores[baseline])
            )
            row["cautious_lead"] = row["lead"] - row["standard_error"]
        versions.append(row)
    # On a tie the baseline sorts first and stays.
    versions.sort(key=lambda r: (-r["cautious_lead"], r["version"] != baseline))
    best = versions[0]
    kept = best["version"] == baseline
    return {
        "baseline": baseline,
        "direction": direction,
        "run_sd": run_sd,
        "repeats": repeats,
        "chance_if_all_equal": _chance_if_all_equal(list(scores.values())),
        "versions": versions,
        "carry_forward": best["version"],
        "lead": best["lead"],
        "cautious_lead": best["cautious_lead"],
        "runs_each_to_prove": None
        if kept
        else runs_needed(run_sd, best["cautious_lead"]),
        "scope": "A choice for the next step. Not evidence of a gain.",
    }
