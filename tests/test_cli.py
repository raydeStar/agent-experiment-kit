from __future__ import annotations

import json
from pathlib import Path

from agent_experiment_kit.cli import main


def init_args(root: Path) -> list[str]:
    root.mkdir(parents=True, exist_ok=True)
    configuration = root / "configuration.json"
    configuration.write_text(
        '{"model":{"id":"model-v1","temperature":0},"prompt_hash":"frozen"}\n',
        encoding="utf-8",
    )
    return [
        "--repository-root",
        str(root),
        "init",
        "--id",
        "exp-cli-contract",
        "--claim-scope",
        "benchmark-uplift",
        "--lane",
        "model-capacity",
        "--hypothesis",
        "A frozen prompt improves exact accuracy by five points.",
        "--mechanism",
        "frozen-prompt",
        "--baseline-sha",
        "a" * 40,
        "--branch",
        "experiment/frozen-prompt",
        "--runtime-path",
        "src/runtime.py",
        "--configuration-file",
        str(configuration),
        "--development-slice",
        "dev-v1",
        "--metric",
        "accuracy",
        "--minimum-delta",
        "0.05",
        "--minimum-sample-size",
        "20",
        "--control",
        "raw-model",
        "--holdout-id",
        "holdout-v1",
        "--holdout-fingerprint",
        "c" * 64,
        "--rollback",
        "Remove the prompt override.",
        "--sealed-at",
        "2026-09-03T12:00:00Z",
    ]


def test_init_is_canonical_and_planned_manifest_validates(tmp_path: Path) -> None:
    assert main(init_args(tmp_path)) == 0
    path = tmp_path / "experiments" / "exp-cli-contract" / "manifest.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    assert manifest["status"] == "planned"
    assert len(manifest["preregistration"]["digest"]) == 64
    assert (
        main(
            ["--repository-root", str(tmp_path), "validate", "--id", "exp-cli-contract"]
        )
        == 0
    )


def test_init_is_deterministic_when_inputs_and_seal_time_match(tmp_path: Path) -> None:
    first = tmp_path / "first"
    second = tmp_path / "second"
    assert main(init_args(first)) == 0
    assert main(init_args(second)) == 0
    first_text = (
        first / "experiments" / "exp-cli-contract" / "manifest.json"
    ).read_text(encoding="utf-8")
    second_text = (
        second / "experiments" / "exp-cli-contract" / "manifest.json"
    ).read_text(encoding="utf-8")
    assert first_text == second_text
