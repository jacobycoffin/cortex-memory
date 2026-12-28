# Offline Hermes host

The scoped comparison uses parent main `eb94fb54efe14f58889847fbed42506450b9c485` and oracle `d084c8c95cda32f751a461fd72f43150e3ccfbcd`. All 14 Python files assigned to `provider-hermes` in the audit were byte-identical at those revisions. Dependencies can differ. Only the pinned tree is executed as an oracle.

## Integration boundary

Use an explicitly supplied private v34 database, absolute binary path, trusted channel and session. The bridge performs no profile discovery, installation or network requests. The optional plugin registers the bridge when Hermes loads it. The Python class exists because Hermes calls Python methods. A synthetic example appears in `tests/parity/hermes_host.py`. The same callbacks run without a display.

1. Construct one `OutputHooks()` per host and pass it to each `BloodProvider(binary, db, channel=..., hooks=..., **options)`. Route the host output callback to `hooks.transform_llm_output(response_text, session_id=...)`. The caller owns that hook. No global Hermes manager mutation occurs.
2. Call `initialize(session_id)` for a primary agent. Read `system_prompt_block()` separately from the per-turn evidence. A missing binary, refused configuration or inaccessible database yields empty context. An optional single-worker queue accepts `queue_prefetch(query)`. Warming opens an independent native process, touches candidate pages and never selects evidence or stores a query. Busy submissions are dropped. TTL zero disables warming. There is no retained answer cache.
3. Call `prefetch(query)` before inference and inject its result as fallible evidence. One outstanding turn is allowed. A valid empty context still needs sync. A different session cannot consume the pending result. The first turn may resume the latest visible session in the same channel within 72 hours. Legacy unlabeled accesses are excluded. Foreground retrieval uses global approved technical evidence only, current validity, primary membership and no unresolved preconditions. The host does not inherit framework-local visibility of unreviewed writes.
4. The output dispatcher removes recognized model-authored legacy or trace receipts, adds a rendered count once per turn and optionally links a real task ID and asks for a grade. No provider answer is synthesized. Call `sync_turn(user_content, assistant_content)` on the completed response. It strips the footer, resolves usage, records a normalized episode, and optionally stages semantic proposals in a single transaction. Literal lexical overlap of at least two distinct terms and 18% of the smaller vocabulary supplies conservative attribution. This is observational evidence. It does not establish causal influence.
5. Subsequent sync can grade the last attributed turn using explicit grade tokens, unambiguous conversational signals or a single unique eight-character reference. The transaction rechecks channel, session, shown IDs, body, revision, eligibility and prior outcome. Current-turn failure rolls back previous feedback too. Switching or ending a session closes the pipes and attempts to finish outstanding usage without credit. A crash or stale pending snapshot may leave unresolved usage. The Python bridge reinitializes on a failed pending sync without replaying the answer. Direct protocol users must do the same. No pruning, consolidation or approval occurs on shutdown.

The stdio protocol is trusted host traffic, never a model tool. Launch `cortex-bin --hermes-host ABSOLUTE_DB` with `CORTEX_BLOOD_WRITES=yes`, `CORTEX_BLOOD_SESSION` and `CORTEX_BLOOD_CHANNEL`. The first newline-terminated JSON object supplies all fields of `HermesConfig`. A valid handshake returns true. Subsequent lines are three-string JSON arrays. Each gets one JSON value. Null means no transformation or a refused operation. Frames are bounded at 64 KiB.

| Event | Two argument strings | Result |
| --- | --- | --- |
| system | empty, empty | system block |
| warm | query, empty | success flag |
| search | query, empty | evidence without changing turn attribution |
| prefetch | query, empty | evidence text |
| output | response segment, empty | replacement or null |
| sync | user, assistant | recorded flag and staged count |
| capture | role, content | staged count |
| add or replace | user or memory, content | pending flag |
| end | empty, empty | finish without credit |

The bridge supplies typed defaults. Top k is 1–6, token budget 120–4000, and optional receipt URLs accept a simple HTTPS authority and path. Query strings, credentials and fragments are rejected. `include_profile` is off by default. When requested it compiles up to five visible active pins or constraints within 640 characters, separate from turn attribution. Never pass the unfiltered operator preamble, floor, continuity or compiler output into an agent. Automatic capture defaults off here and requires the explicit private channel. Built-in add and replace mirror pending agent proposals. Remove by text stays refused. Conversation capture uses the existing local semantic review envelope with operator remember and undo. Episodes and usage queries are private local data. Channel labels on access records do not partition the episode table. Use separate private stores for different people.

## Remaining parity limits

- The isolated smoke test does not verify production gateway registration, package-manager upgrades, general YAML editing, fleet, general tool outcome capture, project inference, learned token budgets, concurrent pending turns, multi-session cache, arbitrary dashboard URLs or remote services. No default activation or performance claim.
- The optional profile reuses clause and prompt compilation, with a stricter pool than the operator projections. General always-on floor injection, unrestricted project counts, all prompt sections and adaptation to arbitrary system/version metadata remain outside this host.
- No full structured attribution, creation reinforcement, task co-use edges, automatic maintenance or stale-task reconciliation. Auto-capture is limited to bounded standalone technical semantic proposals. Other kinds require separate review paths. No support for blind removal or direct approval. Revocation between selection and sync can refuse resolution.
- Drift and verifier scripts retain the synthetic preflight, snapshot and lexical symbol checks documented in the audit. No live interpreter discovery or general AST comparison.
- `--paired-values CSV_A CSV_B` extends the binary gate with ordinary decimal inputs up to 4096 values, five integer digits and nine fractional digits. Default paired resampling only. No policy replay, automatic activation or evaluation of real histories.

## Evidence boundaries

The synthetic host compares the exact linked receipt and grade hint with the pinned Python hook. Its remaining assertions exercise native behavior against expected database effects, including a warm-only read, single-segment emission, audience filtering, review followed by undo, duplicate sync, revoked targets, credential refusal and clean SQLite integrity and foreign-key checks. The test scans for the synthetic credential in a separate process because closing raw database descriptors in the SQLite-owning process can drop POSIX locks. It resolves the temporary path before exercising the older operator write CLI on macOS. No real prompt, tool result or remote decision is needed.

The paired gate checks 30 binary cases and 18 decimal cases. Decisions, reasons and endpoints match the pinned defaults on these inputs. Decimal means allow 1e-14 absolute or relative error because Python versions can use compensated summation. This is algorithm verification, not evidence that a memory policy improves user outcomes.

All 14 focused scripts below passed on the Mac with Blood 0.0.19. This includes 68 configuration previews, 41 floor blocks, 84 prompt objects, six symbol comparisons, two expected isolated loader failures and a forced episode-write rollback with recovery. The initial fixture had failures at built-in staging, macOS path handling, decimal parsing and the raw SQLite scan. The final checks passed after the fixes described above and in the test code. That comparison did not exercise the installed Hermes loader.

## Optional private-profile plugin

Hermes keeps its existing Python provider interface. The registration shim in
[`hermes_plugin/`](../../hermes_plugin/) forwards requests to a native Blood
process over local pipes. Blood owns admission, storage, ranking, feedback
and review. This plugin is for a dedicated private, single-user Hermes profile.
Do not use it in a shared gateway. Its channel is fixed to `private`.

From the repository root, use an existing, dedicated profile directory with
mode 0700, the release binary and an initialized private v34 copy. Supply
absolute paths. The installer leaves activation and config.yaml alone.

```sh
bash scripts/install.sh --blood install --home "$PROFILE" --binary "$BINARY" --db "$COPY" --auto-capture
bash scripts/install.sh --blood backup --home "$PROFILE"
bash scripts/install.sh --blood upgrade --home "$PROFILE" --binary "$NEXT_BINARY" --db "$COPY" --auto-capture
bash scripts/install.sh --blood rollback --home "$PROFILE"
```

Rollback restores the plugin and its path settings. Keep the prior binary
at its own versioned path. Memory data and binaries are outside that backup.
The installer refuses an unmanaged plugin. Use the same optional flags on
upgrade to keep capture or semantic retrieval enabled.

Hermes loads a Python adapter that registers `cortex_memory`. Its `search`
action returns eligible evidence without replacing the current turn's
pending receipt. With capture enabled, `remember` stages a proposal.
Blood handles storage, ranking and the admission decision.

For semantic search, pass both `--model-dir "$MODEL"` and
`--ort-lib "$ORT"` on install or upgrade. Use a trusted absolute path to
the ONNX Runtime library and the pinned quantized BGE directory. The
default remains lexical and graph retrieval. To populate missing vectors
in an authorized private copy, run the following maintenance command.

```sh
CORTEX_BLOOD_MODEL="$MODEL" CORTEX_ORT_LIB="$ORT" "$BINARY" --backfill-vectors "$COPY" 64
```

The limit is 1–256 successful inserts. The command skips ineligible rows,
checks the text again under the write lock and never replaces existing
vectors. Each insert commits separately. Repeat until embedded reaches zero.
When the process performing review has both absolute model paths in
`CORTEX_BLOOD_MODEL` and `CORTEX_ORT_LIB`, Blood attempts to embed newly
approved eligible memories immediately after commit. Configure the review
process separately from the Hermes plugin. The database decision survives
a missing model or an embedding failure. Use backfill for recovery.

### Isolated gateway verification

Run `tests/port/gateway_hermes.py` with the installed Hermes interpreter
and the Hermes source root on PYTHONPATH. The test skips package-manager
relaunch and dependency activation. It starts the real gateway runner
with a temporary profile and synthetic messaging adapter, checks provider
discovery, stages a memory, verifies approval and undo through tool search,
then stops the runner. This leaves production routing and delivery untested.

For manual installation, place `hermes_plugin/__init__.py`,
`hermes_plugin/plugin.yaml` and `hermes_bridge.py` together under
`$HERMES_HOME/plugins/cortex/`. Keep that directory private. The plugin uses
the same name as the legacy provider, so use a fresh profile for testing.
Place a private `blood.json` alongside those three files, with absolute paths
to a trusted release executable and an initialized private v34 database.

```json
{"binary":"/absolute/path/to/cortex-bin","db":"/absolute/path/to/copy.db","auto_capture":true}
```

Enable `cortex` in the profile and set `memory.provider` to `cortex`.
Setting `auto_capture` to false disables both automatic conversation capture
and mirroring of built-in writes. With capture enabled, a successful built-in
add or replacement becomes a pending proposal. Failed and staged tool calls
do not enter this path. A replacement does not delete the original memory.
A text-only removal does not authorize an archive. Hermes may still keep its
own built-in copy. Only approve a proposal after checking its content.

```sh
cortex-bin --db "$DB" review list
cortex-bin --db "$DB" review approve "$PROPOSAL_ID"
cortex-bin --write-db "$DB" review "$PROPOSAL_ID" undo
```

The last command reverses an eligible operator decision. A single full proposal ID is required. Prefixes, batch approval, viewer
approval and generic writer approval do not extend to built-in proposals.

## Installed Hermes smoke test

From the repository root, use a Hermes checkout and its interpreter. Build
`blood/cortex-bin` first. Run in a separate process because the test changes
its working directory and environment before importing Hermes.

```sh
PYTHONPATH="$HERMES_AGENT" "$HERMES_AGENT/venv/bin/python" -B blood/tests/port/live_hermes.py
```

This test creates a temporary plugin, profile and synthetic store. The real
loader and memory manager exercise capture, approval, queued prefetch,
cross-session recall, attribution and undo. This does not activate a gateway.
Before initialization, `is_available()` checks local files. Once initialized,
it reports whether the host pipe is live. A timed-out pipe is replaced on
the next valid turn. The failed operation is never retried automatically.
A healthy host can return empty context when all memories lack approval.

## Focused reproduction

From the repository root with the shared read-only toolchain in D, on the prepared Mac, use a canonical temp path for the legacy operator CLI. Each command releases the advisory lock independently.

```sh
export CORTEX_SRC="$D/ref" PATH="$D/bin:$D/pinned/bin:$PATH"
export TMPDIR="$(cd "$TMPDIR" && pwd -P)/"
cd blood
mkdir -p .native-lib
cp "$D/../tmp.dW5SUKjQwm/clean/.native-lib/libsqlite3.a" .native-lib/
locked_provider_check() {
  "$D/pinned/bin/python" -c 'import fcntl, subprocess, sys
with open("/tmp/cortex-blood-port-build.lock","a") as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
locked_provider_check blood check --all-errors
locked_provider_check blood build --release -o cortex-bin
for suite in hermes_host paired_hits batch builtin_event provider audience adapter_config continuity floor preamble prompt plugin_drift symbol_drift adapter_preflight; do
  locked_provider_check python -B "tests/parity/$suite.py" || exit 1
done
python -B docs/parity/file_audit.py
```
