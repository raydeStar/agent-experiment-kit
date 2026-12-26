# Glossary

**Acceptance.** A verdict of `benchmark-qualified` or `contract-verified`. It
means the committed evidence supports one predeclared claim under one
predeclared rule. Older text may say "promotion"; it is the same thing.

**Arm.** One side of a comparison: `baseline` or `candidate`.

**Baseline.** The unchanged system the candidate is compared with, identified
by a commit.

**Behavior check.** A few episodes run before any outcome test to confirm the
agent actually does what the candidate asks of it.

**Candidate.** The one change under test, identified by a commit.

**Claim scope.** What an acceptance would claim: `benchmark-uplift` (the score
improved) or `contract-hardening` (a deterministic contract now holds).

**Configuration fingerprint.** A hash of the configuration snapshot: model,
prompts, tools, settings and anything else that shapes agent behavior. Every
run must carry the sealed one.

**Decision rule.** Which phases must prove the gain. `every-phase`, the default,
holds development, its repeat and validation each to the lower confidence bound.
`holdout` asks the first two to show the gain and unseen items to prove it. The
rule is sealed, and the repository's policy says which are allowed.

**Development slice.** The item set used for the development and exact-repeat
phases. It may be public or already seen.

**Evidence.** The run files and artifacts committed for an experiment.

**Exact repeat.** A second paired run on the same items at the same candidate
commit. It shows the development result was not a lucky draw.

**Gate.** The check that decides whether evidence supports a verdict. The word
is also used for the CI job that runs it. A "gated phase" is one of the three
paired phases a candidate must pass.

**Guardrail.** A boundary the candidate must not cross, recorded per item as
`guardrails_passed`. Guardrails say what the change must not do; the metric
says what it must achieve.

**Holdout.** An item set kept unseen until the validation phase and used once.
If anything seen in it influences the implementation, whether a failure, a
success or a trace, it is consumed and must be retired.

**Instrument.** Everything that turns a version into a score: model, runtime,
evaluator, limits and item set.

**Item.** One unit of evaluation, such as a task or a question. Each item has
an id and a fingerprint of its exact input.

**Lane.** The kind of thing a claim is about: `model-capacity`,
`harness-capability` or `product-quality`. An experiment declares one, and its
verdict cannot claim another.

**Lower confidence bound.** A cautious estimate of the true improvement: the
value the paired difference is unlikely to fall below. The kit computes it by
bootstrap resampling of the per-item differences.

**Manifest.** The file that declares an experiment: hypothesis, mechanism,
baseline, configuration, metric, thresholds and holdout. It is sealed with a
digest before any result exists.

**Minimum delta.** The smallest improvement worth accepting, in the metric's
units. The lower confidence bound must reach it. Some text calls this the
minimum practical effect.

**Minimum sample size.** The number of paired items each gated phase must have.

**Noise.** How much a score moves between runs of the same version.

**Observation.** One item's result in one run: its value and whether its
guardrails passed.

**Paired difference.** For each item, the candidate's value minus the
baseline's. The decision rule works on these differences.

**Phase.** A stage of evidence: `development`, `exact-repeat`, `validation` or
`product-guardrail`. The first three are gated by the decision rule; the fourth
is pass or fail.

**Probe.** A reversible diagnostic on public or already-consumed inputs.
It informs the next decision. A fixed count can be checked with `aek screen`.

**Proxy.** A cheaper scorer used to screen candidates in place of the one that
matters: a smaller model, fewer items or shorter episodes. It needs its own
calibration against known answers; see `PLANNING.md`, step 4.

**Protected runtime path.** A path that may not change in a pull request
without an accepted experiment covering it, as listed in
`experiments/policy.json`.

**Run file.** The record of one arm in one phase: what was measured, at which
commit, on which items, with which artifacts.

**Seal.** To fix a manifest's declaration with a digest. Changing a sealed
declaration fails validation.

**Verdict.** The recorded decision: `benchmark-qualified`, `contract-verified`,
`rejected`, `inconclusive` or `blocked`.

**ECC.** [affaan-m/ECC](https://github.com/affaan-m/ECC), an open-source,
MIT-licensed collection of skills, agents and hooks for coding-agent
harnesses. The kit is designed to be installed beside it.
