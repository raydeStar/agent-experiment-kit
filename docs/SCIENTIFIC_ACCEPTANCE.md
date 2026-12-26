# Scientific acceptance contract

Agent Experiment Kit uses **operational acceptance**, not the claim that an
empirical hypothesis has been proven true. An acceptance means the committed
evidence supports one predeclared change under one predeclared decision rule.

The terminal decision states the claim's scope:

- `benchmark-qualified` supports a predeclared benchmark-uplift claim in one
  lane.
- `contract-verified` supports a deterministic contract-hardening claim and
  explicitly does not claim benchmark uplift.

## Unit of evidence

Every arm emits a hashed observations artifact. Each observation contains a
stable item ID, a fingerprint of the evaluated input, a finite numeric metric
value, and its product-guardrail result. The gate verifies the artifact bytes
and derives the run's sample size, mean, and guardrail result from those rows.

Baseline and candidate arms must contain the same item IDs and input
fingerprints. Development and exact-repeat phases must use the same dataset and
item-set fingerprints. Validation inputs may not overlap development inputs.

## Decision rule

The analyzer computes paired candidate-minus-baseline differences, reversing
the sign for lower-is-better metrics. It then calculates a deterministic,
one-sided bootstrap lower confidence bound using the predeclared sample count,
confidence level, bootstrap count, and seed.

Under the default `every-phase` rule, a phase passes only when:

1. its paired sample meets the predeclared minimum size;
2. both arms pass their row-derived guardrails; and
3. the lower confidence bound meets or exceeds the minimum delta.

Acceptance additionally requires an unchanged candidate source SHA across all
runs, exact reproduction, later disjoint validation, product guardrails, lane
identity, unexposed holdout answers, and immutable Git provenance.

## The holdout rule

The rule above asks development, its repeat and validation to prove the gain
separately. That is safe and, on a small panel, close to unpassable. A manifest
sealed with `--decision-rule holdout` (schema v3) divides the work differently:

| Phase | `every-phase` | `holdout` |
|---|---|---|
| Development | lower bound reaches the minimum delta | observed difference reaches it |
| Exact repeat | lower bound reaches it | observed difference reaches it, again |
| Validation, on unseen items | lower bound reaches it | lower bound reaches it |

Seen items show the gain. Unseen items prove it. The pairing, the guardrails, the
order of phases and one attempt per arm per phase are unchanged. The seal has to
hold more, as listed below.

Both rules make the same promise about new items, because both end with the
same test on them. What the holdout rule gives up is the extra protection of
passing that test three times. A useless candidate also gets further before it
fails, so it costs more runs.

The table comes from 1,500 simulated experiments per row through the gate
itself: 58 pass/fail items per phase, a baseline that solves about nine, 30 of
every 54 items never solvable, minimum delta 0.02.

| True gain | `every-phase` accepts | `holdout` accepts |
|---|---|---|
| None | 0.0% | 0.1% |
| 1.16 tasks, exactly the minimum delta | 0.1% | 0.6% |
| 4 tasks | 1.5% | 14% |
| 6 tasks | 9% | 36% |
| 8 tasks | 28% | 62% |
| 12 on development items, none on unseen ones | 1.7% | 1.8% |

The last row is why the phases are not pooled into one bound. A pooled version
was simulated first. It found honest gains more often, at 78% for six tasks, and
also accepted 43% of candidates that had only learned their development items.

Because one phase carries the whole proof, the rule asks more of the seal and of the
unseen items than the default rule does.

It cannot be sealed unless:

- both item sets are sealed too (`aek init --development-item-set` and
  `--validation-item-set`), so losing items cannot be left out afterwards and the run
  cannot be stopped while it is ahead;
- the confidence level is at least 0.9 and the minimum sample size at least 20.

Validation does not pass, whatever its bound says, when:

- an earlier run of any phase, a product check included, used the same item id or input.
  Give unseen items ids of their own;
- development had not shown the gain before the unseen items were run.

Such an experiment can still be closed as rejected, inconclusive or blocked.

The repository opts in, not the author. Add the rule to
`experiments/policy.json`; as with every policy change, a pull request is judged
by the policy of the branch it targets.

```json
{ "allowed_decision_rules": ["every-phase", "holdout"] }
```

## Trust boundary

The gate detects missing, mismatched, edited, or internally inconsistent
evidence. It does not attest that a hostile runner actually executed its stated
command. Use a controlled CI runner or add signed provenance when adversarial
evidence fabrication is in scope.

## Known limits of the rule

- **Small samples.** The percentile bootstrap is optimistic when a phase has
  few items. At a true gain exactly equal to the minimum delta, where a 95%
  bound should pass 5 times in 100, simulation gives about 6 to 8 at 20 to 30
  items and about 6 at 50. It can be far higher when a few items carry large
  losses. Requiring three phases compounds this down, but plan for at least 30
  paired items per phase, and more for skewed metrics. `aek init` warns below
  30.
- **What is resampled.** The bootstrap resamples items. Drift between runs, and
  items that are not independent of one another, such as many tasks from one
  repository, are outside the bound.
- **The item set is not sealed under the default rule.** The manifest seals the holdout's identity,
  not the list of items in either set. The gate checks that both arms cover the
  same items and that no input is counted twice. It cannot know that items were
  left out. Put item-set fingerprints in the sealed configuration snapshot when
  that matters.
- **The holdout rule leans on the holdout.** Validation is the only phase that
  proves anything, so a holdout that leaked into the design is no longer caught
  by two other bounds. Spend each holdout once. The gate cannot know that an item was
  seen before if it carries a new id and a changed input.
- **Holdout reuse.** Two experiments may name the same holdout. The gate does
  not track reuse across experiments; retiring a consumed holdout is a
  discipline, not a check.
- **Self-reported times.** Run and verdict timestamps are checked for order,
  not for truth. Commit order under `--git-provenance` is the stronger check.
- **One attempt per arm per phase.** The gate refuses a second run for the same
  arm and phase, and refuses run files that the manifest does not list. A phase
  that must be run again needs a new revision.
- **Cost.** The bootstrap is plain Python, at roughly 0.2 microseconds per
  resampled item. The default 10,000 resamples take about 0.2 seconds per phase
  at 100 items and about 17 seconds at 10,000 items, on every validation.
