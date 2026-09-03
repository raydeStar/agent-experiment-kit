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
3. the lower confidence bound meets or exceeds the minimum practical effect.

Acceptance additionally requires an unchanged candidate source SHA across all
runs, exact reproduction, later disjoint validation, product guardrails, lane
identity, unexposed holdout answers, and immutable Git provenance.

## Trust boundary

The gate detects missing, mismatched, edited, or internally inconsistent
evidence. It does not attest that a hostile runner actually executed its stated
command. Use a controlled CI runner or add signed provenance when adversarial
evidence fabrication is in scope.
