"""Opt-in item commitments and read-only repository diagnostics."""

from __future__ import annotations

from pathlib import Path

import pytest
from test_authoring import EXPERIMENT, record_args, write_observations
from test_cli import init_args

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import (
    load_json,
    manifest_digest,
    sha256_json,
    write_json,
)
from agent_experiment_kit.item_sets import KEY
from agent_experiment_kit.mining import audit_holdouts


def identities(path: Path) -> str:
    return sha256_json(
        sorted(
            [
                {key: row[key] for key in ("item_id", "input_fingerprint")}
                for row in load_json(path)["observations"]
            ],
            key=lambda row: row["item_id"],
        )
    )


@pytest.mark.parametrize("phase", ["development", "exact-repeat", "validation"])
def test_both_writers_and_readers_enforce_declaration(
    tmp_path: Path, phase: str, capsys: pytest.CaptureFixture[str]
) -> None:
    args = init_args(tmp_path)
    obs = write_observations(tmp_path, "baseline", [1.0, 0.0])
    field = "validation" if phase == "validation" else "development"
    assert main(args + [f"--{field}-item-set", identities(obs)]) == 0
    folder = obs.parents[1]
    command = record_args(tmp_path, "baseline", "baseline", obs)
    command[command.index("development")] = phase
    original = load_json(obs)
    changed = load_json(obs)
    changed["observations"][0]["input_fingerprint"] = "f" * 64
    write_json(obs, changed)
    assert main(command) == 2
    assert not (folder / "runs").exists()
    assert "sealed declaration" in capsys.readouterr().err
    original["observations"].reverse()
    write_json(obs, original)
    assert main(command) == 0
    # Simulate a different sealed expectation on the validation side.
    path = folder / "manifest.json"
    manifest = load_json(path)
    snapshot = manifest["configuration"]["snapshot"]
    snapshot[KEY][field] = "a" * 64
    manifest["configuration"]["fingerprint"] = sha256_json(snapshot)
    manifest["preregistration"]["digest"] = manifest_digest(manifest)
    write_json(path, manifest)
    assert (
        main(["--repository-root", str(tmp_path), "validate", "--id", EXPERIMENT]) == 1
    )
    captured = capsys.readouterr()
    assert "sealed declaration" in captured.out + captured.err


def test_declarations_must_be_valid_and_unambiguous(tmp_path: Path) -> None:
    args = init_args(tmp_path)
    assert main(args + ["--development-item-set", "bad"]) == 2
    assert (
        main(
            args
            + ["--development-item-set", "a" * 64, "--validation-item-set", "a" * 64]
        )
        == 2
    )
    write_json(tmp_path / "configuration.json", {KEY: {"development": "b" * 64}})
    assert main(args + ["--validation-item-set", "a" * 64]) == 2
    assert main(args) == 0


def test_holdout_diagnostic_never_opens_raw_artifacts(tmp_path: Path) -> None:
    assert main(init_args(tmp_path)) == 0
    assert audit_holdouts(tmp_path)["incomplete"] == [EXPERIMENT]
    obs = write_observations(tmp_path, "baseline", [1.0, 0.0])
    command = record_args(tmp_path, "baseline", "baseline", obs)
    command[command.index("development")] = "validation"
    assert main(command) == 0
    original = load_json(obs.parents[1] / "manifest.json")
    obs.unlink()
    assert audit_holdouts(tmp_path)["incomplete"] == []
    for i in range(3):
        args = init_args(tmp_path)
        args[args.index(EXPERIMENT)] = f"exp-other-{i}"
        if i == 0:
            args[args.index("holdout-v1")] = "renamed"
        if i == 1:
            args[args.index("c" * 64)] = "e" * 64
        run = load_json(obs.parents[1] / "runs" / "baseline.json")
        assert main(args + ["--validation-item-set", run["item_set_fingerprint"]]) == 0
    result = audit_holdouts(tmp_path)
    assert result["consumed"] == 1
    assert result["manifests"] == 4
    for reason in (
        "possible reuse by items",
        "possible reuse by id",
        "possible reuse by dataset",
        "conflicting dataset",
    ):
        assert reason in str(result["issues"])
    write_json(tmp_path / "experiments" / "broken" / "manifest.json", {})
    assert "invalid manifest" in str(audit_holdouts(tmp_path)["incomplete"])
    assert (
        main(["--repository-root", str(tmp_path), "discover", "--audit-holdouts"]) == 0
    )
    assert original == load_json(obs.parents[1] / "manifest.json")
