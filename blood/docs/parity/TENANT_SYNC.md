# Local profiles, grants and offline changes

The trusted operator passes explicit absolute owner-only store paths to the existing
`--sync` and `--queue` commands. A Mac client and a headless adapter can use the
same profile and review queue. Neither a prompt nor a tool argument grants access.
Adapters must authorize the profile, device, channel and peer outside this CLI.
There is no account discovery, device pairing, background replication or installation.
Only pass synthetic data in process arguments during evaluation.

## Read scopes

After `--sync DB` use these operations.

- `own DEVICE` returns only eligible device-specific rows. `visible DEVICE` includes eligible global rows too. `device-split ''` counts up to 5,000 nonarchived rows by device. Shared in this diagnostic means no device constraint. Other authorization checks still apply. Ambiguous or invalid device scopes count as unknown.
- `scoped '{"device":"dock","channel":"team","namespaces":["work"]}' [ROOT_ID]` intersects every scope component. Supply empty fields to omit a grant. Unknown, duplicate or ambiguous dimensions are withheld. One namespace key (namespace, namespaces or domain) can name a string or up to eight names. Match is case-insensitive and any listed name qualifies. Device aliases follow the existing ASCII normalization. The optional root returns only visible graph neighbors. Both ends come from the same bounded 200-row snapshot. Python stringifies lists on some writer paths, so a list-shaped string is never interpreted as an array.
- `bridges '["home","other"]' QUERY` opts into a single authorized project pair per call. Only project-only rows in the named foreign project qualify. At most two bridges from 400 recent eligible rows, with at least three common terms and 60% shorter-set coverage. No implicit provider injection.
- `session-report ''` summarizes distinct nonblank sessions by unordered pair and up to 50 single-session examples. `sessions LEFT RIGHT` checks a single pair. Neither operation grants graph access or creates edges.

## Two-store fleet

Both ends explicitly run `--sync DB fleet-enable TENANT`. Use lower-case technical tenant names. Each enrollment creates a random local generation. The source owns the grants and reads remain local, with no copy of shared content at the recipient.

1. `--sync SOURCE fleet-preview RECIPIENT '["ID"]'` returns the exact content, participants and digest for local review. Only approved, current, unscoped technical semantic records pass. Finance tenants, account sources, protected rows, credentials, sensitive identifiers, active holds and imported v2 records are excluded. Sensitive content is withheld instead of offering automatic redaction.
2. `--sync SOURCE fleet-grant RECIPIENT '["ID","DIGEST","reviewer","reason-code"]'` rechecks the source, recipient and version under a source write lock. Actor and reason are bounded operator labels. A digest detects changes and does not authenticate a human.
3. `--sync RECIPIENT fleet-search SOURCE QUERY` checks current grants and exact record revisions against the read-only source. Returns layer and origin labels. No cache. The merge uses at most 200 recent candidates per store, simple token containment, 0.85 shared weight, six slots, three shared slots and 1,000 estimated tokens. Identical normalized local content wins. Archive, delete, correction, scope restriction or recall-set revocation suppresses a shared result on the next read. The source must be accessible on each call.
4. `--sync SOURCE fleet-audit TENANT` shows up to 200 grant receipts without bodies. `fleet-revoke DIGEST` withdraws one. Re-sharing needs a fresh preview and approval. `fleet-disable TENANT` retires a generation. Re-enrollment cannot resurrect old grants. Physical deletion cascades the source grant rows.

For a separate reviewed file transfer, use `--sync SOURCE export-v2 FILE '["origin","channel","ID"]'` for global records or `export-channel-v2` with the same arguments for a record already restricted to exactly that channel. A channel-only export rejects a missing, different, duplicate or composite scope. Both refuse active holds. The trusted operator must establish the same audience across profiles before authorizing a transfer. On the destination, run `review-v2 FILE SHA256`, inspect the returned record, then use `accept-v2 FILE TOKEN` to approve it. `--sync RECEIVER revoke-v2 LOCAL_ID ORIGINAL_SHA256` archives a received copy. `restore-v2` with the same arguments checks the original scope, content, acceptance and revocation history. The receipt remains consumed. This explicit receiver action cannot recall exported files remotely. Legacy v1 files never authorize import.

## Offline queue

Initialize one private SQLite queue per device and destination with `--queue Q init DB local` or `stage`. Local mode is for trusted operator writes only. Staging does not approve proposals. Queues bind both the exact destination path
and the oldest recall-set ID when the destination is available, otherwise on
the first drain. A fresh profile at a reused path is refused. A clone with
identical history is indistinguishable. Verify the first destination externally.

- `--queue Q enqueue TEXT` retains the existing 500-entry bound and stable semantic key. `--queue Q import-jsonl ABS_PATH` accepts a private Python queue into **stage only**. Default conversation / USER_STATED semantic rows only, up to 4 MiB and 500 lines, unparked, canonical content and matching keys. A bad line rolls back the file. Timestamps are not transferred and the input file is untouched.
- Before disconnecting, use `--sync DB offline-base ID` for an unscoped local Blood record. The revision binds the record, state, current version, content and recall set. While offline, use `--queue Q change '{"op":"correct","id":"ID","revision":"REV","text":"New technical statement."}'`. For reversible deletion use `archive` with empty text. Undo with `restore` and the fresh archived revision. Corrections retain version history. Stage queues refuse direct edits.
- `--queue Q drain DB` checks the destination and applies changes in order. Receipts commit in the target transaction before queue acknowledgement. Transient failures retry on the next drain. Conflicting revisions remain parked and block later rows. Inspect `conflicts ''`, then `retry KEY` after repair, or `withdraw KEY` to discard a stale queued intent before submitting a newly reviewed change. No last-writer-wins merge. Archive propagates through the common store on the next read. There is no distributed tombstone exchange between independent replicas.

## Evidence and limits

All nine sync-federation Python files were byte-identical in pinned d084c8c and main eb94fb5. The paired fixtures execute the pinned Python package. These commands run from blood/ with the prepared 0.0.19 compiler, pinned SQLite and the pinned Python interpreter on PATH, plus CORTEX_SRC pointing at d084c8c. On macOS use a physical temporary path for SQLite NOFOLLOW.

```sh
export TMPDIR="$(cd "${TMPDIR:-/tmp}" && pwd -P)"
locked() {
  python -c 'import fcntl,subprocess,sys
with open("/tmp/cortex-blood-port-build.lock","a") as f:
    fcntl.flock(f,fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
locked blood check --all-errors
locked blood build --release -o cortex-bin
for t in tenant_sync review_share offline federation layer_merge; do
  locked python -B "tests/parity/$t.py" || exit 1
done
python -B docs/parity/file_audit.py
```

The initial fixture passed a Python list through a writer that stores it as a string.
The test now seeds a real JSON array and covers invalid shapes. An initial macOS
MCP check rejected the /var alias. The physical path is required by the unchanged
MCP loader. The initial fleet preview exposed a SQLite nested JSON type mismatch
that is now covered by a full grant/read/revoke cycle.

The tests do not establish real-device authorization, Mac UI or Hermes hook wiring,
full Python command flags, cross-process authentication, distributed consistency,
per-read fleet audit, semantic ranking parity, arbitrary queue formats or provider deployment.
Keep these operations outside model-facing tools. A caller with raw file access can bypass the CLI.

### Local verification record

Blood 0.0.19 check and release build passed on macOS. All five focused scripts
above passed during this implementation, including the 48 paired merge selections.
All five scripts passed again on the final release binary after profile binding,
device-only reads, inventory and channel-preserving export. The export test
also checks active and released legal holds. The expanded tenant test simulates target commit followed
by queue acknowledgement failure, a profile replaced at the same path,
two independently enrolled recipients with the same tenant name, revoked
membership, a suppressed grant insert and re-approval after explicit withdrawal.
The generated inventory check matched all 427 rows. No full suite or live sync ran.
