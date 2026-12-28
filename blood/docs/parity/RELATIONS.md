# Local graph and identity operations

Base `eb94fb5`. The 30 Python paths tagged `relations-entities` in
`file_audit.tsv` are unchanged from oracle `d084c8c` at that base. The
original audit describes an earlier port. This addendum describes the
bounded implementation and retains the earlier tests and reference modules.

## Interface

Run `cortex-bin --relations /absolute/private.db OP ARG ...` against a
disposable local v34 copy. Results are JSON arrays. A refusal exits 1 with
no output. Each write below requires a final `--apply`, runs under
`BEGIN IMMEDIATE`, and rolls back on failure. Each read runs on a read-only
connection. Missing optional tables have temporary empty counterparts.
Times supplied as arguments use whole UTC seconds like
`2001-01-01T00:00:00+00:00`. Use full IDs. Never put private data or
credentials in command arguments. Process arguments may be observable.

| Read | Result |
| --- | --- |
| `neighbors ID` | Up to 50 positive incident links passing the gate and shared active primary membership. Includes orientation. |
| `explain ID ID` | Both directions, strength, distinct witness types with counts, strongest origin, mixed and citable flags, gate status even for a blocked link. |
| `plan TIME` | Count of eligible weights that would fade in the oldest 5,000. |
| `resolve NAME` | All exact candidates, ambiguity flag, hostname fallback. |
| `profile NAME` | One resolved node, summary, active typed relationships, hygiene verdict and timeline of up to 25 memory references. |
| `topics ID`, `tools ID` | Topic metadata or execution references and actual outcomes. |
| `preview SOURCE TARGET` | Entity merge counts, kind and summary conflicts and freshness digest. |
| `diff TARGET SOURCE` | Memory merge text and structural loss flags, lengths and freshness digest. |
| `prefer TASK` | Existing procedure streak gate, including ties and abstentions. |
| `co-use ID` | Candidate IDs supported by helpful or validated co-use across at least two sessions and tasks. Veto, negative labels, contradictory links and corrections block suggestions. |
| `episode STATEMENT` | Evidence for a supplied technical statement across up to 5,000 episodes. Three repetitions across two sessions reach review only after boilerplate, broadcast, previous promotion and numeric or negation conflict checks. |
| `workflow TASK FINGERPRINT` | Ordered tool chains from the exact task and fingerprint with three distinct sessions and contexts. Failed attempts for the same chain withhold the suggestion. |

| Write, append `--apply` | Effect |
| --- | --- |
| `adopt TIME`, `release SRC DST REL ACTOR` | Set the epoch or release the exact stored orientation. Two independent non-legacy witness types also release a new link for scoring. |
| `witness ID ID REL TYPE KEY` | Deduplicated machine evidence. Relations are related, co_used, co_observed or contradicts. Types are co_used, co_observed, co_retrieval or similarity. |
| `feedback ID ID related` or `unrelated` | Replace a pair judgment in either order. Reinforce a link or set a veto. Refuses contradiction or supersession pairs. |
| `fade TIME`, `restore decay` | Exponential fade with a 120-day half-life and a quarter-weight floor. Repeated sweeps use the ledger base. Stale weights block restore. |
| `node ID NAME KIND [SUMMARY]`, `alias ID NAME`, `attach NAME MEMORY` | Create a typed node, learn an alias, attach exactly one resolved ID. |
| `assert SRC DST TYPE EVIDENCE`, `retract SRC DST TYPE` | Reinforce or close a typed relationship. Only works_with is symmetric. |
| `topic NAME ID ...` | Name an explicit nonempty member set. Reuses an existing Python topic with the same members. |
| `merge SOURCE TARGET ACTOR DIGEST`, `undo MERGE_ID` | Recompute preview, reject kind conflicts, use the existing entity ledger and compare aliases and memory postimages before undo. Both nodes survive. |
| `absorb TARGET SOURCE ACTOR DIGEST`, `unmerge MERGE_ID` | Keep the target verbatim. Require full source text containment and no detected structural loss. Record the original states, version the source as superseded and check its merge version before restoring. |
| `link MEMORY EXECUTION`, `unlink MEMORY EXECUTION` | Record or remove context, deriving the tool name from a real execution. No causal attribution. |
| `outcome TASK TOOL RESULT TIME` | Record success or failure in procedure_outcomes. Duplicate stamps with the same outcome do not increase support. |
| `arguments COMMAND RESULT ARG ...` | Record a filtered ASCII argv and success or failure as data. Return aggregate counts only. |

## Integration and boundaries

The binary dispatches through `relations_command` in `relations.blood`.
Within the existing rank transaction `active_association_gate(db)` returns
an internal SQL predicate for edge alias `e`. Expansion, graph voting,
operator association walks and the offline lab apply this predicate.
Supersession visibility stays in the existing provider fence. Direct
retrieval still applies its content and audience checks. The operator
reports are local inspection tools. Never copy their output into a
provider prompt without the harness admission and content checks.

The independent evidence queries derive suggestions at read time, so
corrections can remove support without changing the source observations.
They do not promote facts, write automatic edges, run tools, or authorize
client actions. Workflow evidence uses recorded step and workflow success,
not a separate verified task grade. Procedure IDs use the existing
`task::tool` convention and assume the caller supplies truthful, distinct
outcome timestamps. Digests check freshness only. Operators supply consent.

Remaining differences by audit family

- Edge provenance and explanation are structured projections. No prose
  citation renderer, broad feedback statement resolver or full script flag
  compatibility. Fade rounding can differ from Python. Feedback replaces
  judgments, with opposite feedback available, without exact weight undo.
- Entity resolution handles supplied names and ASCII folding. Full-text
  mention extraction, automatic classification, detailed profile rendering,
  graph clustering and automatic topic naming remain open. New topic IDs
  use a truncated SHA-256 of sorted JSON members. Python creates SHA-1 IDs.
- Memory review refuses lossy edits and graph rewiring. It does not implement
  arbitrary rewritten survivor text or the full merge_diff_records format.
  Entity merge retains the target summary and both node records.
- Episode evidence is a review signal only. Tool message extraction,
  automatic capture, argv replay, manual notes, full script wrappers and
  end-to-end Mac, Hermes and MCP wiring are outside this tested interface.
  No claim of retrieval improvement or real-world workflow success.

## Reproduce focused checks

Use the toolchain, pinned oracle and SQLite library in START-HERE. Set
`D` to the shared toolchain directory. The command below resolves macOS's
system temporary directory alias before creating disposable fixtures.
Each command takes and releases the shared build lock.

```sh
cd blood
export CORTEX_SRC="$D/ref" PATH="$D/bin:$PATH"
export TMPDIR="$(realpath "$TMPDIR")"
locked_relations() {
  "$D/pinned/bin/python" -B -c '
import fcntl, subprocess, sys
with open("/tmp/cortex-blood-port-build.lock", "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))
' "$@"
}
locked_relations blood check --all-errors
locked_relations blood build --release -o cortex-bin
for case_name in relations graph direct_graph edge_gate entity_merge tool_evidence relationship_support fade
do
  locked_relations "$D/pinned/bin/python" -B "tests/parity/$case_name.py" || exit 1
done
```

Observed on macOS with Blood 0.0.19 and the pinned SQLite archive. Check
and release build passed. The integration test, graph, tool_evidence,
relationship_support and fade passed on the first focused run. The first
direct_graph and edge_gate CLI searches exited 2 and the old entity_merge
lifecycle write exited 1 under the system /var alias. All three and the
integration suite passed with TMPDIR resolved to /private/var. No
NOFOLLOW protections were relaxed. The integration fixture also checks
database integrity, foreign keys, refusal rollback and read-only snapshots.
The full system suite, provider responses and live profiles were not run.
