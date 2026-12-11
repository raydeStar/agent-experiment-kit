"""Sealing and recording: the commands that write evidence, not the ones that judge it."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest
from test_cli import init_args

from agent_experiment_kit import __version__
from agent_experiment_kit.cli import main
from agent_experiment_kit.core import sha256_file, sha256_json

EXPERIMENT = "exp-cli-contract"
CANDIDATE_SHA = "d" * 40


def write_observations(
    root: Path,
    run_id: str,
    values: list[float],
    *,
    experiment: str = EXPERIMENT,
    metric: str = "accuracy",
    folder: str = "raw",
) -> Path:
    path = root / "experiments" / EXPERIMENT / folder / f"{run_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    document = {
        "schema_version": "1.0",
        "experiment_id": experiment,
        "run_id": run_id,
        "metric_name": metric,
        "observations": [
            {
                "item_id": f"item-{index:03d}",
                "input_fingerprint": sha256_json(f"input-{index}"),
                "value": value,
                "guardrails_passed": True,
            }
            for index, value in enumerate(values)
        ],
    }
    path.write_text(json.dumps(document), encoding="utf-8")
    return path


def record_args(root: Path, run_id: str, arm: str, observations: Path) -> list[str]:
    arguments = [
        "--repository-root",
        str(root),
        "record",
        "--id",
        EXPERIMENT,
        "--phase",
        "development",
        "--arm",
        arm,
        "--observations",
        str(observations),
        "--runner-name",
        "test-runner",
        "--runner-version",
        "1.0",
        "--runner-command",
        "test-runner --frozen",
    ]
    if arm == "candidate":
        arguments += ["--source-sha", CANDIDATE_SHA]
    return arguments


def test_version_flag_reports_the_package_version(
    capsys: pytest.CaptureFixture[str],
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out.strip() == f"aek {__version__}"


def test_record_writes_run_files_the_gate_accepts(tmp_path: Path) -> None:
    assert main(init_args(tmp_path)) == 0
    values = [1.0, 0.0] * 10
    baseline = write_observations(tmp_path, "development-baseline", values)
    candidate = write_observations(tmp_path, "development-candidate", [1.0] * 20)
    assert (
        main(record_args(tmp_path, "development-baseline", "baseline", baseline)) == 0
    )
    assert (
        main(record_args(tmp_path, "development-candidate", "candidate", candidate))
        == 0
    )

    experiment = tmp_path / "experiments" / EXPERIMENT
    manifest = json.loads((experiment / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "running"
    assert manifest["evidence"]["runs"] == [
        "runs/development-baseline.json",
        "runs/development-candidate.json",
    ]
    run = json.loads(
        (experiment / "runs" / "development-baseline.json").read_text(encoding="utf-8")
    )
    assert run["source_sha"] == "a" * 40
    assert run["sample_size"] == 20
    assert run["primary_value"] == 0.5
    assert run["dataset_id"] == "dev-v1"
    assert run["dataset_fingerprint"] == run["item_set_fingerprint"]
    assert run["artifacts"] == [
        {
            "role": "observations",
            "path": "raw/development-baseline.json",
            "sha256": sha256_file(baseline),
        }
    ]
    assert (
        main(["--repository-root", str(tmp_path), "validate", "--id", EXPERIMENT]) == 0
    )
    assert (
        main(["--repository-root", str(tmp_path), "compare", "--id", EXPERIMENT]) == 0
    )


@pytest.mark.parametrize(
    ("dev_gain", "repeat_gain", "expected"),
    [(1, 1, 0), (1, None, 1), (1, 0, 1), (0, 1, 1), (None, None, 1)],
)
def test_compare_only_advances_through_complete_passing_phases(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
    dev_gain: int | None,
    repeat_gain: int | None,
    expected: int,
) -> None:
    from agent_experiment_kit import validation

    assert main(init_args(tmp_path)) == 0
    for phase, gain in (("development", dev_gain), ("exact-repeat", repeat_gain)):
        if gain is None:
            continue
        for arm, value in (("baseline", 0), ("candidate", gain)):
            name = f"{phase}-{arm}"
            path = write_observations(tmp_path, name, [value] * 20)
            record = record_args(tmp_path, name, arm, path)
            record[record.index("development")] = phase
            assert main(record) == 0

    capsys.readouterr()
    args = ["--repository-root", str(tmp_path), "compare", "--id", EXPERIMENT]
    assert main(args) == 0
    plain = json.loads(capsys.readouterr().out)
    calls = []
    original = validation.analyze_phases

    def counted(*params):
        calls.append(1)
        return original(*params)

    monkeypatch.setattr(validation, "analyze_phases", counted)
    assert main([*args, "--require-pass", "exact-repeat"]) == expected
    streams = capsys.readouterr()
    assert json.loads(streams.out) == plain
    assert ("STOP" in streams.err) == bool(expected)
    assert len(calls) == 1
    assert main([*args, "--require-pass", "development"]) == (0 if dev_gain else 1)
    assert main([*args, "--require-pass", "validation"]) == 1


def test_validation_runs_default_to_the_sealed_holdout(tmp_path: Path) -> None:
    assert main(init_args(tmp_path)) == 0
    observations = write_observations(tmp_path, "validation-baseline", [1.0] * 20)
    arguments = record_args(tmp_path, "validation-baseline", "baseline", observations)
    arguments[arguments.index("development")] = "validation"
    assert main(arguments) == 0
    run = json.loads(
        (
            tmp_path / "experiments" / EXPERIMENT / "runs" / "validation-baseline.json"
        ).read_text(encoding="utf-8")
    )
    assert run["dataset_id"] == "holdout-v1"
    assert run["dataset_fingerprint"] == "c" * 64


def test_a_recorded_run_cannot_be_overwritten(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(init_args(tmp_path)) == 0
    observations = write_observations(tmp_path, "development-baseline", [1.0] * 20)
    arguments = record_args(tmp_path, "development-baseline", "baseline", observations)
    assert main(arguments) == 0
    first = (
        tmp_path / "experiments" / EXPERIMENT / "runs" / "development-baseline.json"
    ).read_bytes()
    assert main(arguments) == 2
    assert "immutable" in capsys.readouterr().err
    assert (
        tmp_path / "experiments" / EXPERIMENT / "runs" / "development-baseline.json"
    ).read_bytes() == first


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"experiment": "exp-someone-else"}, "different experiment"),
        ({"metric": "latency"}, "sealed metric is accuracy"),
        ({"folder": "elsewhere"}, "refusing to write an invalid run file"),
    ],
)
def test_record_refuses_observations_that_do_not_belong(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], change: dict, message: str
) -> None:
    assert main(init_args(tmp_path)) == 0
    observations = write_observations(
        tmp_path, "development-baseline", [1.0] * 20, **change
    )
    arguments = record_args(tmp_path, "development-baseline", "baseline", observations)
    assert main(arguments) == 2
    assert message in capsys.readouterr().err
    assert not (tmp_path / "experiments" / EXPERIMENT / "runs").exists()


def test_record_refuses_observations_outside_the_experiment(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(init_args(tmp_path)) == 0
    inside = write_observations(tmp_path, "development-baseline", [1.0] * 20)
    outside = tmp_path / "outside.json"
    outside.write_bytes(inside.read_bytes())
    arguments = record_args(tmp_path, "development-baseline", "baseline", outside)
    assert main(arguments) == 2
    assert "must be stored inside" in capsys.readouterr().err


def test_the_candidate_arm_must_name_its_commit(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(init_args(tmp_path)) == 0
    observations = write_observations(tmp_path, "development-candidate", [1.0] * 20)
    arguments = record_args(
        tmp_path, "development-candidate", "candidate", observations
    )
    del arguments[arguments.index("--source-sha") : arguments.index("--source-sha") + 2]
    assert main(arguments) == 2
    assert "--source-sha is required" in capsys.readouterr().err


def test_init_protects_evidence_from_line_ending_conversion(tmp_path: Path) -> None:
    assert main(init_args(tmp_path)) == 0
    attributes = tmp_path / "experiments" / ".gitattributes"
    assert "* -text" in attributes.read_text(encoding="utf-8")


def test_init_keeps_an_existing_attributes_file(tmp_path: Path) -> None:
    attributes = tmp_path / "experiments" / ".gitattributes"
    attributes.parent.mkdir(parents=True)
    attributes.write_text("# ours\n", encoding="utf-8")
    assert main(init_args(tmp_path)) == 0
    assert attributes.read_text(encoding="utf-8") == "# ours\n"


def test_init_refuses_template_placeholders(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = init_args(tmp_path)
    (tmp_path / "configuration.json").write_text(
        '{"model": {"id": "replace-with-model-id"}, "tools": ["replace-with-tool"]}',
        encoding="utf-8",
    )
    assert main(arguments) == 2
    error = capsys.readouterr().err
    assert "model.id" in error and "tools[0]" in error
    assert not (tmp_path / "experiments" / EXPERIMENT).exists()


def test_the_shipped_configuration_template_is_all_placeholders(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = init_args(tmp_path)
    template = Path(__file__).resolve().parents[1] / "templates"
    (tmp_path / "configuration.json").write_bytes(
        (template / "configuration.example.json").read_bytes()
    )
    assert main(arguments) == 2
    assert "template placeholders" in capsys.readouterr().err


def test_init_refuses_to_seal_what_validate_would_reject(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = init_args(tmp_path)
    (tmp_path / "configuration.json").write_text("{}", encoding="utf-8")
    assert main(arguments) == 2
    assert "refusing to seal an invalid manifest" in capsys.readouterr().err
    assert not (tmp_path / "experiments" / EXPERIMENT / "manifest.json").exists()


def test_init_checks_the_baseline_commit_in_a_git_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    subprocess.run(
        ["git", "init", "-b", "main"], cwd=tmp_path, check=True, capture_output=True
    )
    assert main(init_args(tmp_path)) == 2
    assert "baseline SHA is not a commit" in capsys.readouterr().err
    assert not (tmp_path / "experiments" / EXPERIMENT / "manifest.json").exists()


def test_init_refuses_an_uplift_claim_without_a_positive_delta(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = init_args(tmp_path)
    arguments[arguments.index("--minimum-delta") + 1] = "0"
    assert main(arguments) == 2
    assert "positive --minimum-delta" in capsys.readouterr().err


def test_init_refuses_an_unreadable_seal_time(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    arguments = init_args(tmp_path)
    arguments[arguments.index("--sealed-at") + 1] = "yesterday"
    assert main(arguments) == 2
    assert "invalid timestamp" in capsys.readouterr().err


def test_init_warns_when_the_sample_is_too_small_for_the_bound(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert main(init_args(tmp_path)) == 0
    assert "optimistic below about 30" in capsys.readouterr().err
