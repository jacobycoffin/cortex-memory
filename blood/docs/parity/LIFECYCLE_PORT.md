# Offline lifecycle handoff

Base `eb94fb5`, pinned oracle `d084c8c95cda32f751a461fd72f43150e3ccfbcd`.
The 48 Python files and scripts tagged exactly `lifecycle` in the base audit
were compared by Git with the oracle. There were no changes. The store diff
closes a failed schema initialization. The related newer core backup changes
belong to the storage lane. The historical audit and gate ledger remain intact.

This implements part of the lifecycle backlog. It does not activate a timer,
a profile, a provider, or a new default memory policy. See the parent project's
Brain Foundations and Integration documents for the separation between turn
capture, offline processing and reviewed changes.

## Interface for headless clients and Mac integration

Use an explicit, private v34 database. New operator calls use
`cortex-bin --lifecycle /absolute/path OP [ARG]`, with one JSON array on
success. Rejected operations exit 1 without stdout. All changes in one call
share an immediate transaction. These commands are for trusted local
operators. They can return identifiers and must not be exposed as unrestricted
model tools. Existing `--read-db` diagnostics still have no mutation authority.

| OP | ARG and effect |
|---|---|
| replay-schedule | Optional count, 0 to 5000, default 50. Return scores, reasons, signal breakdown, exclusions and deferrals. |
| due | Optional count, default 2, clamped to 1 to 5 within the accepted range. Return IDs and dates of open commitments due now. |
| commitment-done, commitment-abandon, commitment-reopen | Existing prospective ID. Update status and state together, preserve versions. Reopen only an unchanged closure. |
| expiry-assign, expiry-review, expiry-undo | Memory ID. Classify by kind and optional volatility, acknowledge, or restore the last unchanged assignment. Dates use UTC seconds. No automatic expiry. |
| enqueue | One active or cold ID. Duplicate queued work is idempotent. A parked item can be retried. Done rows stay done as in Python. |
| idle, sweep | No argument. Check four activity sources, 600 seconds of quiet and a one-hour lock timeout. Busy returns run=false. An allowed sweep processes up to 500 queued rows against a shared shadow feature pass, with three attempts before parking ineligible rows. Review the dry run in consolidation_runs and consolidation_members. No automatic merge. |
| regenerate | Named consenting operator. Inspect up to 50 recent pending candidates, preserve stale claims and sources under a retired signature, and stage up to six eligible replacements from the first 200 qualifying edges. Use summary-drift for aggregate preview. |
| undo-regenerate | Run ID. Refuse reviewed replacements or forgotten sources. Restore the pending candidates and retire their replacements in one transaction. |
| forget-period, forget-entity | Explicit UTC month, date or date interval, or literal technical entity. Return an expiring envelope and eligible IDs. The visible primary population is bounded by the existing impact filters. |
| forget-apply | JSON object with envelope and nonempty ids array. Recheck visibility, state, hash, expiry, holds and ladder protections. A duplicate, changed or unknown ID rejects the entire batch. Versioned tombstones, one receipt, no deletion. Use restore with each ID for explicit restoration. |
| propose-orphan_strand | One operator-selected ID passing the normal 0.25 pruning cutoff. The proposal must go through apply-pruning before it affects the graph. |
| regret, regret-restore | JSON object with memory_id and numeric score. Clamp score to [0,1]. Deliberately store an empty query. Only restore eligible archived or actively stranded rows. |

Sleep stays outside the inference path. Run `--db DB sleep` in shadow by
default. Apply still needs both `--mode apply` and `--apply`. Existing
`proposals` review and `sleep-undo` remain separate. Dirty dependencies
produce pending repair proposals only. The local writer's versioned correct
operation feeds these proposals. The replay view checks current primary
membership, applicability, scope, state, supersession, dirty and stranded
flags, holds and commitment closure. A separate review path still identifies
ambiguous context-dependent items without making them replayable. It filters both historical co-use and
new episode evidence before graph writes. It is an internal offline filter,
not provider authorization. Explicit apply also honors operator denial
and policy filtering at an unchanged evidence count. This is deliberately
stricter than the reference apply path, which checks only earlier applied
counts. Sleep undo requires an unchanged version and update timestamp. Summaries are extractive proposals with citations,
never automatically recalled facts.

The public `--db DB apply-pruning ID` and `undo-pruning ID` now support
orphan_strand. Both audit snapshots must agree, new edges win on key
collision, and stale or held rows fail closed. The offline shadow failure
ledger honors the per-run and proposal caps. Admission still owns transport.
**P-CLI-01 remains blocked.** No matching authorized chat recording was
available. No test supplies a chat reply or substitutes a Jev decision.

## Verification

From blood/ with D pointing at the supplied toolchain, copy the supplied
pinned SQLite archive to .native-lib/libsqlite3.a first. Each command takes
and releases the shared advisory lock separately.

```sh
export CORTEX_SRC="$D/ref" TMPDIR=/private/tmp
locked_lifecycle() {
  "$D/pinned/bin/python" -c 'import fcntl,subprocess,sys
with open("/tmp/cortex-blood-port-build.lock","a") as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
locked_lifecycle "$D/bin/blood" check --all-errors
locked_lifecycle "$D/bin/blood" build --release -o cortex-bin
locked_lifecycle "$D/pinned/bin/python" -B tests/parity/lifecycle_port.py
```

The focused runner includes paired CLI, review, replay, retention, rollback,
summary drift, impact and missing-credential tests plus new synthetic cases.
It exercises current main behavior through the identical audited reference
files. It does not test an installed Hermes instance, a Mac UI, production
data, a live model, or the whole system.

## Development evidence

Blood 0.0.19 check and release build passed on macOS. All 13 focused
fixture scripts passed in one run. The proposal CLI checks covered atomic
rollback, link denial, stale undo and repeated undo. The final replay case
preserved context review and excluded superseded and operator-denied pairs.

Initial operator fixtures rejected Darwin's /var alias before proposal creation.
The lifecycle and Sleep paths now use the existing restricted path conversion.
An initial strand apply failed on an ambiguous reason column. The final SQL
qualifies the strand reason. A compiler check caught an immutable loop borrow
and a fixed-array JSON conversion while normalizing summary excerpts. The
replacement uses an owned copy and a typed vector.

The focused fixtures check two copies of strand edge snapshots, a newer edge
winning on reversal, a conflicting snapshot refusal, an operator correction
with two preserved versions, and an expired, protected or changed forget
target. They compare replay plans and missing-credential limits with Python
and verify that old helpful usage cannot reintroduce suppressed sources.

## Remaining work by audit family

- Sleep, priority, proposals, journal and diff still lack full adaptive policy,
  trial, journal and reporting parity. No remote reflection, automatic repair,
  durable wall-clock scheduler or general cross-scope processing. Replay
  planning is separate from the existing episode cursor. Historical raw
  episodes are not scrubbed by a tombstone. Explicit review, stale source
  retirement and provider visibility checks remain necessary.
- Queue draining uses a bounded shared feature pass, without Python's arbitrary
  callback or foreground time budget. Unexpected SQL failures roll back the
  sweep. Semantic consolidation, A/B experiments and night-wide rollback
  still need model evidence and integration. Existing feature-run undo is
  independent. No live generalization quality claim.
- Summaries and summary regeneration cover pending bundles only. No automatic
  approval, free-form synthesis, arbitrary summary-node rewrite or retraction.
  Replacement of an unchanged pair is a native extension to the Python
  retirement step because v34 enforces a unique source signature.
- Forget previews do not expand graph neighbors, rerun arbitrary retrieval,
  accept foreign envelopes or override protections. Literal entity matching
  and whitespace handling retain the port's restricted text rules. Forget
  ladder, restore, dormancy, retention and receipts lack all custom policies,
  family aging, compacted-index reconstruction and receipt purging.
- No new automatic core block construction, core history/diff rendering,
  voice transformation, demotion/promotion, decay-class ranking, compaction
  deletion, interference merge, rejection learning or learned-fact undo.
  The corresponding script wrappers are not drop-in replacements. Expiry
  backfill and commitment creation/rescheduling remain outside this slice.
- Model-driven pruning application stays disabled. Scheduled nonempty
  provider passes, explicit transport overrides and arbitrary provider
  answers remain unverified. The CLI failure ledger is independent of the
  local operator proposal path.
