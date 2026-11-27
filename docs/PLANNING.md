# Planning: can this test see the gain?

The gate accepts a candidate only when the lower confidence bound of its paired
difference clears the predeclared minimum delta. That rule guards against false
wins. It does not say, before the run, whether the planned sample could ever
clear the bound. An experiment that cannot pass is sealed, run and rejected,
and the rejection teaches nothing about the idea.

Two steps come before `aek init`: measure the instrument, then plan the test.

## 1. Measure the instrument

The instrument is everything that turns a version into a score: model, runtime,
evaluator, limits and item set. Run the unchanged baseline against itself and
see how much the score moves.

1. Run the baseline at least twice, and preferably five times, under the exact
   conditions candidate runs will use. Write each run's per-item values in the
   observations schema, with the same item IDs and input fingerprints.
2. Compare them:

   ```
   aek noise --observations instrument/run-1.json instrument/run-2.json instrument/run-3.json
   ```

   The report gives each run's mean, how many items changed value between
   identical runs, and the standard deviation of the per-item paired
   difference. That last number is what `aek plan` needs.
3. Keep the files and the `--json` report together, for example under
   `instrument/<date>/`. The observations format needs an `experiment_id`;
   use one such as `exp-instrument-20270105`. They are diagnostic records. They are not
   acceptance evidence and the gate does not read them.

Measure again whenever the model, runtime, evaluator, limits or item set
change. A measurement of the old instrument says nothing about the new one.

A deterministic instrument (temperature 0, fixed seed, exact-match scoring) may
agree with itself on every item. `aek noise` then reports no disagreement. The
uncertainty lies in which items the slice contains, and the gate's bootstrap
already accounts for that; plan with the spread of a real paired difference
from an earlier experiment, or with `--flip-rate`.

### When only totals are visible

Some targets return one number per run and no per-item detail, for example a
hosted scorer. Give the totals of repeated runs of one version:

```
aek noise --scores 10 10 8 9 9 8 9 8 10 --gain 1
```

```
9 runs of one version: mean 9.00, lowest 8, highest 10.
Run-to-run spread (sd): 0.87. With this few runs the true spread is plausibly 0.62 to 1.48.
Two runs of the same version differ by less than 0.8 half the time, and by less than 2.4 nineteen times in twenty.
Where only totals are visible, catching a true gain of 1 takes 10 run(s) of each version (80 times in 100, false alarms 5 in 100), or 28 if the true spread is at the top of its range.
```

If the target allows one run a day, that last line is a schedule.

## 2. Plan the test

Give the rule you intend to seal, the sample size, the measured spread, and the
gain you predict:

```
aek plan --minimum-delta 0.02 --items 58 --difference-sd 0.37 --expected-gain 0.05
```

```
Rule: lower 95% bound of the paired difference >= 0.02, on 58 items (difference sd 0.370).
One phase passes 80 times in 100 only if the true gain is at least 0.141.
All 3 gated phases pass 80 times in 100 only if the true gain is at least 0.171.
With no true gain, one phase passes 1.99% of the time.
Expected gain 0.05: one phase passes 15.2% of the time, all 3 about 0.4%.
To pass 80 times in 100 at that gain, plan 941 items for one phase, or 1470 for all 3.
These figures are the best case. The spread between identical runs is a floor: a candidate that helps some items and hurts others spreads wider.
```

Read it as a decision:

- **The predicted gain passes less than about half the time.** Do not seal this
  experiment. Enlarge the item set, look for a larger effect, or shelve the idea
  with the condition that would reopen it.
- **The predicted gain is at or below the minimum delta.** No sample size
  passes reliably. Either the minimum delta is set above what matters, or the
  idea is too small to be worth an acceptance.
- **The items needed exceed what exists or what you can afford.** That is a
  finding about the project. Take it to the
  [project checkpoint](PROJECT_CHECKPOINT.md).

Set `--minimum-sample-size` from this plan when you run `aek init`. After
sealing, `aek plan --id <experiment>` reads the sealed minimum delta,
confidence level and sample size back from the manifest.

`--difference-sd` comes from `aek noise --observations`. For a pass/fail metric
without that measurement, `--flip-rate` is the share of items on which two runs
of the same version disagree. The planner adds the items a real gain would
change, so a perfectly steady instrument (`--flip-rate 0`) can still be planned
for once you give an expected gain.

## 3. Check the behavior before the outcome

A candidate that changes what the agent is asked to do must first show that the
agent does it. Before any outcome run:

1. Name what in the trace shows the new behavior, and the rate that counts as
   delivered, for example four episodes of five.
2. Run three to five episodes on the target model. A scripted stand-in tests
   the plumbing, not the behavior.
3. Below the rate, do not seal. Record the version in the ledger as not
   delivered. The idea is still open; this delivery of it is not.

A configuration-only change with nothing to observe skips this check and says
so in its plan.

## What the arithmetic assumes

- The lower bound is approximated as the mean minus a normal multiple of its
  standard error. The test suite checks this against the gate's own bootstrap;
  the two agree within a few points once a phase has a few dozen items.
- The three gated phases are treated as independent. Development and
  exact-repeat share items, so the true chance of passing all three is somewhat
  higher than reported.
- The spread between identical runs is a floor for the spread under a real
  gain. A candidate that fixes some items and breaks others spreads wider, and
  needs more items than the plan says. Treat the plan as the best case.
- A plan is a forecast. The sealed rule and the committed evidence decide.
