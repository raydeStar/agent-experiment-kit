"""Synthetic two-factor replay. The common case hides a dependency on indexing."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

from agent_experiment_kit.cli import main
from agent_experiment_kit.core import sha256_json


def run() -> None:
    # Work done on two short documents and one long one. Higher is better.
    arms = {
        "control": [3, 4, 2],
        "index": [3, 4, 3],
        "retry": [3, 4, 2],
        "both": [3, 4, 6],
        "early_control": [2, 2, 2],
        "early_both": [2, 2, 1],
    }
    groups = {"one": "short", "two": "short", "three": "long"}
    with TemporaryDirectory() as directory:
        root = Path(directory)
        (root / "groups.json").write_text(json.dumps(groups), encoding="utf-8")
        for arm, counts in arms.items():
            doc = {
                "schema_version": "1.0",
                "experiment_id": "exp-search-demo",
                "run_id": arm,
                "metric_name": "facts_recovered",
                "observations": [
                    {
                        "item_id": key,
                        "input_fingerprint": sha256_json(["synthetic", key]),
                        "value": value,
                        "guardrails_passed": True,
                    }
                    for key, value in zip(groups, counts)
                ],
            }
            (root / f"{arm}.json").write_text(json.dumps(doc), encoding="utf-8")
        args = [
            "--repository-root",
            directory,
            "diagnose",
            "--baseline",
            "control.json",
            "--candidate",
            "both.json",
            "--a-only",
            "index.json",
            "--b-only",
            "retry.json",
            "--early-baseline",
            "early_control.json",
            "--early-candidate",
            "early_both.json",
            "--groups",
            "groups.json",
            "--direction",
            "higher",
        ]
        if main(args):
            raise SystemExit(2)
    print(
        "One long document did all the heavy lifting. Try a fresh one before celebrating."
    )


if __name__ == "__main__":
    run()
