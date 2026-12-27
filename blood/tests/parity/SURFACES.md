# Local surfaces — integration evidence, not a replacement

Pinned Python tree `d084c8c95cda32f751a461fd72f43150e3ccfbcd`. The release built
from `4a9e789` had SHA-256
`4a6b7cbcfb2346348f7c633c1cfb70ff2495b9a3b123d949be894f976b478cb4`.
Only private disposable synthetic stores. No installed profiles, hosted inference or external transport.

```sh
export PATH="$TMPDIR/b019/tool/usr/lib/llvm-18/bin:$TMPDIR/b019:$PATH"
export LD_LIBRARY_PATH="$TMPDIR/b019/tool/usr/lib/x86_64-linux-gnu"
export CORTEX_SRC=../cortex-reference
export ORACLE="$TMPDIR/cortex-blood-rust-oracle/debug/cortex-cli"
export CORTEX_BLOOD_MODEL="$HERMES_HOME/models/bge-small-en-v1.5"
export CORTEX_ORT_LIB="$HERMES_HOME/cortex/pydeps/py3.14/onnxruntime/capi/libonnxruntime.so.1.32.0"
bash tests/parity/run-local.sh
```

Requires the isolated oracle dependencies used by REQUESTS.md plus local Chrome
and Python websockets for the browser test. The browser test uses a throwaway
profile and `--no-sandbox` for root in this environment; synthetic inputs only.
First suite failed because the Chrome port file existed before it was populated.
After waiting for an actual page endpoint: three individual passes, then the final
expanded suite passed 22 Blood tests, manifest verification and 66 scripts.
These include benchmark drivers, **negative** oracles and inventory scripts. This
is not 66 independent parity gates. No performance claim. See DIFFERENCES.md.

## Selection and access

All paths below must be absolute private regular files, in a trusted disposable
directory. DB is an existing v34 store (`--init-db DB` creates a new one).
There is no home directory probing or automatic migration in these new modes.

* `CORTEX_BLOOD_DB=DB ./cortex-bin --mcp` or `./cortex-bin --mcp --db DB`
  selects the direct SQLite contract. `CORTEX_BLOOD_WRITES=yes` explicitly
  enables direct writes. No DB selection retains the existing log MCP.
  `--mcp --provider cortex DB` still uses the narrower staged-write contract.
  Keep these distinct: the direct interface can see its own unreviewed writes;
  provider prefetch must never inherit that exception.
* `./cortex-bin --db DB COMMAND ...` selects the operator CLI. See
  [the command ledger](fixtures/cli_commands.json). `harness-contract` also
  works without `--db`; it prints the portable policy, not installed hooks.
  `review approve|reject PREFIX` acts on one eligible local creation proposal;
  `proposals` lists Sleep candidates only. Do not mistake either for the other.
* `--queue Q init DB local|stage` binds a new SQLite queue to the destination
  path before DB needs to exist. `--queue Q enqueue TEXT`, `--queue Q status`, `--queue Q render`,
  `--queue Q drain DB`. Stage for provider use. Only a separate local operator
  review admits it. Delivery commits the replay receipt in DB before acknowledging
  Q, so interruption cannot repeat a write. Inspect `remaining` and `stopped_on`.
* `--sync DB set-device ID DEVICE` only narrows scope. `visible DEVICE`,
  `neighbors DEVICE ID` and `sessions LEFT RIGHT` are explicit operator queries.
  `export NEW_FILE JSON_ID_ARRAY` writes private JSONL and a separate checksum
  manifest. No implicit all-rows mode. `verify FILE` compares a nonempty private export (up to 4 MiB) to its adjacent manifest. `projects PROJECT` reports aggregate scope counts, with cross-project recall disabled. No import, transport or remote reader.
* `--db DB dashboard --port PORT --no-open [--allow-review]` requires a fresh
  random `CORTEX_VIEW_TOKEN` (32–128 alphanumeric, underscore or hyphen characters)
  from the operator environment. Enter it locally, not in a URL. Linux loopback
  tested. No cookie or persistent login. The authenticated view is a trusted
  operator's full-library diagnostic, **not** a provider or a tenant-safe page.
  Do not expose, proxy or activate it. The C shim only handles socket I/O;
  Blood parses requests and owns authorization, data, HTML and review decisions.

## Evidence and boundaries

| Script | Matched or verified | Not established |
|---|---|---|
| `surface_inventory.py` | 49 pinned surface files; all 58 parser names accounted for; rejection probes leave data_version unchanged | All 58 names now have routes, **all classified partial**. Rejection probes are not positive coverage or proof of parity. |
| `console.py` | 78 comparisons to real `cli.main`, exit codes and parsed JSON or exact text, including scoring trend, quality, refinery, learning export, plain status, score reasons, panel, preset filters, harness, inbox, reports and `explain` | Not 78 distinct commands; not all option combinations or error messages. |
| `commands.py` | Store audit including a broken FTS index, recall set health, trace/filter summaries, feedback, write ledger, vault and four review report projections | Report readers are not workers. Semantic, schema and reconsolidation proposal tables empty in these fixtures. |
| `surfaces.py` | All five public tool schemas equal the reference; three in read mode; persistent remember/repeat, search projections, brief text, stats subset, prefix archive, refusal and separate operator review | No cross-channel parity; see the negative core test. No equality claim for generated IDs, scores, clocks or full envelopes. |
| `offline.py` | Matching initialized queue rendering under a competing writer, queue keys, duplicate behavior and inserted content/kind/state; failed middle row resumes in order, wrong target rejected, replay after undo cannot re-admit | Not Python JSONL queue interchange, multi-node replication or a background worker. |
| `federation.py` | Device-visible rows, neighbor exclusion in both directions, conflict without overwrite, scope merge, session counts and distinct-session admission; masked JSONL objects, project counts, native and Python verification, tamper and permission checks | No fleet promotion, cross-project bridge, import or authenticated device identity. |
| `viewer.py --browser` | Snapshot stats except path/bytes, displayed row/edge fields, `store.explain` object, unchanged read version, HTTP 401/403/413/409, action change, stale preview, confirmation and replay; Chrome unlock, as-of and entity history, report, decision → memory → back, count, search, follow, back, lock, no horizontal overflow at 390 and 1200 px | Not the complete dashboard, password/account flow, phone, watch, pulse or a visual fidelity sign-off. |

`views.py`, `entity.py`, `provider.py`, `lifecycle.py`, `pruning.py`, `prompt.py`,
`paired_hits.py` and `provider_boundary.py` also ran. Their operator projections
are not necessarily routed through the same user interfaces as in Python.

For the verification lane: preserve P-SEC-01. P-SEC-03 and P-PROV-03 remain
unchanged. Do not count the manifest's baseline labels or passing helper scripts
as an integration sign-off. The additional MCP scope conflict is independent of
continuity: it occurs even with no accesses or sessions to resume.

## Resumed operator integration

Use `./cortex-bin --db /absolute/disposable.db …` only. Operator views can
show records that are not eligible for recall. Dates, floats, ASCII text rules,
limits, local provenance, presentation text and generated identifiers can differ.
This is a list of positive scenarios, not a list of fully ported modules.

* `console.py`: empty and populated `decision-log`, `attention-learning`,
  `neighborhood-report`, `learning-dataset` (JSON or `--jsonl`; optional `--include-text` only for
  approved, current, unscoped technical memories and identical linked remembered
  proposal bodies; any denied item refuses the entire selected batch), `scoring-trend`, `quality-report`, `refinery-report`,
  `refinery-summary` and `refinery-shadow`. Compares JSON including rates,
  week and split membership; validates rather than equalizes generated times.
  Quality uses the default policy and only counts the telemetry hygiene rule.
  Shadow reranks the local lexical/feature pool, not graph/ONNX candidates;
  supported case is unscoped current retrieval. Do not treat the report as
  evidence for promoting a policy. Learning metadata and IDs are private.
* `decisions.py`: independent synthetic stores and actual Python CLI. Approval,
  explicit large-change confirmation, rejection, stale baseline refusal,
  rollback and factory reset of persisted weight profiles. **`weight-proposals`
  can write**: a ten-observation regression restores the previous weights;
  an abort on history insert leaves the previous profile active. The native
  ranker still uses factory coefficients. `procedures-sync` resolves usage
  and fallback labels, skips conflicting grades, previews by default and
  deduplicates a repeated `--apply`. `maintenance` logs even a preview;
  `--apply` rolls back state if logging fails. `--read-db DB retention` stays
  read-only. Nondefault retention policies are not supported.
* The same script proves proposal feedback and rejection, reviewed relationship
  extension and reversal, abstraction from three examples and reversal, stale
  semantic skip, keep-separate, two-source merge and undo. Scope, protection,
  legal holds and existing unrelated evidence restrict writes. A trigger on
  lineage insert rolls back the result, its indexes and both source changes.
  No text supersession, protected override, existing-edge reinforcement,
  semantic link-only decision or complete source snapshot migration. Negative
  feedback requiring reversal of applied schema or reconsolidation is refused;
  use explicit operator undo for supported actions. No bulk approval.
* `sleep_cycle.py`: `sleep` runs shadow; `sleep --mode apply --apply` and
  `sleep-undo ID` exercised on disposable files. Old episode replay, co-use
  deduplication (three tasks, two witnesses), repeated shadow, one applied
  association, weak-edge decay, cooling, conflict on a later edit and repeated
  undo. Shadow consumes bookkeeping. One transaction per cycle, no model
  reflection, default thresholds only. No dirty dependency repair, scoped
  corpus, or active retention/connection policies; not every summary, graph
  rule or error report is matched. Native lifecycle also records versions.
* `mechanics.py`: paired `auto-judge` disabled, quiet, enabled with no work;
  `brain-mechanics` already-running, awaiting Sleep, completed shadow pruning
  with no candidates, and not-due. A nonempty pruning pass that needs a
  model fails without updating its completion stamp. **No model caller**:
  pending eligible judgment, due non-pruning jobs and remote engine options
  are not implemented. No timer installation. Do not count quiet returns as
  proof of an adjudicated memory.
* `vault_storage.py`: `vault-index DIR [--apply]` uses a flat owner-controlled
  directory, simple ASCII H1 notes up to 64 KiB each and 1 MiB total. Compared
  plans, audit and stats except file bytes/path across first scan, no-op and
  a revised section. Rejects symlinks and apply by omission; no recursive,
  wiki-link, arbitrary Markdown, reactivation or missing-file sweeps. Mixed
  credential apply leaves only a refusal receipt. `notes_io.c` bounds reads.
* `password_reset.py`: `dashboard-password [--username NAME] [--auth-file ABS.json]`
  rotates a private version-1 auth file in an owner-controlled directory next
  to a disposable database by default. The pinned verifier accepts generated
  passwords, rejects the previous password and session, and interoperates
  across resets. The test never prints passwords. The CLI intentionally
  returns a temporary password to the operator; never send it to logs or MCP.
  `auth_io.c` provides entropy, platform PBKDF2 and atomic file replacement.
  **The Blood viewer still uses the environment bearer, not that file**;
  reset does not change a running viewer token. No cookie/session sign-off.

## Unsigned or excluded behavior

P-CLI-03 remains unsigned: the direct MCP brief withholds channel-only facts
from a caller supplying no channel; the pinned oracle exposes one. No change
to P-PROV-03 channel retention or continuity injection or P-SEC-03 erasure.
P-SEC-01 receipt-only refusal remains approved. A queue conflict stops replay
and retains the entry and its successors. Python's constraint branch increments
`parked_now` but does not append that entry to `remaining`; Blood does not
copy this loss behavior. The SQLite queue is not JSONL interchange. No import
or multi-node consistency claim. No production, remote services or private data.

## Viewer read contracts

`GET /api/snapshot` includes `decision_log` (latest 160), `attention_learning`
and `refinery` in the same read snapshot. `GET /api/attention-learning` serves
the default projection. `POST /api/history` requires the same bearer plus the
exact origin and JSON content type, even when review writes are disabled.
Example body: `{"since":"1900-01-01","until":"2099-01-01","entity":"Beacon"}`.
The dates are midnight UTC; use an empty string for no entity. The returned
`believed` set is bounded to 50, `learned` and `retired` to 100 each in the
open-left closed-right interval. The entity timeline is all-time, not filtered
by that interval. `viewer.py --browser` compares all four projections with the
pinned source and checks actual rendered rows, invalid dates, authentication,
origin denial and 390/1200 px overflow. The first new comparison caught the
Python `isoformat()` millisecond-to-microsecond difference, now normalized for
v34 offset timestamps. This is an operator interface, not channel authorization.
