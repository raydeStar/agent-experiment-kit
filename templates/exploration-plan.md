# Exploration plan

Use an existing log or these five lines for a reversible probe on public or
already-consumed inputs. Fill the first four before spending. Record one
result per version. An exploratory result never qualifies a candidate.

- **Decision** — {{ hypothesis }}. Advance to {{ next action }} if it holds.
- **Cheapest check** — {{ prior evidence or replay }}, {{ eligible inputs }} and {{ observable }}.
- **Budget** — up to {{ minutes }} and {{ calls }}. Keep {{ required controls }}.
- **Rule** — advance if {{ threshold }}, stop if {{ condition }}, reopen if {{ new evidence }}.
- **Result** — {{ action and evidence link }}, {{ elapsed minutes, calls and GPU minutes }}, {{ unrun items }}.

For example, require delivery in four of five eligible episodes. After two
misses at most three can succeed. Stop optional attempts and log `not delivered`.
If time runs out with the threshold still reachable, log `inconclusive`.
An infrastructure error is not a miss. Keep any required harm check.

At a plateau, label the family, name the rival explanation and write the
next action under each result. Identify an eligible matched success and
the first event where a failure diverges. For a two-factor probe record
baseline, A only, B only and both with the same budget and controls.
Prespecify groups, endpoint, evidence of delivery and any earlier checkpoint.
Record failures and ties. A probe with no delivery leaves the cause open.
See [research when stalled](../docs/RESEARCH_WHEN_STALLED.md).

At a new question or a pause, reuse or write a short
[prior-work note](prior-work.md) inside the same budget. Check the
[decision log](decisions.csv) before spending again. Record what changed
in the next action after a probe, including a useful negative result.

For a score comparison, also record the prediction and use
[planning](../docs/PLANNING.md). For promotion, start a fresh sealed experiment.
