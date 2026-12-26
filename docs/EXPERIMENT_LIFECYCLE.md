# Experiment lifecycle

One experiment tests one candidate against one baseline. This page follows it
from the first measurement to the verdict: the command for each step, the files
it writes, and the rules the gate applies. The
[quickstart](../examples/quickstart/README.md) runs the same steps on synthetic
data, and `--keep` leaves the result on disk to read beside this page.

Terms are defined in the [glossary](GLOSSARY.md).

For an exploratory question, start with the
[exploration plan](../templates/exploration-plan.md). The procedure below
applies to qualification. Never use an early count stop inside a sealed phase.

## The files

```
experiments/
  .gitattributes            written by `aek init`; stops line-ending conversion
  policy.json               optional; protected paths and allowed lanes
  <experiment-id>/
    manifest.json           the sealed plan, plus the list of runs and the verdict
    raw/<run-id>.json       per-item observations for one run
    runs/<run-id>.json      one run file per arm and phase
    verdict.json            written by `aek finalize`
```

Evidence is hashed byte for byte. `experiments/.gitattributes` marks it as
binary so git never converts its line endings; without it, a clone on Windows
can fail the hash check. Keep that file.

## Step 1. Measure the noise

Use at least two matching unchanged baseline runs, preferably five.
Reuse prior diagnostics where applicable. See
[planning](PLANNING.md).

```
aek noise --observations instrument/run-1.json instrument/run-2.json instrument/run-3.json
```

The files use the observations format below. They are diagnostic and are not
part of any experiment, but the format needs an `experiment_id`; use one such
as `exp-instrument-20270105`.

## Step 2. Plan the test

```
aek plan --minimum-delta 0.05 --items 200 --flip-rate 0.5 --expected-gain 0.25
```

Take the sample size from the plan. If the predicted gain passes less than
about half the time, stop here.

## Step 3. Seal the plan

Describe everything that shapes the agent's behavior in a configuration file.
Start from [`templates/configuration.example.json`](../templates/configuration.example.json)
and replace every `replace-with-...` value; `aek init` refuses a file that
still has one.

```
aek --repository-root . init \
  --id exp-verifier-v1 \
  --claim-scope benchmark-uplift \
  --lane harness-capability \
  --hypothesis "A bounded read-back verifier improves strict completion by 0.25." \
  --mechanism bounded-read-back \
  --baseline-sha <full 40-character commit SHA of the baseline> \
  --branch experiment/verifier-v1 \
  --runtime-path src/runtime/verifier.py \
  --configuration-file experiment-configuration.json \
  --development-slice public-dev-v1 \
  --metric strict-completion \
  --minimum-delta 0.05 \
  --minimum-sample-size 200 \
  --control unchanged-harness \
  --holdout-id opaque-cert-v1 \
  --holdout-fingerprint <SHA-256 identifying the holdout, without its answers> \
  --rollback "Remove the verifier path and restore the baseline route."
```

On a small panel, consider `--decision-rule holdout`. It lets development and its
repeat show the gain and leaves the proof to unseen items. The repository's
policy must allow it, and both item sets must be sealed with
`--development-item-set` and `--validation-item-set`. See
[the holdout rule](SCIENTIFIC_ACCEPTANCE.md#the-holdout-rule).

In PowerShell, end each line with a backtick instead of a backslash.
`aek init --help` describes every option.

The command writes `experiments/exp-verifier-v1/manifest.json` with a digest of
the whole declaration. It refuses a manifest that `validate` would reject, and
in a git repository it checks that the baseline commit exists.

**Commit the manifest now, by itself, before producing any result.** Any later
change to the hypothesis, mechanism, configuration, metric, thresholds or
holdout breaks the digest. A changed plan is a new experiment or a new
revision, sealed again.

## Step 4. Build the candidate

Change only the declared runtime paths, on top of the commit that holds the
manifest, and commit. Note the candidate's commit SHA: every candidate run in
this experiment must be measured at that one commit.

## Step 5. Run and record, one phase at a time

For each run, your own runner writes an observations file under the
experiment's `raw/` folder:

```json
{
  "schema_version": "1.0",
  "experiment_id": "exp-verifier-v1",
  "run_id": "development-baseline",
  "metric_name": "strict-completion",
  "observations": [
    {
      "item_id": "task-001",
      "input_fingerprint": "<SHA-256 of the exact input the agent received>",
      "value": 1,
      "guardrails_passed": true
    }
  ]
}
```

One row per item. `value` is the metric for that item, for example 1 for
solved and 0 for not. `guardrails_passed` is false when the run broke a
boundary on that item, whatever its score.

Then `aek record` writes the run file and lists it in the manifest:

```
aek --repository-root . record --id exp-verifier-v1 \
  --phase development --arm baseline \
  --observations experiments/exp-verifier-v1/raw/development-baseline.json \
  --runner-name my-runner --runner-version 1.4.0 \
  --runner-command "my-runner --suite public-dev-v1"

aek --repository-root . record --id exp-verifier-v1 \
  --phase development --arm candidate \
  --observations experiments/exp-verifier-v1/raw/development-candidate.json \
  --source-sha <candidate commit SHA> \
  --runner-name my-runner --runner-version 1.4.0 \
  --runner-command "my-runner --suite public-dev-v1"
```

`aek record` computes the sample size, the mean, the guardrail state, the
artifact hash and the item-set fingerprint from the rows, so nothing is typed
by hand. The baseline arm defaults to the sealed baseline commit. Validation
runs default to the sealed holdout's identity. Run files are immutable: a
correction is a new run with a new id.

After each phase, look at the result before going on:

```
aek --repository-root . compare --id exp-verifier-v1 --require-pass development
```

Advance only if that command exits 0. After the repeat, require
`--require-pass exact-repeat` before spending the holdout. After validation
require `--require-pass validation`. A missing, incomplete or failed phase
through the requested one returns 1, preserving the JSON report for valid
evidence. Plain `compare` returning 0 means only that the report is valid.
Also check holdout availability, the budget and the registered order.
No comparison replaces the product check or the final verdict.

Run the phases in this order.

| Phase | Arms | Items | Passes when |
|---|---|---|---|
| `development` | baseline and candidate | the development slice | the lower bound reaches the minimum delta |
| `exact-repeat` | baseline and candidate | the same items again, same candidate commit | the same rule, again |
| `validation` | baseline and candidate | the holdout, disjoint from development | the same rule, on unseen items |
| `product-guardrail` | candidate | your regression suite | every guardrail passes |

The first three are the gated phases: each is judged by the confidence bound.
Under the holdout rule the first two are judged on the observed difference
instead, and `aek compare` reports which was used as `judged_on`.
The fourth is pass or fail. Stop at the first phase that does not pass. In
particular, do not run validation unless the exact repeat passed: the gate
treats that as misuse of the holdout.

**Commit the evidence after the candidate commit**, not in the same commit as
the code it measures.

## Step 6. Decide

```
aek --repository-root . finalize --id exp-verifier-v1 \
  --decision benchmark-qualified --reason "All sealed gates passed."
```

`finalize` validates the proposed verdict before writing it and refuses one
the evidence does not support.

| Verdict | Meaning | What the gate requires |
|---|---|---|
| `benchmark-qualified` | The benchmark improved | Claim scope `benchmark-uplift`; all three gated phases pass; product guardrail passes; holdout unconsumed |
| `contract-verified` | A deterministic contract now holds | Claim scope `contract-hardening`; the same phases. It never counts as a benchmark gain |
| `rejected` | The candidate did not earn acceptance | Every declared runtime path restored to the baseline; evidence kept |
| `inconclusive` | The test could not support a decision either way | Evidence kept |
| `blocked` | The experiment could not be run or completed | Evidence kept |

For a rejection, restore the declared runtime paths to the baseline and commit
before validating.

Commit the verdict, then check everything, including the order of commits:

```
aek --repository-root . validate --id exp-verifier-v1 --git-provenance
```

## The commit order

With `--git-provenance` the gate reads git history. It expects:

1. the baseline commit;
2. the manifest, committed before any run file or artifact;
3. the candidate commit, a descendant of both;
4. the evidence, committed after the code it measured;
5. the verdict.

The candidate commit must still be reachable from `HEAD`, and for an accepted
experiment the declared runtime paths must not have changed since it.

## What the gate checks along the way

- Every run names this experiment, the sealed digest and the frozen
  configuration fingerprint.
- Baseline runs were measured at the sealed baseline commit; every candidate
  run at one and the same commit.
- Every run started after the seal. Timestamps are self-reported; the commit
  order is what `--git-provenance` verifies.
- There is one run per arm per phase. A second one is an error, not an average.
- Every file in `runs/` is listed in the manifest. An unlisted run file is a
  hidden attempt and fails validation.
- No input is counted twice under different item ids.
- The product guardrail run is a candidate run.
- The verdict is dated after the seal and after the evidence it judges.
- Baseline and candidate cover the same items with the same input
  fingerprints.
- The exact repeat uses the development item set and starts after development
  ends. Validation starts after the repeat ends.
- Validation uses the sealed holdout and shares no input with development.
- Reported sample size, value and guardrail state match the rows.
- No artifact path leaves the experiment directory, and no file changed after
  its first commit.

## The item-set fingerprint

A run file carries a fingerprint of its item set so that two runs can be shown
to cover the same items. It is the SHA-256 of the canonical JSON of the list of
`{item_id, input_fingerprint}` pairs, sorted by `item_id`. `aek record`
computes it; the definition is here for anyone writing run files another way.

## Practical notes

- `--repository-root` goes before the command: `aek --repository-root . validate`.
- `python -m agent_experiment_kit` is the same as `aek`.
- Exit codes: 0 for success, 1 for invalid evidence or an unmet required phase, 2 for a usage
  error or input the kit cannot read.
- `--git-provenance` needs full history. In CI, check out with `fetch-depth: 0`.
- If a run breaks for reasons unrelated to the candidate, do not replace it.
  Finalize the experiment as `blocked` and seal a new revision.
