# Native storage handoff

The Python references remain unchanged. This increment targets the standalone
Blood executable on disposable, private v34 SQLite databases. The original
audit describes the imported snapshot. This note records subsequent work.

## One store per person and profile

The launcher selects an absolute, private database path. Use opaque local
identifiers. Never provide an account name, a secret or a bearer token.
After creating the store, bind its owner and profile once. A repeated bind
must match both values. The pair lives in one metadata row, so backups carry
the same identity. Binding an existing file labels its whole history. It does
not check who created those rows. Never bind a shared or mixed-origin store.

```sh
./cortex-bin --init-db "$DB"
./cortex-bin --write-db "$DB" bind-profile person-1 lab
./cortex-bin --read-db "$DB" profile ''
./cortex-bin --write-db "$DB" remember-record note-1 '{"owner":"person-1","profile":"lab","adapter":"hermes","session":"session-1","channel":"lab","source_ref":"turn-42","kind":"semantic","content":"The garden lantern uses a copper reflector.","until":""}'
./cortex-bin --read-db "$DB" versions note-1
CORTEX_BLOOD_CHANNEL=lab ./cortex-bin --write-db "$DB" correct note-1 'The garden lantern uses a steel reflector.'
CORTEX_BLOOD_CHANNEL=lab ./cortex-bin --write-db "$DB" revert-version note-1 "$PRIOR_VERSION_ID"
```

For in-process integration, call `profile_matches(db,owner,profile)` in the
same transaction as the read or mutation. `bind_profile_tx` and
`profile_record_tx` require the caller's writer transaction. The latter
verifies the pair again. Roll back on false. A missing profile reads as an
empty array. This interface is for a trusted local operator or launcher.
Identity is routing metadata. File permissions, admission, consent and the
provider's visibility checks still apply. Keep owner, profile, adapter,
channel and session out of model-controlled arguments. Existing generic
operator commands are file-scoped and do not require the pair. Adapters must
still wire their own profile checks and use the existing candidate review
path for automatic captures. No new MCP or Hermes permissions are enabled.

| Input | Stored lifetime |
| --- | --- |
| Working scratch | Refused by the durable writer. Keep in session memory. |
| semantic | Durable unreviewed claim. Use an empty until value. |
| procedure | Durable unreviewed procedure. No execution or automatic verification. |
| episode | Requires a future UTC validity end, such as 2099-01-01T00:00:00Z. Expiry excludes ordinary current provider recall and preserves history. |
| prospective | Requires a future UTC due time. Stores an open prospective item. The due time does not delete the memory or send a reminder. |

Adapter writes require a channel and source reference. The raw channel is
preserved for access checks. A folded term is for indexing only. Source type
records the adapter, and the default evidence category remains agent
inference. Correction and revert append versions. Revert copies only the
selected prior body of that same record. It retains the current scope,
validity, admission and source. Archive and restore use the existing
lifecycle log and legal holds. Raw operator reads can include expired rows.

## Recovery and indexing

* Use `--backup-db SOURCE NEW_PATH` or `--restore-db SOURCE NEW_PATH` for a
  full SQLite page copy. Existing targets are refused. In addition to
  physical integrity and foreign keys, the copy must pass metadata shape,
  mode, FTS row/content and feature frequency checks. A damaged or older
  store may need an independent forensic copy before explicit migration.
* On that disposable copy, use `--migrate DB apply schema --assume-copy`.
  Unknown versions or context modes abort. Upgrades repair missing FTS
  entries, missing feature sets, missing context terms and stale mode
  postings. They preserve stored restrictions and refuse ambiguous shapes.
  The registry's three named migrations retain their reverse operations.
  Schema rollback after a successful upgrade requires the original copy.
* Core Markdown and JSON restore remains a read-only eligibility plan.
  Known IDs of any length, including restricted or archived IDs, cannot
  redirect a restore to another record. Content fallback requires a unique
  active match across the store and the normal visibility fence.
* `--read-db DB missing-embedding-count MODEL` and
  `missing-short-embedding-count` count all outstanding active and cold
  rows without loading models or writing. ID previews remain capped at 500.
* The vault reader checks each descendant directory by descriptor and
  refuses links. Limits are 12 directory levels, 8192 entries, 128 path
  bytes, 64 KiB per note and 1 MiB total transport. Nested headings use
  their ancestry. Chunk limits count Unicode scalars. The vault stays
  read-only. Existing source edits invalidate stale embeddings.
* Simple explicit wikilinks in retained prose create evidence between the
  oldest eligible document chunks. Repeating an unchanged import preserves
  edge timestamps and weight. A missing or ambiguous target, a self-link,
  multiple links per line or an edit requiring removal of existing evidence
  refuses the whole apply transaction. Use the directory importer for links.

## Remaining audit gaps

* **store.py, store_read.py, cortex_records.py** — the typed interface is a
  subset of metadata, role classification, presentations and session cache
  invalidation. Unicode uses Blood simple case folding plus common expanding
  folds. Rare expansions, combining marks and Unicode-version differences
  can disagree with Python. Legacy transport and receipt hashes still have
  ASCII restrictions. No universal Unicode equivalence claim.
* **cortex_schema.py, migrations.py, scripts/migrations.py** — tests exercise
  constructed old shapes. Arbitrary historical files, partial postings,
  malformed timestamps, stale optional tables and custom triggers are not
  exhaustively covered. No implicit upgrade on read.
* **core_backup.py, scripts/core_backup.py, scripts/backup_restore_drill.py**
  — no automatic promotion or pinning from a document, scheduled backups,
  or in-place replacement. Restore plans still use bounded ASCII inputs.
* **backfill.py, scripts/backfill.py, scripts/backfill_embeddings.py,
  scripts/backfill_short_embeddings.py, runtime_path.py** — no inferred
  audience writes, Python sidecar discovery, long-running model jobs or
  macOS free-page gate. No live embedding execution was requested.
* **vault.py, vault_header.py, scripts/vault_header.py** — ASCII paths and
  heading labels, restricted Markdown and body filters. No complex wikilink syntax,
  automatic removal, reactivation, ambiguous same-slug movement, daily or
  procedural profiles, or rewriting source notes. Excluded directories
  are skipped without counting their descendants.

## Focused verification

From blood/ with Blood 0.0.19 on PATH, the prepared static SQLite library,
CORTEX_SRC at d084c8c95cda32f751a461fd72f43150e3ccfbcd and the pinned
Python environment, run the following. The recovery check also loads the
parent Python package from this checkout (base eb94fb5).

```sh
export TMPDIR="$(cd "${TMPDIR:-/tmp}" && pwd -P)"
run_storage_locked() {
  python -c 'import fcntl,subprocess,sys
with open("/tmp/cortex-blood-port-build.lock","a") as lock:
 fcntl.flock(lock,fcntl.LOCK_EX)
 sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
run_storage_locked blood build --release -o cortex-bin
for suite in storage_profile storage_recovery storage_vault storage_links storage_reports schema upgrade migrate edge_upgrade snapshot crud core_restore vault_storage vault_flags; do
  run_storage_locked python -B "tests/parity/$suite.py" || exit 1
done
```

## Evidence from this worktree

The release executable matched 193 schema objects and seeds, 21 CRUD
events, all three named migration round trips, page-copy WAL isolation,
legacy edge recovery and the bounded core restore comparisons. The new
recovery fixture removes FTS, postings and a column under a synthetic v21
marker. It injects ignored writes into features, terms, frequencies, schema
version and reversal ledger, checking serialized SQLite state after failures.
The v33 fixture compares repaired mode terms with an independent Python
reindex. Neither fixture is a historical production database.

Initial failures identified Darwin's /var alias in native writers, stale
mode terms after an audience change and a regex capture returning the
position of the last directory. All three were corrected and retested.
Nested vault tests compare chunk keys, hashes, text, provenance and tuning.
The link test compares decoded evidence with the pinned importer and
checks repeat stability, ambiguous aliases and rollback on ignored inserts.
All data is fictional. No live profiles, model services or deployment.

For the grouped checks, the same lock wrapper above ran the following
focused Python command once per group, releasing the lock between them.

```sh
storage_group() {
  run_storage_locked python -B -u -c 'import sys,runpy,traceback
sys.path.insert(0,"tests/parity")
failed=[]
for suite in sys.argv[1:]:
 print(suite)
 try: runpy.run_path("tests/parity/"+suite+".py",run_name="__main__")
 except Exception: traceback.print_exc(); failed.append(suite)
print("Failures",failed)
sys.exit(bool(failed))' "$@"
}
storage_group schema storage_profile storage_recovery upgrade migrate snapshot edge_upgrade core_restore crud storage_reports
storage_group storage_links storage_vault vault_storage vault_flags
```

Both groups passed (14 scripts). The four vault checks ran again after the
final vault-only changes for ancestor symlinks and legal holds. The other
ten checks ran before those last vault-only changes. The system-wide suite
was not run.
