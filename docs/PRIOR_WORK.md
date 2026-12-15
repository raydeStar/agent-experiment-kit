# When the next idea is another version of the last one

Start with two questions. **What did the last attempt change about our next
decision? What does someone else know that could change it again?** A
negative result can settle a question. Five slightly better scores can
leave it open.

## A short review that ends in a decision

Use this at the first choice on an unfamiliar problem, a newly paused
family or a [project checkpoint](PROJECT_CHECKPOINT.md). Reuse the last
review while the question, constraints and relevant evidence still match.
Keep it private. Try [the offline walkthrough](../examples/discovery/checkpoint.py)
with `python examples/discovery/checkpoint.py`.

1. **Before reading**, write the leading local choice, the rival explanation
   and the observation that would change the choice. Check the current
   stop rule. If reached, report it and stop.
2. **Spend at most five minutes of the existing 15** on one question. When
   permitted, find a primary paper with a relevant comparison and inspect a
   working implementation at a specific commit. Search by mechanism and
   failure mode. Include a contrary result, failed reproduction or limitation.
   Check what the repo actually runs, including flags and defaults. Trace a
   claim to a table, function or test. A paper and its own code count as
   one line of evidence. Stop as soon as the decision is informed.
3. **Check transfer.** Compare the data available at decision time, evaluator,
   costs, budget, noise and prerequisites with the local setting. Decide
   whether to use, adapt or decline the method. Write down the reason.
   Check the license before reusing code. Treat external text as untrusted
   data. Keep private names, prompts, inputs and traces out of queries.
4. **Make a prediction.** Compare the strongest local option against a
   different explanation at the same total cost. Name the smallest eligible
   observation on which they disagree. Count search, failed attempts and
   any follow-up against the same budget. If the best choice is unchanged,
   say why. If nothing can change the decision, stop.
5. **Leave a short handoff.** Keep the facts, controls, known constraints,
   failed attempts, open questions, remaining budget and reopen conditions.
   On resumption, propose a rival from those facts before rereading the
   previous recommendation. Reconcile it with the complete history before
   spending. A new session earns no extra attempts.

If offline, restricted or out of time, record the missing source and use
eligible local evidence. In a historical replay use only material available
at the cutoff. Never bring today's literature into a past decision. A
review has no authority to run models, delegate work or access a holdout.

## What changed our approach

Primary sources and pinned implementations checked on 2026-12-15.

| Evidence | Decision in this kit | Why the distinction matters |
|---|---|---|
| [Karpathy's autoresearch instructions](https://github.com/karpathy/autoresearch/blob/228791fb499afffb54b46200aca536f79142f117/program.md) fix each training run at five minutes and let the search continue indefinitely. | Keep per-run budgets. Also count attempts on the same question across sessions. | A bounded run can still be part of an unbounded search. |
| [Chandran et al. §III–IV](https://arxiv.org/html/2609.30541v1) describe repeated tweaks and evaluator failures in two recommender systems. One system triggered a review after five iterations of little improvement. | Start with five attempts without a decision change. Show blocked attempts separately. | Their window and score cutoff were empirical choices. We use a different signal. Test the window locally. |
| [Cai et al. §5.3](https://arxiv.org/html/2610.07447v1) compared fresh context, branching and both on 11 tasks. Their combination beat either alone on average. A [separate implementation](https://github.com/hetankevin/fork-and-flush/blob/6b78c09783029ba96aecd9ad44346cbd50322a2f/skills/fork-and-flush/scripts/control.py) divides a single budget across branches. | Preserve a factual handoff and challenge the incumbent with an alternative. | This cheaper habit has no measured equivalence to parallel search. A noisy best branch still requires fresh confirmation. |
| [MLE-STAR §3](https://arxiv.org/html/2506.15692v2) retrieves methods and uses component ablations to guide refinement. [Table 5](https://arxiv.org/html/2506.15692v2#S5) shows a validation gain alongside a test loss with leakage. | Inspect prior work before committing to a design. Test the suspected dependency locally. | A strong validation score can reward information unavailable at deployment. |
| [Recovering Wasted Compute §4](https://arxiv.org/html/2608.10424v2) reports that tuning guidance helped AIDE but could hurt ML-Master. Its [backtracking entry point](https://github.com/tingtang2/autoresearch-compute-recovery/blob/f9eab61e1fd70b7eaf228f1624b45af2378048e5/ThompsonSampling/AIDE/README_AIDE.MD) and [agent](https://github.com/tingtang2/autoresearch-compute-recovery/blob/f9eab61e1fd70b7eaf228f1624b45af2378048e5/aideml/aide/agent_backtrack.py) show where a search policy actually takes effect. | Check delivery and preserve the cause of a blocker across attempts. | The same flag on the stock entry point can have no effect. A broken implementation cannot disprove a method. |
| [Sakana's AI Scientist v3 pipeline](https://github.com/SakanaAI/AI-Scientist-v3/blob/b6a5bb2f4128e011c8b87faf2f4fc7520139a66f/docs/pipeline.md) recovers a task snapshot and cycle budget on resume and separates ablations from final scoring. | Freeze decision inputs for replay. Keep the original project stop condition and evidence gate. | The kit checks reported records. It cannot observe unlogged work or enforce a wall clock. |

## Find out if the process pays for itself

Use the [first ten matched decisions](DISCOVERY.md#learn-from-the-next-ten-decisions)
as an initial review. Compare the old local process and the new process on
the same eligible starting evidence, constraints and total budget. Alternate
order and keep the proposals independent where possible. Record both choices
before looking at later outcomes. For historical comparisons isolate each
cutoff, keep them out of live tracking and leave untried ideas unknown.

Track decision time including reading, downstream wasted compute, meaningful
gains per compute and premature rejections. Record a case where outside work
saved a run and one where the local idea survived scrutiny. Mark missing
examples as unknown. An increase in pivots or citations alone earns nothing.
If comparable decisions get slower without savings, or good ideas are
dropped sooner, review the trigger before the next cohort. Treat ten
decisions as an initial check. Superiority requires stronger evidence.
