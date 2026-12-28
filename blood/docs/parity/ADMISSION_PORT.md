# Episode admission in Blood

Local integration notes for the 40 admission rows of the imported audit. The audit describes the original snapshot. These changes extend its offline surface. The pinned oracle is d084c8c95cda32f751a461fd72f43150e3ccfbcd. The comparison checkout is eb94fb54efe14f58889847fbed42506450b9c485. The Python admission modules have identical blobs at these revisions. Current main additionally refuses migration of unknown context modes and closes the failed connection. It fixes the clock in the procedure bridge test. Neither change grants an audience.

## Harness and operator contract

Run from blood/ on a private disposable schema 34 store. The harness must already have recorded the episode with a nonempty session and a dated observation. Supply the audience from trusted launch context. Never let an assistant choose it. The examples assume episode 17 exists.

```sh
./cortex-bin --write-db "$DB" capture 17 '["user","channel","Harbor"]'
./cortex-bin --write-db "$DB" capture 17 '["assistant","channel","Harbor"]'
./cortex-bin --read-db "$DB" capture-queue ''
./cortex-bin --write-db "$DB" review "$PROPOSAL" remember
./cortex-bin --write-db "$DB" review "$PROPOSAL" undo
./cortex-bin --read-db "$DB" procedure-gate '["first","second","first"]'
```

* Capture accepts one exact channel or project, or two empty scope fields for explicitly global input. Unknown axes and wildcard audiences refuse. The local operator queue spans scopes and includes prose. Keep it out of provider prompts and client-controlled RPCs. The ordinary provider fence still excludes project records unless a separate trusted project-aware reader is used.
* Each episode and role gets one immutable receipt. Replaying the same source is a no-op. A changed observation or different audience refuses. Capture stores hashes and proposal references in blood_capture_sources and blood_capture_evidence. It adds no raw episode copies to those tables. Exact observations grouped under the same envelope share a pending row. Repetition in one episode cannot advance the count. Up to eight facts per turn, 128 observations per pending item and 100 queue items per read. No background polling.
* The English extractor anchors relative dates to the episode calendar date. Transient requests and one-turn overrides stay out of the queue. A durable preference is user-stated. An assistant observation or hedged statement is a hypothesis capped at 0.55 confidence on approval. Other approved observations are capped at 0.88. These are conservative heuristics. The caller remains responsible for honoring overrides in session scratch and preserving prior preferences. Protected inputs are refused. No automatic consent or approval.
* The operator chooses remember, reject, or promote using the full proposal ID. Promote requires exact captured user evidence across at least three distinct episodes, two sessions and two UTC dates. This is stricter than the Python token-overlap preview. Approved rows retain Blood local provenance for undo and the original source category. Promotion writes Python-readable promotion_evidence citations. All writes, including the audit, share the review transaction. Undo archives a created row, preserves its historical citations, and returns the proposal to pending. Pinned and held rows are fenced. The conservative existing preflight also considers archived neighbors, so reapproval after undo can be refused.
* The ordered procedure gate accepts up to 128 identifiers after the caller has resolved access. Only offered means three consecutive successful runs. A missing ledger is unvalidated. A damaged column set is unreadable. No run notes are exposed. Reconciliation remains a separate operation. A procedure memory is a claim and the harness must gate it before offering advice.

## Judge and lifecycle contract

The shared Blood function `judge_record(db, enabled, engine, purpose, exchange, expected)` accepts an explicit Boolean, chat or jev, admission or pruning, the exact recorded JSON bytes as a string, and the trusted expected SHA-256 hex digest. Keep the digest independent of untrusted input. Empty output means refuse. Callers must verify current candidate eligibility and the request snapshot under the write lock. The shadow recorder checks these again, pins the authorized Birchport recording and compares the result against the database-derived policy grid. Production has no fixture injection switch. No endpoint discovery, credential access, HTTP, fallback model, timers or paid services.

The Jev branch returns a policy grid report. The admission subset handles one candidate without feedback boosts. The chat subset validates one decision and returns action and confidence only. Both admission adapters and successful chat pruning need authorized matching exchanges before any apply wiring. Only recorded Jev pruning has positive evidence. The fixture cannot stand in for the default chat request.

## Focused reproduction

Set D to the supplied toolchain root, CORTEX_SRC to its ref directory, and PATH to include D/bin. Install the pinned SQLite archive in .native-lib. Run each line under a separate exclusive Python fcntl.flock on /tmp/cortex-blood-port-build.lock. On macOS use the physical temporary root for the legacy init-db test.

```sh
export PATH="$D/bin:$PATH" CORTEX_SRC="$D/ref"
locked() {
  "$D/pinned/bin/python" -c 'import fcntl,subprocess,sys
with open("/tmp/cortex-blood-port-build.lock","a") as lock:
    fcntl.flock(lock,fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
locked blood check --all-errors
locked blood build --release -o cortex-bin
locked "$D/pinned/bin/python" -B tests/parity/capture_flow.py
locked "$D/pinned/bin/python" -B tests/parity/capture_flow.py --main
locked "$D/pinned/bin/python" -B tests/parity/procedure_report.py
export TMPDIR="$(cd "$TMPDIR" && pwd -P)"
for suite in admission preflight limits pruning_transport jev_recorded; do
  locked "$D/pinned/bin/python" -B "tests/parity/$suite.py" || exit 1
done
```

## Outstanding parity

* Extraction, splitting, refinery, scope capture, project detection, project scope, session scope, dry run and two-pass remain bounded English paths. Automatic project discovery, personal lexicons, free-form preconditions, backfills, disagreement persistence and full Unicode normalization are open.
* Deduplication blocks merge candidates without rewriting a neighbor. Confirmation writes, semantic paraphrase grouping, contradiction resolution, prediction-error updates, learned importance and volatility backfills remain open. Quota, throttle and triage previews do not schedule sweeps, reserve automatic writes or mutate triage batches.
* Core promotion and demotion, schema formation, model selection, model gates, live Jev metrics, automatic linking, full judge batches, provider transport and automatic approvals remain incomplete. Python script output and option parity are partial. No Hermes, dashboard or Mac UI hook has been switched. No real-user effectiveness or release claim.

## Local results

Blood 0.0.19 check and release build passed. The capture test passed against both source trees, including idempotent replay, independent support, source mutation, scope tampering, rollback on audit failure, pin protection, citations, undo and episode-relative anchoring. Procedure checks passed 62 confidence and validation comparisons plus ordered batches for absent, populated and damaged ledgers. The admission suite matched 34 extraction and 11 classifier cases and passed review reversal. Preflight, limits and missing-credential pruning controls passed. The recorded Jev test matched the shadow ledgers and rejected cross-engine and cross-purpose reuse. No live responses were requested.

Initial failures exposed Darwin alias handling and SQLite nested JSON subtype handling in the new writer. Capture was retested through the original temporary path after fixing both. The pre-existing init-db path still required a physical temporary root for admission.py. These focused runs provide no system-suite or release evidence.
