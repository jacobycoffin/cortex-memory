# Offline learning and preference replay

Local branch based on eb94fb5. The 46 cognition entries in file_audit.tsv
remain the historical baseline. This addendum describes new coverage and
remaining limits. The Python reference modules in those rows are unchanged
from d084c8c to eb94fb5. Main adds connection cleanup on schema failure and
uses a fixed clock in the procedure bridge test. Both oracle runs below use
fresh databases. No harness hooks, provider calls, live profiles, automatic
promotion or Sleep changes.

## Contract for Mac and headless callers

The same release binary exposes these operator-only JSON array results via
`--read-db DB OP ARG`. Use an absolute path to a private synthetic schema-34
store. An empty argument means the empty string. An invalid request fails
without an answer. Callers own authentication, evidence classification,
completeness, audience isolation and stable identifiers. Never put private
text in process arguments. There is no active policy or native app wiring.

* `person-shadow` accepts a numeric JSON matrix for one person and one style
  dimension. The header is [person, project, task, day, one_turn]. Every other
  row is [person, project, task, original_episode, revision, day, source, value,
  outcome]. Use positive IDs, revisions and day numbers. Both project and task
  may be zero together for an explicit global preference. Values are 1 short,
  2 detailed and 0 withdrawn or no request. Sources are 1 explicit user rule,
  2 user choice, 3 assistant output and 4 retrieval. Outcomes are 0 unknown,
  1 confirmed by the user and 2 harmful. Supply only complete authorized data
  within 128 rows and the 8192-byte reader bound. Do not truncate.
* A one-turn override leaves history intact. Exact context precedes global.
  Explicit revisions must be ordered across that context. Withdrawal blocks
  fallback. The latest grade replaces its original episode, including a
  retraction. Project A choices cannot influence project B. Assistant and
  retrieval rows add no support. Stable episode identity is mandatory across
  sessions. A caller relabeling an echo as a new user action cannot be detected.
* With no explicit rule the experimental floor is six distinct confirmed choices,
  five fresh-equivalent votes, at least 6:1 weighted support and no recent harm
  on that value. Each vote starts at 64 units, halves every 30 days and expires
  at 180. These thresholds are provisional. The result always has shadow=true,
  a basis, value and support_units. Never inject a tentative choice. Example
  input `[[7,1,2,100,0],[7,0,0,5,1,90,1,1,0],[7,1,2,6,2,95,1,2,0]]`
  yields context value 2. The isolated [contrast experiment](../../research/preference/README.md)
  has no runtime connection to this replay.
* `influence-check` accepts [content, response, object_value] for supplied ASCII
  technical evidence. It combines exact value, anchors, token overlap and
  weighted feature similarity. A score alone never supplies a verdict.
  `outcome-report` takes an empty argument. Weighting stays disabled.
* `belief-stale` accepts a memory ID. It subtracts the stale penalty before
  clamping and applying authority. `authority-shadow` accepts up to 128
  [subject, predicate, category, source_type, score] arrays with scores in
  [0,1]. It preserves input order and returns only scores and cap flags.
* `calibration-report` takes an empty argument. It measures per-kind Brier loss,
  coverage and guarded ceilings over at most 20,000 memories. It follows the
  Python proxy labels including historical reverted corrections. A used record
  is a proxy for calibration only. Do not infer task success from it.
* `weight-evidence` takes an empty argument. It measures the 13 signal means,
  counts and separation for selected candidates with explicit influence, using
  the last seven days of the newest 50,000 traces. Compare signals by name.
  Only simple technical task labels and well-formed typed snapshots are covered.
  `procedure-rank` accepts an ISO instant and orders the top 20 recorded
  procedures by confidence then identifier. Technical labels only. Use after
  the existing procedure sync. Decimal ties, malformed dates, Python coercion
  and arbitrary identifiers remain outside these comparisons.
* `regret-on` and `regret-off` accept kind or kind:days (1 through 36500).
  A custom window changes the preview only.

## Manual transactions

Use `--write-db DB OP ID VALUE` from a trusted local operator. The writer
expands Darwin's system /var and /tmp aliases with the existing reader helper
before NOFOLLOW. It does not resolve arbitrary symlinks. The new learning
actions require active primary unreviewed global standalone Blood-local rows
without pins, protection, holds or validity dates. Undo expects a superseded
original. All use the existing immediate transaction and content refusal gate.

* `dispute-open A B` marks an unordered pair. `dispute-win WINNER LOSER` sets
  winner.supersedes_id atomically. `dispute-undo WINNER LOSER` clears the exact
  link and reopens that dispute. `dispute-close A B` closes without a winner.
  Only disputes with the Blood operator reason can be resolved here. Repeated
  opens cannot overwrite a resolved winner. Dependent facts stay dirty on undo
  so revalidation is conservative.
* `self-correct TARGET MESSAGE` requires a strong marker and explicit target.
  It creates a separate unreviewed local correction, versions the old state
  and records provenance in both directions. Weak, empty and duplicate
  replacements fail closed. `undo-correction TARGET NEW_ID` requires the exact
  unmodified replacement and retained membership. Find NEW_ID in the private
  self_corrections ledger. Undo keeps the audit rows and clears the link so
  direct current search can see the original again. Python retains that link.
  No automatic target selection, inferred approval or provider delivery.
* `record-strength ID manual` and `record-polarity ID manual` classify the
  current local body. Repeating updates one row. No automated backfill.
  `log-abstention ID task:score:threshold` records a shadow comparison only.
  Session-bound or actual abstentions cannot be overwritten.
* `batch atomic` accepts an array of [outcome, ID, task:verdict] string tuples
  using the existing outcome contract. A bad ID rolls back the whole batch.
  Resubmitting the same task replaces its verdict. Use only IDs actually used.

## Outstanding work

No inference transport, generated judgments, proposal application, adaptive
reconsolidation, live score changes, arbitrary outcome detail, automatic
lesson authoring or procedure recommendation. Prior audit limits still apply
to recall planner overrides, metacognitive enforcement, citation history,
fact-family formation, derived fact maintenance, full provenance, prompt
delivery, staleness scheduling, correction mining, cluster-level adjudication,
scripts and broader scopes. No claim of full product parity, real-user gains,
latency, cross-device integration or safety for deployment.

## Reproduction

Run from blood/ with Blood 0.0.19, D pointing to the prepared toolchain,
the pinned Python source at $D/ref, and the pinned SQLite archive under
.native-lib. The lock wrapper below reproduces the per-command build lock.
The script's default arm checks the oracle SHA. Its --main arm then loads
this checkout's Python modules in the same synthetic isolation.

```sh
export CORTEX_SRC="$D/ref"
cat > /tmp/cortex-cognition-lock.py <<'PY'
import fcntl,sys,subprocess
with open('/tmp/cortex-blood-port-build.lock','a') as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 sys.exit(subprocess.call(sys.argv[1:]))
PY
run_locked() { python3 /tmp/cortex-cognition-lock.py "$@"; }
run_locked "$D/bin/blood" build --release -o cortex-bin
run_locked "$D/pinned/bin/python" -B tests/parity/person_learning.py
run_locked "$D/pinned/bin/python" -B tests/parity/person_learning.py --main
for suite in write_db belief preference; do
    run_locked "$D/pinned/bin/python" -B "tests/parity/$suite.py" || exit 1
done
(
    cd research/preference
    run_locked "$D/bin/blood" test --release --engine native
    run_locked "$D/bin/blood" test --engine vm --timeout 60
)
```

Initial writer checks failed on Darwin's /var path. The identical fixture
passed on the canonical path, then passed on /var after sharing sqlite_path
with the reader. The existing write_db check passed 103 refusals after that
fix. The isolated lab passed 10/10 on each engine, with zero skips and
refusals. The mixed replay tied the fixed baseline with 16 correct and
16 incorrect at 32/64 coverage. The other 32 cases were abstentions.

The release build and both person_learning arms passed. The checks include
correction marker extraction, a forced mid-transaction rollback, duplicate
body refusal, pinned and stale replacements, hold checks in both pair orders,
symlink refusal, episode duplication, decay, conflicting revisions, project
changes, explicit withdrawals, abstention replacement, evidence-only scoring,
and parity of the calibrated report and signal values. The existing belief
test passed task replacement, source ceilings, trust, stability and inert
retrieval. Only focused checks were run.
The preference regression passed 87 classifications, eight CLI checks,
40 revival reports and the cap check.
