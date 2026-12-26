"""Check the kit's advice on choosing, on projects whose true gains are known.

Run it with `python examples/choosing/simulate.py`. It takes about half a minute and
uses no model. Every project is invented: scores vary by 0.018 from run to run, an
ordinary idea changes the true score by about -0.002 plus or minus 0.005, a medium
one by plus or minus 0.012, and a big one adds 0.03 to 0.08. Change those numbers to
match your own project.
"""

from __future__ import annotations

import math
import random
from statistics import mean

from agent_experiment_kit import choosing

NOISE = 0.018
RUNS = [10, 5, 5, 5, 5, 9, 5, 1, 2, 1]  # the baseline first, then nine versions


def idea(rng: random.Random, big: float, spread: float = 0.005) -> float:
    if rng.random() < big:
        return rng.uniform(0.03, 0.08)
    return rng.gauss(-0.002, spread)


def pick(rng: random.Random, big: float, spread: float, projects: int = 3000) -> None:
    """Three ways to pick from versions with uneven numbers of runs."""
    ways = (
        "highest average",
        "above 2 standard errors",
        "aek choose (1 standard error)",
    )
    true_gain = dict.fromkeys(ways, 0.0)
    worse = dict.fromkeys(ways, 0)
    promised = dict.fromkeys(ways, 0.0)
    for _ in range(projects):
        true = [0.0] + [idea(rng, big, spread) for _ in RUNS[1:]]
        scores = {
            str(i): [true[i] + rng.gauss(0, NOISE) for _ in range(count)]
            for i, count in enumerate(RUNS)
        }
        means = [mean(runs) for runs in scores.values()]
        gaps = [m - means[0] for m in means]
        clear = [g / (NOISE * math.sqrt(1 / n + 0.1)) for g, n in zip(gaps, RUNS)]
        chosen = choosing.choose(scores, "0")
        top = max(range(len(means)), key=means.__getitem__)
        sure = max(range(len(means)), key=clear.__getitem__)
        sure = sure if clear[sure] > 2 else 0
        for way, index, promise in (
            (ways[0], top, gaps[top]),
            (ways[1], sure, gaps[sure]),
            (ways[2], int(chosen["carry_forward"]), chosen["cautious_lead"]),
        ):
            true_gain[way] += true[index] / projects
            worse[way] += true[index] < 0
            promised[way] += promise / projects
    for way in ways:
        print(
            f"  {way:30} true gain {true_gain[way]:+.4f}  promised {promised[way]:+.4f}"
            f"  worse than the baseline {100 * worse[way] / projects:4.1f}%"
        )


def spend(
    rng: random.Random, ideas: int, filtered: bool, projects: int = 1500
) -> float:
    """68 runs by successive halving, with or without a shaky check beforehand.

    The check keeps 80% of the big ideas and 20% of the ordinary ones.
    """
    total = 0.0
    for _ in range(projects):
        true = [idea(rng, 0.1) for _ in range(ideas)]
        alive = [
            t for t in true if not filtered or rng.random() < (0.8 if t > 0.02 else 0.2)
        ][:34]
        baseline = rng.gauss(0, NOISE / math.sqrt(10))
        field = [(t, 0.0, 0) for t in alive]
        left = 68
        while field:
            each = max(1, left // (3 * len(field))) if len(field) > 1 else left
            each = min(each, left // len(field))
            if each < 1:
                break
            field = [
                (t, s + sum(rng.gauss(t, NOISE) for _ in range(each)), n + each)
                for t, s, n in field
            ]
            left -= each * len(field)
            field.sort(key=lambda row: row[1] / row[2], reverse=True)
            if len(field) == 1:
                break
            field = field[: math.ceil(len(field) / 2)]
        if field and field[0][2] and field[0][1] / field[0][2] > baseline:
            total += field[0][0]
    return total / projects


def main() -> None:
    choosing.SHUFFLES = 1  # the difference test is not needed here
    rng = random.Random(7)
    print("Picking from ten versions with 1 to 10 runs each")
    for big, spread, name in (
        (0.0, 0.005, "only ordinary ideas"),
        (0.0, 0.012, "medium ideas, good and bad"),
        (0.1, 0.005, "one idea in ten is big"),
    ):
        print(f" {name}")
        pick(rng, big, spread)
    print("Spending 68 runs, one idea in ten big: true gain of the version kept")
    for ideas in (12, 40, 120):
        plain, checked = spend(rng, ideas, False), spend(rng, ideas, True)
        print(f"  {ideas:3} ideas: run them {plain:+.4f}, check first {checked:+.4f}")


if __name__ == "__main__":
    main()
