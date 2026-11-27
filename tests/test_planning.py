from __future__ import annotations

import json
import math
import random
from pathlib import Path

import pytest

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import ContractError
from agent_experiment_kit.planning import (
    chi2_quantile,
    difference_sd_from_flip_rate,
    observation_noise,
    plan,
    runs_needed,
    score_spread,
)
from agent_experiment_kit.validation import _paired_statistics

FINGERPRINT = "a" * 64


def observations(run_id: str, values: list[float]) -> dict:
    return {
        "schema_version": "1.0",
        "experiment_id": "exp-instrument",
        "run_id": run_id,
        "metric_name": "strict-success",
        "observations": [
            {
                "item_id": f"item-{index:03d}",
                "input_fingerprint": FINGERPRINT,
                "value": value,
                "guardrails_passed": True,
            }
            for index, value in enumerate(values)
        ],
    }


def test_chi_square_quantiles_match_tables() -> None:
    for probability, degrees, expected in (
        (0.05, 1, 0.00393),
        (0.95, 1, 3.841),
        (0.05, 2, 0.1026),
        (0.95, 2, 5.991),
        (0.05, 8, 2.733),
        (0.95, 8, 15.507),
    ):
        assert chi2_quantile(probability, degrees) == pytest.approx(expected, rel=0.03)


def test_score_spread_reports_sd_and_an_honest_range() -> None:
    spread = score_spread([10, 10, 8, 9, 9, 8, 9, 8, 10])
    assert spread["mean"] == pytest.approx(9.0)
    assert spread["sd"] == pytest.approx(0.866, abs=0.001)
    assert spread["sd_low"] < spread["sd"] < spread["sd_high"]
    assert spread["typical_gap"] < spread["rare_gap"]


def test_fewer_runs_give_a_wider_sd_range() -> None:
    five = score_spread([8, 9, 10, 9, 9])
    twenty = score_spread([8, 9, 10, 9, 9] * 4)
    assert five["sd_high"] / five["sd_low"] > twenty["sd_high"] / twenty["sd_low"]


def test_one_run_is_not_a_noise_measurement() -> None:
    with pytest.raises(ContractError):
        score_spread([9])


def test_runs_needed_matches_the_textbook_two_sample_size() -> None:
    assert runs_needed(1.0, 1.0) == 13
    assert runs_needed(1.0, 2.0) == 4
    with pytest.raises(ContractError):
        runs_needed(0.0, 1.0)


def test_identical_baseline_runs_have_no_noise() -> None:
    values = [1.0, 0.0, 1.0, 1.0]
    noise = observation_noise([observations("a", values), observations("b", values)])
    assert noise["flip_rate"] == 0
    assert noise["difference_sd"] == 0
    assert noise["unsteady_items"] == 0


def test_baseline_noise_is_computed_from_item_disagreements() -> None:
    first = observations("a", [1.0, 0.0, 1.0, 0.0])
    second = observations("b", [1.0, 1.0, 0.0, 0.0])
    noise = observation_noise([first, second])
    assert noise["runs"] == 2
    assert noise["items"] == 4
    assert noise["run_means"] == [0.5, 0.5]
    assert noise["unsteady_items"] == 2
    assert noise["flip_rate"] == pytest.approx(0.5)
    assert noise["difference_sd"] == pytest.approx(math.sqrt(0.5))
    assert noise["largest_mean_gap"] == 0


def test_baseline_runs_must_be_true_repeats() -> None:
    first = observations("a", [1.0, 0.0])
    with pytest.raises(ContractError):
        observation_noise([first])
    with pytest.raises(ContractError):
        observation_noise([first, observations("b", [1.0, 0.0, 1.0])])
    changed = observations("b", [1.0, 0.0])
    changed["observations"][0]["input_fingerprint"] = "b" * 64
    with pytest.raises(ContractError):
        observation_noise([first, changed])
    other_metric = observations("b", [1.0, 0.0])
    other_metric["metric_name"] = "latency"
    with pytest.raises(ContractError):
        observation_noise([first, other_metric])


def test_flip_rate_gives_the_pass_fail_difference_sd() -> None:
    assert difference_sd_from_flip_rate(0.25) == pytest.approx(0.5)
    # 25% of items flip by noise; a 0.1 gain changes a further tenth of the rest.
    assert difference_sd_from_flip_rate(0.25, 0.1) == pytest.approx(math.sqrt(0.315))
    # A steady instrument can still be planned for once a gain is expected.
    assert difference_sd_from_flip_rate(0.0, 0.1) == pytest.approx(0.3)
    assert difference_sd_from_flip_rate(0.05, 0.1) > 0
    with pytest.raises(ContractError):
        difference_sd_from_flip_rate(0.0)
    with pytest.raises(ContractError):
        difference_sd_from_flip_rate(0.1, 1.5)
    with pytest.raises(ContractError):
        difference_sd_from_flip_rate(1.2)


def test_more_items_let_the_rule_see_smaller_gains() -> None:
    small = plan(0.02, 0.95, 58, 0.37)
    large = plan(0.02, 0.95, 580, 0.37)
    assert large["smallest_gain_one_phase"] < small["smallest_gain_one_phase"]
    assert small["smallest_gain_one_phase"] < small["smallest_gain_all_phases"]
    assert small["false_pass_if_no_gain"] < 0.05


def test_the_smallest_gain_passes_at_the_target_rate() -> None:
    base = plan(0.05, 0.95, 200, 0.5)
    at_one = plan(0.05, 0.95, 200, 0.5, expected_gain=base["smallest_gain_one_phase"])
    at_all = plan(0.05, 0.95, 200, 0.5, expected_gain=base["smallest_gain_all_phases"])
    assert at_one["phase_pass"] == pytest.approx(0.8)
    assert at_all["all_phases_pass"] == pytest.approx(0.8)
    assert at_one["items_needed_one_phase"] == pytest.approx(200, abs=1)
    assert at_all["items_needed_all_phases"] == pytest.approx(200, abs=1)


def test_a_gain_at_the_minimum_delta_cannot_be_planned_for() -> None:
    result = plan(0.05, 0.95, 5000, 0.5, expected_gain=0.05)
    assert result["phase_pass"] == pytest.approx(0.05)
    assert result["items_needed_one_phase"] is None
    assert result["items_needed_all_phases"] is None


def test_plan_rejects_unmeasured_or_impossible_inputs() -> None:
    for kwargs in (
        {"items": 0},
        {"difference_sd": 0.0},
        {"confidence_level": 1.0},
        {"target": 1.0},
    ):
        arguments = {
            "minimum_delta": 0.05,
            "confidence_level": 0.95,
            "items": 100,
            "difference_sd": 0.5,
        }
        arguments.update(kwargs)
        with pytest.raises(ContractError):
            plan(**arguments)


def gate_pass_rate(gain: float, items: int, trials: int) -> float:
    """How often the gate's own bootstrap passes simulated pass/fail pairs."""
    manifest = {
        "evaluation": {
            "primary_metric": {
                "direction": "higher",
                "minimum_delta": 0.05,
                "analysis": {
                    "confidence_level": 0.95,
                    "minimum_sample_size": items,
                    "bootstrap_samples": 200,
                    "seed": 7,
                },
            }
        }
    }
    runs = [
        {
            "id": arm,
            "phase": "development",
            "arm": arm,
            "dataset_id": "simulated",
            "dataset_fingerprint": FINGERPRINT,
            "guardrails_passed": True,
        }
        for arm in ("baseline", "candidate")
    ]
    generator = random.Random(20261127)
    passed = 0
    for _ in range(trials):
        baseline = {}
        candidate = {}
        for index in range(items):
            item_id = f"item-{index:03d}"
            baseline[item_id] = (FINGERPRINT, float(generator.random() < 0.4))
            candidate[item_id] = (FINGERPRINT, float(generator.random() < 0.4 + gain))
        result, errors = _paired_statistics(
            manifest,
            runs,
            {"baseline": baseline, "candidate": candidate},
            "development",
        )
        assert not errors
        passed += bool(result["passed"])
    return passed / trials


def test_plan_agrees_with_the_gates_bootstrap() -> None:
    items, trials = 100, 150
    for gain in (0.05, 0.22):
        # Independent arms at 0.4 and 0.4 + gain: the difference has this variance.
        low, high = 0.4, 0.4 + gain
        difference_sd = math.sqrt(low * (1 - low) + high * (1 - high))
        predicted = plan(0.05, 0.95, items, difference_sd, expected_gain=gain)
        observed = gate_pass_rate(gain, items, trials)
        assert observed == pytest.approx(predicted["phase_pass"], abs=0.12)


def test_noise_command_reports_scores_and_observations(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"
    first.write_text(
        json.dumps(observations("a", [1.0, 0.0, 1.0, 0.0])), encoding="utf-8"
    )
    second.write_text(
        json.dumps(observations("b", [1.0, 1.0, 0.0, 0.0])), encoding="utf-8"
    )
    arguments = [
        "noise",
        "--scores",
        "10",
        "10",
        "8",
        "9",
        "--gain",
        "1",
        "--observations",
        str(first),
        str(second),
    ]
    assert main(arguments) == 0
    text = capsys.readouterr().out
    assert "Run-to-run spread" in text
    assert "aek plan --difference-sd 0.707" in text
    assert main([*arguments, "--json"]) == 0
    report = json.loads(capsys.readouterr().out)
    assert report["scores"]["runs_needed"] >= 1
    assert report["observations"]["flip_rate"] == pytest.approx(0.5)


def test_noise_command_rejects_missing_or_malformed_input(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(["noise"]) == 2
    assert main(["noise", "--gain", "1"]) == 2
    assert main(["noise", "--scores", "9"]) == 2
    malformed = tmp_path / "bad.json"
    malformed.write_text('{"observations": []}', encoding="utf-8")
    assert main(["noise", "--observations", str(malformed), str(malformed)]) == 2
    assert "ERROR" in capsys.readouterr().err


def test_plan_command_reads_the_sealed_rule_from_a_manifest(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    from test_cli import init_args

    assert main(init_args(tmp_path)) == 0
    capsys.readouterr()
    arguments = [
        "--repository-root",
        str(tmp_path),
        "plan",
        "--id",
        "exp-cli-contract",
        "--flip-rate",
        "0.2",
        "--expected-gain",
        "0.1",
    ]
    assert main([*arguments, "--json"]) == 0
    result = json.loads(capsys.readouterr().out)
    assert result["minimum_delta"] == 0.05
    assert result["confidence_level"] == 0.95
    assert result["items"] == 20
    assert result["difference_sd"] == pytest.approx(math.sqrt(0.2 + 0.1 * 0.8 - 0.01))
    assert main(arguments) == 0
    assert "One phase passes" in capsys.readouterr().out


def test_plan_command_needs_a_rule_and_one_measure_of_spread(
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["plan", "--difference-sd", "0.5"]) == 2
    assert main(["plan", "--minimum-delta", "0.05", "--items", "100"]) == 2
    assert (
        main(
            [
                "plan",
                "--minimum-delta",
                "0.05",
                "--items",
                "100",
                "--difference-sd",
                "0.5",
                "--flip-rate",
                "0.2",
            ]
        )
        == 2
    )
    assert "ERROR" in capsys.readouterr().err
    assert (
        main(
            [
                "plan",
                "--minimum-delta",
                "0.05",
                "--items",
                "100",
                "--difference-sd",
                "0.5",
                "--expected-gain",
                "0.05",
            ]
        )
        == 0
    )
    assert "cannot pass reliably" in capsys.readouterr().out
