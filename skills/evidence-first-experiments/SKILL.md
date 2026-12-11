---
name: evidence-first-experiments
description: Choose the cheapest informative check for a proposed model, agent, prompt or harness change. Plan bounded probes, compare noisy scores, and qualify or reject experiments with the Agent Experiment Kit CLI and CI evidence gate.
license: MIT
metadata:
  origin: agent-experiment-kit
---

# Evidence-First Experiments

Use this skill to make experimental progress cumulative without teaching the
runtime to imitate a benchmark or leaving failed candidates in production.
The skill guides judgment. The `aek` CLI and evidence-gate workflow enforce the
parts that can be checked mechanically.

## When to Activate

- Diagnose a proposed change, compare models, or decide which test to buy next.
- Judge a measured gain, promote a candidate, or review protected runtime paths.

Read AGENTS.md, project policy and the current decision first. For analysis
only, stop before edits or live work. Check relevant prior attempts, baseline,
configuration and available evidence. Respect existing authorizations and
stop conditions. Never inspect hidden answers or weaken the evaluator.

## Start with the decision

1. **Discovery.** What would change your next action? If all answers lead
   to the same step, skip the test. Check existing failures, traces and
   reopen conditions. Bound the opportunity using the fraction of items the
   change could affect and their score caps. An observed best is an estimate.
2. **Probe.** For a reversible check on public or already-consumed inputs,
   use `templates/exploration-plan.md`. Prefer offline replay. Record the
   observable, eligible inputs, spend limit and stop/advance rules before
   testing. Skip calibration and manifests for a behavior question.
3. **Compare scores.** Use matching calibration and a prediction before
   judging an outcome. A search can choose among variants. Its best result
   never counts toward acceptance. Freeze one candidate and measure again
   from scratch with fresh evidence when qualifying it.

Honor requests for complete data. Never use a probe to bypass a protected
change, release, holdout or promotion requirement.

## Check behavior before buying a score test

A scripted check can verify plumbing. To check delivery, identify a trace
event and threshold and use eligible episodes on the actual target model,
typically three to five. Verify the configuration actually used. A fallback
model, disabled tool or broken evaluator changes the measurement.

For a fixed-count exploratory screen, predeclare a stop if successes plus
remaining opportunities fall below the requirement. For four of five,
two misses already settle it. `aek screen --total 5 --required 4 --completed 2
--successes 0` reports `unreachable`. Equality is still reachable. A met
count clears only that prerequisite. Keep controls and mark unrun items.
Never truncate a sealed phase. Record failed delivery as `not delivered`,
a budget stop with an open question as `inconclusive`, and infrastructure
failure separately. Skip a behavior check for a config-only change with
nothing to observe and say why.

## Measure the instrument before judging scores

See `docs/PLANNING.md` and `docs/PROJECT_CHECKPOINT.md`. For complete
qualification steps see `docs/EXPERIMENT_LIFECYCLE.md`.

1. Reuse diagnostics only for matching model, runtime, evaluator, limits,
   environment and items. Fill gaps to at least two unchanged runs,
   preferably five. Use `aek noise`. For binary outcomes supply the flip
   rate and expected gain to `aek plan`. Count item evaluations and price
   both the first decision and full validation before spending.
2. When a proxy judges scores, check it against a known gain and a known
   null. Calibrate the exact duration and setup. Repeat to estimate spread.
   Use an uncalibrated proxy for behavior only. Do not rank or eliminate
   candidates on its scores.
3. Compare coverage of several variants with the same number of unchanged
   runs. Even identical versions solve different items.
4. Check ceiling, failure causes, hit rate and the dated numeric stop rule.
   Stop when it is met. Keep the current decision on one page.

## Declare exactly one primary lane

- `model-capacity`: closed-book knowledge, reasoning, model identity,
  quantization, context, sampling, adapters, or model routing.
- `harness-capability`: tools, retrieval, evidence, state, permissions,
  verification, recovery, and externally checked task completion.
- `product-quality`: tone, continuity, UX, safety, latency, reliability,
  cross-platform parity, and user-visible regressions.

Never translate a gain from one lane into a claim about another. Record the
other lanes as guardrails or run separate experiments.

## Predeclare before behavior or evidence changes

Before sealing:

- Record a prediction in the ledger: the expected gain and the probability that
  it is real. Never edit it afterwards.
- Run `aek plan` with the measured spread. Take the minimum sample size from the
  plan. Do not seal an experiment whose predicted gain passes less than about
  half the time; enlarge the item set, find a larger effect, or shelve the idea
  with its reopen condition.
- State what the candidate must not do, as guardrails, alongside what it must
  achieve. A success criterion without boundaries invites a candidate that
  meets the number and breaks the product.

Use `aek init` to seal:

- one falsifiable hypothesis and one generalized mechanism;
- the baseline SHA, candidate branch, and every runtime path the candidate may
  add or change;
- exact configuration fingerprint, paired controls, development slice, primary
  metric, direction, minimum delta, and rollback;
- an opaque holdout identity and fingerprint without answers or scorer logic.

The configuration snapshot covers everything that shapes agent behavior: model,
prompts, tools, settings, and any installed skills, hooks, rules, or learned
memory. Freeze automatic learning for the duration, and keep both arms on the
same snapshot apart from the candidate itself.

Predeclare the minimum sample size, confidence level, bootstrap count, and
analysis seed. Commit the manifest before committing
or collecting run results. Any change to
the mechanism, configuration, metric, threshold, routing rule, or holdout is a
new revision. Do not repair the digest after seeing results; that is a new
candidate, wearing the old candidate's hat.

The party that builds the candidate does not edit the acceptance: not the
evaluator, the item set, the thresholds, or the guardrails.

## Run the gates in order

For automation use `aek compare --id ID --require-pass PHASE` after each
paired phase. Advance only on exit 0 from this explicit check. Plain
`compare` can succeed with a failed phase. Check the holdout is still
unconsumed before using it.

1. Run paired baseline and candidate arms on the declared development slice.
2. Preserve per-item values and input fingerprints in the observations schema,
   plus raw outputs, artifact hashes, timing, calls, tokens, validity, and
   resource observations. Use `aek record` to write each run file, and let
   `aek` derive aggregate scores and confidence bounds. Alternate arm order when drift or heat may bias it.
3. If development passes, rerun the exact unchanged candidate commit on the
   exact same item set. A lucky win whose
   exact repeat fails is rejected.
4. Only after the repeat passes, run the disjoint frozen holdout once. If
   anything seen in it influences implementation, whether a failure, a success
   or a trace, mark it consumed and retire that version.
5. Run product guardrails and relevant focused-to-broad regression suites.
6. Use oracle controls only diagnostically to separate model ceiling from
   harness limitation. Do not promote the oracle itself as normal runtime.

Every scheduled item stays in the denominator. A clean timeout or budget
exhaustion is a failure of the arm that produced it. An infrastructure failure
is not an observation: do not score it as zero for either arm, and do not judge
a candidate against a baseline run that failed or is incomplete. The gate
allows one run per arm per phase and refuses run files that are not listed,
so a broken run cannot be quietly replaced. Record the experiment as
`blocked`, keep its evidence, and seal a new revision to run again.

Do not inspect hidden expected answers, scorer predicates, or evaluator
internals while optimizing. Do not weaken the evaluator.

## Finalize honestly

Run `aek compare`, then `aek finalize`. Promotion requires the predeclared lower
confidence bound—not only the point estimate—to clear the minimum delta in
development, exact repeat and disjoint validation. The separate product
guardrail must pass and the claim must match the declared lane.

For rejection:

- preserve the manifest, raw results, hashes, comparison, and verdict;
- remove every rejected implementation and dormant runtime flag declared in
  `candidate.runtime_paths`;
- keep diagnostic tooling only when it is clearly non-runtime and independently
  useful.

Use `inconclusive` when the plan shows the test could not have passed the
predicted gain. That is neither a win nor a refutation of the idea.

Lead the handoff with `benchmark-qualified`, `contract-verified`, `rejected`,
`inconclusive`, or `blocked`. Never call `contract-verified` evidence a benchmark
gain.
Separate proven results from scaffolding and include baseline, commands,
artifacts, paired outcomes, costs, regressions, and uncertainty. Report the
benchmark result, the independent validation, and any deployed outcome as three
separate things; each is a claim of its own.

## Keep score

Log a probe in one line with the action, evidence link, elapsed minutes,
calls, GPU minutes where used, and what would reopen it. For scored versions
include source, forecast, detectable gain, observed delivery and outcome.
Track reversals with a linked entry. Refresh the single current brief at
checkpoints or when a decision changes. Keep superseded instructions in the
history. Record lessons that change the workflow with their evidence.

## Anti-Patterns

- **Sealing a test that cannot pass.** A rejection from an underpowered test
  says nothing about the idea.
- **Any-of-k as the primary metric.** Scoring an item as solved if one attempt
  of several succeeds inflates the score and breaks one observation per item
  per run. Use it as a diagnostic, not as the sealed metric.
- **Promoting the best of several variants.** The winner of a search carries
  selection luck. Seal it as one candidate and measure it again.
- **"Repeated or explained."** An explanation is not a repeat. The exact repeat
  runs on the same items at the same commit.
- **Tuning against the judge.** Iterating on evaluator feedback until a
  threshold is met consumes that evaluation set. So does revising the evaluator
  after seeing results.
- **Self-assessed grades as evidence.** A model's rating of its own work is a
  diagnostic at most.
- **Reading a result inside the noise as a win or a loss.**
- **Outcome tests of an instruction the agent is not following.**
- **Evaluator gaming.** A candidate that reaches the checker, the answers, the
  network or the item list has not improved. Review traces of unexpectedly
  large gains for it before believing them.
- **Infrastructure failures scored as model failures,** in either arm.
- **Drift between arms.** A skill, hook or learned instinct that changed
  between baseline and candidate runs is an uncontrolled second mechanism.

## Related Skills

This skill decides acceptance. It works beside general harness skills, such as
those in ECC, which cover the surrounding work. See `docs/USING_WITH_ECC.md`.

- `eval-harness`: defining evals and graders. Its pass@k figures are
  diagnostics here.
- `benchmark-optimization-loop`: searching variants during exploration. Hand
  one candidate to this skill for acceptance.
- `loop-design-check`: designing an autonomous loop, including its boundaries
  and its independent judge.
- `verification-loop`: build, lint and test checks inside the product
  guardrail ring.
- `continuous-learning-v2`: capturing lessons between experiments. Freeze it
  during one.
