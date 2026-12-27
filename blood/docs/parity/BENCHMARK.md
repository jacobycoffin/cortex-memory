# Matched synthetic workloads — 2026-12-23

Blood returned the same ordered content for all measured direct searches in both
runs. All measured medians and p95s were lower in this run. These are synthetic,
model-off fixtures, not an overall parity result or a service deployment.

Run `CORTEX_SRC=../cortex-reference python3 -B docs/parity/matched.py >.blood/measured.json`
from the root after the release build. [Observed JSON](matched.json) for Blood 0.0.19
`f488966`, executable SHA-256 `95debbb61a1b4d2be2b67763f06bb34a62eff58eb3bf6b8648cba2e8805fff7b`;
Python Cortex `d084c8c95cda32f751a461fd72f43150e3ccfbcd` loaded directly from that checkout.
Linux, sequential Python/Blood/Blood/Python on the same host, two samples of each
workload per arm. Wall time in ms, pooled median and nearest-rank p95; peak resident
KiB from worker VmHWM before shutdown, not the driver. Host caches and contention
uncontrolled. Descriptive, not statistical thresholds. Synthetic corpus seed 5162026.

## Persistent direct MCP, both real stdio servers

Each run uses an independent empty v34 store created before timing. An initial
empty-path probe failed on Blood initialization; it requires an existing DB.
Python `mcp_server.serve()` vs native `--mcp` with explicit writes. No preload or
semantic model. Defaults otherwise (including Python cache); timings include pipe
round trip to complete response line, not validation. Startup includes launch to
initialize for both initial and reopened processes. Checks: 64 unique creations,
16 duplicates return the original ID, immediate lookups during growth, broad searches
interleaved with absent probes and 16 archives, revoked checks and process restart.
Both reopen checks compare all stored text/state pairs and SQLite integrity.

Operation | n/arm | Python median | Python p95 | Blood median | Blood p95
---|---:|---:|---:|---:|---:
absent | 32 | 1.45 | 3.11 | 0.80 | 1.70
archive | 32 | 6.49 | 11.13 | 1.57 | 5.68
broad | 128 | 5.96 | 8.85 | 2.17 | 3.40
duplicate | 32 | 5.94 | 10.60 | 3.00 | 6.99
immediate | 128 | 4.02 | 7.20 | 1.13 | 2.18
restart | 128 | 2.45 | 3.79 | 0.75 | 1.65
revoked | 32 | 2.19 | 3.61 | 0.64 | 1.52
startup | 4 | 276.30 | 302.65 | 6.81 | 8.89
write | 128 | 10.11 | 19.52 | 4.80 | 10.33

Peak per run Python [42884, 42860] → Blood [12920, 12904] KiB.
All 160 labeled searches per arm matched first result or absence in each run.
The previous 12/64 broad mismatches all changed membership, not merely order.
Now both repetitions had 0/64 membership or order differences. No broad relevance
labels; this compares content positions, not UUIDs, all scores or mutation ledgers.

The reference gives the top ten seed candidates a peak-normalized graph bonus
even without edges. Direct Blood search now applies it within the visible pool;
`direct_graph.py` also checks linked scores and membership revocation. No invisible
neighbors or graph-only candidates are introduced. The persistent writer now reuses one connection only between transactions;
`surfaces.py` checks final-statement rollback, revocation, schema, permissions and
whole-directory replacement. Earlier 4ff2a12 showed slower writes and duplicate p95 4.46 → 9.90 ms; this did not repeat. Host load varies; no causal attribution.

## Prepared retrieval control, not end-to-end MCP

`scale.measure` uses one 1,024-record synthetic Python snapshot backed up for each
worker. Persistent JSON lines: Python MemoryRetriever vs native --rank-lines, graph
and model off, top ten, large budget, one warmup. 320 queries per run (80 each exact,
question, broad and absent). No ordered differences or repeat drift, 160/160 labeled
first hits and 80/80 correct abstentions on each arm. Median 23.61 → 4.60 ms,
p95 33.58 → 7.06 ms, peak 46296 → 10388 KiB. Different distribution and interface
from MCP. Both arms still miss three paraphrases in the separate frozen suite.
