"""Choosing what to carry forward: useful when nothing can be proven, never a proof."""

from __future__ import annotations

import json
import random

import pytest

from agent_experiment_kit.choosing import choose
from agent_experiment_kit.cli import main
from agent_experiment_kit.core import ContractError

STEADY = [0.36, 0.38, 0.37, 0.35, 0.39, 0.37, 0.36, 0.38]


def test_one_lucky_run_does_not_replace_a_steady_baseline() -> None:
    result = choose({"base": STEADY, "new": [0.38]}, "base")
    assert result["lead"] == 0 and result["carry_forward"] == "base"
    assert result["runs_each_to_prove"] is None


def test_the_same_lead_counts_once_it_has_been_repeated() -> None:
    once = choose({"base": STEADY, "new": [0.382]}, "base")
    often = choose({"base": STEADY, "new": [0.38, 0.39, 0.37, 0.39, 0.38]}, "base")
    assert once["carry_forward"] == "base"
    assert often["carry_forward"] == "new"


def test_the_lead_is_measured_against_its_own_standard_error() -> None:
    # Two runs each, sd 1 within each version: the standard error is exactly 1.
    half = 0.5**0.5
    for lead, carried in ((0.999, "base"), (1.001, "new")):
        scores = {"base": [-half, half], "new": [lead - half, lead + half]}
        result = choose(scores, "base")
        assert result["run_sd"] == pytest.approx(1)
        assert result["versions"][-1]["version"] in {"base", "new"}
        assert result["carry_forward"] == carried


def test_a_large_gain_is_carried_forward_and_easy_to_prove() -> None:
    result = choose({"base": STEADY, "new": [0.50, 0.52, 0.51]}, "base")
    assert result["carry_forward"] == "new"
    assert 0 < result["cautious_lead"] < result["lead"]
    assert result["chance_if_all_equal"] < 0.02
    assert result["runs_each_to_prove"] <= 2


def test_a_repeated_lead_beats_a_slightly_larger_single_one() -> None:
    scores = {"base": STEADY, "once": [0.452], "often": [0.45, 0.44, 0.46, 0.45, 0.45]}
    assert choose(scores, "base")["carry_forward"] == "often"


def test_lower_can_be_better() -> None:
    result = choose({"base": [9.0, 9.2, 8.9], "new": [5.0, 5.1]}, "base", "lower")
    assert result["carry_forward"] == "new"
    assert result["lead"] > 0
    assert result["versions"][0]["mean"] == pytest.approx(5.05)


@pytest.mark.parametrize(("scale", "shift"), [(1e-6, 0), (1e6, 0), (1, 1e8)])
def test_the_units_do_not_matter(scale: float, shift: float) -> None:
    scores = {"base": [36.0, 38.0, 37.0, 35.0, 39.0], "new": [41.0, 42.0]}
    changed = {k: [x * scale + shift for x in runs] for k, runs in scores.items()}
    first, second = choose(scores, "base"), choose(changed, "base")
    assert first["carry_forward"] == second["carry_forward"] == "new"
    assert first["chance_if_all_equal"] == second["chance_if_all_equal"]
    assert first["runs_each_to_prove"] == second["runs_each_to_prove"]


def test_the_order_of_versions_does_not_matter() -> None:
    scores = {"base": STEADY, "a": [0.42, 0.40], "b": [0.37], "c": [0.41, 0.43, 0.42]}
    turned = dict(reversed(list(scores.items())))
    first, second = choose(scores, "base"), choose(turned, "base")
    assert first["carry_forward"] == second["carry_forward"] == "c"
    assert first["cautious_lead"] == pytest.approx(second["cautious_lead"])


def test_it_switches_for_the_worse_less_often_than_the_highest_average() -> None:
    # Uneven run counts and only small true differences: where picking the top
    # average goes wrong, because the version with one run is on top by luck.
    generator = random.Random(5)
    runs = [10, 5, 5, 5, 9, 1, 2, 1]
    worse = {"cautious": 0, "average": 0}
    for _ in range(300):
        true = [0.0, *(generator.gauss(-0.002, 0.005) for _ in runs[1:])]
        scores = {
            str(i): [true[i] + generator.gauss(0, 0.018) for _ in range(count)]
            for i, count in enumerate(runs)
        }
        average = max(scores, key=lambda name: sum(scores[name]) / len(scores[name]))
        worse["average"] += true[int(average)] < 0
        worse["cautious"] += true[int(choose(scores, "0")["carry_forward"])] < 0
    assert worse["cautious"] < 0.7 * worse["average"]


@pytest.mark.parametrize(
    ("scores", "baseline"),
    [
        ({"a": [1.0, 2.0]}, "a"),
        ({"a": [1.0, 2.0], "b": [1.0]}, "c"),
        ({"a": [1.0], "b": [2.0]}, "a"),
        ({"a": [1.0, 1.0], "b": [2.0, 2.0]}, "a"),
        ({"a": [1.0, 2.0], "b": []}, "a"),
        ({"a": [1e200, 2e200], "b": [1e200]}, "a"),
        ({"a": [1.0, 2.0], "b": [float("nan")]}, "a"),
    ],
)
def test_it_refuses_what_it_cannot_judge(
    scores: dict[str, list[float]], baseline: str
) -> None:
    with pytest.raises(ContractError):
        choose(scores, baseline)


def test_the_command_says_it_is_a_choice(capsys: pytest.CaptureFixture[str]) -> None:
    command = ["choose", "--baseline", "base", "--scores", "base", *map(str, STEADY)]
    assert main([*command, "--scores", "new", "0.5", "0.52"]) == 0
    output = capsys.readouterr().out
    assert "Carry forward new" in output and "not evidence of a gain" in output
    assert main([*command, "--scores", "new", "0.38", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)["carry_forward"] == "base"
    few = ["choose", "--baseline", "a", "--scores", "a", "0.36", "0.361"]
    assert main([*few, "--scores", "b", "0.38"]) == 0
    assert "rests on only 1 repeated run" in capsys.readouterr().out
    assert main([*command, "--scores", "new", "high"]) == 2
    assert main([*command, "--scores", "base", "0.4"]) == 2
