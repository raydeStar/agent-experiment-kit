from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest

from agent_experiment_kit.cli import main

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "quickstart" / "run.py"


def load_example():
    spec = importlib.util.spec_from_file_location("quickstart_example", EXAMPLE)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.parametrize(
    ("true_gain", "decision", "phases_run"),
    [(0.25, "benchmark-qualified", 3), (0.02, "rejected", 1)],
)
def test_quickstart_reaches_the_verdict_the_evidence_supports(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    true_gain: float,
    decision: str,
    phases_run: int,
) -> None:
    example = load_example()
    root = tmp_path / "repository"
    assert example.main(["--keep", str(root), "--true-gain", str(true_gain)]) == 0
    output = capsys.readouterr().out
    assert f"Verdict: {decision}" in output
    assert "PASS" in output

    experiment = root / "experiments" / "exp-quickstart"
    manifest = json.loads((experiment / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == decision
    assert main(
        [
            "--repository-root",
            str(root),
            "compare",
            "--id",
            "exp-quickstart",
            "--require-pass",
            "validation",
        ]
    ) == (0 if phases_run == 3 else 1)
    gated = [name for name in manifest["evidence"]["runs"] if "product" not in name]
    assert len(gated) == 2 * phases_run
    runtime = (root / "src" / "runtime.py").read_text(encoding="utf-8")
    expected = "candidate" if decision == "benchmark-qualified" else "baseline"
    assert expected in runtime


def test_quickstart_refuses_to_build_in_a_directory_with_content(
    tmp_path: Path,
) -> None:
    (tmp_path / "existing.txt").write_text("keep me\n", encoding="utf-8")
    with pytest.raises(SystemExit):
        load_example().main(["--keep", str(tmp_path)])
    assert (tmp_path / "existing.txt").exists()
