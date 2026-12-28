# Context contrast lab — not linked into Cortex

Run in this directory with Blood 0.0.19: `blood check --all-errors`, `blood test --engine vm`, `blood test --release --engine native`. Require executed=10, passed=10, skipped=refused=0. Dev native linked incompatible TLS symbols here; release native and VM are separate checks.

Only fictional, already classified evidence. No database, natural language parsing, active personalization, permissions, inferred writes or model. Callers must provide a complete authorized slice, one style dimension, stable original episode IDs, revisions and a fresh nonzero epoch covering policy, data and membership. Never truncate to 128. The prototype cannot detect omitted rows or an incorrectly reused epoch. Preparation is quadratic, bounded to 128 entries. A prepared snapshot checks keys and version in constant work; this is not a measured end-to-end speedup.

Style 1 = short, 2 = detailed, 0 = withdrawn or abstain. Explicit corrections supersede inferred votes in the exact context. A one-turn choice does not mutate the snapshot. Experimental implicit floor: six distinct episodes and at least six sevenths agreement. No threshold calibrated on people. The 128 seven-choice permutations with repeated final events test policy consistency, not generalization.

`predict` tests two hypotheses only. With brief status for A and a detailed lesson for B, both task and project could explain the pattern. Brief status on B distinguishes them, predicting a detailed lesson for A. Reverse that third set of choices and the prediction reverses. Sixteen held-out combinations test both directions and both axes. No prediction for uncertain context, observed target, any explicit history in scope, ambiguous patterns or reused episode IDs across cells. Never inject these predictions. A project-by-task interaction can still fool this method: these are constrained hypotheses, not proof of preference. The 256 synthetic users in noise.blood follow exactly one axis with noisy choices: 92 correct, zero wrong, 164 abstentions. This is selective coverage, not perfect learning. Measure full routing and validation under churn before any integration.

## Mixed-context replay

The exhaustive test in [mixed.blood](mixed.blood) constructs all 16 binary
style assignments on two tasks and two projects. Each of four cells is held
out in turn. Each observed cell contains six distinct agreeing user episodes.
The comparator always chooses short on exactly the cases the predictor answers.
Neither policy scores abstentions as successes.

| Policy | Correct | Wrong | Abstained | Answered / total |
|---|---:|---:|---:|---:|
| Context contrast | 16 | 16 | 32 | 32 / 64 |
| Short on the same mask | 16 | 16 | 32 | 32 / 64 |

Every mistake came from a table with one exception to the other three cells.
The unseen interaction is indistinguishable from a single-axis rule on the
observations available. There is no measured advantage over the default on
this balanced synthetic population. Keep contrast predictions isolated.
