# Offline evaluation for the Blood port

Base `eb94fb54efe14f58889847fbed42506450b9c485`. All 43 paths whose
second audit column is exactly `evaluation` have unchanged Python source
relative to `d084c8c95cda32f751a461fd72f43150e3ccfbcd`. Their dependencies
can still drift. The fixed replay checks both trees in separate processes.
Keep the oracle independent. No provider activation, remote service, profile
discovery or production data is part of this run.

## Reproduce

Use the prepared Blood 0.0.19, native libraries and independent Git checkout
from [START-HERE](../../START-HERE.md). Run from `blood/` with a Python
environment that has the pinned reference's dependencies. Use an absolute
`CORTEX_SRC` pointing at the clean pinned checkout. The CI command acquires
`/tmp/cortex-blood-port-build.lock` separately for each check, build and test.
Do not wrap it in another lock.

```sh
python3 -B docs/parity/verify_coverage.py "$CORTEX_SRC"
python3 -B docs/parity/file_audit.py
report=$(mktemp)
python3 -B tests/evaluation_ci.py > "$report" &&
python3 -B tests/check_evaluation_evidence.py < "$report"
```

For a separately built release use `python3 -B tests/evaluation_ci.py --built`.
The runner requires assertions and emits one aggregate JSON record to stdout.
An absent test stays missing on failure. Preserve the exit code. The binary
digest binds the measurements to this build. A changed binary invalidates
the run. Do not merge runs across builds or treat a null field as a pass.
The validator rejects a changed corpus, omitted check, unpaired clients,
incomplete trials, unobserved peak RSS or unsupported live claim. It cannot
authenticate a report edited together with its hashes. The historical release
ledger is separate.

## Native interfaces for integrators

* `cortex-bin --freeze-used ABS_DB [MIN_CASES]` computes a manifest
  from active, nonempty synthetic memories with recorded used events.
  It returns just a digest, count and minimum. Preserve that manifest
  externally. `cortex-bin --evaluate-used ABS_DB CONFIG_JSON` rebuilds
  the labels within its read snapshot and verifies those pins before
  scoring. Supply the manifest plus optional settings and baseline below.
  The default minimum is 200. Up to 16,384 input events are accepted.
  The strongest 240 normalized queries contribute up to four distinct
  targets each, ordered by most recent use. The last wording wins.
  Non-ASCII queries fail closed. Native ordinal keys in normalized order
  differ from Python's hashed case keys. No label file is emitted.
  Preserve the disposable snapshot for exact replay. Changed cohorts
  fail the digest check. These labels can correlate with ranking inputs.
  They are not independent judgments.
* `cortex-bin --evaluate ABS_DB CONFIG_JSON < labels.jsonl` is an
  operator diagnostic. It takes a private regular v34 database and a single
  read snapshot. No in-place writes or exports. Use disposable synthetic
  stores only. The JSON argument is small numeric metadata and the label
  hash. Never place raw labels or paths to personal stores in CI.
* Supply `labels_sha256` (SHA-256 of the exact stdin bytes) and `case_count`.
  Optional fields are `min_cases` (200), `policy` (fixed), `top_k` (6),
  `token_budget` (700), and `baseline`. A baseline contains the same digest,
  policy, top_k and token_budget plus a `metrics` object with numeric
  `hit_at_k`, `mean_recall_at_k`, `mrr` and `zero_result_rate` in [0,1].
  The Python baseline needs its retrieval settings supplied explicitly.
  Never substitute current results for missing baseline fields.
* Each JSONL object follows v1 with a unique `case_id`, nonblank `query`
  and nonempty string list `relevant_memory_ids`. Blank lines and comments
  beginning with # count toward the digest only. Duplicate targets count
  once. A single inactive or missing target retires the entire case. Bounds
  are 8 MiB, 4,096 cases, 64 KiB per line and 256 targets per case.
  Exit 0 means within tolerances. Exit 1 means a drop above .01 hit or
  recall, .02 MRR, or an increase above .01 zero-result rate. Exit 2 with
  `missing_baseline` provides measurements only. Exit 2 without a report
  rejects malformed, mismatched, unsupported or insufficient inputs.
* The fixed policy uses graph restart votes on an edge-free snapshot.
  `no_graph` removes those votes and `no_expansion` removes synonym
  expansion. `adaptive` uses native planner thresholds, budgets and limits.
  Historical plans and depth two are refused. Compare only identical
  surviving cohorts. The test drops one depth-two prompt from **every**
  ablation arm and retains it in the full fixed regression. Adaptive
  equivalence beyond the exercised cases is unknown. Reporting uses
  interpolated quantiles. Context counts joined content characters divided
  by four, rounded up. Its legacy `*_ms` keys contain approximate tokens.
  Retrieval timing excludes planning, label handling and context measurement.
* `cortex-bin --label-agreement` accepts JSON on stdin, one or two
  `[labeller, [[case_id, [target_id, ...]], ...]]` sets in a list. It rejects
  anonymous and duplicate authors and duplicate case keys. Overlap is
  Jaccard on sets. Two empty answers agree. Single-sided cases contribute
  to coverage only. No shared cases yields null agreement. Distinct names
  are assertions and do not establish blind or independent collection.
* `cortex-bin --usefulness` accepts up to 4,096 paired turns in one JSON
  array. Each row is `[client, session, turn, needed, correction_probe,
  fixed, candidate]`. Clients are `cli`, `mcp`, `hermes` or `mac`.
  Session and turn are positive integer ordinals. Each client/session/turn
  tuple must be unique. The two flags are booleans. Both arms are
  `[shown, relevant, stale, repeated_instructions, outcome, manual_reviews]`.
  Count only evidence actually supplied to the harness. Relevant and stale
  are disjoint. Use null for unavailable repeats, outcomes and reviews.
  Outcomes are explicit success, failure or neutral strings. Neutral is
  excluded from the success denominator. All and returning (session > 1)
  cohorts overlap. Compare counts with their observation totals. Missing
  outcomes never become successes. A correction requires current evidence
  with no stale evidence. Abstaining on a needed turn reduces coverage.
  Both aggregate commands use a 1 MiB stdin ceiling and exit 2 on invalid
  inputs. They do not persist, log or return submitted identifiers.

## Evidence boundaries

The CLI and stdio MCP probes use the same provider store across three
synthetic sessions. A repeated built-in instruction is staged twice and
withheld. The pinned Python store reviews it once, then applies a correction
before session two. The native local review command rejects built-in
provenance, so this is a reader comparison, not native Hermes review parity.
The fixed control is operator rank with six hits and budget 700 on the
same reviewed history. The clients share that history. Never add their
review counts. The repeat count is a scripted recurrence, not a change
in user behavior. Independent numeric controls test task outcome handling.
No agent response, live task success, native Mac UI, installed Hermes
session, or reduction in human work was measured.

The rank diagnostic uses 48 documents and 30 prompts, including six absent
queries, four fresh workers per arm in alternating ABBA blocks. Each runs
one startup query then 30 warm queries. First response includes process
startup and fixture initialization, including Python's reference check.
Times are round-trip wall time. Warm p95/p99 use nearest rank. Peak process
RSS is taken from wait4 per child and normalized to KiB. macOS reports bytes
and Linux reports KiB. It includes runtime overhead and excludes descendants.
No latency threshold or general performance claim follows from this sample.

The [audit](file_audit.tsv) remains the per-file backlog. Outstanding work
includes persistent private label files, protected baseline
storage, independent blind-order authoring, external datasets, density and
semantic sweeps, graph depth two, adaptive training and Sleep variants,
dashboard-scale workloads, full experimentation and shadow workflows,
transport and model-dependent comparisons, private
history validation where applicable. No release gate or live policy changed.

## Local result on 2026-12-27

Darwin arm64, Blood 0.0.19, Python 3.14.10, prepared static SQLite.
The commands above passed for all nine focused scripts and the evidence
validator. Binary SHA-256 was
`7f48a464dffd81ecbebb1c1e78720eda3ad9df407ad4d707890e7c1105ed7a23`.
Linux, installed Hermes and the native Mac UI remain unmeasured.

* 27 pinned labels, 25 scored and two retired. Both Python trees matched
  hit@6 .84, recall .82, precision .72, MRR .84, zero-result rate .08 and
  median approximate context 20 tokens. Native selection matched eight
  synthetic used cases from ten events. Rebuilding after label drift
  rejected the previous digest. All four matched 24-case policies had
  hit@6 and MRR .833333. This sample shows no adaptive ranking benefit.
* CLI and MCP each covered three needed turns and both correction probes.
  Each withheld all six unnecessary contexts against three for fixed rank.
  Both policies shared one review and one repeated instruction. Task
  success was unobserved.
* The rank diagnostic matched exact order and cost with recall@10 and
  MRR .875 and median context 19 approximate tokens. All six absent
  queries returned nothing. On this shared host, Blood first-response
  median was 11.87 ms. Warm median, p95 and p99 were 1.53, 4.51 and
  5.55 ms with peak RSS 8,144 KiB. The Python worker measured 602.04 ms
  first response, 2.26, 6.26 and 9.98 ms warm, and 82,624 KiB peak.
  Host contention and Python setup affect these numbers.
