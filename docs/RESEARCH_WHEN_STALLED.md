# When a project stalls

A hundred variants can still be one experiment if they all depend on the
same assumption. Start with the decision that the next observation could
change. Keep discovery, score estimation and qualification separate.

## What other teams learned

| Evidence | Practical use | Limit |
| --- | --- | --- |
| [Tufa Labs' ARC-AGI-3 write-up](https://www.kaggle.com/competitions/arc-prize-2026-arc-agi-3/writeups/general-approaches-now-beat-domain-specific-tricks) and [final results](https://arcprize.org/blog/arc-prize-2026-results-analysis) | The winning team varied several settings together under a simulated time budget. They used regression to screen effects. Start small with two interacting changes and charge each run its full latency. | Their games were turn-based. A sweep chooses follow-ups and still needs independent confirmation. |
| [Tufa's later controlled comparison](https://tufalabs.ai/research/arc-prize-2026-post-training/) | Two models looked nearly tied at an early checkpoint. At the planned endpoint one cleared deeper levels. Compare the first divergent event and the final outcome. | This study followed the competition. Their winning submission used the base model. |
| [Daniel Franzen's ARC milestone](https://github.com/da-fr/arc-agi-3-solution/blob/main/WRITEUP.md) | Inspect intermediate frames, retain useful functions and record the result of each action separately from recovery. Verify what an action accomplished after it was applied. | These are the author's observations from one contest. Test transfer on the target workload. |
| [Gemma developer agent, 13th place](https://www.kaggle.com/competitions/gemma-4-developer-agent/writeups/13th-place-unmodified-public-baseline-11-ablati) | An unchanged public solution placed highly after eleven unsuccessful changes. Measure the distribution of unchanged runs and record every attempted configuration. | Ranks also depend on other participants, selection and score noise. |

## Decide which assumption to challenge

1. Group eligible failures by the **first event that went wrong**. Separate
   missing information, a wrong decision, delivery failure, no observable
   effect and loss of progress later. Count eligible opportunities as well
   as failures. Include a matched unexpected success and a negative control.
2. Pick two rival explanations. Write one observation that would distinguish
   them and the next action for either answer. Check which earlier result
   would contradict your favorite. Log the mechanism family separately from
   the version. Ten changes to the same timeout are one family.
3. Pick the smallest design that answers the question. Record the stop rule,
   consequence of missing delivery and resource ceiling **before** looking.
   Use [the probe template](../templates/exploration-plan.md). Keep the
   discovery budget, prior rejections and protected inputs in force.
4. Update the project brief with one eliminated explanation, one unresolved
   assumption or a candidate to test on new data. Only a delivered change
   measured at adequate sensitivity can support a claim about its effect.
   A missing delivery leaves the underlying question open.

| Question | Cheap investigation on eligible material |
| --- | --- |
| Would a perfect upstream step matter? | Substitute a checked intermediate result offline. If failures remain, inspect the next step. Keep this oracle out of the candidate and its evidence. |
| What can we remove? | Disable one step with the same inputs, resource budget and guardrails. Record the actual behavior removed. |
| Does one improvement enable another? | Use all four conditions below. A single A/B comparison cannot separate the two effects. |
| Did one cluster carry the gain? | Group by a predeclared characteristic and omit each group in turn. Keep every group in the official result. |
| Are we exploring the same solution repeatedly? | Compare a different representation, information source or control policy. Measure behavioral novelty, such as reaching a new state or solving a different failure class, against equal-budget baseline repeats. Novelty prioritizes probes only. |

A possible allocation for a stalled project is 40% of exploration time on
promising changes, 30% on different approaches, 20% on unexpected successes
and 10% on speculative ideas. Reassess at the next [checkpoint](PROJECT_CHECKPOINT.md).
These are optional planning weights for time. The kit's historical mix still
tracks first choices. Neither is a quota or a reason to spend unused budget.

## Test an interaction

Use a [two-level factorial design](https://www.itl.nist.gov/div898/handbook/pri/section3/pri3331.htm).
Match inputs within each [block](https://www.itl.nist.gov/div898/handbook/pri/section3/pri332.htm),
such as a task and seed. Balance or randomize condition order where valid.
Reset state between arms, preserve dependencies inside a run, and check
each change reached the intended step. Freeze the endpoint and guardrails.

| Condition | Index | Retry | Synthetic facts recovered on a long document |
| --- | --- | --- | ---: |
| Baseline | Off | Off | 2 |
| A only | On | Off | 3 |
| B only | Off | On | 2 |
| Candidate | On | On | 6 |

Retry adds zero alone and three with the index. The **interaction** is
the difference between those two gains. On the two short documents in the
example, all four arms tie. Give each length group equal weight and the
combined gain is 2, the interaction is 1.5 and omitting long documents
leaves zero gain. Try fresh long documents before expanding the claim.

Run `python examples/diagnose/run.py` on an installed checkout. For your own
eligible [observations v1](../schemas/observations-v1.schema.json) use

```sh
aek diagnose --baseline base.json --candidate both.json --direction higher --a-only a.json --b-only b.json --early-baseline early-base.json --early-candidate early-both.json --groups groups.json --json
```

- Only the final two arms and direction are required. Give each input a
  distinct experiment/run identity. Files must use the same metric, item IDs
  and unique matching input fingerprints. Use repository-relative paths and
  optionally `--at-commit` with a full SHA for all files. JSON includes hashes.
- Omit both single-change arms for an ordinary paired comparison. Include
  both for conditional gains and the interaction. Positive means better
  after direction adjustment. A positive interaction can accompany a loss.
- Omit both early files when no comparable early checkpoint exists. Ties
  at either end stay outside the reversal denominator. Repeated measurements
  of the same run never become independent trials.
- An optional group file maps every ID, for example
  `{"one":"short","two":"short","three":"long"}`. Each group gets equal weight
  after averaging within it. Without a map each item has equal weight.
  A group's contribution is its mean divided by the group count. The
  `without` field recomputes the remaining mean and is null for a single group.
  Preselect groups on information available before outcomes. Post hoc groups
  generate hypotheses only. Arithmetic means require comparable units.
- Failures of guardrails stay in the data and are counted across all inputs.
  Exit 0 means the calculation completed. The output has no approval status.
  No command here runs a workload, changes a manifest or grants holdout access.

## For time-ordered simulations and paper trading

Decide how to measure upside and unacceptable harm separately. Record the
date cutoff, eligible universe, data vintage, costs, benchmark, capital,
exposure policy and all tried variants. Distinguish a one-year return,
calendar-year compound growth and a session-based annualization. Lock one
primary convention. Never change conventions to clear a target.

Use [rolling forecast origins](https://otexts.com/fpp3/tscv.html) on development
history. Fit on earlier observations only, allow labels and overlapping
positions to resolve, then score the next window. Preserve the same trade
clock, cash and stop rules in every arm. For example, cross one **frozen**
signal change with one sizing change, checking both singly and jointly
under predeclared cost and risk scenarios. Recompute the full path per arm.
Report net results, turnover, drawdown, exposure and forced stops. Keep
stress cases separate from the primary endpoint. A risk failure stays a
failure even when profit rises.

Use this command only for descriptive contrasts on comparable development
windows. Summarize within a window first. Removing a period from a portfolio
with state requires replaying it to estimate a new equity path. Averaging
yearly returns does not produce compound growth. Correlated trades,
overlapping windows and resampled paths from the same history cannot be
counted as fresh independent observations. Use a suitable time-series study
for inference. The kit's item bootstrap cannot establish a trading edge from
dependent daily returns.

Keep a tally of the search and seal a fresh chronological or prospective
check before acting on a selected result. See [Bailey et al. on backtest
overfitting](https://scholarworks.wmich.edu/math_pubs/42/). A small gap to a
preferred return alone does not justify another parameter sweep. Paper
research grants no execution authority.
