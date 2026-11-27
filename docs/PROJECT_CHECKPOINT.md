# Project checkpoint

The gate judges one candidate at a time. The checkpoint asks what the gate
cannot: is this project still worth candidates at all?

Run it before the first experiment, then every two weeks or after every five
rejected or unsealed candidates, whichever comes first. Write the answers down
before looking at any new result, in a one-page `BELIEFS.md`
([template](../templates/beliefs.md)).

## 1. Ceiling

What could the best possible change score with this model and these limits?

- Run oracle controls early: hand the agent the right file, the right tool or
  the gold evidence and see what it then solves. They are diagnostic and never
  shipped, but they bound the lane before design starts.
- Count the items never solved by any version in any run.
- State the headroom in the metric's units: ceiling minus baseline.

If the headroom is smaller than the smallest gain `aek plan` says the test can
pass, work in this lane cannot be accepted here. Change the lever or the goal.

## 2. Where failures come from

Sort a sample of failed episodes by cause before choosing a mechanism: the
agent could not find the place, could not make the right change, ran out of
budget, or was blocked by the environment. A harness change can help the first,
third and fourth. It rarely helps the second, which belongs to the
model-capacity lane.

## 3. Hit rate

From the ledger ([template](../templates/ledger.csv)): how many candidates were
tested, and how many cleared the gate?

- No acceptance in the first five to ten candidates is information about the
  class of idea, not only about each idea. Lower the predicted probability for
  the next idea of that class.
- Compare predictions with results. If ideas given an even chance are accepted
  one time in twenty, the next plan should say so.

## 4. Stop-or-switch condition

Write one dated, numeric condition under which work stops or the goal changes.
For example:

> By 20 October: if no candidate has been accepted and the headroom is under
> the smallest gain our tests can pass, stop candidate work and write up.

Write it before the results arrive. When it is met, stop and report. Going on
past it is a new decision by the owner, recorded with its own condition.

## The ledger

One row per candidate version, including versions never sealed. The prediction
columns are filled before the test and never edited afterwards.

| Column | Meaning |
|---|---|
| `predicted_gain`, `probability` | The gain expected and the chance it is real |
| `smallest_passable_gain` | From `aek plan`, at the planned sample size |
| `behaviour_check` | Observed rate, or `skipped: config-only` |
| `result` | Measured paired delta and its lower bound |
| `outcome` | The sealed verdict, or `not delivered` / `not sealed` / `shelved` |
| `reopen_if` | The evidence that would justify another version |

Separate the idea from the version. An idea is dropped only after a version
that demonstrably changed behaviour showed no effect in a test that could have
passed the predicted gain.

When a lesson changes how experiments are run, change this kit and say what
taught it. A rule kept in one project's notes is lost to the next project.
