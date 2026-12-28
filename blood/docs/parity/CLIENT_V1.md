# Native client v1

Run `cortex-bin --client-v1 ABSOLUTE_DB OPERATION`. This is a one-shot
subprocess interface for a local app or headless adapter. Pass an argument
vector directly. Send one UTF-8 JSON object on stdin and close the pipe.
The input cap is 50,000 bytes. Only `describe` skips stdin and DB access.
Use a private regular file with schema 34. Never pass user text as shell syntax.

Success exits 0 with `{"version":1,"ok":true,"result":...}`. Errors use
`{"version":1,"ok":false,"error":{"code":"..."}}`. Exit 2 means malformed
input or an unknown operation. Exit 1 covers denied permission, refusal
and unavailable data. An unavailable record can be absent, stale, held,
unsupported or outside the reader's audience. Don't retry with wider access.
Check the result as well as the exit status, especially for an archive miss.

| Operation | Input | Result |
| --- | --- | --- |
| describe | none | supported operations, bounds and launch flags |
| stats | `{}` | visible counts and state summary without local paths. Mixed visibility omits unpartitioned episode, recall and proposal totals |
| recall | `{"query":"violet lantern","limit":6}` | results with evidence IDs, scores, state and provenance. Limit defaults to 6 and caps at 25 |
| explain | `{"id":"FULL_ID"}` | current version number, source, approval, confidence and outcome counts |
| export | `{"id":"FULL_ID"}` | one visible current record, including content and revision |
| remember | `{"content":"The workshop uses violet lamps."}` | direct MCP result including ID and created flag. Also accepts kind, source, importance, pinned and entities |
| correct | `{"id":"FULL_ID","revision":1,"content":"The workshop uses blue lamps."}` | revised ID and revision. Get the actual revision from explain |
| forget | `{"id":"FULL_ID","reason":"Retired fixture"}` | archive result or archived=false. Reason optional, prefix minimum 8 |
| restore | `{"id":"FULL_ID","revision":1}` | true only for the archive immediately after that active revision. Retain the explain result before forget |
| propose | `{"content":"The observatory uses a brass astrolabe."}` | pending ID and occurrence count, excluded from recall |
| review | `{"action":"list"}` or `{"action":"approve","id":"FULL_PROPOSAL_ID"}` | first 25 eligible local rows within the output budget, or true. Also reject and undo |
| record_episode | `{"user":"...","assistant":"..."}` | true when created, false on same-session duplicate |

The launcher controls `CORTEX_BLOOD_WRITES=yes`. Set
`CORTEX_BLOOD_REVIEW=yes` only for a separate operator process. Do not pass
that permission to an agent. Episode capture needs `CORTEX_BLOOD_SESSION`.
All writes on this interface require an absent `CORTEX_BLOOD_CHANNEL`.
These records have no channel column for replay. Reads use the standalone
direct fence. A caller cannot grant itself a project or channel in JSON.
Use the existing `--batch DB begin QUERY [BUDGET]` and `--batch DB finish JSON`
for channel-labelled evidence selection and grading. They require both session
and channel, plus write permission. Do not clear a channel to export a turn.

## Integration boundaries

- The MCP server still advertises the pinned five tools (three read-only).
  Its direct stream accepts arrays and single requests, requires initialization
  for tool calls, ignores notifications, and emits one JSON line per response.
  It validates whole frames before execution. Array members commit independently.
  Discovery and initialization preserve native read-only and private-store checks.
- Corrections require the exact current version of an active, unreviewed,
  unpinned, unprotected direct MCP write with matching origin and no hold.
  Old versions survive. The change invalidates vectors, refreshes text and feature
  indexes and presentation, dirties dependents, records reconsolidation and
  protects the corrected record. There is no automatic override of protection.
- Restore requires matching local direct origin, body, lifecycle event and
  version history. It checks visibility again under the same write lock and
  rolls back on failure. It does not remove version or archive evidence.
- Direct remember, correction and episode capture refuse recognized prompt
  overrides. This is narrower than the Python quarantine path. A refusal
  does not grant a second way to write the rejected text.
- Export is a local record projection. It grants no permission to share or import.
  Explain describes the stored record. Use the existing opt-in trace for ranking
  details. Proposals use the native local semantic envelope for compatibility
  with review and its undo. They do not reproduce arbitrary harness metadata.
- Technical content only. Unsupported case folding, protected classes, projects,
  cross-channel episodes, remote inference and live activation stay unsupported.
  Entity writes accept up to 20 bounded ASCII names and merge existing terms.
  No general Python object ABI, host hook installation, indexed model parity,
  unrestricted archived reads, full error parity or default chat judgments.
  The operator audit remains an inventory, not a passing release gate.

## Verification

The ten `cli-api` reference files have identical bytes at d084c8c95 and
eb94fb54e. Run from `blood/` with Blood 0.0.19, the prepared static SQLite
library, `CORTEX_SRC` set to the independent pinned reference and `PY` set
to the pinned Python executable. The wrapper serializes each command on
the shared build host.

```sh
locked_cli_test() {
  "$PY" -c 'import fcntl, subprocess, sys
with open("/tmp/cortex-blood-port-build.lock", "a") as f:
    fcntl.flock(f, fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
locked_cli_test blood check --all-errors
locked_cli_test blood build --release -o cortex-bin
for test in client_v1 direct_stream surfaces bootstrap remember_batch trace_stream
do
  locked_cli_test "$PY" -B "tests/parity/$test.py" || exit 1
done
```

The first Mac runs failed at client recall and direct initialization for
`/var/...` fixture paths. The same tests passed with the physical
`/private/var/...` root. The CLI now applies the existing Darwin alias
expansion before opening these readers and retains SQLite NOFOLLOW.

## Audit row handoff

| Reference files | Native coverage and remaining checks |
| --- | --- |
| `__init__.py`, `plugin.yaml` | The direct handshake identifies Cortex 0.3.0. Native provider registration remains separate. Host installation and hook delivery belong to the Hermes adapter. |
| `__main__.py`, `cli.py` | Existing operator commands plus the versioned dispatch in main. The bootstrap test checks module JSON and exit codes on five commands. It does not cover all flags, presentation modes or adaptive policies. |
| `client.py`, `harness.py`, `preturn_contract.py` | Direct records and proposals, bounded before-turn and finish via batch, standalone episode write with session-bound deduplication. No implicit assistant attribution, automatic write edits, general preload API or arbitrary candidate component map. |
| `mcp_contract.py`, `mcp_server.py` | Existing tool schemas plus frame and metadata handling. Server initialization, unknown tools and methods, bad JSON, arrays, notifications, no-final-newline handling and ordered write/read have focused tests. Strict request IDs and envelope checks can still differ. The Python contract helper's independent audit and rendering APIs are not exported. |
| `scripts/mcp_smoke_test.py` | Bootstrap runs the unmodified pinned client against both processes. The Python smoke script remains an independent verifier. |

For integration, keep `mcp_frame` in the existing stdio loop, the
`rpc_request` split in MCP dispatch, `correction_history` in the writer
and `direct_entities` / `direct_archive` under the direct transaction.
The new client uses the existing review transaction with full IDs.
The reader's stats projection preserves the caller's path spelling even
when SQLite opens the expanded system path.

## Observed results on the isolated Mac worktree

Blood check and release build succeeded. All six focused scripts above
passed. The initial surface comparison after opening the expanded paths
also exposed a stats path spelling mismatch. Preserving the input spelling
in the projection fixed it. The final surface comparison matched five
writable and three read-only discovery schemas, and retained the approved
channel restriction. The trace test checked 23 redacted traces. The client
fixture exercised injected late failure, legal holds, review undo, stale
revisions and changed scope on restore. Episode hashes and duplicate behavior
matched the pinned adapter. Direct stream and bootstrap were repeated after
the interrupted run to confirm their exit status. No system suite, live
profile, Mac UI, network provider, deployment or cross-branch integration
was exercised.
