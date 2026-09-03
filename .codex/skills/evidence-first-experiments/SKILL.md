---
name: evidence-first-experiments
description: Plan, run, judge, promote, or reject agent and model experiments using immutable preregistration, paired controls, exact repeats, disjoint holdouts, lane-scoped claims, preserved evidence, and mandatory rejected-code cleanup. Use for benchmark optimization, model comparisons, prompt or routing trials, tool-harness changes, product-quality experiments, latency or resource tradeoffs, and CI evidence gates.
---

# Evidence-First Experiments

Use this skill to make experimental progress cumulative without teaching the
runtime to imitate a benchmark or leaving failed candidates in production.
The skill guides judgment. The `aek` CLI and evidence-gate workflow enforce the
parts that can be checked mechanically.

## Establish the local contract

1. Read the repository's `AGENTS.md` and experiment policy completely.
2. Inspect the worktree, branch, baseline commit, current runtime, and existing
   evidence before proposing a mechanism.
3. Identify any consumed, public, or contaminated evaluation sets. They may be
   useful for diagnosis, but they are not fresh benchmark-qualification evidence.
4. Do not start a run while relevant infrastructure, configuration identity, or
   the baseline is unknown.

For analysis-only requests, stop before editing behavior or running an
experiment.

## Declare exactly one primary lane

- `model-capacity`: closed-book knowledge, reasoning, model identity,
  quantization, context, sampling, adapters, or model routing.
- `harness-capability`: tools, retrieval, evidence, state, permissions,
  verification, recovery, and externally checked task completion.
- `product-quality`: personality, continuity, UX, safety, latency, reliability,
  desktop/headless parity, and user-visible regressions.

Never translate a gain from one lane into a claim about another. Record the
other lanes as guardrails or run separate experiments.

## Predeclare before behavior or evidence changes

Use `aek init` to seal:

- one falsifiable hypothesis and one generalized mechanism;
- the baseline SHA, candidate branch, and every runtime path the candidate may
  add or change;
- exact configuration fingerprint, paired controls, development slice, primary
  metric, direction, minimum improvement, and rollback;
- an opaque holdout identity and fingerprint without answers or scorer logic.

Predeclare the minimum sample size, practical effect threshold, confidence
level, bootstrap count, and analysis seed. Commit the manifest before committing
or collecting run results. Any change to
the mechanism, configuration, metric, threshold, routing rule, or holdout is a
new revision. Do not repair the digest after seeing results; that is a new
candidate, wearing the old candidate's hat.

## Run the gates in order

1. Run paired baseline and candidate arms on the declared development slice.
2. Preserve per-item values and input fingerprints in the observations schema,
   plus raw outputs, artifact hashes, timing, calls, tokens, validity, and
   resource observations. Let `aek` derive aggregate scores and confidence
   bounds. Alternate arm order when drift or heat may bias it.
3. If development passes, rerun the exact unchanged candidate commit on the
   exact same item set. A lucky win whose
   exact repeat fails is rejected.
4. Only after the repeat passes, run the disjoint frozen holdout once. If its
   failures influence implementation, mark it consumed and retire that version.
5. Run product guardrails and relevant focused-to-broad regression suites.
6. Use oracle controls only diagnostically to separate model ceiling from
   harness limitation. Do not promote the oracle itself as normal runtime.

Do not inspect hidden expected answers, scorer predicates, or evaluator
internals while optimizing. Do not weaken the evaluator.

## Finalize honestly

Run `aek compare`, then `aek finalize`. Promotion requires the predeclared lower
confidence bound—not only the point estimate—to clear the minimum practical
effect in development,
exact-repeat, disjoint-validation, and product-guardrail evidence, and its claim
lane must match the declared lane.

For rejection:

- preserve the manifest, raw results, hashes, comparison, and verdict;
- remove every rejected implementation and dormant runtime flag declared in
  `candidate.runtime_paths`;
- keep diagnostic tooling only when it is clearly non-runtime and independently
  useful.

Lead the handoff with `benchmark-qualified`, `contract-verified`, `rejected`,
`inconclusive`, or `blocked`. Never call `contract-verified` evidence a benchmark
gain.
Separate proven results from scaffolding and include baseline, commands,
artifacts, paired outcomes, costs, regressions, and uncertainty.
