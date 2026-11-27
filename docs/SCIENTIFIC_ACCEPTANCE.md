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

The v2 analyzer computes paired candidate-minus-baseline differences, reversing
the sign for lower-is-better metrics. It then calculates a deterministic,
one-sided bootstrap lower confidence bound using the predeclared sample count,
confidence level, bootstrap count, and seed.

A phase passes only when:

1. its paired sample meets the predeclared minimum size;
2. both arms pass their row-derived guardrails; and
3. the lower confidence bound meets or exceeds the minimum delta.

Acceptance additionally requires an unchanged candidate source SHA across all
runs, exact reproduction, later disjoint validation, product guardrails, lane
identity, unexposed holdout answers, and immutable Git provenance.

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
- **The item set is not sealed.** The manifest seals the holdout's identity,
  not the list of items in either set. The gate checks that both arms cover the
  same items and that no input is counted twice. It cannot know that items were
  left out. Put item-set fingerprints in the sealed configuration snapshot when
  that matters.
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
