# Project checkpoint

The gate judges one candidate at a time. The checkpoint asks what the gate
cannot: is this project still worth candidates at all?

Run it before the first score comparison, then every two weeks or after five
rejected or unsealed candidates, whichever comes first. Write the answers down
before looking at any new result, in a one-page `BELIEFS.md`
([template](../templates/beliefs.md)).

Use one current brief. Refresh it when the decision changes or a checkpoint
is due. Keep superseded instructions in history. A cheap behavior probe
can use a single line in the existing log.

## 1. Ceiling

First bound the contribution of the proposed change. If it can help only
one of six equally weighted items capped at one unit each, and nothing
else moves, the maximum gain is 1/6. A 0.23 target would require broader
reach. Seeing gains on just one item so far is weaker than proving that cap.

What could the best possible change score with this model and these limits?

- Run oracle controls early: hand the agent the right file, the right tool or
  the gold evidence and see what it then solves. They are diagnostic and never
  shipped, but they bound the lane before design starts.
- Count the items never solved by any version in any run.
- State the headroom in the metric's units: ceiling minus baseline.

If the headroom is smaller than the gain `aek plan` can reliably detect,
consider a larger panel or a different mechanism before spending.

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
- Split the count by `source`. It is the only record of whether a way of
  finding ideas has paid for itself here. A handful of rows per source shows a
  direction, not a rate.

## 4. Stop-or-switch condition

Write one dated, numeric condition under which work stops or the goal changes.
For example:

> By 20 October: if no candidate has been accepted and the headroom is under
> the smallest gain our tests can pass, stop candidate work and write up.

Write it before the results arrive. When it is met, stop and report. Going on
past it is a new decision by the owner, recorded with its own condition.

## When variants solve different items

Exploration often shows one variant solving items another missed, or several
variants together covering more than the best one alone. Identical runs do the
same. In the [case study](CASE_STUDY_NOISY_INSTRUMENT.md), 12 of 23 tasks
changed outcome across five runs of one unchanged version.

Before reading a difference in which items were solved as a property of the
variants, compare it with the same number of runs of the unchanged baseline:

1. Take as many baseline runs as there are variants being compared. The runs
   from the instrument measurement will do. Count the items solved in at least
   one of them.
2. Count the items solved by at least one of the variants.
3. Only the excess of the second count over the first suggests the variants
   differ in kind. With fewer baseline runs than variants the budgets are not
   equal and the comparison says nothing.

The same holds for one item. "Only variant B solved it" becomes an observation
about B when B solves it again and repeated baseline runs do not.

Coverage across runs is a diagnostic. It can suggest a hypothesis worth
sealing. It is never the sealed metric, and an agent that gets one attempt has
not earned it.

## The ledger

One row per candidate version, including versions never sealed. The prediction
columns and `source` are filled before the test and never edited afterwards.

| Column | Meaning |
|---|---|
| `predicted_gain`, `probability` | The gain expected and the chance it is real |
| `smallest_passable_gain` | From `aek plan`, at the planned sample size |
| `behavior_check` | Observed rate, or `skipped: config-only` |
| `result` | Measured paired delta and its lower bound |
| `outcome` | The sealed verdict, or `not delivered` / `not sealed` / `shelved` |
| `reopen_if` | The evidence that would justify another version |
| `source` | Where the idea came from: `failures`, `successes`, `variant-comparison`, `oracle`, `outside` (a paper or another project) or `intuition` |
| `cost`, `evidence` | Actual spend with units, and a link to the result |
| `decision_minutes`, `model_calls`, `gpu_minutes` | Elapsed time to an actionable answer and resources used |
| `revises` | ID of a prior decision that later evidence reversed |

Append the new columns to an existing ledger if useful. Leave unknown
amounts blank and reserve zero for measured zero. A behavior-only probe can
leave the score columns empty. Compare median time and total spend per
decision within each type of question. Check reversals alongside speed.
Keep follow-up evidence in a linked row.

Separate the idea from the version. An idea is dropped only after a version
that demonstrably changed behavior showed no effect in a test that could have
passed the predicted gain.

When a lesson changes how experiments are run, change this kit and say what
taught it. A rule kept in one project's notes is lost to the next project.
