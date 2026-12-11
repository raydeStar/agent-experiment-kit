"""One synthetic decision. No Git, model, web service or account required."""

from pathlib import Path
from tempfile import TemporaryDirectory

from agent_experiment_kit.cli import main


def run() -> None:
    here = Path(__file__).resolve().parent
    root = ["--repository-root", str(here)]
    with TemporaryDirectory() as scratch:
        evidence = str(Path(scratch) / "inventory.json")
        receipt = str(Path(scratch) / "decision.json")
        for command in (
            ["discover", "--source", "traces.md", "--save", evidence],
            [
                "rank",
                str(here / "ideas.json"),
                "--evidence",
                evidence,
                "--save",
                receipt,
            ],
            ["replay", receipt, "--verify-sources"],
        ):
            if main(root + command):
                raise SystemExit(2)
    print("Same answer, zero benchmark calls. The GPU can keep its slippers on.")


if __name__ == "__main__":
    run()
