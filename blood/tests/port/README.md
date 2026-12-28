# Blood integration checks

Target `eb94fb54efe14f58889847fbed42506450b9c485` on macOS, Blood 0.0.19.
The independent Python oracle and Rust CLI must be at `d084c8c95cda32f751a461fd72f43150e3ccfbcd`.
Use the offline toolchain, static SQLite with FTS5 from the pinned build, and
the existing Rust target containing `source`, `digests` and `debug/cortex-cli`.
The only listener in these checks is a temporary authenticated IPv4 loopback
dashboard. No provider answers, model downloads, profile discovery, installs,
external requests or policy activation are needed.

## Reproduce from blood/

Set D to the prepared toolchain directory. The following commands use its
existing read-only artifacts. Adjust the Rust target if prepared elsewhere.

```sh
export PATH="$D/bin:$PATH" CORTEX_SRC="$D/ref"
export CORTEX_RUST_TARGET="$D/../tmp.dW5SUKjQwm/clean/.blood/rust-target"
P="$D/pinned/bin/python"
umask 077
mkdir -p .native-lib
cp "$D/../tmp.dW5SUKjQwm/clean/.native-lib/libsqlite3.a" .native-lib/
"$P" -B docs/parity/verify_coverage.py "$CORTEX_SRC"
"$P" -B docs/parity/file_audit.py
"$P" -B tests/port/locked.py blood check --all-errors
"$P" -B tests/port/locked.py blood build --release -o cortex-bin
"$P" -B tests/port/track.py > .native-lib/port-coverage.tsv
"$P" -B tests/port/track.py --branches
"$P" -B tests/port/track.py --boundaries
"$P" -B tests/port/run.py crud cli_remember admission belief eval_metrics lifecycle audit unit_audit builtin_event entity reader headless refusal review_share viewer_metric batch procedure_report floor
"$P" -B tests/port/run.py cross_client context trace_stream
"$P" -B tests/port/run.py dashboard
"$P" -B tests/port/run.py learning
"$P" -B tests/port/run.py hermes
```

With no arguments the runner selects all 24 focused probes. Each takes the
shared advisory lock separately. Do not wrap the runner in another lock.
The initial direct CRUD test failed on the macOS /var symlink. The runner
resolves temporary paths physically and keeps SQLite's no-follow check intact.

## Read the tracker

The generated TSV joins all 427 original audit paths to 15 branch names,
their existing evidence, gaps and a representative subsystem probe. The
post-pin section adds 15 changed paths outside blood/ through the target
commit. Five production paths repeat deliberately. The remaining ten are
packaging and test changes assigned explicitly in track.py. A probe result
does not resolve a row. Branch ancestry does not certify behavior.

Review the deltas independently before changing the oracle. Storage owns
restore identity, unknown-context migration refusal, connection cleanup and
embedding backfill safety. Coordinate the latter with retrieval and operations
on tokenizers and optional embeddings. Recheck the two Rust test updates,
CLI proposal assertions and procedure time control with their respective owners.
The original audit, historical differences and gate ledger remain unchanged.

## Observed interfaces and limits

- The Hermes bridge uses the pinned Python plugin in a synthetic registry.
  The native reader opens the same private v34 database in fresh processes.
  This exercises the adapter boundary without starting Hermes or a menu app.
- Native built-in user events stage successfully. The generic writer cannot
  approve them. A single full proposal ID through the operator CLI preserves
  built-in provenance and supports undo. See the [installed Hermes smoke
  test](../../docs/parity/HERMES_HOST.md).
  Native MCP memory_stage supports review, then provider and lexical reads.
  The operator fixes a preference by undoing and rejecting its old proposal,
  then reviewing a distinct replacement. A near-duplicate wording was refused
  during development. This sequence is neither atomic correction nor an erase.
- Shadow compares ordered FTS IDs on an independent backup and verifies the
  candidate's data version. Failure midway through a batch leaves no first
  write. Restore refuses to overwrite the active store. A new copy from a
  post-withdrawal checkpoint passes integrity and foreign-key checks without
  reviving withdrawn memories. Older backups need a separate revocation
  replay policy before cutover. No live rollback or physical wipe was tested.
- Trust the launcher for database selection. Separate fixture files model
  profiles. Use the fenced provider for scoped reads. The operator dashboard
  and lexical diagnostics are privileged and cannot enforce tenant identity.
- Context compiles only the research policy and contract plus one Blood test
  in scratch. One-turn choices, conflicting revisions and withdrawal are
  isolated from production. Procedure streaks and namespace-limited due
  intentions are read-only diagnostics on seeded evidence. Scheduling,
  preference injection, automatic procedure execution and user benefit
  remain unverified. Greeting abstention is checked before injection.
- Dashboard uses --no-open without a GUI. It serves search controls and linked
  records. The test filters snapshot JSON, inspects an edge and explanation,
  rotates the token by restarting, and checks database bytes and data_version.
  CLI selection traces are observed separately, with silence when disabled.
  The current snapshot has no retrieval trace. Do not infer activation from
  aggregate pulse data. Viewer and observability still need a shared trace
  feed, explicit unavailable state, browser search/animation checks, and
  revocation of an open client. Linux and packaged Mac launch remain untested.
- The source scan covers top-level Blood and C process calls, the launcher
  and dynamic dependencies. It checks the exact self-launch arguments for
  the isolated attention worker and rejects other process launches. Only libSystem appeared on this Mac. SQLite
  is static, optional ONNX Runtime uses dlopen, and the Python harness and
  pinned Rust CLI are test dependencies. This scan cannot exclude arbitrary
  indirect calls or identify every statically linked language.

## Local integration order

Inspect --branches and review each exact tip against the target. Preserve
reference files. Check overlap in main.blood, reader.blood, package.blood,
schema and visibility fences before merging. Integrate storage and privacy
first, then admission, relations, retrieval, cognition, lifecycle and sync.
Follow with provider, CLI and service surfaces, then observability, viewer,
operations and evaluation. Rebuild and rerun the affected probes and each
owner's new tests after every merge. Repeat the focused matrix on the final
combined commit. Keep successful chat-backed P-CLI-01 and release parity open.

## Local evidence at eb94fb5

Blood check and release build passed. All 24 named probes above passed
across focused runs. The 15 sibling tips still pointed to the base at the
integration check, so this evidence covers the baseline and these fixtures
only. No sibling implementation was merged. The TSV contained 442 data rows
plus the header. The boundary scan passed on the Mac release binary.

An initial Hermes assertion incorrectly required zero ranked hits on the old
cue. The pinned feature extractor gives “copper” and the corrected sentence
containing “prefer” a shared ending (`tri:er$`). The final test checks for
the corrected ID and rejects obsolete text or foreign evidence even when
the old cue ranks the corrected record. After archive, recall must be empty.
The native lexical no-match contract returns exit 1 and a zero count.
