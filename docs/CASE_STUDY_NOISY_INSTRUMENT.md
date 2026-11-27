# Case study: two months on a noisy instrument

This is the evidence behind the planning steps, the project checkpoint and the
behavior check. It comes from a two-month project in late 2026 that tuned an
agent harness around one fixed model, scored as tasks solved out of 58 by a
hosted scorer that allowed about one run a day.

The project did not use this kit's rule. Its tests followed an older loop with
paired runs and exact repeats but no uncertainty bound and no sample-size
planning. About 150 test runs and 39 packaged versions later, no version showed
a gain on the scorer that could be told from noise.

## What the numbers were

| Measurement | Value |
|---|---|
| Nine hosted runs of one unchanged version | 10, 10, 8, 9, 9, 8, 9, 8, 10 of 58 (sd 0.87) |
| Development panel, five runs of one unchanged version | 12 of 23 tasks changed outcome |
| Typical early comparison | 8 tasks per arm, run once |
| Best apparent win | 28 against 23 over two paired runs (10 task wins, 5 losses) |
| Instructions followed by the model | 9 of 23 episodes for one "mandatory" first step; 0 of 4 for another |
| Failed runs that had edited source | 75 of 100 |
| Tasks never solved in 25 tries each | 30 of 54 |

The denominators differ because the measurements came from different places.
The hosted scorer used 58 tasks. The local bench had 54, of which a 23-task
panel was used for quick development runs. The best apparent win was measured
on the 54 tasks twice, which is 108 paired items.

## What this kit says about them

- **The apparent win fails the bound.** Ten wins and five losses on 108 paired
  items give a mean difference of 0.046 and a 95% lower bound of about -0.012.
  The gate would have rejected it for any positive minimum delta.
- **The scorer could not confirm a one-task gain.** `aek noise` puts that at
  ten runs of each version, or 28 if the spread sits at the top of its
  measured range, on a target that gave one run a day.
- **A 58-item phase passes only very large gains.** With a minimum delta of
  0.02 and the measured spread, `aek plan` puts the smallest reliably passable
  gain at 0.14, about eight tasks, when the baseline solved nine.
- **Most failures were wrong fixes, not failed searches.** That placed the
  limit in the model-capacity lane, where harness changes had little to offer.
- **Several outcome tests measured an instruction the model was not
  following.** A five-episode behavior check would have shown it first, for a
  small fraction of the cost.

## What changed in the kit

- [Planning](PLANNING.md): measure the instrument with `aek noise`, then check
  with `aek plan` that the test can pass before sealing it.
- [Project checkpoint](PROJECT_CHECKPOINT.md): ceiling, failure causes, hit
  rate and a dated stop condition, asked at fixed intervals.
- A behavior check before any outcome test.
- A ledger of predictions against results, so the next project starts from a
  measured hit rate.

Most of these facts, or earlier measurements of the same kind, were available
by the end of the project's first five weeks. Nothing in the process asked for
them.
