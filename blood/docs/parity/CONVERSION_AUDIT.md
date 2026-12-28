# Blood conversion audit

**Verdict: incomplete.** The native executable can run without linking Python or Rust.
Hermes can keep its Python plugin interface. Blood must receive writes and
execute recall without routing through the Python Cortex engine. The installed
product also includes separate clients and tooling. The [file inventory](file_audit.tsv) maps production files to
evidence and gaps. Counting mapped files or passing probes cannot establish parity.

## What was exercised

- [Frozen replay](EVALUATION_PORT.md) accepts graphs and checks a connected fixture
  against the reference with and without recorded use. It returns aggregate metrics.
  Replay on a snapshot containing later outcomes is retrospective. A held-out query
  can influence its own ranking through the stored access history.
- The [Hermes smoke test](HERMES_HOST.md) loads the bridge in an isolated Hermes
  profile and exercises the native worker. It does not switch a user's provider.
  The synthetic host additionally checks recovery of closed foreground and warm
  pipes. An empty result from an unapproved store is expected.
- Query plans now start from restricted access events, candidate IDs and edges
  before checking memory visibility. Supersession excludes null references before
  computing the set of replaced IDs. Preserve those restrictions when tuning.
- The feedback fixture checks the reuse of corrected memories on used and helpful
  receipts. The Sleep fixture compares nonempty summary signatures and statuses.
  The existing Blood string terminator already supplies the separator between IDs.

## Integrated paths and release checks

- The [isolated Hermes installer](HERMES_HOST.md) supports install, backup,
  upgrade and rollback. The host exposes search and staged remember. The
  model test exercises optional native BGE scoring and vector backfill.
  The isolated gateway test exercises startup, registration, staged capture,
  review, search and undo with a local synthetic platform. Configured review
  processes embed approved records after commit. Verify upgrades and real
  platform delivery separately before switching providers.
- The cross-client fixture checks recorded use, source groups, duplicate
  passages and near-miss pairs. Explicit years use year-end validity. Undated historical replay uses no assumed year.
  Test historical queries and less common Unicode casing against independent
  labels. Keep exploratory small samples out of the release gate.
- Feedback now includes confirmed and validated events. Pruning preview
  and proposals exclude ineligible rows before scoring. Recorded chat
  admission and pruning exercise successful parser paths with invented
  fixtures. No remote judgment service was contacted.
- `--migration-status ABS_DB [ABS_BACKUP]` reads the migration ledger and
  optionally checks the backup. Apply and reverse remain copy-only.
  A preflight cannot demonstrate successful recovery on a deployment.
- The cookie daemon serves read-only snapshot and memory detail without a
  Python upstream. Detail is withheld when the full history cannot be shown.
  Set `CORTEX_DASHBOARD_TRUSTED_PROXIES=127.0.0.1` only behind a loopback
  proxy that overwrites both client address headers and restricts direct
  access. Otherwise forwarded addresses cannot change the login throttle.
- `--sync ABS_DB fleet-use` accepts a JSON object on stdin with `query`,
  `session_id` and `results` containing `id`, `score` and `layer` (local or
  shared). It returns local hits and records shared usage in the tenant store.
  A failed ledger write rolls back. Search alone leaves the ledger unchanged.
- The Mac smoke test exercises setup validation, bearer authentication and
  service health. Verify interactive accessibility, lifecycle controls and
  non-bearer client sessions separately.
- Hosted CI checks inventory and Rust. Blood execution requires the pinned
  compiler on PATH or a matching archive at `BLOOD_COMPILER_URL`. A skipped
  native job provides no release evidence.

Keep synthetic fixtures in CI. Keep personal databases, labels and per-case
results outside the checkout. A provider switch requires separate deployment
verification and must preserve approval, scoping and undo behavior.
