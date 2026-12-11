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

For a score comparison, also record the prediction and use
[planning](../docs/PLANNING.md). For promotion, start a fresh sealed experiment.
