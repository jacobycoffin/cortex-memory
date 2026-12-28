# Offline retrieval service

This is an opt-in, read-only operator interface for a private schema 34 snapshot.
No provider registration, profile discovery, logging of access events, writes,
automatic injection, remote requests, or new authority for an MCP client.
The parent owns one worker per stream. Use a separate stream for each user,
session, project and audience. Close stdin on teardown. The native worker
uses the same executable via posix_spawn and a local socket pair. Only Blood
handles ranking, admission checks, cache decisions, and output.

## Calling from a local harness

Launch `cortex-bin --attention /absolute/private.db`. Set
`CORTEX_BLOOD_PROJECT` in the trusted launch environment for an exact project
identifier (ASCII letters, digits, dot, colon, underscore or dash, 1–128 bytes).
Leave it unset for global-only results. The process never chooses a project
from user text. Pass one complete JSON object per line, at most 8192 bytes.

```json
{"op":"get","timeout_ms":2000,"ttl_ms":45000,"request":{"query":"Which gearbox fits the telescope?","as_of":"","task":"auto","selection":"diverse","limit":6,"budget":900,"weight":0.0,"floor":0.6,"neighbors":20,"depth":1,"threshold":0.16,"skip":false,"suppress_preferences":false}}
```

- `get` returns `state` and ordered `rows` containing only id, score and cost.
  Accept rows only for fresh, joined or cached responses. Retrieve text through
  the consuming harness's own current eligibility and rendering gates. A pick
  is fallible evidence. Never place the result on a public dashboard.
- `hint` submits the same request asynchronously. A matching get joins the
  in-flight worker. Duplicate hints coalesce. A different request replaces
  the single outstanding hint. `clear` with the same envelope discards the
  entry and stops the worker. There is no shared on-disk query cache.
- A caller can set skip or suppress_preferences for just this turn. The planner
  also abstains on greetings and self-contained requests. The complete decoded
  request keys the entry, including these flags, time, task, model and budgets.
  A later ordinary request can use its own prior result.
- Limit 0–20, token budget 0–4000. Empty task uses operator bounds. An explicit
  task takes the smaller of the operator ceilings and task allocation. Auto
  uses the existing scored task classifier. Selection accepts diverse,
  confidence (0.85 score ratio) and density (0.35 score-per-token ratio).
  Diverse also limits each vault path to two slots, folds section anchors,
  and skips whitespace-token Jaccard matches at 0.85 or higher. It continues
  selecting eligible alternatives under the same budget. Unlike Python's
  post-selection replacement, every replacement goes through the original
  eligibility, similarity and token gates.
  Costs estimate memory tokens before final rendering. A zero cap returns no picks.
- Optional request field `"rerank":true` adds up to 0.05 using min-max
  normalized BM25 within the top 50 scored candidates before negative cues
  and usage boosts. Off by default. ASCII tokenization retains repetitions.
  The flag participates in the cache key and does not change the encoder.
- Depth 0, 1 or 2 controls graph traversal. Weight 0 disables vector retrieval.
  A positive weight up to 100 requires an explicit absolute
  `CORTEX_BLOOD_MODEL` directory and trusted local `CORTEX_ORT_LIB`.
  The worker checks the pinned model and tokenizer before first load and
  retains the encoder for later requests. Use an immutable artifact directory.
  No download or model fallback. Only preindexed 384-dimensional BGE-small
  rows participate. Floor is in [-1,1], neighbors 0–128 with at least limit
  retained. The evidence anchor is max(0.45, floor), ceiling max(0.80,
  anchor + 0.05), with a squared ramp. A vector-only hit can fill up to 0.20
  of the score. Only pre-vector candidates seed the walk.
- A blank as_of means current. A date or ISO instant with up to six fractional
  digits selects inclusive valid-time windows. Historical results still require
  current approval and membership. This is not a reconstruction of old authority.
  Open, explicitly due prospective items join current retrieval before scoring
  (at most two, +0.18 once per ID). Only exact project-only scope or global
  scope passes. Composite scope, unmet preconditions, system or version
  restrictions and nontechnical bodies stay excluded. Standalone facts and
  project-only context-dependent facts with no other requirements are supported.
- Timeout 1–30000 ms bounds the demand wait. A timeout discards partial output
  and terminates the child. The caller may retry. No best-so-far partial
  ranking. Scheduling, SQLite checks, process startup and reaping can overshoot
  the requested time. A speculative child is checked at demand, replacement
  or teardown, without a timer thread. TTL 0 disables reuse, maximum 45000 ms.
  Version and file identity are rechecked on demand, along with time-boundary
  counts for due items and validity. Count checks scan the snapshot. No stale
  reuse on an observed change. No protection against malicious file swapping
  by the store owner, system clock rollback or post-return changes.
- `CORTEX_BLOOD_TRACE=stderr` sends a separate JSON event per completed worker
  search, including hints. No event is fabricated for cache hits. The five
  stage_us entries cover candidate lookup, vector scan, pool merge and scoring,
  graph, then fusion and selection. They exclude process and encoder startup,
  query embedding and tracing. Edges are at most 288 positive transitions with
  source mass before the final walk step, replayed inside the same snapshot.
  Endpoints index the event's candidate slots. Only numeric components,
  ordinal ranks, a random trace identifier and fixed field names are emitted.
  Consume stderr concurrently. The dashboard owner must wire the event stream.
  No reinforcement, outcome or task-learning side effects.

## Recorded paths

For read-only local diagnostics use
`cortex-bin --read-db /absolute/private.db attention-path '["left","right"]'`.
The result is the shortest recorded chain of IDs with both endpoints included.
A path describes adjacency, with no inference about the direction of support.
This separate operator surface is global-only, current-only and technical-only.
It searches breadth-first for at most six hops, breaks ties by parent order
then ID, and rejects oversized searches above 4096 candidate nodes in a
frontier or at 20000 visited nodes. No reachable authorized chain returns
an empty array. A refused request exits nonzero. The trace stream never
carries this ID list. Do not forward it to the dashboard.

## Evidence and boundaries

The 46 paths with audit column 2 equal to retrieval have no source delta from
d084c8c to eb94fb5. The latter also closes a failed store initialization and
changes embedding maintenance outside those paths. The test opens each Python
implementation in its own process. It uses six fictional memories, three edges,
eight queries repeated twice in each of five configurations. The same private
store and original BGE artifacts feed both arms. The first request includes
process launch, imports and first model load. Warm medians use the remaining
15 requests with result reuse disabled. This tiny fixture cannot predict
production latency, relevance or large-store behavior.

Run from blood with the supplied Blood toolchain on PATH, the pinned archive
in .native-lib, D pointing at the supplied toolchain root, and the two explicit
local BGE environment variables above. Each command below takes and releases
the shared build lock independently.

```sh
export CORTEX_SRC="$D/ref"
py="$D/pinned/bin/python"
locked_retrieval() {
  "$py" -c 'import fcntl, subprocess, sys
with open("/tmp/cortex-blood-port-build.lock", "a") as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    sys.exit(subprocess.call(sys.argv[1:]))' "$@"
}
locked_retrieval blood build --release -o cortex-bin
locked_retrieval "$py" -B tests/parity/attention.py
CORTEX_SRC="$(cd .. && pwd)" locked_retrieval "$py" -B tests/parity/attention.py
# macOS SQLite NOFOLLOW rejects /var symlink components in legacy tests.
export TMPDIR="$(cd "$TMPDIR" && pwd -P)"
for script in model_rank reader history_rank graph; do
  locked_retrieval "$py" -B "tests/parity/$script.py"
done
```

Remaining gaps by audit family

- Ranking uses the existing lexical and feature approximations. Exact Unicode
  and phrase behavior, learned policy weights, fully adaptive context feedback,
  combined history caps, conflict and stability policies, automatic serial
  position, Unicode reranking, neighborhood parity, exact spare replacement,
  post-render spend reconciliation and session rewrite integration remain open.
- Existing entity, anchoring, as-of, constraint and context-tag tools retain
  their earlier limits. No new alias writes, version reconstruction, inferred
  permissions, polarity backfill or cross-project traversal.
- The graph walk supports multiple ranked seeds and near-miss pair suppression.
  Free-text path resolution, path evidence and hub summaries, cluster expansion, co-retrieval evidence writes,
  degree overflow and near-miss proposal tooling remain separate gaps.
- The worker is a single cancellable local process. No multi-client scheduler,
  durable queue, stale fallback, automatic background startup, latency report
  reconciliation, installer, dashboard server or Hermes/MCP switch. No tests
  against a live profile. Existing Python code and undo paths are unchanged.

## Recorded Mac run at bc89133

Blood 0.0.19 release, pinned SQLite archive and quantized BGE-small-en-v1.5.
With each oracle, 80/80 ordered lists matched, including per-row token cost and
score within 0.00001. These are 40 distinct settings/query pairs per oracle,
each repeated twice. The comparison checks agreement, not answer quality.
Times in milliseconds are cold / median warm, with reuse disabled.

| Weight, floor, depth | Pinned Python | Blood in pinned run | Main Python | Blood in main run |
|---|---:|---:|---:|---:|
| 0, 0.60, 0 | 404.92 / 0.60 | 156.22 / 5.97 | 379.83 / 0.62 | 29.64 / 3.58 |
| 0, 0.60, 1 | 517.07 / 0.92 | 20.51 / 7.57 | 453.97 / 0.86 | 22.38 / 8.13 |
| 0.25, 0.60, 1 | 665.42 / 7.26 | 243.15 / 11.15 | 543.55 / 3.97 | 219.01 / 10.46 |
| 10, 0.45, 1 | 560.69 / 7.01 | 183.30 / 13.77 | 529.56 / 4.36 | 158.82 / 10.40 |
| 2, 0.75, 0 | 833.58 / 7.69 | 199.45 / 10.52 | 519.56 / 3.81 | 173.80 / 8.28 |

Uncached Blood warm latency regressed in all five settings. The Python harness
reuses its database connection. Blood reopens and prepares a new read handle
per miss. Cold starts were faster in this run, with only one cold observation
per setting. A separate ten-hit replay after joining a lexical hint measured
0.206 ms median in the pinned run and 0.199 ms in the main run. No paired
Python cache-hit measurement. No general performance claim.

Additional assertions covered a two-hop chain and a hidden bridge, read-only
trace and slot edges, usage weighting, existing near-miss judgments and release,
hint replacement and deduplication, expiry with no write, completion, revocation,
loss of approval, exact scope and composite rejection, date validation, task
limits, selectors, greetings, one-turn preference suppression, timeout recovery
and a second unscoped process. Only the ordered comparison above is differential.

## Follow-up build with path lookup, diversity and reranking

The same commands passed against d084c8c and the Python source at bc89133.
The latter was verified identical to origin/main eb94fb5 outside blood/.
Each arm again matched 80/80 ordered results plus three optional BM25
comparisons. Path nodes matched the Python finder forward, reverse and at
zero hops. A scope change hid both the bridge and its zero-hop lookup.
Additional tests covered vault sections, distinct sources and small budgets.

| Weight, floor, depth | Pinned Python | Blood in pinned run | Main Python | Blood in main run |
|---|---:|---:|---:|---:|
| 0, 0.60, 0 | 930.78 / 1.28 | 43.60 / 6.82 | 390.18 / 0.65 | 19.98 / 3.73 |
| 0, 0.60, 1 | 682.56 / 1.01 | 21.63 / 8.56 | 437.10 / 1.14 | 29.13 / 12.13 |
| 0.25, 0.60, 1 | 774.90 / 5.10 | 447.70 / 12.04 | 2169.04 / 11.34 | 425.62 / 23.97 |
| 10, 0.45, 1 | 566.02 / 4.83 | 162.50 / 11.40 | 563.58 / 4.50 | 163.38 / 11.26 |
| 2, 0.75, 0 | 594.04 / 3.99 | 176.59 / 6.85 | 577.19 / 6.04 | 185.89 / 7.52 |

Cache-hit medians were 0.242 and 0.220 ms. Startup varied substantially
across runs. All four focused legacy scripts passed. An earlier model_rank
run failed on the default /var temp path. Repeating with the physical
/private/var directory fixed that without relaxing SQLite NOFOLLOW.
The initial reranker test assumed the top score must rise on every query.
That assumption failed even though all compared scores agreed. It now
checks for a nonzero change across the fixture and compares every returned
score and ID against the oracle.
