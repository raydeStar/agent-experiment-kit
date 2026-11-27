# Using the kit with ECC

[ECC](https://github.com/affaan-m/ECC) is a broad harness layer: skills,
agents, hooks and rules for day-to-day agent work across Claude Code, Codex and
other harnesses. This kit is narrow: it decides whether a measured improvement
is real. They are meant to be installed together. ECC does the surrounding
work; the kit keeps the acceptance decision.

This page was written against ECC at commit `4adeee6` (November 2026). ECC
moves quickly, so check the skill names below against your installed version.

## Who does what

| Stage | Use | Notes |
|---|---|---|
| Designing an autonomous loop | ECC `loop-design-check` | Its boundaries become this kit's guardrails. |
| Defining evals and graders | ECC `eval-harness` | Prefer deterministic graders. One observation per item per run. |
| Searching for a better variant | ECC `benchmark-optimization-loop` | Exploration only. Hand over one candidate. |
| Measuring noise, planning the test | `aek noise`, `aek plan` | ECC has no equivalent. |
| Sealing, pairing, bounding, repeating, holdout | `aek init`, `compare`, `finalize`, `validate` | The kit's contract, unchanged. |
| Build, lint, tests on the candidate | ECC `verification-loop` | Runs inside the product-guardrail ring. |
| Independent review of the evidence | `experiment-judge` agent | Read-only; never the builder. |
| Capturing lessons afterwards | ECC `continuous-learning-v2`, the ledger | Frozen while an experiment runs. |

## Fundamentals that stay

ECC's evaluation guidance does not include these, and nothing in it replaces
them:

- A sealed, digested preregistration committed before any result.
- Baseline and candidate paired per item on identical input fingerprints.
- A lower confidence bound that must clear a predeclared minimum effect at a
  predeclared minimum sample size.
- An exact repeat on the same items at the same commit.
- A disjoint holdout touched once, after the repeat.
- Claims scoped to one lane.
- Rejected code removed while its evidence is kept.
- Metrics derived from hashed per-item rows, enforced in CI.

## Where the kit is stricter

ECC covers far more ground than evaluation, and its guidance is written for
day-to-day work. Where acceptance is at stake, follow the kit.

| ECC guidance | In this kit |
|---|---|
| A typical capability target is pass@3 above 90% (`eval-harness`) | Any-of-three is a diagnostic. The sealed metric has one observation per item per run. |
| Promote the best measured admissible variant (`benchmark-optimization-loop`) | The best of a search is sealed as one candidate and measured again. |
| A delta must be repeated or explained (`benchmark-optimization-loop`) | It must be repeated: same items, same commit. |
| Iterate against a model-scored rubric until a pass threshold (`gan-style-harness`) | That consumes the evaluation set. Use it for exploration only. |
| A model's self-assessed diff quality is one grader type (`harness-optimizer`) | Self-assessment is never acceptance evidence. ECC's `benchmark-optimization-loop` says the same. |
| Learned instincts can be promoted across projects automatically (`continuous-learning-v2`) | Freeze learning during an experiment. Anything learned is part of the configuration fingerprint. |

The two agree that a changed evaluator needs a new version and a rerun of both
arms. In the kit that is a new revision with a new sealed manifest.

ECC is stricter than the kit in one place. Its own eval-harness gate refuses to
execute a candidate until a verified containment backend exists, and so far
offers no promotion path. The kit verifies committed evidence and does not
attest how it was produced. Use a controlled runner where fabricated or
contaminated evidence is a real risk.

## What goes in the configuration snapshot

Everything ECC installs shapes agent behavior. Both arms of an experiment must
run with the same set, and the sealed snapshot should name it:

- the ECC version or commit, and the install profile or module list;
- which hooks are enabled;
- rules and context files in effect;
- learned instincts or memory, frozen for the run.

A hook that fires in one arm and not the other is a second mechanism.

## Practices adopted from ECC

ECC is MIT-licensed work by its authors. The practices below were learned from
its skills and agents and are restated here in this kit's own words; no ECC
text or code is included. They are now part of the kit's skill:

- Boundaries on what a candidate must not do are declared with its success
  criterion, and the builder does not edit the acceptance.
- Every scheduled item stays in the denominator; failures and timeouts are
  never dropped.
- A run records the configuration it actually achieved, not the one requested.
- A baseline arm that failed or is incomplete is never used to judge a
  candidate.
- Benchmark result, independent validation and deployed outcome are reported
  separately.
- An independent judge reviews the evidence; the builder does not grade it.
- Unexpectedly large gains are checked for evaluator gaming before they are
  believed.

## Installing side by side

The kit's skill lives at `skills/evidence-first-experiments/`, in the same
layout ECC uses, with plugin manifests for Claude Code and Codex. Install ECC
as its own instructions describe, then add this repository as a second plugin
source. The skill and agent names do not collide with ECC's.

The Python package is separate and is what CI uses:

```
python -m pip install -e ".[test]"
aek --repository-root . validate --git-provenance
```
