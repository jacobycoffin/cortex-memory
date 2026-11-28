# Cortex status: what works, what is broken, what needs a decision

Verified on the box on 2026-11-28. Every "works" line was exercised, not inferred; every "broken" line
names the command or file that shows it.

## Working

| Surface | Evidence |
|---|---|
| Dream cycle | `sleep_runs` 04:20 today, mode `apply`, completed, 400 episodes, 127 changes applied |
| Morning report | delivered 05:10 today (journal shows the message, no delivery-failure line) |
| Dashboard, Python | `:8100` → 200 |
| Service, Rust | `:8090` → `/dashboard.css` 200, `/api/pulse` 401 (auth gate, expected) |
| Headless view | `env -u CORTEX_DB cortex-rs pulse --once` → renders, exit 0 |
| Proposal inbox | `cortex-memory proposals` lists 109; retention dry run: 0 dangling, 0 stale |
| Cron watchdog | silent (no standing failures); scans every store, re-alerts, fails loudly when it can see nothing |
| Timers | 5: judge 30 min, health hourly, dream 04:15, report 05:10, retention Sundays |
| Pre-dream snapshot | 840 MB → 199 MB in 34 s, integrity-checked, keeps 3 |

## Broken, in priority order

**1. `dashboard.py` has 11 functions the repo does not.** `scripts/check_live_drift.py` reports them; the
morning report now prints the count every day. A repo deploy would silently delete the Jev
admission/prune runner that `dashboard.py` imports and the UI calls. Next action: port those functions
into the repo (18 defs, 655 interleaved lines) with the split UI intact — not a copy in either
direction, since each side owns work the other lacks. *Do not deploy `dashboard.py` until this is done.*

**2. The proposal queue has no consumer.** 109 pending, growing ~19 per night (association and
reinforcement), and 72 `context_review` rows have never been decided because nothing can decide them:
they are single-memory reviews with no counterpart to compare. Left alone this becomes noise that
buries the 18 rows that actually need a human. Needs a decision: which kinds may auto-apply with a
receipt, and which must stop being generated.

**3. Pruning was not running, and the threshold was never the problem.** *Corrected 2026-11-28: the
first version of this document said the cut was too high and only 7 of 3,535 candidates qualified. That
was wrong.* The last stored run was 2026-10-16 with `candidate_count` 0 — and running the pass by hand
at the same 0.25 threshold found **12 candidates** and proposed `cool` for 5. Three separate faults:

- `CORTEX_AUTO_JUDGE_ENABLED` (master switch) was off while `CORTEX_AUTO_JUDGE_PRUNE` (this pass's own
  flag) was on, and `_run_adaptive_pruning` returns **before** querying candidates when the config is
  disabled — so no run row was written and nothing reported the stall. Fixed: shadow is `apply=False`
  hardcoded, so its own flag is enough (PR #271).
- The judge unit loaded only `dashboard.env`; `auto-judge.env` was never read, so its endpoint/model
  were ignored.
- The endpoint pointed at `api.deepseek.com` with `DEEPSEEK_API_KEY`, which does not exist on the box.
  Now `https://opencode.ai/zen/go/v1/chat/completions`, `deepseek-v4.1-flash`, `OPENCODE_GO_API_KEY`.

First real shadow run: 12 candidates, 12 judged, 0 applied — 5 `cool`, 7 `keep`. The 5 cools were reviewed
and applied (each `active` → `cold`, reversible with `undo-pruning`).

**4. Procedure grading is thin.** 6 of 246 active procedures have ever been graded. `backfill_from_usage`
works; ongoing grading depends on usage outcomes reaching `procedure_outcomes`, and the second write
path (`label_task_outcome`, called only from the dashboard) still bypasses the bridge. A reconciler is
the right shape — two paths can record the same fact.

**5. `:8100` still serves the monolith.** The split UI assets (`dashboard.css`, `dashboard.js`,
`pulse.html`, vendor libs) exist in the repo and on `:8090`, not in the live Python plugin. Not a bug;
an unfinished migration, and it is blocked behind item 1.

## Corrections to earlier audit claims

Three findings from the auditor pass were wrong and would have caused damage if acted on:

| Claim | Reality |
|---|---|
| `brain_mechanics` passes dead ~6 weeks | **Running.** `meta` has `brain_mechanics:consolidation:completed_at` = today 12:45, plus pruning/schemas/weights at 00:44 |
| `memory_creation_feedback` has "a call site and no readers" | **Wired end to end.** `jev.py:657-658` reads the counts; `hermes_provider.py:1414` populates the session map. Zero rows is behaviour, not wiring |
| `edge_decay`, `recall_events`, `vault_header` are dead | **Live.** Operator scripts import them via `from cortex import <module>`, a form `grep 'from .<name> import'` cannot see |

The pattern: "no caller found by grep" is not evidence of dead code. Every deletion needs a second
check — run it, or trace the import form — before the first `git rm`.

## Deliberately not touched

- `relevance_pruning` stays: it is a data-lifecycle decision (item 3), not dead code.
- The 72 `context_review` proposals stay: they are valid, and the retention sweep no longer expires
  them (it treated a NULL counterpart as "dangling", which would have deleted all 72 on the next run).
