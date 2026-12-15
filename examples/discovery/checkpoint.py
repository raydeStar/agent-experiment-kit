"""Replay a synthetic plateau, including the local choice before consulting prior work."""

from pathlib import Path
from tempfile import TemporaryDirectory

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import load_json, write_json


def run() -> None:
    here = Path(__file__).resolve().parent
    plan = load_json(here / "ideas.json")
    for idea, family in zip(plan["ideas"], ("retry", "deadline", "reuse")):
        idea["family"] = family

    with TemporaryDirectory() as scratch:
        directory = Path(scratch)

        def command(*args: str) -> None:
            if main(["--repository-root", str(here), *args]):
                raise SystemExit(2)

        for stage, expected in (("local", "retry"), ("reviewed", "cache")):
            inventory = directory / f"{stage}-inputs.json"
            proposal = directory / f"{stage}-plan.json"
            receipt = directory / f"{stage}-decision.json"
            options = ["--source", "traces.md", "--save", str(inventory)]
            if stage == "reviewed":
                options += ["--decisions", "decisions.csv", "--source", "prior-work.md"]
                plan["prior_work"] = {
                    "note": "prior-work.md",
                    "before": "Investigate another retry.",
                    "after": "Test whether the second read can be removed.",
                    "limit": "A later request can require fresher data.",
                    "falsifier": "A required refresh rules out unconditional reuse.",
                }
                plan["elapsed_minutes"] += 3
                plan["ideas"][2]["evidence"].append("prior-work.md")
            write_json(proposal, plan)
            command("discover", *options)
            command(
                "rank",
                str(proposal),
                "--evidence",
                str(inventory),
                "--save",
                str(receipt),
            )
            if load_json(receipt)["report"]["next_probe"] != expected:
                raise RuntimeError(f"Expected {expected} at {stage}")
        command("replay", str(receipt), "--verify-sources")
    print("Five retries are quite enough. Check whether the read is needed.")


if __name__ == "__main__":
    run()
