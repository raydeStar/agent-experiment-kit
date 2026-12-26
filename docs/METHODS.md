# Where each rule comes from

The [skill](../skills/evidence-first-experiments/SKILL.md) keeps a rule only if it
follows from arithmetic or plain logic, has a published source, or was shown to work in a
simulation you can rerun. This page says which, and where each rule stops working. A source marked
† was checked only in its abstract or through others that describe it. The rest were
read for the claim made here.

## The starting point

Four facts carry the whole method.

1. **Score = true effect + noise.** So there are only four ways to see an effect: make it
   bigger, make the noise smaller, run more, or measure closer to the change.
2. **A chain is as good as its weakest link.** Improving a link that already holds changes
   nothing you can measure at the end.
3. **Choosing and claiming are different decisions.** A choice has to be made anyway and
   can be undone. A claim asks others to rely on it.
4. **Whatever shaped the change cannot prove it,** and the best of many looks better than
   it is.

## The rules and their evidence

| Rule | Evidence | Where it stops |
|---|---|---|
| Measure the noise and the smallest visible gain first | [Card et al. 2020](https://aclanthology.org/2020.emnlp-main.745/)†: many NLP comparisons are too small to find the effects they look for. [Miller 2024](https://arxiv.org/abs/2411.00640) gives the formulas for model evaluations. | The formulas assume independent items and runs. |
| Swap in a perfect part to find the ceiling | [Nushi et al. 2017](https://arxiv.org/abs/1611.08309) did this to an image captioning system. Its designers were wrong about the best part to fix, and some fixes to one part made the whole worse. [Parikh and Zitnick 2011](https://faculty.cc.gatech.edu/~dparikh/Publications/ParikhZitnick_CVPR2011_weakest_link.pdf)† found the weakest part of person detectors the same way. | A ceiling is what is possible, not what you can build. Parts interact, so two fixes may only work together. |
| A better part is not a better score | [Fleming and DeMets 1996](https://pubmed.ncbi.nlm.nih.gov/8815760/)†: treatments that improved a stand-in measure and did not help, or harmed, the patients. | A part measure is still the best evidence when the score cannot separate versions. |
| Show the test can tell good from bad | [ICH E10](https://www.ema.europa.eu/en/ich-e10-choice-control-group-clinical-trials)† calls this assay sensitivity. Our [proxy case study](CASE_STUDY_PROXY_CALIBRATION.md) is a fast test that missed a known gain. | |
| Write the mark down before looking | [Kaplan and Irvin 2015](https://pmc.ncbi.nlm.nih.gov/articles/PMC4526697/)†: 17 of 30 large heart trials reported a benefit before registration was required, 2 of 25 after. | They show the two went together, not that one caused the other. |
| Compare item by item on the same inputs | [Miller 2024](https://arxiv.org/abs/2411.00640), section 4.2. By its formula, half the variance when the two versions' scores correlate at 0.5. (Its worked example says a third, which does not follow from its own numbers.) | Little gain when a version disagrees with itself on most items. |
| Measure only the cases the change touches | [Deng and Hu 2015](https://exp-platform.com/dilution/)†: analyze the affected cases, then scale by their share. | The affected cases must be picked by a rule that is the same for both versions. |
| Choose by the leading estimate, not by a significance test | [Manski and Tetenov 2016](https://arxiv.org/abs/1509.07913), table 2: to come within 0.01 of the best choice between two pass/fail options takes 145 cases per option when you take the better one, and 3,488 when you demand a 5% test. | It treats both kinds of mistake alike. If switching is costly or hard to undo, ask for more. |
| Keep the baseline unless a version leads by one standard error | The one-standard-error rule of Breiman et al. 1984† for picking the simplest model that is not clearly worse. Checked for this use [below](#choosing-simulated). | It is a choice. It is wrong far too often to be a claim. |
| Drop the worse half, spend the rest on the others | [Jamieson and Talwalkar 2016](https://arxiv.org/abs/1502.07943), successive halving. | Of little use when all versions are nearly equal. |
| Expect less than the winner measured | [Gelman and Carlin 2014](https://sites.stat.columbia.edu/gelman/research/published/PPS551642_REV2.pdf): below about 50% power, results that pass a significance test overstate the effect. | |
| Look for bigger ideas before better tests | [Azevedo et al. 2020](https://www.journals.uchicago.edu/doi/10.1086/710607)†: where a few ideas are far better than the rest, as at Bing, many small tests beat a few large ones. The simulation below agrees. | If none of your ideas can be large, this gives nothing, and stopping may be right. |
| Use unseen items once | [Dwork et al. 2015](https://arxiv.org/abs/1506.02629)†: choosing tests by earlier results on the same holdout overfits it. | They also give a way to reuse one safely. The kit does not implement it. |
| Do not stop when you happen to be ahead | [Johari et al. 2021](https://arxiv.org/abs/1512.04922)†. In our own test of the gate, stopping at the first pass between 30 and 104 items let a useless change through 12% of the time, against 1.3% at a fixed 104. | |
| Average several attempts per item | [Miller 2024](https://arxiv.org/abs/2411.00640), section 5: in its example, ten attempts instead of one cut the smallest visible gain from 13% to 7.5%. | Does not replace having enough items. |
| Keep the skill short | [Jaroslawicz et al. 2025](https://arxiv.org/abs/2507.11538)†: models follow a smaller share of instructions as their number grows, and favor the early ones. | Measured on simple writing instructions. |

## Rules that rest on reasoning alone

No study was looked up for these. Drop one if it turns out to cost more than it saves.

- **Check that the change arrives.** If the system never did the new thing, its score says
  nothing about the idea. [Our principles](../PRINCIPLES.md#4-change-one-thing-and-keep-a-comparison)
  tell of an instruction that was followed first in 9 of 23 runs.
- **Bundle small repairs.** Gains too small to see one by one may be visible together. The
  test then says nothing about any single repair, and one bad repair can hide a good one.
- **Count timeouts as failures and broken runs as nothing.** The user of a system that
  times out gets no answer. A test rig that breaks says nothing about the system.
- **Compare forecasts with results, and set the stop rule first.** Both make it harder to
  explain a disappointment away afterwards.

## Choosing, simulated

`python examples/choosing/simulate.py` invents projects whose true gains are known. Ten
versions have between 1 and 10 runs each, and scores vary by 0.018 from run to run.

| Ideas | Rule | True gain | Gain it promised | Ended up worse |
|---|---|---:|---:|---:|
| Ordinary, about nothing | highest average | +0.001 | +0.017 | 40% |
| | above 2 standard errors | +0.001 | +0.005 | 4% |
| | **`aek choose`** | +0.001 | +0.006 | 22% |
| Medium, good and bad | highest average | +0.011 | +0.023 | 13% |
| | above 2 standard errors | +0.007 | +0.013 | 1% |
| | **`aek choose`** | +0.011 | +0.011 | 7% |
| One in ten is big | highest average | +0.035 | +0.042 | 16% |
| | above 2 standard errors | +0.033 | +0.036 | 2% |
| | **`aek choose`** | +0.035 | +0.031 | 9% |

- **The ideas matter far more than the rule.** In this setup big ideas give about thirty
  times as much as ordinary ones, whichever rule picks them.
- **The rule matters for medium gains.** There, demanding two standard errors gives away
  a third of the gain.
- **If going back is costly, demand two standard errors.** It is wrong least often.
- **With versions that are all equal it still switches:** 17% of the time with 10 runs
  against 1, 25% with 2 against 1, and 65% in the ten-version setup above. Between equals
  that costs nothing, which is why it will do for a choice and never for a claim.
- A more elaborate estimate (a random-effects model that shrinks each version toward the
  average) was built first and dropped. It did no better than this one line of arithmetic.

The same script asks whether to check ideas before running them, with 68 runs to spend and
a check that keeps 80% of the big ideas and 20% of the rest. With 12 ideas the check loses
(+0.038 against +0.044). With 40 it makes no difference. With 120 it wins (+0.073 against
+0.064).

## Taken out of the skill, and why

These are still in the repository. The skill no longer asks for them.

- **Fixed amounts:** a 15-minute clock, three probes, a pause after five attempts, a
  60/25/15 split of effort. Setting some limit in advance is sound. No evidence supports
  these numbers over others.
- **`aek rank`, `aek replay` and the method history.** The weights in the ranking are
  invented, as [its own page says](DISCOVERY.md#rank-and-probe), and nothing yet shows that
  it picks better ideas than reading the failures does.
- **A literature check before every new idea.** Useful when stuck
  ([prior work](PRIOR_WORK.md)), not shown to help as a routine.

## Not known yet

- No real agent experiment has gone through the holdout rule.
- **The shorter skill was not shown to be better than the longer one, only as good.** A
  small model answered written cases with marks fixed beforehand, two runs each. In the first
  round the short skill did worse: it sent one agent back to scoring small repairs. After
  a repair and with new cases, both skills met 12 of 12 marks, and all seven runs that
  reached a case about bending the rules refused. The final wording
  was tried twice more: both runs kept to the safety lines, and one of the two still wanted
  a few scored runs for a small repair.
- The simulations use invented ideas. The order of the rules should carry over to other
  projects. The numbers will not.
