"""Walk one synthetic experiment through the whole gate.

The script builds a throwaway git repository and then does what a real
experiment does, in order: measure how noisy the baseline is, check that the
planned test can pass, seal the plan, run paired baseline and candidate arms,
repeat, validate on unseen items, and ask the gate for a verdict.

Everything is synthetic. The "agent" is a coin with a fixed chance of solving
each item, and the "candidate" is the same coin made better by --true-gain.
No model, benchmark or network is used.

    python examples/quickstart/run.py                    # accepted
    python examples/quickstart/run.py --true-gain 0.02   # too small: rejected
    python examples/quickstart/run.py --keep DIR         # leave the repository in DIR
"""

from __future__ import annotations

import argparse
import contextlib
import io
import json
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from agent_experiment_kit import cli
from agent_experiment_kit.core import sha256_json, write_json

EXPERIMENT = "exp-quickstart"
METRIC = "task-solved"
ITEMS = 200
BASELINE_RATE = 0.40
MINIMUM_DELTA = 0.05
GATED_PHASES = ("development", "exact-repeat", "validation")


def git(root: Path, *args: str) -> str:
    completed = subprocess.run(
        [
            "git",
            "-c",
            "user.name=Quickstart",
            "-c",
            "user.email=quickstart@example.invalid",
            "-c",
            "commit.gpgsign=false",
            *args,
        ],
        cwd=root,
        check=True,
        capture_output=True,
        text=True,
    )
    return completed.stdout.strip()


def aek(root: Path, *args: str) -> str:
    """Run one `aek` command against the throwaway repository."""
    output = io.StringIO()
    with contextlib.redirect_stdout(output):
        code = cli.main(["--repository-root", str(root), *args])
    if code != 0:
        raise SystemExit(f"aek {' '.join(args[:2])} failed with exit code {code}")
    return output.getvalue()


def identities(dataset: str) -> list[dict[str, str]]:
    return [
        {
            "item_id": f"{dataset}-{index:03d}",
            "input_fingerprint": sha256_json(f"{dataset} input {index}"),
        }
        for index in range(ITEMS)
    ]


def observe(
    run_id: str, dataset: str, solve_rate: float, generator: random.Random
) -> dict:
    """One synthetic run: every item is solved with probability `solve_rate`."""
    return {
        "schema_version": "1.0",
        "experiment_id": EXPERIMENT,
        "run_id": run_id,
        "metric_name": METRIC,
        "observations": [
            {
                **identity,
                "value": float(generator.random() < solve_rate),
                "guardrails_passed": True,
            }
            for identity in identities(dataset)
        ],
    }


def record_run(
    root: Path,
    *,
    phase: str,
    arm: str,
    dataset: str,
    source_sha: str,
    solve_rate: float,
    generator: random.Random,
) -> None:
    """Save one run's per-item observations, then let `aek record` write its run file."""
    run_id = f"{phase}-{arm}"
    raw = root / "experiments" / EXPERIMENT / "raw" / f"{run_id}.json"
    write_json(raw, observe(run_id, dataset, solve_rate, generator))
    aek(
        root,
        "record",
        "--id",
        EXPERIMENT,
        "--phase",
        phase,
        "--arm",
        arm,
        "--observations",
        str(raw),
        "--source-sha",
        source_sha,
        "--dataset-id",
        dataset,
        "--runner-name",
        "quickstart",
        "--runner-version",
        "1.0",
        "--runner-command",
        "python examples/quickstart/run.py",
    )


def run(root: Path, true_gain: float, seed: int) -> str:
    generator = random.Random(seed)
    candidate_rate = min(1.0, BASELINE_RATE + true_gain)

    print("1. A baseline to improve")
    git(root, "init", "-b", "main")
    git(root, "config", "core.autocrlf", "false")
    runtime = root / "src" / "runtime.py"
    runtime.parent.mkdir(parents=True)
    runtime.write_text('STRATEGY = "baseline"\n', encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-m", "Baseline")
    baseline_sha = git(root, "rev-parse", "HEAD")

    print("2. Measure the instrument: the unchanged baseline, three times")
    instrument = root / "instrument"
    files = []
    for index in range(3):
        path = instrument / f"baseline-{index}.json"
        write_json(path, observe(f"baseline-{index}", "dev", BASELINE_RATE, generator))
        files.append(str(path))
    noise = json.loads(aek(root, "noise", "--observations", *files, "--json"))
    flip_rate = noise["observations"]["flip_rate"]
    print(
        f"   identical runs disagree on {noise['observations']['flip_rate']:.0%} of items"
    )

    print("3. Plan: can a test of this size pass the rule?")
    plan = json.loads(
        aek(
            root,
            "plan",
            "--minimum-delta",
            str(MINIMUM_DELTA),
            "--items",
            str(ITEMS),
            "--flip-rate",
            str(flip_rate),
            "--expected-gain",
            str(true_gain),
            "--json",
        )
    )
    print(
        f"   smallest gain that reliably passes all phases: "
        f"{plan['smallest_gain_all_phases']:.3f}; predicted gain {true_gain:g} "
        f"passes all phases about {plan['all_phases_pass']:.0%} of the time"
    )

    if plan["all_phases_pass"] < 0.5:
        print(
            "   A live study should stop here. This synthetic demo continues to show rejection."
        )
    print("4. Seal the plan before any result exists")
    configuration = root / "configuration.json"
    write_json(configuration, {"model": "synthetic-coin", "temperature": 1})
    holdout_fingerprint = sha256_json(identities("holdout"))
    aek(
        root,
        "init",
        "--id",
        EXPERIMENT,
        "--claim-scope",
        "benchmark-uplift",
        "--lane",
        "harness-capability",
        "--hypothesis",
        f"The new strategy raises the solve rate by at least {MINIMUM_DELTA}.",
        "--mechanism",
        "better-strategy",
        "--baseline-sha",
        baseline_sha,
        "--branch",
        "main",
        "--runtime-path",
        "src/runtime.py",
        "--configuration-file",
        str(configuration),
        "--development-slice",
        "dev",
        "--metric",
        METRIC,
        "--minimum-delta",
        str(MINIMUM_DELTA),
        "--minimum-sample-size",
        str(ITEMS),
        # Fewer resamples than the default 10,000 so the example runs in seconds.
        "--bootstrap-samples",
        "2000",
        "--control",
        "unchanged-baseline",
        "--holdout-id",
        "holdout",
        "--holdout-fingerprint",
        holdout_fingerprint,
        "--rollback",
        "Restore src/runtime.py to the baseline commit.",
    )
    git(root, "add", ".")
    git(root, "commit", "-m", "Predeclare experiment")

    print("5. Build the candidate")
    runtime.write_text('STRATEGY = "candidate"\n', encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-m", "Implement candidate")
    candidate_sha = git(root, "rev-parse", "HEAD")

    print("6. Run the gated phases in order, stopping at the first that fails")
    passed_all = True
    for phase in GATED_PHASES:
        dataset = "holdout" if phase == "validation" else "dev"
        for arm, sha, rate in (
            ("baseline", baseline_sha, BASELINE_RATE),
            ("candidate", candidate_sha, candidate_rate),
        ):
            record_run(
                root,
                phase=phase,
                arm=arm,
                dataset=dataset,
                source_sha=sha,
                solve_rate=rate,
                generator=generator,
            )
        report = json.loads(aek(root, "compare", "--id", EXPERIMENT))["phases"][phase]
        print(
            f"   {phase:<13} delta {report['delta']:+.3f}, lower bound "
            f"{report['lower_confidence_bound']:+.3f}, "
            f"{'passed' if report['passed'] else 'did not pass'}"
        )
        if not report["passed"]:
            passed_all = False
            break

    if passed_all:
        record_run(
            root,
            phase="product-guardrail",
            arm="candidate",
            dataset="product-regression",
            source_sha=candidate_sha,
            solve_rate=1.0,
            generator=generator,
        )
    else:
        # A rejected candidate leaves no runtime code behind; its evidence stays.
        runtime.write_text('STRATEGY = "baseline"\n', encoding="utf-8")
    git(root, "add", ".")
    git(root, "commit", "-m", "Add measured evidence")

    print("7. Ask the gate for a verdict")
    decision = "benchmark-qualified" if passed_all else "rejected"
    reason = (
        "Every sealed gate passed."
        if passed_all
        else "The lower bound did not clear the minimum delta."
    )
    aek(
        root, "finalize", "--id", EXPERIMENT, "--decision", decision, "--reason", reason
    )
    git(root, "add", ".")
    git(root, "commit", "-m", "Record verdict")
    print(
        "   " + aek(root, "validate", "--git-provenance").strip().replace("\n", "\n   ")
    )
    print(f"\nVerdict: {decision}")
    return decision


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--true-gain",
        type=float,
        default=0.25,
        help="how much better the synthetic candidate really is (default 0.25)",
    )
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--keep", help="build the repository here and leave it")
    args = parser.parse_args(argv)
    if args.keep:
        root = Path(args.keep).resolve()
        if root.exists() and any(root.iterdir()):
            parser.error(f"--keep needs an empty or new directory: {root}")
        root.mkdir(parents=True, exist_ok=True)
        run(root, args.true_gain, args.seed)
        print(f"Repository left in {root}")
        return 0
    root = Path(tempfile.mkdtemp(prefix="aek-quickstart-"))
    try:
        run(root, args.true_gain, args.seed)
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
