---
name: evidence-first-experiments
description: Plan, run, judge, promote, or reject agent and model experiments using noise measurement, sample-size planning, immutable preregistration, paired controls with a confidence bound, exact repeats, disjoint holdouts, lane-scoped claims, preserved evidence, and mandatory rejected-code cleanup. Use for benchmark optimization, model comparisons, prompt or routing trials, tool-harness changes, product-quality experiments, latency or resource tradeoffs, and CI evidence gates.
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

- A change to an agent, model, prompt, tool harness or routing rule is meant to
  improve a measured score.
- Someone asks whether a measured gain is real, or asks to iterate until a
  benchmark improves.
- Another loop has produced a candidate that someone wants to promote. Search
  loops explore; this skill decides.
- A pull request touches a protected runtime path and needs an accepted
  experiment.

For analysis-only requests, stop before editing behavior or running an
experiment.

## Establish the local contract

1. Read the repository's `AGENTS.md` and experiment policy completely.
2. Inspect the worktree, branch, baseline commit, current runtime, and existing
   evidence before proposing a mechanism.
3. Identify any consumed, public, or contaminated evaluation sets. They may be
   useful for diagnosis, but they are not fresh benchmark-qualification evidence.
4. Do not start a run while relevant infrastructure, configuration identity, or
   the baseline is unknown.

## Measure the instrument and check the project

Do this before the first candidate, and again whenever the model, runtime,
evaluator, limits, or item set change. See `docs/PLANNING.md` and
`docs/PROJECT_CHECKPOINT.md`. `docs/EXPERIMENT_LIFECYCLE.md` has every
command, file and rule in order.

1. Run the unchanged baseline against itself, at least twice and preferably
   five times, and summarize it with `aek noise`. Record how far identical runs
   disagree. Every later result is read against that.
2. Write the project checkpoint: the ceiling for this model and these limits,
   where failures come from, the hit rate so far, and one dated, numeric
   stop-or-switch condition.
3. If the stop-or-switch condition is met, stop and report. Do not manufacture
   another candidate to avoid stopping.

## Declare exactly one primary lane

- `model-capacity`: closed-book knowledge, reasoning, model identity,
  quantization, context, sampling, adapters, or model routing.
- `harness-capability`: tools, retrieval, evidence, state, permissions,
  verification, recovery, and externally checked task completion.
- `product-quality`: tone, continuity, UX, safety, latency, reliability,
  cross-platform parity, and user-visible regressions.

Never translate a gain from one lane into a claim about another. Record the
other lanes as guardrails or run separate experiments.

## Explore cheaply, accept strictly

Cheap, reversible development runs on public or already-consumed items need
only the five-line exploration plan in `templates/exploration-plan.md`.
Exploration may compare several variants and chooses what to seal next. It is
never acceptance evidence, and its best variant becomes one predeclared
candidate, measured again from the start.

Identical runs also solve different items. Read "items only this variant
solved", or the combined coverage of several variants, against the same number
of runs of the unchanged baseline. Only the excess says anything about the
variants. See `docs/PROJECT_CHECKPOINT.md`.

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

## Check the behavior before the outcome

A candidate that changes what the agent is asked to do must first show that the
agent does it.

1. Name what in the trace shows the new behavior and the rate that counts as
   delivered.
2. Run three to five episodes on the target model. A scripted stand-in tests
   the plumbing, not the behavior.
3. Below the rate, do not seal. Record the version as not delivered; the idea
   stays open.

Record the configuration each run actually achieved, not the one requested. A
fallback model, a disabled tool, or a degraded evaluator is a different run.

## Run the gates in order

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
development,
exact-repeat, disjoint-validation, and product-guardrail evidence, and its claim
lane must match the declared lane.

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

After every verdict, and for every version that was never sealed:

1. Add the ledger row: prediction, the smallest gain the test could pass,
   behavior check, result, outcome, cost, reopen condition, and where the idea
   came from.
2. Rewrite the one-page `BELIEFS.md` in place.
3. When a lesson changes how experiments are run, change the kit and say what
   taught it.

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
