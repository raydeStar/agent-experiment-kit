# Case study: a fast proxy that could not see a known gain

This is the evidence behind [planning step 4](PLANNING.md#4-calibrate-a-proxy-before-it-judges).
It comes from a project in late 2026 that tuned an agent against a hosted
scorer. The scorer ran each version on hidden items for ten minutes an item and
allowed about five runs a day. To screen ideas faster, the project ran the same
agent code on a local proxy: a smaller model, public items and two-minute
episodes.

Before the proxy judged any idea, it was asked to reproduce a change the hosted
scorer had already measured as a gain.

## What the numbers were

| Measurement | Value |
|---|---|
| Hosted scorer, the known change, five runs against sixteen | about +26% on the items that can move, 2.2 standard errors |
| Proxy, two-minute episodes, five paired rounds, 18 items | −2.8%, paired standard error 11.1 points |
| The same rounds, each item's difference bounded at ±1 baseline unit | −0.9%, paired standard error 7.2 points |
| Proxy, ten-minute episodes, one pair, 6 of the items | +26.1% |
| The first two minutes of that ten-minute pair | +18.8% |
| Five separate two-minute pairs on the same 6 items | −10.6% |
| Two-standard-error threshold, extrapolated before the run | 11.5–16.4% |
| Two-standard-error threshold, measured from the completed pairs | 22.1% |
| Hosted run-to-run spread, whole score | 4–7% |
| Hosted run-to-run spread, items that can move | 16–20% |

The hosted score includes items that sit at their ceiling in every run. The
"items that can move" rows leave those out.

## What happened on repeat

Four ten-minute pairs on the same six items gave the following readings.
The comparison fixed the baseline units across checkpoints, capped each
item's contribution at one unit in either direction, and weighted items
equally. The earlier single pair used its own baseline units.

| Time within those runs | Mean gain | Paired standard error |
|---|---:|---:|
| 2 min | +5.4% | 7.5 points |
| 4 min | +6.5% | 4.7 points |
| 6 min | +17.3% | 6.2 points |
| 8 min | +16.6% | 7.9 points |
| 10 min | +15.6% | 5.4 points |

The registered ten-minute comparison cleared its two-standard-error
threshold of 10.8 points. The two-minute reading would have missed it.
These checkpoints share episodes and cannot count as independent trials.
The project used a diagnostic rule distinct from the kit's sealed gate.

A second change measured −12.2% with a paired standard error of 24.7
points across three pairs. That leaves the sign unresolved. This study
supports sensitivity to one known gain. It cannot establish that the proxy
reliably recognizes a null or ranks other candidates correctly.

## What it showed

- **The short proxy missed a real gain.** Judged on two-minute episodes, the
  known change would have been dropped.
- **Episode length mattered.** The later checkpoints detected more of
  the effect. The original short and long panels also differed in size.
- **One calibration pair is not a calibration.** The same agents over the same
  two minutes read +18.8% in one pair and −10.6% across five. A single pair on
  six items swung by about 30 points. More pairs were run before the proxy was
  trusted.
- **Extrapolated noise was optimistic.** The plan assumed items varied
  independently. The completed pairs showed a threshold about a third higher
  than the top of the extrapolated range.
- **The hosted scorer looked steadier than it was.** On the items that can
  move, the proxy and the hosted scorer were about equally noisy. Five runs on
  either could see only gains of about a quarter.
- **Bounding each item helped here.** A bound on each item's
  difference cut the paired standard error by a third. Removing the
  low-scoring items instead raised it, because fewer items means more noise.
- **The idea list was sized below what could be seen.** The candidates then
  queued hoped for 3–12%. Neither instrument could confirm that at five runs.

## What changed in the kit

- [Planning](PLANNING.md) and the skill now ask for a known gain and a known
  null at the intended duration before relying on proxy scores. Behavior
  checks can still use cheap replays.
