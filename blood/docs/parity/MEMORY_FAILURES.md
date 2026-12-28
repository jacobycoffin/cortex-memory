# How to investigate a missed memory

Start with a private copy. Keep the queries, labels and results for individual
cases outside the checkout. An agent can retrieve the right note and still
give the wrong answer. Evaluate those two events separately.

## Available now

1. Freeze a set of questions with expected memories. Group paraphrases
   together before splitting development and evaluation examples. Withhold
   recorded uses for those questions and remove future information when
   testing what Cortex could have known at a particular time.
2. Run [offline replay](EVALUATION_PORT.md#diagnose-missed-memories) with
   `diagnose_misses` enabled. Compare standard, personal and wider personal
   ranking on the same copy. Keep top-k and token budget fixed. A wider
   search can increase latency. Time separate runs without diagnostics.
3. Compare which cases were won and lost. A higher average can hide the loss
   of a rare correction. Score first-hit rank, missed obligations, inappropriate
   recall and incorrect use of old facts separately. Include questions where
   the correct action is to abstain.
4. Inspect visibility locally before changing ranking. An expired fact or
   another project's memory may be correctly absent. Never turn a hidden
   match into a hint, returned count or suggestion for the requesting agent.

## Experiments to run next

These are proposals. Each should start in shadow mode on separate copies.

| Failure | Experiment | What would justify shipping |
| --- | --- | --- |
| A renamed project disappears from search | Keep dated aliases with source citations. Try both current and previous names within the same authorized scope. | Better recall across renames without merging unrelated projects or reviving revoked links. |
| The agent mistakes repeated text for independent evidence | Group notes by original source. Replay a single mistaken claim copied into many summaries against a later direct correction. | Copying a note does not raise confidence. Current questions use the correction and historical questions retain dated provenance. |
| A commitment is remembered after the opportunity passes | Evaluate existing prospective items against explicit state changes, such as opening a particular project. Surface one reminder before the relevant action. | Measure missed triggers, irrelevant interruptions and duplicates. Completion and cancellation suppress further reminders. A reminder grants no permission to act. |
| A useful detail is lost during consolidation | Before a Sleep change, replay prior questions on two disposable snapshots, one with the proposed change. Compare recalled sources and dates, then test undo. | Block a change that loses protected facts, changes project scope, or cannot be reversed. Show specific regressions privately. |
| A result was retrieved but ignored or misused | Compare a response with and without the same evidence in a controlled offline task. Check whether the cited source supports the answer. | Better task outcomes and fewer unsupported claims, with the same context budget. A mere exposure earns no positive feedback. |

For the dashboard, distinguish retrieved, included, cited and independently
confirmed memories. Use a separate indicator for unknown outcomes. Animate
recorded events only. Suppress hidden sources and raw prompts. A private
comparison can show how a proposed change affects the same question.

Research references include [LongMemEval](https://arxiv.org/abs/2410.10813)
for updates, temporal reasoning and abstention, [LoCoMo](https://aclanthology.org/2024.acl-long.747/)
for long conversations, and [PM-Bench](https://arxiv.org/abs/2607.12385) for
delayed intentions. Local replay results are independent of these benchmarks.
