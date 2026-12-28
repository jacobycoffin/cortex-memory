# Native observation interfaces, version 1

The implementation targets the local v34 store. All 20 `observability` rows of
`docs/parity/file_audit.tsv` were compared byte for byte between main
`eb94fb5` and oracle `d084c8c`. They matched. The historical audit remains a
record of the imported snapshot. These additions do not establish full parity.

## Viewer integration

An authorized local host may call `search_activity(db,ctx)` from Blood within
a read snapshot. Obtain ctx from the trusted process launch via
`access_context()`. Keep the database path and both audience fields out of
browser input. The same read-only projection is available headlessly through
`cortex-bin --batch "$DB" activity ''`. This shares the existing named launch
gate (`CORTEX_BLOOD_WRITES=yes`, `CORTEX_BLOOD_CHANNEL`,
`CORTEX_BLOOD_SESSION`). The activity operation opens the store read-only.
A host should expose only this operation to an authorized dashboard. Never
expose a generic batch or SQL endpoint. No web server or menu bar is required.

The object contains `version: 1`, `events` in chronological order, and `gap`.
The snapshot covers at most 32 recalls from the last five minutes for the
exact channel and session. A gap of `no_history`, `no_recent_activity` or
`truncated` explains absent or incomplete history. Each event has a fresh
128-bit random `handle`, `age_ms`, `surface`, `elapsed_ms`, `stage_ms`,
`candidates`, `selected`, `rendered`, `reported_used`, `outcome`, `slots`
and its own `gap`. A slot contains only a one-based rank and nullable
rendered and reported-use flags. There are at most 32 ranks per event on
native data. No query, text, location, ID, user-supplied label or absolute
timestamp is needed for animation.

Use (handle, rank) as a key for a node in the current authorized snapshot.
Discard that map on refresh, disconnect or audience change. The handle
cannot fetch a memory. For a richer viewer, the authorized host can associate
the ranks with its own in-memory turn result before serialization. Never
resolve a client-supplied durable ID or join across snapshots by rank.
The feed is a snapshot, with new handles on every poll. It has no cursor or
exactly-once delivery. A model response is not required to see a search.

The four measured intervals cover candidate retrieval and filtering (`fts`),
scoring, selection and rendering. They do not partition all elapsed time.
Provider rendering means building the structured evidence returned to a
client. Actual downstream injection and use are unknown (`downstream_unknown`).
Batch `rendered` means included in the prepared block. A pending turn reports
null usage and `awaiting_feedback`. Once finished, zero means the harness
reported no use. A missing trace or timing carries a gap. Do not infer use,
correctness or confidence from an animation or the number of retrieved rows.
The pre-existing opt-in numeric stderr JSONL is independent of this feed.

## Private operator and evaluation

Use `cortex-bin --read-db "$DB" OP ARG` on an absolute, owner-only path. Pass
an empty argument unless specified. `observation_report(db,op,arg,size)` is
the embedded equivalent, where size is the main file length in bytes. Each
successful query returns a one-element array of versioned objects. A missing
turn returns an empty array. These are store-wide operator views, **not**
audience-scoped browser routes. Their outputs exclude durable identifiers.

| OP | Contents |
| --- | --- |
| observe-turn | ARG is a private task ID. Up to 1,000 candidate decisions with normalized reasons, graded scores, source and scope categories, confidence, correction lineage flag, prior experience, rank, reported use, answer citation and outcome. Unknown values stay unknown. |
| observe-events | Lifetime ranked/citation counts and component coverage over the last 200 traces. |
| observe-receipts | Latest 200 receipts, offered, used, share and zero-use turns. |
| observe-effects | 90-day access events, repeated unused injections, lifetime capped use boost and resolved outcome totals. A model of benefit requires additional evidence. |
| observe-history | An optional private memory ID selects its 90-day effects. Empty ARG ranks ten influential rows among up to 4,000 used memories and shows the twenty most frequently injected but unused rows with at least five injections. Outputs omit identifiers and queries. |
| observe-health | Seven checks with status and worst verdict. Latency and abstention use 500 rows. Storage growth uses the observed memory lifespan. Missing data may yield unknown. |
| observe-timing | Newest 512 timed runs. Excludes cache hits, separates allowlisted counters, reports p50/p95/max and stage p99. |
| observe-phases | ARG is a JSON array of recorded phase samples within the 8 KiB CLI limit. Nearest-rank p50/p95, maxima, skipped rows and strict default budget breaches for recall, write, prune and consolidate. |
| observe-storage | File and page sizes, free pages, dbstat including index ownership, triage estimates and 30/90/365-day projections based on four tables' last 30 days of inserts. Unknown table names are grouped under other. |

The storage projection requires SQLite dbstat. The pinned macOS archive
supports it. Estimates follow Python's character count and 320-byte overhead
convention. Archiving alone does not free space. Projection uses logical
page count, which may differ from file size with WAL. No vacuum or sweep runs.

## Local CLI phase measurements

Set `CORTEX_BLOOD_PHASES=stderr` to receive one JSONL record per measured CLI
operation with version, phase, duration_ms and ok. Explicit candidate tracing
takes precedence if both modes are enabled. The phase report accepts the
resulting records as an array. File routing and retention belong to the host.
The measured calls are batch begin and remember, provider recall after preload,
write-db, and lifecycle prune, cli-prune, shadow and consolidate. A rejected
operation can be timed with ok false. Validation before dispatch is excluded.
The reporter includes refused samples in duration distributions.

History follows the oracle's 90-day scoring policy. Each used event contributes
one point, each linked tool call two, and each newly formed association one
up to 200 associations. Session counts use the largest per-event distinct
count. Absent optional ledgers contribute no evidence. Ties at the sample
boundary use memory ID for deterministic selection. This report cannot infer
causation and never changes ranking.

## Persistence and attribution

Named, write-enabled provider searches and batch begins share a transactional
trace writer. The provider keeps its existing technical-query guard. Empty
retrievals can be recorded. Greetings, warming, read-only searches and trials
do not enter this writer. The top ten and selected candidates retain full
components. Others keep graded signals and describe dropped information.
Ranked events and top-five breakdowns join on task. Triggers reject updates
and deletes of events. A failed trace write aborts the transaction.

`--batch "$DB" finish` retains the existing explicit used IDs and outcome
contract. For optional independent answer evidence, `--batch "$DB" receipt`
takes a JSON array of task ID and answer. Keep these inputs private, including
process arguments. The existing citation detector checks only rendered,
unchanged, provider-eligible memories for a marker or five-word match.
Selected but withheld rows stay unused. The result contains offered, used
and unused counts. The answer and matched phrase are never stored. A repeated
identical attribution is idempotent. Contradictory replacements fail closed.
No receipt is generated without a recorded selection. `--batch "$DB" write-receipt`
takes one to three remembered IDs as a JSON array, and returns unique
six-character handles only for this launch's own writes. Handles are private.
They confer no authority to edit or delete a memory.

Exact text retention is off by default. With `CORTEX_BLOOD_REPLAY=yes`,
nonempty batch blocks without separate constraints are saved with their
rendered IDs and SHA-256. The next eligible capture prunes Blood-owned rows
older than 30 days for that channel and session only. The existing private
`--read-db "$DB" replay TASK` verifies the digest before returning the block.
The digest detects changes and does not authenticate the store. Erasure
previews and transactions include replay copies referencing targeted IDs.
Immutable events retain identifiers internally. This does not purge backup
copies, historical private access logs or legacy traces. Never publish raw
replay, private operator exports, usage tables or command arguments.

## Remaining boundaries

* The host still owns dashboard authentication, transport and animation.
  Other search entry points need trusted audience wiring to emit scoped
  events. Live worker probes, Hermes installation and device tests are outside
  this offline slice.
* Constraints are excluded from replay until the renderer supplies their
  complete identity list for erasure. There is no new replay browser or
  scheduled pruning job. The existing access and usage tables can contain
  private queries. Numeric telemetry and these reports omit them.
* Phase measurement covers CLI boundaries only. No automatic profile file,
  per-process log rotation, background workers or MCP phase stream is enabled.
  Timing excludes arbitrary counter names and numeric strings. SQLite decimal
  rounding may differ from Python at half ties.
* History deliberately omits raw query samples and free-form digests.
  The usage boost is diagnostic only. Write handles do not
  parse free-text corrections or mutate by prefix. The existing versioned
  edit and reversible lifecycle paths remain authoritative. The observation
  views implement fixed, privacy-safe shapes rather than the full legacy
  private serializers. No legacy CLI aliases or automatic migration.

## Reproducing the focused checks

Use the supplied Blood 0.0.19 toolchain directory as D and the prepared
pinned SQLite archive. From the repository root on the shared Mac, run each
command under its own lock. The canonical private temporary path avoids
macOS SQLite NOFOLLOW rejecting the /var alias.

```sh
cd blood
export PATH="$D/bin:$PATH" CORTEX_SRC="$D/ref" TMPDIR=/private/tmp
mkdir -p .native-lib
cp "$D/../tmp.dW5SUKjQwm/clean/.native-lib/libsqlite3.a" .native-lib/
obs_run() {
  "$D/pinned/bin/python" -c 'import fcntl,subprocess,sys
with open("/tmp/cortex-blood-port-build.lock","a") as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
obs_run blood check --all-errors
obs_run blood build --release -o cortex-bin
for suite in observability trace_stream audit batch provider erase observation_history observation_phases
do
  obs_run "$D/pinned/bin/python" -B "tests/parity/$suite.py" || exit 1
done
```

The observability fixture uses independent Python readers for the stored
events, breakdowns, replay and receipts. It compares the seven health
statuses, cache exclusion, counters, component coverage, write handles and
phase budgets, and exercises transaction rollback, erasure, corrupt rows,
receipt conflicts, retention, audience separation and activity limits.

On the shared arm64 Mac the type check, release build and all six focused
scripts above passed. The first batch attempt used a /var temporary path
and failed on the greeting before retrieval. It passed on /private/tmp,
including retry and rollback. The numeric stream regression exercised 23
traces. The provider regression used the macOS network-denial sandbox.
The erase regression covered held successors, rollback, restart and ID
reuse. No full system suite, installed service or live history was tested.

The follow-up release build passed the type check and the two additional
scripts for history and phase measurement. The observability and trace_stream
scripts also passed again on that build. History was compared against the
pinned archaeology reader with and without optional ledgers. The phase test
measured a real write, provider recall, shadow consolidation and refused prune
on a disposable database. It verified disabled tracing, candidate stream
priority and compatibility with the Python phase reader and budget summary.
