# Seven principles for honest progress

These are the ideas behind this kit, written for any problem where you change
something and want to know whether it helped: a model, a product, a price, a
process. They are ordered as you would act on them.

Each has a question you can answer without knowing the method, and a story.
The stories come from one two-month project, an attempt to improve an AI coding
agent for a public contest, described in the
[case study](docs/CASE_STUDY_NOISY_INSTRUMENT.md). It did not win. The
principles are what it left behind.

## 1. Break the problem into its smallest parts

Find exactly where things go wrong, and how good they could be at best, before
you fix anything.

*Ask: what is the biggest cause I can actually change?*

> By the second week we knew that three in four failures were wrong fixes, not
> failures to find the problem. That pointed at the AI's own skill, which
> instructions and settings barely move. We tuned instructions and settings
> for seven more weeks.

## 2. Learn what "no change" looks like

Every number moves on its own. Watch it move before you touch anything, so you
can tell a real change from an ordinary week.

*Ask: how much does this vary when we do nothing?*

> We entered the exact same version nine times, and it scored anywhere from 8
> to 10 out of 58. For the first five weeks we had been judging ideas on
> differences smaller than that.

## 3. Say what you expect before you look

Write down what you think will happen and what would count as success.

*Ask: what result would prove me wrong?*

> We graded every idea from A to D before testing it, but never wrote down how
> big a gain we expected. After about 150 tests we could not say which grades
> had been wrong, so we learned nothing about our own judgment.

## 4. Change one thing and keep a comparison

Change several things at once and you will not know which one mattered. Keep a
like-for-like comparison, and check the change really happened.

*Ask: compared with what?*

> We told the AI a new first step was mandatory. In 23 runs it did the step
> first 9 times and skipped it entirely 9 times. We learned that from a long
> test of whether the step helped; five quick runs would have shown it was not
> happening.

## 5. Everything earned is measured and proven twice

One good result can be luck. A real one is bigger than the usual ups and downs,
happens again, and works somewhere you did not plan for.

*Ask: has it worked a second time?*

> Our best result was 28 against 23, and we promoted it. But the first round
> had been 3 behind and the second 8 ahead, so the win never happened twice.
> That version then failed to finish nine of its ten official runs.

## 6. Keep the losses on the books

Record what failed and what it cost, because an average with the failures left
out lies to you. Undo what did not work, and keep the record that it did not.

*Ask: what did we try that is not written down?*

> This is the one we kept from the start. About 150 tests were written down,
> nearly all of them disappointments, and that record is why this list has
> numbers in it instead of impressions. The cost was a log too long for anyone
> to read, which is why it now comes with a one-page summary.

## 7. Set the exit before you start

Decide now what result, by what date, means stop or change course. You will not
judge it fairly in the middle.

*Ask: when do we stop?*

> The best score in the contest was the same in week two as in week nine, with
> more than twice as many teams trying. That was the signal to stop or change
> goals, and we had no rule that said so.

## How the kit holds you to them

| Principle | In the kit |
|---|---|
| 1. Break the problem down | [Project checkpoint](docs/PROJECT_CHECKPOINT.md): ceiling and failure causes |
| 2. Learn what "no change" looks like | `aek noise`, then `aek plan` ([planning](docs/PLANNING.md)) |
| 3. Say what you expect first | `aek init` seals the plan before any result; the ledger records the prediction |
| 4. Change one thing, keep a comparison | Paired baseline and candidate on identical items; the behaviour check |
| 5. Measured and proven twice | A confidence bound, an exact repeat and unseen items ([acceptance](docs/SCIENTIFIC_ACCEPTANCE.md)) |
| 6. Keep the losses on the books | Evidence is immutable once committed; rejected code is removed and its record kept |
| 7. Set the exit first | The dated stop-or-switch condition in the project checkpoint |

The gate enforces most of 3 to 6 mechanically. Principles 1, 2 and 7 are habits
the tools can only prompt, which makes them the ones most easily skipped.
