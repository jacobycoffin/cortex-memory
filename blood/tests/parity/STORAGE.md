# SQLite storage handoff — local, synthetic only

Reference `d084c8c95cda32f751a461fd72f43150e3ccfbcd`, schema 34. This updates
the original inventory for the **storage boundary**; it does not certify the
whole Cortex application or redirect the TSV CLI/MCP to SQLite. No live paths,
model changes, new channel records, provider injection, or permanent erasure.

## Reproduce

From the repo root, using only scratch stores (the tests create and remove them):

```bash
export PATH="$TMPDIR/b019/tool/usr/lib/llvm-18/bin:$TMPDIR/b019:$PATH"
export LD_LIBRARY_PATH="$TMPDIR/b019/tool/usr/lib/x86_64-linux-gnu"
export CORTEX_SRC=../cortex-reference PYTHONDONTWRITEBYTECODE=1
set -e
blood --version
blood build --release -o cortex-bin
blood test
for t in test_log.py test_storage.py test_native_mcp.py tests/parity/{schema,migrate,upgrade,crud,transactions,snapshot,vault_storage,storage_reports,write_db,consent,reader,graph,views,erasure_oracle}.py; do printf '%s\n' "$t"; python3 -B "$t"; done
git diff --check
```

Blood 0.0.19: release built, 18/18 unit tests and all 17 scripts above exited
zero. The 17 storage entries in the 427-file manifest matched their pinned SHA-256
values. The executable uses SQLite directly; Python supplies fixtures and expected
results, never the runtime path. See `tests/parity/` for exact comparisons.

## Storage commands and gates

* **P-STO-01** `--write-db DB OP ID VALUE` supports `remember`, `remember-project`
  (ID `project:key`, not a channel), `correct`, `archive`/`restore` (value `manual`),
  and `link` (value is the other local ID, same project, symmetric `related`).
  `--read-db DB get ID` returns zero or one decoded record in an array. `crud.py`
  checks 21 events against Python after each step, including one duplicate per
  project, two corrections, repeated archive, edge reinforcement, versions,
  context, features, frequencies, presentations, decisions and access events.
  Independent clocks compare nullability, generated IDs are mapped or excluded,
  symmetric edges canonicalized. Cross-open get, versions and neighbors compare
  actual values, including timestamps. Ordered FTS and feature queries are in
  `reader.py`. Raw FTS alone is not MemoryRetriever (13/30 orders differ).
* **P-STO-02** `--init-db DB` is exclusive, private, WAL. 193 non-internal
  schema objects compared, plus seeds, integrity and FK checks. `--migrate DB
  apply schema --assume-copy` is an explicit atomic upgrade, not a registry
  entry. A populated v33-shaped copy with earlier missing columns, old review FK,
  missing postings/context and a non-covering index was compared to Python on
  reopen. Backfill runs inside the transaction. `upgrade.py` checks repeat and
  injected rollback. `migrate.py` compares apply, repeat, reverse, failed apply and
  reapply of all three ledger entries. Do not reverse migrations on real stores.
* **P-STO-03** `--write-db DB batch atomic JSON` accepts 1–128 technical
  `[op,id,value]` triples (64 KiB max), validates decoded entries first, then
  uses one immediate transaction with per-record savepoints. A failed member
  aborts the batch. `transactions.py` compares constraint codes on the two
  schemas and checks actual writer failure on a trigger, malformed header,
  truncated database, competing writers, WAL reads, busy timeout and rollback.
  After external commits, refresh Python's cached FTS metadata via MATCH and
  independently check integrity on a new connection. The TSV tail test remains
  separate in `test_storage.py`.
* **P-STO-04** `--backup-db SOURCE NEW` / `--restore-db SOURCE NEW` preserve
  committed WAL rows, versions, FTS, edges and audit history (`snapshot.py`).
* **P-STO-05** `--write-db DB vault-note NAME.md TEXT` takes supplied Markdown,
  never discovers or opens a vault. `vault_storage.py` compares two sections
  with VaultIndexer. Unchanged bytes leave `data_version` unchanged; an edit
  keeps both IDs and adds one version. A missing section fails without changing
  existing records. The whole note passes the receipt gate before hashing.

## Manifest boundary and intentional differences

| Source inventory | Native storage behavior and limits |
| --- | --- |
| `store.py`, `store_read.py`, `cortex_records.py` | SQLite facade split among storage, sqlite, reader, writer, features and views. Private absolute paths only; JSON projections instead of arbitrary SQL. Operator-supplied local IDs and OK/error status rather than UUID tuple or Python exception. Duplicate updates the first matching local record, not an alias. Archive is reversible. No editing arbitrary Python-owned records. No automatic admission: default semantic claims only, not every metadata combination, role heuristic, presentation length or quality rule. ASCII write hashing only; Unicode reads are not full case folding. Session-local Python cache triggers are not installed on short-lived Blood connections; external readers use SQLite data_version. |
| `cortex_schema.py`, `migrations.py`, `scripts/migrations.py` | Schema, column repair, v26 review rebuild, v34 covering index, registry ledger and reversal. Unlike Python, no implicit upgrade; reject missing, malformed, zero or future markers rather than overwriting them. Tests cover the described composite fixture, not every historical file. Legacy inference, classifier, edge evidence and policy recompilation are not part of structural migration. |
| `scripts/backup_restore_drill.py`, `core_backup.py`, `scripts/core_backup.py` | Full SQLite snapshots plus `--read-db DB core-members ''` (pins and promotions). Not a Markdown exporter or an authorization to promote or re-pin records from a file. |
| `backfill.py`, `scripts/backfill.py`, `scripts/backfill_embeddings.py`, `scripts/backfill_short_embeddings.py` | `backfill-plan ''` returns the default 500-row plan without creating Python's optional tables. `missing-embeddings MODEL`, `missing-short-embeddings MODEL`, `texts IDS_JSON`, `short-texts IDS_JSON` supply full/short inputs. No inferred scope writes, live jobs or model execution. `storage_reports.py` compares these and core membership with the Python APIs. |
| `vault.py`, `vault_header.py`, `scripts/vault_header.py` | Supplied simple ASCII Markdown with distinct top-level headings and regular semantic sections up to 1600 bytes. Import time replaces filesystem mtime. No directory traversal, nested-section reconciliation, wikilinks, missing-file sweep or ambiguous header rewrite. `vault-headers ''` compares the default header report on normalized note text. |
| `runtime_path.py` | No Python sidecar or import-path manipulation in Blood. |

P-SEC-01 overrides Python: refuse the entire credential-bearing entry, receipt
only. Pin/hold checks remain in place. Local corrections invalidate old vectors.
P-SEC-03 and P-PROV-03 remain unchanged; see `docs/parity/DIFFERENCES.md`.
Only operator storage was tested; these commands are not a production migration
or provider activation procedure.
