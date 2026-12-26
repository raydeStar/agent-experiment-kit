# Planning: can this test see the gain?

The gate accepts a candidate only when the lower confidence bound of its paired
difference clears the predeclared minimum delta. That rule guards against false
wins. It does not say, before the run, whether the planned sample could ever
clear the bound. An experiment that cannot pass is sealed, run and rejected,
and the rejection teaches nothing about the idea.

## First ask what would change the next action

Check the current decision and existing evidence. Try an archived replay or
a [bounded probe](../templates/exploration-plan.md) before a score comparison.
For a count requirement in an exploratory panel, declare an early stop if
successes so far plus remaining eligible attempts falls below the minimum.

```
aek screen --total 5 --required 4 --completed 2 --successes 0 --json
```

Use `status` in the JSON. A valid calculation always exits 0.

| Status | Meaning |
|---|---|
| `unreachable` | Even winning every remaining attempt falls short. Stop optional work for this question if allowed. |
| `reachable` | Both outcomes are possible. Continue only within budget. Equality between maximum and target is still reachable. |
| `met` | The count is already satisfied. All other conditions remain in force. |

Keep required controls and full data commitments. Count eligible completed
attempts only, record infrastructure failures separately and label unrun
items. Never infer uplift, discard a sealed item or unlock a holdout from a
count. The command only does arithmetic. It never reads or writes evidence.

For a score claim, measure the instrument and plan before `aek init`.

## 1. Measure the instrument

The instrument is everything that turns a version into a score: model, runtime,
evaluator, limits and item set. Run the unchanged baseline against itself and
see how much the score moves.

1. Use at least two unchanged runs, preferably five, under the exact
   conditions candidate runs will use. Write each run's per-item values in the
   observations schema, with the same item IDs and input fingerprints.
2. Compare them:

   ```
   aek noise --observations instrument/run-1.json instrument/run-2.json instrument/run-3.json
   ```

   The report gives each run's mean, how many items changed value between
   identical runs, their disagreement rate and paired spread. For pass/fail
   outcomes use `flip_rate` with an expected gain. The `binary_values` flag
   means only that all observed values are zero or one. Confirm the metric.
3. Keep the files and the `--json` report together, for example under
   `instrument/<date>/`. The observations format needs an `experiment_id`;
   use one such as `exp-instrument-20270105`. They are diagnostic records. They are not
   acceptance evidence and the gate does not read them.

Reuse matching diagnostics and fill only missing runs. Measure again when
the model, runtime, evaluator, limits, environment or item set changes.
An archived control is never a fresh baseline for a sealed phase.

A deterministic instrument (temperature 0, fixed seed, exact-match scoring) may
agree with itself on every item. `aek noise` then reports no disagreement. The
uncertainty lies in which items the slice contains, and the gate's bootstrap
already accounts for that; plan with the spread of a real paired difference
from an earlier experiment, or with `--flip-rate`.

### Items that never move

`aek noise` counts items that failed every run and lists them in `--json`. They
cost runs in both arms and hide small gains. In the
[case study](CASE_STUDY_NOISY_INSTRUMENT.md) they were 30 of 54.

Leaving them out is allowed before the seal and easy to get wrong:

- **Choose from baseline runs only.** Selecting on a candidate's results
  selects its luck.
- **Have enough runs.** An item that failed five times in five could still be
  solved 45% of the time. After 20 runs the ceiling is about 14%.
- **Keep a few in.** A candidate may unlock what the baseline never solved, and
  that is often the best thing it can do.
- **Say so in the claim.** The gain is then a gain on items the baseline
  sometimes solves. Seal the item sets with `--development-item-set` and
  `--validation-item-set`.

Choose the holdout the same way, from pass/fail history alone. Reading its
traces to decide consumes it.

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

### When no affordable test can prove it

You still have to decide what to carry forward. That takes far less evidence than a
proof, because a wrong choice between two nearly equal versions costs little.

```
aek choose --baseline old --scores old 0.36 0.38 0.37 0.35 0.39 --scores new 0.395 --scores other 0.39 0.38 0.40 0.39
```

```
version  runs     mean     lead  lead - 1 standard error
other       4     0.39    +0.02  +0.0112
new         1    0.395   +0.025  +0.0107
old         5     0.37     (baseline)
One version varies by 0.0131 (sd) from run to run. If all versions were equal, scores this far apart would come up 12% of the time.
Carry forward other. Expect less than its measured +0.02: the best of several is partly luck. Proving +0.0112 takes about 17 new runs of each.
This is a choice for the next step. It is not evidence of a gain.
```

`new` has the highest average, from one run. `other` is a little lower over four, and
wins. Give it every run, the bad ones too. It keeps the baseline unless a version leads by
more than one standard error. Two equal versions still swap about one time in six.
Demand two standard errors when going back would be costly.
[How well this works](METHODS.md#choosing-simulated) was simulated. The result never
passes a phase and never supports a claim.

## 2. Plan the test

For a fixed paired SD at the forecast effect, try this example.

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
At this size, budget 116 item evaluations for development and 348 total through validation, excluding calibration and product checks.
Fixed spread. For pass/fail baseline repeats, use --flip-rate with --expected-gain.
Power assumes the stated effect and independent phases. It does not estimate whether the effect is real.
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

### The holdout rule

```
aek plan --decision-rule holdout --minimum-delta 0.02 --items 58 --flip-rate 0.137 --expected-gain 0.1034
```

Same items, same total runs. For a gain of six tasks in 58, the forecast of
passing all three phases goes from 6% under `every-phase` to 33%. The
[rule and its limits](SCIENTIFIC_ACCEPTANCE.md#the-holdout-rule) are in the
acceptance contract.

Only unseen items prove the gain here, so that is where extra runs pay. Give the
holdout more items with `--validation-items`. When there are no more, a fixed
number of attempts per item also helps: record each item's **mean** over the
attempts, for both arms, and seal the number of attempts in the configuration.
Any-of-k is not a mean and is never the sealed metric. Measure the spread again
on those means and plan with `--difference-sd`.

### Pass/fail outcomes

```
aek plan --minimum-delta 0.04 --items 100 --flip-rate 0.01 --expected-gain 0.10
```

Here identical versions disagree on 1% of items. Their paired SD is 0.10.
But a true gain of ten percentage points requires at least 10% of outcomes
to differ, giving an SD of at least 0.30. Substituting the baseline SD would
predict nearly certain passage. The flip model estimates about **22%** power
across all three phases. It needs 266 paired items per phase for 80% power.

The model assumes the effect lands independently of baseline disagreements.
For disagreement rate f and gain g, variance is
`f + abs(g) * (1 - f) - g²`. The planner recomputes spread at each gain,
including zero for false alarms. A steady baseline (`--flip-rate 0`) needs
a nonzero expected gain. The model cannot infer how many failures are fixable.
Use a credible estimate of headroom. For nonbinary metrics use
`--difference-sd` with a representative paired spread.

The budget counts both arms for each item. Multiply by measured cost per
evaluation. Include setup, control and guardrail work separately.

## 3. Check the behavior before the outcome

A candidate that changes what the agent is asked to do must first show that the
agent does it. Before any outcome run:

1. Name what in the trace shows the new behavior, and the rate that counts as
   delivered, for example four episodes of five.
2. Plan three to five eligible episodes on the target model. A scripted
   stand-in checks the plumbing. Honor predeclared exploratory count stops.
3. Below the rate, do not seal. Record the version in the ledger as not
   delivered. The idea is still open; this delivery of it is not.

A configuration-only change with nothing to observe skips this check and says
so in its plan.

## 4. Calibrate a proxy before it judges

When the scorer that matters is scarce, slow or hidden, candidates are often
screened on a cheaper proxy: a smaller model, fewer items or shorter episodes.
`aek noise` measures the proxy against itself. It cannot say whether the proxy
agrees with the scorer that matters. Check that before the proxy judges
anything.

1. **Reproduce known answers.** Take one change the target scorer has measured
   as a clear gain and one it measured as no change. Run each as baseline and
   candidate on the proxy. Keep a table with one row per change: the proxy's
   effect next to the target's. Define tolerances before comparing. Without
   agreement on both, use the proxy for behavior diagnostics only. Do not
   rank or eliminate candidates on its scores. An imprecise result near
   zero does not establish a known null.
2. **Match what the target rewards.** A proxy shortened for throughput misses
   changes that need time to act, such as learning from failures, recovery or
   long plans. Calibrate at the target's length first. A shortened proxy is a
   separate instrument and needs its own calibration.
3. **Repeat the calibration.** One calibration pair can swing as much as the
   effect being calibrated. Budget repeated pairs up front, reuse compatible
   diagnostics and plan from the measured spread. Stop at the cap.
4. **Compare spreads on the same footing.** Items that sit at the target's
   ceiling in every run make its total look steadier than the items that can
   move. Compare the proxy's spread with the target's over comparable items
   only.
5. **Bound each item's value in the metric.** A per-item ratio, such as a
   score divided by the baseline's, lets a few near-floor items swing the mean.
   If the target caps each contribution, define that bound in the proxy
   before testing. Report raw scores too. Never fit a bound to agreement
   or change a sealed metric. Dropping low-scoring items can increase noise.
6. **Size candidates against what both instruments can see.** If five runs
   can only see a gain of about a quarter, a candidate expected to add a few
   percent cannot pass on either. Bundle candidates that address different
   failures, look for a bigger lever, or plan more runs.

The [proxy case study](CASE_STUDY_PROXY_CALIBRATION.md) has the numbers behind
each step.

## What the arithmetic assumes

- The lower bound is approximated as the mean minus a normal multiple of its
  standard error. The test suite checks this against the gate's own bootstrap;
  the two agree within a few points once a phase has a few dozen items.
- The three gated phases are treated as independent. Development and
  exact-repeat share items, so actual joint power can differ.
- Real changes can affect spread in either direction. Check the forecast
  against available paired data, especially for skewed outcomes.
- A plan is a forecast. The sealed rule and the committed evidence decide.
