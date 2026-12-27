# Cortex → Blood verification — 2026-12-24

## Exact historical boundaries — 281adaa (not release acceptance)

SQLite rounded a future start one microsecond after midnight into the result. `context_rank.py` covers ten fractional starts alongside the 36 system/version cases; `history_rank.py` covers inclusive starts and ends at UTC and +05:30. Python discounts future matches; native historical search excludes them before graph voting. No change to current search or access policy.

[Suite](suite-281adaa.txt): 62 uncached checks and 166 supporting scripts passed. Release `4d139131b2cdc353906321240fb87c53525b6e51e624bd5f180c9d662e16936d`. P-CLI-01 still lacks a matching default chat response; the supplied Jev recording tests a different protocol and input. All 427 file mappings retain limits.

Synthetic matched ABBA p95 ms, Python → Blood (samples per arm). [First](matched.json): absent (32): 1.91 → 1.82; archive (32): 5.86 → 1.89; broad (128): 6.95 → 3.24; duplicate (32): 4.03 → 2.72; immediate (128): 3.86 → 1.76; restart (128): 2.73 → 1.85; revoked (32): 2.71 → 1.41; startup (4): 253.27 → 8.18; write (128): 9.06 → 7.67; snapshot (320): 31.17 → 11.70. Ordered differences: 0. Slower native p95: none.

[Repeat](matched-281adaa-repeat.json): absent (32): 1.58 → 2.89; archive (32): 6.72 → 7.12; broad (128): 7.37 → 6.66; duplicate (32): 4.46 → 5.93; immediate (128): 3.83 → 5.21; restart (128): 3.01 → 2.65; revoked (32): 2.68 → 1.92; startup (4): 239.37 → 8.24; write (128): 9.98 → 15.66; snapshot (320): 47.74 → 9.43. Ordered differences: 0. Slower native p95: absent, archive, duplicate, immediate, write.

[Indexed](indexed_graph.json) cold median 861.75 → 388.22 ms. Both wrong at index 7; see [ablation](model_ablation.json) and [policy](DIFFERENCES.md). Rotating artifacts belong to their checkpoint commits.

## Legacy edge proof and exact default request — 647a0c9 (not release acceptance)

An explicit synthetic upgrade used to retain only two evidence rows versus Python’s 26. `edge_upgrade.py` now matches all 26, including 20 shared task uses; silent or aborted inserts and unsafe identifiers roll back. No new edges. See [limitations](DIFFERENCES.md) for timestamps and repeated use. The [separate offline CLI capture](capture_pruning_request.py) reproduces [this pre-credential request](pruning-request-only.json) with the real selector: score 0.164721 and 14 evidence fields, not the supplied Jev snapshot’s 0.1 and four. The native preview matches the metadata, not a chat answer. No request was transmitted. Do not synthesize a response or probe a service.

[Suite](suite-647a0c9.txt): 166 scripts passed, 0 failed. Blood 0.0.19, 62 uncached checks. Release `eac156b167ecf50ea8a2157184460dd461a7b27da0f2f0609078ae46f7b0afcb`. CLI/MCP BGE 161 points; 199 paired console, 194 malformed CLI, 23 trace and 36 context/date checks. Historical 48-pass eda5e69 verification at 8de39fa and 93817c2 preserved. No model calls or activation. P-CLI-01 remains open: the approved injected Jev replay passed, not the default populated chat path. No approved matching synthetic chat recording. All 427 mappings still carry limits.

Synthetic matched ABBA p95 ms, Python → Blood (samples per arm). [First](matched.json): absent (32): 2.32 → 1.17; archive (32): 6.61 → 1.97; broad (128): 7.62 → 3.11; duplicate (32): 5.10 → 3.06; immediate (128): 4.07 → 1.41; restart (128): 2.65 → 1.24; revoked (32): 2.96 → 1.31; startup (4): 236.89 → 7.33; write (128): 8.54 → 6.55; snapshot (320): 27.33 → 6.35. Ordered differences: 0. Slower native p95: none.

[Repeat](matched-647a0c9-repeat.json): absent (32): 1.83 → 1.24; archive (32): 6.37 → 1.89; broad (128): 6.75 → 2.76; duplicate (32): 4.02 → 2.85; immediate (128): 3.42 → 1.42; restart (128): 3.46 → 1.83; revoked (32): 2.24 → 1.46; startup (4): 245.43 → 8.35; write (128): 9.89 → 6.12; snapshot (320): 27.08 → 6.51. Ordered differences: 0. Slower native p95: none.

[Indexed](indexed_graph.json) cold median 723.35 → 336.14 ms; both wrong at index 7. See [ablation](model_ablation.json) and [differences](DIFFERENCES.md). Separate subsystem pairs are not distributions. Rotating artifacts belong to their checkpoint commits.

## Scope-preserving upgrades and bounded CLI settings — 7789adc (not release acceptance)

`upgrade.py` reproduces loss of channel amber and version v2 on a legacy context mode. Native now rolls back rather than widening visibility, and preserves the valid context-dependent control. `mechanics.py` checks 32 disabled cases including negative, separated and oversized windows. A negative audit window previously yielded seven days instead of one. `jev_recorded.py` also compares enabled empty runs at three finite threshold boundaries. Six invalid settings produced no writes (Python ValueError vs native exit 2, not identical errors).

[Suite](suite-7789adc.txt): 165 scripts passed, 0 failed. Blood 0.0.19, 62 uncached checks. Release `cd3fe24ac7e114594350130191a7552ae6bac65b3b01b7c0cacb2011d2ac32c8`. CLI/MCP BGE 161 points; 199 paired console, 194 malformed CLI, 23 trace and 36 context/date checks. Historical 48-pass eda5e69 verification at 8de39fa and 93817c2 preserved. No model calls or activation. P-CLI-01 remains open: the approved injected Jev replay passed, not the default populated chat path. No approved matching synthetic chat recording. All 427 mappings still carry limits.

Synthetic matched ABBA p95 ms, Python → Blood (samples per arm). [First](matched.json): absent (32): 1.71 → 1.11; archive (32): 7.69 → 3.71; broad (128): 7.31 → 3.34; duplicate (32): 3.21 → 3.15; immediate (128): 3.47 → 2.92; restart (128): 2.56 → 1.57; revoked (32): 3.47 → 1.24; startup (4): 220.38 → 9.12; write (128): 8.78 → 8.38; snapshot (320): 27.12 → 6.54. Ordered differences: 0. Slower native p95: none.

[Repeat](matched-7789adc-repeat.json): absent (32): 1.64 → 1.00; archive (32): 6.37 → 2.13; broad (128): 7.55 → 3.31; duplicate (32): 3.32 → 2.03; immediate (128): 3.22 → 1.73; restart (128): 2.96 → 1.44; revoked (32): 2.48 → 1.83; startup (4): 230.41 → 8.06; write (128): 8.50 → 6.48; snapshot (320): 27.06 → 6.44. Ordered differences: 0. Slower native p95: none.

[Indexed](indexed_graph.json) cold median 665.50 → 276.77 ms; both wrong at index 7. See [ablation](model_ablation.json) and [differences](DIFFERENCES.md). Separate subsystem pairs are not distributions. Rotating artifacts belong to their checkpoint commits.

## Default protocol control and filtered restore plan — 5f6260a (not release acceptance)

The supplied Jev recording is verified, not missing. The injected CLI comparison at 024b2d9 passes again. `pruning_transport.py` establishes a different gap: the pinned default chat parser rejects that exact response. With no credentials the CLI raises AutoJudgeError and records one failed run, versus native exit 2 with no run. Neither writes a decision. Do not synthesize a chat envelope or repeat the probe. A positive default-path comparison needs a matching approved recorded chat request, selector snapshot and original reply. Independently, eight read-only `core-restore-plan` comparisons passed. Python pinned stale ID content in the control; Blood counted it missing. No restore writes or wider review authority.

CLI/MCP BGE 161 points, 199 paired console comparisons, 194 invalid invocations, 36 date/context comparisons, 23 trace controls. Strict also checks the sixth file-audit column: 427 mapped rows still carry 175 distinct limitation notes. A complete fixture table alone cannot sign off provider hooks, default inference, dashboard sessions or other partial implementations. Previous timing regressions remain documented below.

[Suite](suite-5f6260a.txt), release `c3b06380bd0de29c7ef9588b70417a0ce2d03a4b728740e6d5371601f63e6aa8`. Blood 0.0.19: 62 uncached checks; 165 scripts passed, 0 failed. Strict exit 1: P-CLI-01 blocked. All 427 rows mapped in 15 subsystems; mapped does not mean complete. Preserved 93817c2 and the 48-pass eda5e69 baseline at 8de39fa. No service calls to a model or live changes.

Synthetic ABBA p95 ms Python → Blood (samples per arm). [matched.json](matched.json): absent (32): 1.51 → 1.13; archive (32): 8.95 → 2.15; broad (128): 8.23 → 2.72; duplicate (32): 3.18 → 2.27; immediate (128): 3.40 → 1.78; restart (128): 2.64 → 1.32; revoked (32): 2.83 → 1.30; startup (4): 243.85 → 6.75; write (128): 8.35 → 7.21; snapshot (320): 24.30 → 6.63. Ordered differences: 0. Slower native p95: none.

[matched-5f6260a-repeat.json](matched-5f6260a-repeat.json): absent (32): 1.77 → 1.39; archive (32): 6.20 → 2.51; broad (128): 6.91 → 3.10; duplicate (32): 3.56 → 2.40; immediate (128): 3.53 → 1.61; restart (128): 2.48 → 1.66; revoked (32): 2.01 → 1.29; startup (4): 252.04 → 7.61; write (128): 9.16 → 6.33; snapshot (320): 26.00 → 5.98. Ordered differences: 0. Slower native p95: none. Individual subsystem pairs are not distributions. Prior rotating artifacts are available at their checkpoint commits.

[Indexed](indexed_graph.json) cold median 667.46 → 282.11 ms; same false positive at 7. See [ablation](model_ablation.json) and [policy](DIFFERENCES.md). No quality waiver.

## Recorded Jev CLI shadow replay — 024b2d9 (not release acceptance)

The approved fictional exchange is present and verified. See `tests/parity/jev_recorded.py`: Python and Blood both proposed cool at 0.77 rather than archive. Run and decision ledgers match after ID/time normalization, with no change to memory, membership, history or edges. The native test build injects a digest-checked recording; Python injects Jev and the original relevance/activity snapshot. The release matches enabled empty pruning but refuses populated work. Default Python pruning selects chat, not Jev; do not reuse a System One response as chat or call an endpoint. Named review only. See DIFFERENCES.md for full scope.

[Suite](suite-024b2d9.txt), release `9013596da598f36dca406c1cf7af9d31da4a3359af5d07ac646339f71a3cc3d3`. Blood 0.0.19: 62 uncached checks; 163 scripts passed, 0 failed. Strict exit 1: P-CLI-01 blocked. All 427 rows mapped in 15 subsystems; mapped does not mean complete. Preserved 93817c2 and the 48-pass eda5e69 baseline at 8de39fa. No service calls to a model or live changes.

Synthetic ABBA p95 ms Python → Blood (samples per arm). [matched.json](matched.json): absent (32): 3.54 → 2.06; archive (32): 47.75 → 5.38; broad (128): 11.74 → 4.63; duplicate (32): 13.12 → 14.57; immediate (128): 6.51 → 6.21; restart (128): 4.12 → 2.25; revoked (32): 5.51 → 2.25; startup (4): 278.88 → 18.47; write (128): 18.48 → 23.47; snapshot (320): 26.95 → 6.61. Ordered differences: 0. Slower native p95: duplicate, write.

[matched-024b2d9-repeat.json](matched-024b2d9-repeat.json): absent (32): 1.72 → 1.70; archive (32): 6.78 → 6.90; broad (128): 7.41 → 4.20; duplicate (32): 5.14 → 4.16; immediate (128): 4.34 → 2.33; restart (128): 2.69 → 1.71; revoked (32): 2.91 → 2.67; startup (4): 264.58 → 7.14; write (128): 9.75 → 8.56; snapshot (320): 27.22 → 6.38. Ordered differences: 0. Slower native p95: archive. Individual subsystem pairs are not distributions. Prior rotating artifacts are available at their checkpoint commits.

[Indexed](indexed_graph.json) cold median 758.94 → 304.17 ms; same false positive at 7. See [ablation](model_ablation.json) and [policy](DIFFERENCES.md). No quality waiver.

## Mixed-activity pruning and candidate selection — 4a697f6 (not release acceptance)

`--read-db DB pruning-preview [1..50]` compares ordered provider metadata without content, calls or ledger effects. At 2e9d47b SQLite integer division erased fractional helpful/harmful activity. One use and one helpful outcome scored 0.221562 instead of 0.291562 and slipped under 0.25. Casting the denominator to REAL leaves all four above-threshold ledgers unchanged and matches the other six admitted scores. A 5001-row differential checks truncation before pending exclusions; pins change the scanned window, holds remain excluded. These are deterministic candidate and operator-decision tests, not model answers. See `tests/parity/pruning.py`. Repeat timings varied sharply; no steady-state speed guarantee.

[Suite](suite-4a697f6.txt), SHA-256 `93e9154d239def9a23e822ee788816f306c1320add30df62d631d68b43be0301`. 62 uncached checks and 162 scripts passed. CLI/MCP home BGE 161 points, 199 paired console checks, 194 invalid calls, 36 context/date comparisons, 23 trace controls. Preserved 93817c2 ancestry and 48 eda5e69 passes at 8de39fa. No live changes or model service calls.

Synthetic ABBA p95 ms Python → Blood (samples per arm). [matched.json](matched.json): absent (32): 1.73 → 2.55; archive (32): 6.24 → 1.73; broad (128): 7.28 → 2.82; duplicate (32): 3.62 → 3.99; immediate (128): 4.10 → 2.78; restart (128): 2.68 → 1.63; revoked (32): 2.67 → 1.19; startup (4): 272.72 → 9.67; write (128): 9.75 → 7.52; snapshot (320): 28.70 → 5.98. Ordered differences: 0. Slower native p95: absent, duplicate.

[matched-4a697f6-repeat.json](matched-4a697f6-repeat.json): absent (32): 5.22 → 2.07; archive (32): 16.97 → 5.50; broad (128): 17.09 → 4.34; duplicate (32): 29.96 → 8.11; immediate (128): 15.71 → 2.91; restart (128): 8.33 → 2.37; revoked (32): 7.32 → 2.17; startup (4): 531.97 → 8.78; write (128): 34.42 → 13.24; snapshot (320): 30.53 → 6.25. Ordered differences: 0. Slower native p95: none. Subsystem operation pairs are not distributions. Retain prior regressions. Rotating links from older entries refer to their original commits.

[Indexed](indexed_graph.json) cold median 673.11 → 294.70 ms. Same false positive at 7 on all four runs. See [ablation](model_ablation.json) and [policy](DIFFERENCES.md); no lab waiver or blanket authority.

`python3 -B docs/parity/gates.py docs/parity/suite-4a697f6.txt --strict` exits 1: 50 bounded passes; P-CLI-01 lacks an approved pre-existing nonempty synthetic pruning exchange. No invented answers or System One probe. 427 mappings across 15 subsystems still include partial behavior, including provider hooks, judgment and dashboard sessions.

## Private core backup — 2e9d47b (not release acceptance)

`--read-db DB core-export [cap]` returns Markdown in JSON, never writes files. Matched human body, parsed payload and omission counts at exact boundaries, including Unicode. Approved standalone technical members only; refused scoped, revoked, credential or malformed input. No restore. Separate regression: four mixed-activity operator proposals incorrectly accepted; see next source revision for repair.

[Suite](suite-2e9d47b.txt), SHA-256 `60a90472739e1fa0173f9aa8527955280000be96ff77700629a3efab8ef3e4eb`. 62 uncached checks and 162 scripts passed. CLI/MCP home BGE 161 points, 199 paired console checks, 194 invalid calls, 36 context/date comparisons, 23 trace controls. Preserved 93817c2 ancestry and 48 eda5e69 passes at 8de39fa. No live changes or model service calls.

Synthetic ABBA p95 ms Python → Blood (samples per arm). [matched.json](matched.json): absent (32): 1.95 → 1.32; archive (32): 8.20 → 2.87; broad (128): 7.40 → 2.79; duplicate (32): 4.99 → 3.25; immediate (128): 4.20 → 1.63; restart (128): 2.84 → 1.53; revoked (32): 2.48 → 1.19; startup (4): 265.66 → 7.56; write (128): 9.82 → 7.47; snapshot (320): 25.48 → 6.25. Ordered differences: 0. Slower native p95: none.

[matched-2e9d47b-repeat.json](matched-2e9d47b-repeat.json): absent (32): 2.41 → 1.33; archive (32): 9.22 → 2.88; broad (128): 7.83 → 3.58; duplicate (32): 4.94 → 11.48; immediate (128): 4.26 → 3.33; restart (128): 3.97 → 2.05; revoked (32): 3.37 → 1.82; startup (4): 249.88 → 11.70; write (128): 11.87 → 13.51; snapshot (320): 32.21 → 6.82. Ordered differences: 0. Slower native p95: duplicate, write. Subsystem operation pairs are not distributions. Retain prior regressions. Rotating links from older entries refer to their original commits.

[Indexed](indexed_graph.json) cold median 777.60 → 348.27 ms. Same false positive at 7 on all four runs. See [ablation](model_ablation.json) and [policy](DIFFERENCES.md); no lab waiver or blanket authority.

`python3 -B docs/parity/gates.py docs/parity/suite-2e9d47b.txt --strict` exits 1: 50 bounded passes; P-CLI-01 lacks an approved pre-existing nonempty synthetic pruning exchange. No invented answers or System One probe. 427 mappings across 15 subsystems still include partial behavior, including provider hooks, judgment and dashboard sessions.

## Signed ledger windows and legacy JSON — 660ad44 (not release acceptance)

Built `d0ec779`; `660ad44` changes only `gates.tsv` to record the observed counts. [Suite](suite-660ad44.txt), SHA-256 `90f88890c0a3b58e28b74600c58b3fadb4e800ceb32e88be42a0079e8a1e6a1b`: 62 uncached checks and 162 scripts passed. Preserved 93817c2 ancestry and verified the 48-pass eda5e69 snapshot at 8de39fa. [CLI](cli_evidence.json): 58 successful command pairs, 79 command/flag pairs, 199 console comparisons and 194 invalid invocations. The old build exited 2 where Python exited 0 for `traces --limit=-9223372036854775809` and for `write-decisions --limit -1` on a malformed row. Blood now checks the entire signed ASCII decimal before clamping read windows; wrong-shaped or malformed containers fall back to empty in lists and summaries without changing either ledger. No change to mutation permissions. Includes duplicate remember rollback, 23 redacted trace controls, 36 context/date comparisons and 161 semantic points on CLI and repeated MCP via the isolated home model path.

Synthetic ABBA p95 ms, Python → Blood (samples per arm). No ordered differences in direct MCP or snapshot. [First](matched.json): absent (32): 1.75 → 1.07; archive (32): 6.00 → 2.20; broad (128): 7.28 → 2.67; duplicate (32): 3.83 → 2.36; immediate (128): 3.80 → 1.75; restart (128): 2.48 → 1.46; revoked (32): 2.62 → 1.02; startup (4): 232.67 → 7.80; write (128): 8.28 → 7.70; snapshot (320): 41.95 → 7.80. Slower native p95: none.

[Repeat](matched-660ad44-repeat.json): absent (32): 3.59 → 2.86; archive (32): 14.22 → 7.56; broad (128): 11.88 → 6.73; duplicate (32): 20.67 → 9.06; immediate (128): 6.23 → 3.38; restart (128): 5.59 → 2.86; revoked (32): 4.86 → 2.23; startup (4): 332.35 → 13.31; write (128): 18.14 → 14.27; snapshot (320): 28.03 → 7.15. Slower native p95: none. Both arms varied considerably. Keep prior absent, restart and write regressions in view. [Subsystem timings](subsystem_pairs.json) are single operations, not distributions.

[Indexed](indexed_graph.json) cold median 701.50 → 291.81 ms. Both arms scored 7/8 twice: index 7 returned the lantern for “quantum hedgehogs”. The [same-binary ablation](model_ablation.json) reproduces the Python false positive without graph or semantic fusion. Lab abstention is not a waiver. [Differences](DIFFERENCES.md) governs privacy-first named-set confirmation. `check_measurements.py` now rejects missing answer comparisons, stale ablations and incorrect summaries and independently verifies flag coverage.

`python3 -B docs/parity/gates.py docs/parity/suite-660ad44.txt --strict` exits 1: 50 bounded passes, P-CLI-01 blocked. No approved nonempty synthetic pruning exchange in the attached or tracked fixtures. The pinned Jev tests construct responses; they cannot prove a real judgment. No System One probe. The [427 mappings](file_audit.tsv) cover 15 subsystems but do not close their limitations, including judge replay, provider integration and dashboard sessions. No activation or deployment. Older rotating artifact links refer to their original revisions.

## Duplicate write and preload fixes; strict release check still fails — 2972061

[Integrated suite](suite-2972061.txt), SHA-256 `29b39e01d3cb7d2b404b24c605f0310dffff9a4f7a139e5c415c4868a3a9ff78`. 62 uncached checks; 162 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. History check: 8de39fa binds 48 passes to eda5e69; both eda5e69 and 93817c2 are ancestors. The [file audit](file_audit.tsv) moved from 207 unmapped at 295bf7d to 160 at 338b71d and zero now. Its 173 distinct limitations are not sign-offs. New comparisons fixed a late duplicate leaving the standalone term out of order and a 2,000-token preload returning two hits instead of six. Weighted postings, frequencies, rollback, 48 ordered preload cases, 36 context cases and 23 trace controls passed. 151 paired CLI comparisons and both home-based BGE surfaces passed. Release evidence now checks implementation and suite files against the tested source. See [offline commands](OFFLINE_COMMANDS.md) and [differences](DIFFERENCES.md). Retain earlier absent, restart and write regressions.

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 1.66 → 1.23; archive (32): 6.32 → 2.00; broad (128): 6.44 → 2.93; duplicate (32): 3.53 → 3.06; immediate (128): 3.25 → 1.67; restart (128): 2.68 → 1.44; revoked (32): 2.41 → 1.19; startup (4): 238.33 → 8.29; write (128): 8.15 → 6.60. Snapshot: 29.30 → 8.01. Slower native p95: none.

[Repeat](matched-2972061-repeat.json): absent (32): 2.77 → 1.22; archive (32): 8.11 → 3.58; broad (128): 7.65 → 3.41; duplicate (32): 5.48 → 4.12; immediate (128): 4.43 → 1.98; restart (128): 4.14 → 1.62; revoked (32): 3.69 → 1.83; startup (4): 251.74 → 8.39; write (128): 10.72 → 10.08. Snapshot: 28.59 → 6.74. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 668.73 → 288.54 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-2972061.txt --strict` exits 1. 50 bounded passes are not release acceptance. All 427 files have evidence links and remaining-behavior notes, not 427 parity sign-offs. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## All file rows mapped; release still blocked — 4c0df75

[Integrated suite](suite-4c0df75.txt), SHA-256 `86470e937f5a01cf24c06467949b2dc1b01d4d0080c18787dbec2c93f66ee5d3`. 62 uncached checks; 161 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. The [file audit](file_audit.tsv) reached zero blank mappings from 160 at 338b71d and 207 at 295bf7d. Native evidence ranges from full fixture comparisons to aggregate projections and intentional safety refusals. The last column is still required reading. Outstanding examples: adaptive learning, full loader and provider hooks, proxy sessions, automatic lifecycle changes and nonempty model-backed pruning. Operator scope and explicit restrictions are in [offline commands](OFFLINE_COMMANDS.md) and [differences](DIFFERENCES.md). Script replay matched ordered IDs on 200 full-size searches and 17 smaller calls after adding depth-one self votes; those instrumented runs are not timings. Retain earlier absent, restart and write regressions.

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 1.93 → 1.74; archive (32): 7.79 → 4.74; broad (128): 7.97 → 3.98; duplicate (32): 9.47 → 5.66; immediate (128): 4.78 → 1.98; restart (128): 2.80 → 2.31; revoked (32): 3.56 → 1.67; startup (4): 298.19 → 8.60; write (128): 11.36 → 10.07. Snapshot: 25.94 → 6.87. Slower native p95: none.

[Repeat](matched-4c0df75-repeat.json): absent (32): 2.73 → 1.27; archive (32): 8.66 → 2.01; broad (128): 8.99 → 2.90; duplicate (32): 5.34 → 2.60; immediate (128): 4.95 → 2.09; restart (128): 3.87 → 2.07; revoked (32): 3.27 → 1.43; startup (4): 260.77 → 8.00; write (128): 9.63 → 6.96. Snapshot: 28.93 → 6.55. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 754.70 → 303.45 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-4c0df75.txt --strict` exits 1. 50 bounded passes are not release acceptance. All 427 files have evidence links and remaining-behavior notes, not 427 parity sign-offs. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## Synthetic task labels, extraction checks and per-turn costs — 086d16d

[Integrated suite](suite-086d16d.txt), SHA-256 `1412b2851d90314e3c55094db4415a6278e5b6e63759f5328ee46e45cc6a1772`. 62 uncached checks; 149 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. Both classifiers agreed on all 53 labels but scored only 44 correct. Fixed the 15.25 mean rounding discrepancy; tested ten half-step means. Additional read-only checks cover assignment buckets, confidence ties, event arithmetic, claims, quotes and directive exceptions. [Boundaries](OFFLINE_COMMANDS.md). No new mutation or retention authority. Retain earlier tail regressions.

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 1.69 → 2.66; archive (32): 5.94 → 3.68; broad (128): 7.00 → 4.96; duplicate (32): 5.37 → 3.48; immediate (128): 4.00 → 2.50; restart (128): 2.65 → 1.90; revoked (32): 2.60 → 2.23; startup (4): 244.24 → 13.30; write (128): 8.89 → 9.78. Snapshot: 29.53 → 6.49. Slower native p95: absent, write.

[Repeat](matched-086d16d-repeat.json): absent (32): 2.04 → 1.63; archive (32): 7.77 → 3.44; broad (128): 7.15 → 3.31; duplicate (32): 4.75 → 2.80; immediate (128): 3.86 → 1.69; restart (128): 3.79 → 1.74; revoked (32): 2.89 → 1.48; startup (4): 255.19 → 15.31; write (128): 8.98 → 7.08. Snapshot: 28.00 → 6.92. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 759.17 → 324.22 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-086d16d.txt --strict` exits 1. 50 bounded passes are not release acceptance. 30 unmapped paths: evaluation 13, operations 8, viewer 7, rust-service 1, provider-hermes 1. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## Read-only learning and ranking evidence — b5b0c9b

[Integrated suite](suite-b5b0c9b.txt), SHA-256 `3536cff0bb5a5a27e8fe7e33dd2c9163a402837a22480429140326a5d9b6f9b8`. 62 uncached checks; 142 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. Paired relationship proposals, optional ledger windows, dispute components, five shadow policies on 211 traces, 691 nearest alternatives and dashboard arithmetic. See [operator notes](OFFLINE_COMMANDS.md). No automatic interception, reversal, retention or activation. Numeric boundary vectors are not measurements. Retain the earlier unstable absent, restart and write tails.

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 3.13 → 0.91; archive (32): 7.70 → 2.19; broad (128): 9.15 → 2.94; duplicate (32): 4.31 → 2.38; immediate (128): 3.89 → 1.70; restart (128): 2.99 → 1.28; revoked (32): 2.83 → 1.03; startup (4): 247.67 → 8.22; write (128): 8.49 → 6.60. Snapshot: 28.37 → 6.60. Slower native p95: none.

[Repeat](matched-b5b0c9b-repeat.json): absent (32): 1.96 → 1.00; archive (32): 7.12 → 1.59; broad (128): 7.48 → 2.63; duplicate (32): 4.05 → 2.28; immediate (128): 4.11 → 1.50; restart (128): 2.92 → 1.12; revoked (32): 2.41 → 0.88; startup (4): 259.60 → 6.75; write (128): 8.70 → 6.14. Snapshot: 60.31 → 11.34. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 883.24 → 593.17 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-b5b0c9b.txt --strict` exits 1. 50 bounded passes are not release acceptance. 48 unmapped paths: evaluation 21, viewer 11, operations 8, cognition 3, lifecycle 2, admission 1, rust-service 1, provider-hermes 1. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## Trusted contradiction scoring and offline impact reports — 3f6b65e

[Integrated suite](suite-3f6b65e.txt), SHA-256 `7b9178452f1a808defd36b93a964d78677b1a3f2934fae1a37afa8752a39d875`. 62 uncached checks; 138 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. The prior scorer ignored contradiction risk. The same synthetic result changed from 0.66213 to the pinned 0.51213. Paired CLI and persistent reader checked nine successive evidence states. Eligibility exclusions, unit audits, tool evidence and read-only impact counts are described in [operator notes](OFFLINE_COMMANDS.md). No activation or envelope write. Retain the prior unstable absent/restart/write tail results.

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 2.55 → 1.26; archive (32): 7.11 → 2.55; broad (128): 7.21 → 2.54; duplicate (32): 4.59 → 2.48; immediate (128): 5.55 → 1.65; restart (128): 2.91 → 1.42; revoked (32): 2.51 → 0.91; startup (4): 244.99 → 8.12; write (128): 10.63 → 6.48. Snapshot: 36.83 → 7.37. Slower native p95: none.

[Repeat](matched-3f6b65e-repeat.json): absent (32): 1.76 → 0.91; archive (32): 9.47 → 1.76; broad (128): 7.51 → 2.88; duplicate (32): 3.30 → 3.10; immediate (128): 3.72 → 1.64; restart (128): 3.02 → 1.51; revoked (32): 2.58 → 0.83; startup (4): 248.84 → 11.65; write (128): 9.50 → 7.71. Snapshot: 32.48 → 7.43. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 721.47 → 299.66 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-3f6b65e.txt --strict` exits 1. 50 bounded passes are not release acceptance. 69 unmapped paths: evaluation 28, viewer 11, cognition 10, operations 8, relations-entities 5, lifecycle 4, admission 1, rust-service 1, provider-hermes 1. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## One-shot terminal and authenticated Rust comparisons — df0c6b5

[Integrated suite](suite-df0c6b5.txt), SHA-256 `03d0c5574e14f964e2657bd71de9fb9ffcdfb35a4028b42984140acdcca3e82e`. 62 uncached checks; 134 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. 42 terminal cases match both Rust binaries, including active proposals and shadow failures. 13 authenticated pulse bodies match; denial, root headers and unavailable upstream checked. No watch, proxy or session equivalence. Rust builds from pinned offline archive; see [operator instructions](OFFLINE_COMMANDS.md). The previous 0456d81 absent tails regressed twice; its first write tail also regressed.

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 2.39 → 1.87; archive (32): 8.55 → 2.97; broad (128): 7.89 → 3.44; duplicate (32): 15.18 → 3.13; immediate (128): 6.13 → 2.24; restart (128): 5.06 → 1.87; revoked (32): 3.39 → 1.50; startup (4): 253.30 → 7.26; write (128): 14.86 → 8.08. Snapshot: 25.67 → 6.01. Slower native p95: none.

[Repeat](matched-df0c6b5-repeat.json): absent (32): 1.76 → 0.96; archive (32): 6.09 → 1.79; broad (128): 7.10 → 2.57; duplicate (32): 3.12 → 2.34; immediate (128): 3.46 → 1.55; restart (128): 3.52 → 1.18; revoked (32): 2.88 → 1.07; startup (4): 257.54 → 7.59; write (128): 8.01 → 6.96. Snapshot: 27.38 → 7.14. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 681.10 → 331.66 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-df0c6b5.txt --strict` exits 1. 50 bounded passes are not release acceptance. 95 unmapped paths: evaluation 28, operations 21, relations-entities 12, viewer 11, cognition 10, lifecycle 10, admission 1, rust-service 1, provider-hermes 1. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## Evidence drift, preference and calibration checks — 0456d81

[Integrated suite](suite-0456d81.txt), SHA-256 `c058cad38c444fdfd4c0fc66d4dcadc3733cafdde70ee1dd25f226c288a42e2d`. 62 uncached checks; 131 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. With the pinned labels, depth-zero at 0.40 suppressed 13 results including four hits. Calibration now uses the default graph restart and matches eight suppressed, zero lost hits and all nine thresholds. Original frozen digest unchanged. New tests also pair two actual synthetic benchmark reports, 87 preference cases, 40 revival reports, citation scope, immutable metadata and 25 summary drift plans. See [operator boundaries](OFFLINE_COMMANDS.md).

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 3.51 → 4.69; archive (32): 10.78 → 5.28; broad (128): 8.38 → 7.78; duplicate (32): 7.86 → 4.74; immediate (128): 5.54 → 2.98; restart (128): 4.72 → 1.26; revoked (32): 3.27 → 2.43; startup (4): 372.27 → 18.28; write (128): 11.98 → 12.37. Snapshot: 32.09 → 8.74. Slower native p95: absent, write.

[Repeat](matched-0456d81-repeat.json): absent (32): 2.38 → 2.58; archive (32): 8.19 → 3.27; broad (128): 7.98 → 4.30; duplicate (32): 4.53 → 3.57; immediate (128): 5.75 → 1.94; restart (128): 3.42 → 2.83; revoked (32): 3.62 → 2.27; startup (4): 274.48 → 13.05; write (128): 9.93 → 8.44. Snapshot: 31.56 → 6.72. Slower native p95: absent. [Indexed model + graph](indexed_graph.json) cold median 725.30 → 295.50 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-0456d81.txt --strict` exits 1. 50 bounded passes are not release acceptance. 119 unmapped paths: evaluation 28, rust-service 25, operations 21, relations-entities 12, viewer 11, cognition 10, lifecycle 10, admission 1, provider-hermes 1. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## Clocked lifecycle, scoped observation checks and two-pass diagnostics — 6c1d5fb

[Integrated suite](suite-6c1d5fb.txt), SHA-256 `1aa2d902d015999d9df8cc3f0e6808719c1ad67e97ec7affef31a52c4dcee3ba`. 62 uncached checks; 126 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. Matched 90 expiry classifications, 20 episode reports, 29 slot comparisons, four named CLI explanations, 20 deterministic two-pass outcomes, aggregate core, edge, confirmation and compaction reports. No lifecycle mutation, new sharing, model judging, or deletion scope. See [operator boundaries](OFFLINE_COMMANDS.md).

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 2.31 → 1.05; archive (32): 7.54 → 1.72; broad (128): 6.99 → 2.64; duplicate (32): 3.42 → 3.01; immediate (128): 3.55 → 1.53; restart (128): 3.38 → 1.24; revoked (32): 2.39 → 0.87; startup (4): 232.58 → 8.10; write (128): 8.00 → 6.77. Snapshot: 27.03 → 7.10. Slower native p95: none.

[Repeat](matched-6c1d5fb-repeat.json): absent (32): 2.34 → 1.17; archive (32): 8.31 → 2.01; broad (128): 8.37 → 2.91; duplicate (32): 6.40 → 2.64; immediate (128): 4.41 → 1.81; restart (128): 3.26 → 1.34; revoked (32): 4.58 → 1.45; startup (4): 246.52 → 7.97; write (128): 12.27 → 6.59. Snapshot: 27.35 → 6.31. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 703.37 → 355.29 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-6c1d5fb.txt --strict` exits 1. 50 bounded passes are not release acceptance. 137 unmapped paths: evaluation 33, rust-service 25, operations 21, cognition 20, lifecycle 13, relations-entities 12, viewer 11, admission 1, provider-hermes 1. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## Offline symbol comparison and admission previews — b152bf6

[Integrated suite](suite-b152bf6.txt), SHA-256 `fcc646612e53f249ecc930f293155da279871d9690e79c4b8fed444609818733`. 62 uncached checks; 118 scripts passed, 0 failed. [CLI observations](cli_evidence.json): 58 commands and 79 command/flag pairs with zero exits on both sides. Six symbol comparison pairs on explicit non-Git trees; 80 dry-run projections, six CLI report bodies, 14 signature cases and six source precedence controls. Refuses custom reasons and unsafe previews. No rule mutations. See [operators](OFFLINE_COMMANDS.md).

Matched synthetic ABBA p95 in ms, Python → Blood (samples per arm). No ordered drift on direct MCP or snapshot. [First](matched.json): absent (32): 2.27 → 1.22; archive (32): 6.77 → 2.04; broad (128): 7.44 → 2.85; duplicate (32): 4.63 → 2.32; immediate (128): 5.25 → 1.60; restart (128): 3.08 → 1.38; revoked (32): 2.83 → 1.00; startup (4): 248.46 → 8.48; write (128): 9.83 → 7.07. Snapshot: 24.97 → 6.30. Slower native p95: none.

[Repeat](matched-b152bf6-repeat.json): absent (32): 1.84 → 1.15; archive (32): 5.81 → 1.99; broad (128): 6.82 → 2.92; duplicate (32): 3.05 → 2.92; immediate (128): 3.67 → 2.06; restart (128): 2.60 → 1.68; revoked (32): 2.36 → 1.22; startup (4): 225.90 → 7.83; write (128): 8.82 → 6.87. Snapshot: 26.41 → 6.62. Slower native p95: none. [Indexed model + graph](indexed_graph.json) cold median 668.04 → 276.70 ms. Both arms returned 1 at index 7 instead of abstaining in both runs (7/8). [Subsystem comparisons](subsystem_pairs.json) are one operation each. Historical rotating links refer to their original commits.

`python3 -B docs/parity/gates.py docs/parity/suite-b152bf6.txt --strict` exits 1. 50 bounded passes are not release acceptance. 155 unmapped paths: evaluation 33, rust-service 25, lifecycle 23, operations 21, cognition 20, relations-entities 14, viewer 11, admission 7, provider-hermes 1. Even mapped paths can have limitations. P-CLI-01 still lacks an approved offline nonempty model-backed exchange. No System One probe, unsafe archive, blanket review, activation or deployment. See [differences](DIFFERENCES.md). Preserve named-set preview/confirmation only and the 48-pass baseline at 8de39fa.

## Offline policy and project plans — b8ecfe7

[Integrated release](suite-b8ecfe7.txt) `b35468ddcd7482552f375f8cf137ab82b9a4b2445427ab871e26f58d35c7f30b`: 62 uncached checks, 115 scripts, [58 successful paired command exits and 79 observed command/flag names](cli_evidence.json). Seven signed project windows compared against Python's plan and script without scope changes. 297 admission and 864 pruning **arithmetic** cases matched. No inference, responses or transport. These do not establish nonempty model-backed CLI behavior. P-CLI-01 remains blocked, with no approved offline exchange attached. See [differences](DIFFERENCES.md). No System One probe, activation, text-only built-in archive or blanket approval. Preserve confirmed named-only bulk approval.

Two matched ABBA runs, Python → Blood p95 in ms (per-side sample counts); no direct MCP ordered differences. [First](matched.json): absent (32): 2.06 → 1.21; archive (32): 7.13 → 2.18; broad (128): 7.10 → 3.47; duplicate (32): 5.03 → 3.61; immediate (128): 4.49 → 1.72; restart (128): 2.67 → 0.97; revoked (32): 2.97 → 1.03; startup (4): 274.60 → 8.03; write (128): 9.86 → 7.61. Snapshot 25.91 → 5.82. Slower native p95: none.

[Repeat](matched-b8ecfe7-repeat.json): absent (32): 3.00 → 1.08; archive (32): 11.20 → 1.72; broad (128): 10.58 → 2.63; duplicate (32): 4.08 → 2.09; immediate (128): 4.01 → 1.43; restart (128): 3.20 → 1.30; revoked (32): 5.19 → 1.08; startup (4): 241.05 → 8.27; write (128): 9.65 → 6.19. Snapshot 26.22 → 6.53. Slower native p95: none. [Indexed graph](indexed_graph.json) cold median 669.85 → 293.63 ms. Each arm scored 7/8 twice: index 7 returned 1 instead of abstaining. [Subsystem pairs](subsystem_pairs.json) cover one operation each, not full parity.

The manifest binds the hashes of the [file audit](file_audit.tsv) and four measurement files. `python3 -B docs/parity/check_measurements.py` rejects missing, repeated and untested mappings, mixed releases, mismatched snapshot workloads, invalid sample counts, nonfinite timing and incomplete graph or subsystem results. Changed latency is reportable, but invalidates old evidence. `python3 -B docs/parity/gates.py docs/parity/suite-b8ecfe7.txt --strict` exits 1 for blocked gates **or** unmapped files. 50 bounded passes are not release acceptance. 160 unmapped paths remain: evaluation 33, lifecycle 25, Rust 25, operations 21, cognition 20, relations 14, viewer 11, admission 9, provider 2. Mapped entries may be partial; consult their limitations. Prior 48-pass eda5e69 baseline preserved at 8de39fa; 93817c2 remains an ancestor.

For the restored compiler, `export TMPDIR="$PWD/.blood"` before the card build exports. Rust oracle at `$HERMES_HOME/cache/scratch/cortex-blood-rust-oracle/debug/cortex-cli`. No outstanding runs. Independent next implementation: compare `scripts/check_live_drift.py` symbol-level output on explicitly supplied **synthetic** repo and plugin trees (not the filename-only `plugin_drift.py`). Never use inferred paths. Continue `dry_run.py` and `scripts/dry_run.py` against disposable stores, screening credentials before any output. Earlier rotating measurement links refer to their checkpoint commits.

## Session, queue and shadow verification — 8fc995d

[Suite](suite-8fc995d.txt): 62 uncached native checks, 113 scripts, [58 paired command successes and 79 observed command/flag names](cli_evidence.json). 16 blocked-worker bursts compared pending order and FTS counts, not asynchronous execution. 15 follow-ups matched session score deltas; wrong audience and revoked rows excluded. 11 abstention guards and seven ledger summaries matched; no ranking or retention change. See [offline commands](OFFLINE_COMMANDS.md). 162 unmapped paths at this revision; mapped paths can be partial. Frozen 8de39fa report still binds 48 passes to eda5e69; both it and 93817c2 are ancestors. P-CLI-01 blocked: 50 bounded passes, not acceptance. No approved nonempty synthetic judge recording attached. Preserve named-only confirmed approval and no automatic built-in removal; no live access or judge probes.

Two matched ABBA runs, Python → Blood p95 in ms (per-side sample counts); no direct MCP ordered differences. [First](matched.json): absent (32): 1.76 → 1.63; archive (32): 5.78 → 1.92; broad (128): 6.16 → 2.73; duplicate (32): 4.37 → 2.08; immediate (128): 3.34 → 1.36; restart (128): 2.58 → 1.34; revoked (32): 2.51 → 1.03; startup (4): 232.26 → 8.18; write (128): 7.91 → 6.01. Snapshot 27.73 → 6.68. Slower native p95: none.

[Repeat](matched-8fc995d-repeat.json): absent (32): 1.63 → 1.49; archive (32): 6.39 → 2.23; broad (128): 6.94 → 3.22; duplicate (32): 3.68 → 2.83; immediate (128): 4.00 → 1.56; restart (128): 2.84 → 1.46; revoked (32): 2.78 → 1.05; startup (4): 266.43 → 7.44; write (128): 8.26 → 6.50. Snapshot 26.07 → 7.42. Slower native p95: none. [Indexed graph](indexed_graph.json) cold median 674.02 → 288.81 ms. Each arm scored 7/8 twice: index 7 returned 1 instead of abstaining. [Subsystem pairs](subsystem_pairs.json) cover one operation each, not full parity.

Run `python3 -B docs/parity/check_measurements.py` to verify all four artifact digests, six negative controls and changed-tail detection. `python3 -B docs/parity/gates.py docs/parity/suite-8fc995d.txt --strict` exits 1. No measurements pending. Use the local compiler setup below (`export TMPDIR="$PWD/.blood"` before build exports). Older links to rotating files should be read at their recording commits.

## Offline cache and model verification — 316b5db

[Suite](suite-316b5db.txt): 62 uncached native checks, 110 scripts, [58 paired command successes and 79 observed command/flag names](cli_evidence.json). 151 console, 36 context and 23 trace checks. Seven public remember kinds and ledger comparisons passed. 19 aggregate cache steps and both model digests verified; CLI and repeated MCP matched 161 semantic points. [Operator boundaries](OFFLINE_COMMANDS.md). 167 unverified paths at this revision; mapped paths may still be partial. P-CLI-01 blocked: no approved synthetic nonempty judge exchange. Neither disabled selectors nor the 50 bounded passes establish acceptance.

Two matched ABBA runs, Python → Blood p95 in ms (per-side sample counts); no direct MCP ordered differences. [First](matched.json): absent (32): 3.48 → 0.96; archive (32): 12.47 → 2.18; broad (128): 10.91 → 2.62; duplicate (32): 5.25 → 2.45; immediate (128): 5.03 → 1.49; restart (128): 2.82 → 1.28; revoked (32): 4.51 → 1.05; startup (4): 245.16 → 7.46; write (128): 10.02 → 6.79. Snapshot 27.07 → 7.00. Slower native p95: none.

[Repeat](matched-316b5db-repeat.json): absent (32): 1.66 → 2.63; archive (32): 8.06 → 3.89; broad (128): 7.26 → 4.55; duplicate (32): 8.11 → 3.76; immediate (128): 3.76 → 2.84; restart (128): 2.80 → 1.33; revoked (32): 2.64 → 1.89; startup (4): 258.22 → 8.92; write (128): 9.39 → 9.09. Snapshot 27.83 → 6.95. Slower native p95: absent. [Indexed graph](indexed_graph.json) cold median 691.67 → 300.67 ms. Each arm scored 7/8 twice: index 7 returned 1 instead of abstaining. [Subsystem pairs](subsystem_pairs.json) cover one operation each, not full parity.

Local compiler cache was absent. Restored Blood 0.0.19 (archive SHA-256 `1ed9c1a22f26a5de04901a0cd2ac4e5dc86fc74dc1151231d30cc01f88a1b9c8`) and extracted Ubuntu Clang 18 inside ignored `.blood/b019`; use `export TMPDIR="$PWD/.blood"` before the card build exports. Rust oracle remains at `$HERMES_HOME/cache/scratch/cortex-blood-rust-oracle/debug/cortex-cli`. No pending measurements. Preserve explicit named confirmations and refusal of all automatic built-in removes; no live or System One access. Earlier aggregate links may point at newer results: use their respective checkpoint commits for historical data.

## Explicit layer selection and matched verification — 5158b50

Tested `5158b50` (`ac7509211d9ec5bba0baba972d7b273d9a2cd9a5f1cd082d61c55b372f82e826`), 62 uncached native checks; 109 scripts passed, 0 failed. 427 hashes; 170 unverified paths, others may be partial. Not replacement acceptance.

[Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 1.62 → 4.27; archive (32): 8.04 → 3.65; broad (128): 7.54 → 4.58; duplicate (32): 4.79 → 3.25; immediate (128): 4.29 → 1.63; restart (128): 2.85 → 2.93; revoked (32): 2.40 → 1.10; startup (4): 428.55 → 12.14; write (128): 8.72 → 8.21. Slower native tails: absent, restart. Broad median 5.18 → 2.45. Snapshot p95 29.84 → 6.46. No ordered differences. [Indexed cold](indexed_graph.json) median 656.06 → 283.41. Both arms returned 1 instead of abstaining at index 7 on both runs; 7/8 each. [15 subsystem probes](subsystem_pairs.json) verify single operations, not whole subsystems.

[Second ABBA, same binary](matched-5158b50-repeat.json): direct MCP p95 Python → Blood ms: absent 2.10 → 1.31; archive 8.91 → 3.51; broad 9.17 → 3.16; duplicate 7.78 → 4.30; immediate 5.12 → 1.63; restart 3.44 → 1.51; revoked 3.60 → 1.37; startup 314.82 → 9.64; write 11.72 → 7.51. Snapshot p95 25.99 → 6.41. No ordered differences. The absent and restart regressions did not repeat; both measurements are retained. No stable tail advantage claimed.

[Integrated log](suite-5158b50.txt) and [observed CLI matrix](cli_evidence.json): paired zero exits for all 58 commands and all 79 command/flag combinations by name, including dashboard Ctrl-C. The matrix matches fixture, command, option names and exit, not arguments or return bodies. The tests separately compare results and effects: 151 console comparisons, 180 malformed calls, six public pruning decisions with history and repeated undo, authenticated explanation/denial, reset overrides and 17 disabled selectors. The missing nonempty judgment comparison still blocks P-CLI-01. This is not a reason to probe System One; no probe was made. Preserve explicit named review, no automatic built-in archive, no activation. 50 bounded passes are not release acceptance.

Reproduce after the build exports with `python3 -B docs/parity/gates.py docs/parity/suite-5158b50.txt --strict` on this binary (expected 1). The runner writes a fresh matrix to its private log folder. Include it alongside the corresponding suite and matched release hashes; do not reuse results from a different binary. No outstanding measurements.

[Offline commands](OFFLINE_COMMANDS.md) describes the new inputs and their limits. Explicit layer merging matched 48 selections. The test supplies results from independent synthetic searches, not an installed shared-store service. Authentication, promotion and cross-tenant access have not been granted.

**Remaining impact.** The pinned CLI can return genuine disabled reports, but not a reproducible nonempty System One result with the available offline fixtures. No approved recording is attached to this card or present in the tracked fixture sets. No System One request made. Do not infer a judgment from BGE, a disabled report, provider stub or an expected failure. A matched nonempty synthetic recording or a compatible offline oracle is still needed. Independent work is not finished: see `file_audit.tsv` (including precompute, prefetch service, preload and the embedding installer). Do not attempt installed profile discovery. Latest evidence supersedes older sequence notes; earlier measurements refer to the artifacts at their respective commits.

## Constraint privacy, contradiction and SLO evidence — 242866f

Tested `242866f` (`aa7231f0120ed55ebaddcf4bc4a887356d5d0d6697c8e0d39e8ba0d6144dbbc9`), 62 uncached native checks; 108 scripts passed, 0 failed. 427 hashes; 171 unverified paths, others may be partial. Not replacement acceptance.

[Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 2.68 → 1.82; archive (32): 8.39 → 2.19; broad (128): 6.87 → 2.74; duplicate (32): 4.51 → 3.39; immediate (128): 3.66 → 2.21; restart (128): 4.39 → 1.16; revoked (32): 2.68 → 1.11; startup (4): 251.27 → 7.64; write (128): 8.52 → 7.34. Slower native tails: none this run. Broad median 5.17 → 2.08. Snapshot p95 28.46 → 6.74. No ordered differences. [Indexed cold](indexed_graph.json) median 732.90 → 295.85. Both arms returned 1 instead of abstaining at index 7 on both runs; 7/8 each. [15 subsystem probes](subsystem_pairs.json) verify single operations, not whole subsystems.

[Integrated log](suite-242866f.txt) and [observed CLI matrix](cli_evidence.json): paired zero exits for all 58 commands and all 79 command/flag combinations by name, including dashboard Ctrl-C. The matrix matches fixture, command, option names and exit, not arguments or return bodies. The tests separately compare results and effects: 151 console comparisons, 180 malformed calls, six public pruning decisions with history and repeated undo, authenticated explanation/denial, reset overrides and 17 disabled selectors. The missing nonempty judgment comparison still blocks P-CLI-01. This is not a reason to probe System One; no probe was made. Preserve explicit named review, no automatic built-in archive, no activation. 50 bounded passes are not release acceptance.

Reproduce after the build exports with `python3 -B docs/parity/gates.py docs/parity/suite-242866f.txt --strict` on this binary (expected 1). The runner writes a fresh matrix to its private log folder. Include it alongside the corresponding suite and matched release hashes; do not reuse results from a different binary. No outstanding measurements.

`batch.py` reproduced a credential-bearing rule leaking its prefix when clipped before checking. Native now inspects full content before clipping, including in preambles. `fact_answer.py` separates supported/denied/both/unknown with scoped or revoked rows withheld. `slo_check.py` covers 30 boundaries and recorded indexed latencies. Earlier sections refer to the artifacts at their respective commits.

## Scope, evidence and latency diagnostics — c72cc64

Tested `c72cc64` (`ec579a53d366ed328227d838f08a608f4b4870b7696962b2ec49399d7146a340`), 62 uncached native checks; 106 scripts passed, 0 failed. 427 hashes; 176 unverified paths, others may be partial. Not replacement acceptance.

[Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 2.29 → 1.28; archive (32): 7.12 → 2.41; broad (128): 7.36 → 2.77; duplicate (32): 6.59 → 3.13; immediate (128): 4.39 → 1.59; restart (128): 2.76 → 1.26; revoked (32): 2.84 → 1.24; startup (4): 253.48 → 8.09; write (128): 10.96 → 6.53. Slower native tails: none this run. Broad median 5.24 → 1.96. Snapshot p95 26.42 → 6.45. No ordered differences. [Indexed cold](indexed_graph.json) median 673.10 → 307.69. Both arms returned 1 instead of abstaining at index 7 on both runs; 7/8 each. [15 subsystem probes](subsystem_pairs.json) verify single operations, not whole subsystems.

[Integrated log](suite-c72cc64.txt) and [observed CLI matrix](cli_evidence.json): paired zero exits for all 58 commands and all 79 command/flag combinations by name, including dashboard Ctrl-C. The matrix matches fixture, command, option names and exit, not arguments or return bodies. The tests separately compare results and effects: 151 console comparisons, 180 malformed calls, six public pruning decisions with history and repeated undo, authenticated explanation/denial, reset overrides and 17 disabled selectors. The missing nonempty judgment comparison still blocks P-CLI-01. This is not a reason to probe System One; no probe was made. Preserve explicit named review, no automatic built-in archive, no activation. 50 bounded passes are not release acceptance.

Reproduce after the build exports with `python3 -B docs/parity/gates.py docs/parity/suite-c72cc64.txt --strict` on this binary (expected 1). The runner writes a fresh matrix to its private log folder. Include it alongside the corresponding suite and matched release hashes; do not reuse results from a different binary. No outstanding measurements.

New scripts and controls: context tag compatibility and scope counts, evidence timeline, module snapshots, cache-inclusive stage statistics and explicit hybrid budgets. Individual limitations are in `file_audit.tsv`. Earlier evidence entries refer to the artifacts at their respective commits.

## CLI coverage and matched runs — f224bee

Tested `f224bee` (`fd9ac5853e2461e99a10c6610ec73112cf3d6e0ee667443227bf04e042231412`), 62 uncached native checks; 104 scripts passed, 0 failed. 427 hashes; 185 unverified paths, others may be partial. Not replacement acceptance.

[Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 2.35 → 1.00; archive (32): 7.38 → 2.06; broad (128): 7.46 → 2.66; duplicate (32): 3.63 → 2.92; immediate (128): 3.49 → 1.52; restart (128): 2.91 → 1.04; revoked (32): 2.95 → 1.32; startup (4): 236.88 → 9.23; write (128): 8.25 → 6.06. Slower native tails: none this run. Broad median 5.53 → 1.92. Snapshot p95 28.19 → 6.29. No ordered differences. [Indexed cold](indexed_graph.json) median 703.94 → 348.60. Both arms returned 1 instead of abstaining at index 7 on both runs; 7/8 each. [15 subsystem probes](subsystem_pairs.json) verify single operations, not whole subsystems.

[Integrated log](suite-f224bee.txt) and [observed CLI matrix](cli_evidence.json): paired zero exits for all 58 commands and all 79 command/flag combinations by name, including dashboard Ctrl-C. The matrix matches fixture, command, option names and exit, not arguments or return bodies. The tests separately compare results and effects: 151 console comparisons, 180 malformed calls, six public pruning decisions with history and repeated undo, authenticated explanation/denial, reset overrides and 17 disabled selectors. The missing nonempty judgment comparison still blocks P-CLI-01. This is not a reason to probe System One; no probe was made. Preserve explicit named review, no automatic built-in archive, no activation. 50 bounded passes are not release acceptance.

Reproduce after the build exports with `python3 -B docs/parity/gates.py docs/parity/suite-f224bee.txt --strict` on this binary (expected 1). The runner writes a fresh matrix to its private log folder. Include it alongside the corresponding suite and matched release hashes; do not reuse results from a different binary. No outstanding measurements.

## Dated search, entity evidence and procedure diagnostics — a31ca81

Tested `a31ca81` (`d89d640b657e7c63bd86886d1467773198b0feb8600efbf34794879895e1ad78`), 62 uncached native checks; 101 scripts passed, 0 failed. 427 hashes; 192 unverified paths, others may be partial. Not replacement acceptance.

[Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 1.89 → 0.92; archive (32): 7.34 → 2.01; broad (128): 7.26 → 2.59; duplicate (32): 3.52 → 3.33; immediate (128): 3.64 → 1.69; restart (128): 2.64 → 1.19; revoked (32): 3.01 → 1.04; startup (4): 241.01 → 7.53; write (128): 8.55 → 6.45. Slower native tails: none this run. Broad median 5.55 → 1.89. Snapshot p95 26.51 → 6.54. No ordered differences. [Indexed cold](indexed_graph.json) median 725.94 → 297.49. Both arms returned 1 instead of abstaining at index 7 on both runs; 7/8 each. [15 subsystem probes](subsystem_pairs.json) verify single operations, not whole subsystems.
P-CLI-01 still open. ISO offset boundaries, signed vault limits, five entity component maps and 62 procedure diagnostics tested. Approval scope unchanged. No live changes, judge probe or pending measurements.

## Operator flag order and corroboration — 612429e

Tested `612429e` (`57e22efeac8721148d9edc1b04a7cb72e46e01a4098886c1768c6f37bb6161d1`), 62 uncached native checks; 99 scripts passed, 0 failed. 427 hashes; 201 unverified paths, others may be partial. Not replacement acceptance.

[Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 2.25 → 0.96; archive (32): 8.80 → 1.76; broad (128): 7.36 → 2.54; duplicate (32): 3.87 → 2.92; immediate (128): 3.81 → 1.74; restart (128): 3.09 → 1.17; revoked (32): 3.00 → 0.96; startup (4): 238.31 → 7.45; write (128): 9.38 → 6.27. Slower native tails: none this run. Broad median 5.45 → 1.91. Snapshot p95 26.19 → 6.85. No ordered differences. [Indexed cold](indexed_graph.json) median 763.75 → 317.37. Both arms returned 1 instead of abstaining at index 7 on both runs; 7/8 each. [15 subsystem probes](subsystem_pairs.json) verify single operations, not whole subsystems.
P-CLI-01 open. `decisions.py` pairs option-first, repeated and interleaved feedback with weight apply/reset/rollback ledger effects. `confirmation.py` and `quota.py` are read-only inspections, not auto-approval or sweeps. Blanket approve-all remains refused; no live actions or judge probes. No measurements pending.

## Named preview and entity-only recall — 8c23222

Tested `8c23222` (`dce91382c51816bb505c1026dc4ef81b6fd51ad751598e2fbb137fbc7db96388`), 62 uncached native checks; 97 scripts passed, 0 failed. 427 hashes; 206 unverified paths, others may be partial. Not replacement acceptance.

[Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 1.56 → 1.35; archive (32): 6.41 → 2.43; broad (128): 6.81 → 2.85; duplicate (32): 7.30 → 5.13; immediate (128): 5.41 → 2.40; restart (128): 3.48 → 1.19; revoked (32): 4.14 → 1.26; startup (4): 295.55 → 8.54; write (128): 10.94 → 7.83. Slower native tails: none this run. Broad median 5.30 → 2.03. Snapshot p95 27.95 → 8.39. No ordered differences. [Indexed cold](indexed_graph.json) median 700.04 → 294.69. Both arms returned 1 instead of abstaining at index 7 on both runs; 7/8 each. [15 subsystem probes](subsystem_pairs.json) verify single operations, not whole subsystems.
Privacy decision settled: no blanket review. `review_cli.py` proves a confirmed one-ID preview cannot approve unseen rows. `entity_rank.py` pairs 11 queries plus native privacy checks. ASCII names and current, global eligibility only. P-CLI-01 open. Next: paired confirmation and portable harness flags. No judge probe or live changes.

## Named reviews, relative dates and search abstention — 626ef42

62 uncached native checks; 96 scripts; 427 hashes across 15 subsystems. 207 unverified rows; others may be partial. No judge probes, activation or automatic built-in removal. CLI and repeated MCP both matched 161 BGE points. Public remember ledger, 23 trace controls, evidence/archive, and 36 system/version/date comparisons passed. These are bounded checks, not replacement acceptance.

Release `39e9e533e9e0915299166dbe474160824a49f6030b3268f4d183de30d1d041af`. [Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 2.03 → 1.91; archive (32): 12.16 → 4.56; broad (128): 8.65 → 3.62; duplicate (32): 13.58 → 5.81; immediate (128): 6.34 → 2.67; restart (128): 3.52 → 1.75; revoked (32): 4.77 → 2.76; startup (4): 291.45 → 9.64; write (128): 15.67 → 11.55. Slower native tails: none this run. Broad median 6.25 → 2.48, peak KiB 42916 → 13708. Snapshot p95 27.36 → 6.65. No ordered differences. [Indexed cold](indexed_graph.json) median 745.72 → 304.70. [Subsystem probes](subsystem_pairs.json) are individual comparisons, not full coverage. Both arms scored 7/8 twice: index 7 returned 1 instead of abstaining. Duplicate p95 swung from a native regression on 092aa06 to a gain here (32 samples/side); no stable tail claim.

P-CLI-01 unresolved authority: `review approve-all arch --limit=1` approves three synthetic rows on Python. Native requires explicit IDs; named approvals and rejections are atomic, stale or altered scope refuses. See `tests/parity/review_cli.py`. Do not broaden authorization based on a list or prefix. Reproduce with the task exports, `export CORTEX_SRC=../cortex-reference PYTHONDONTWRITEBYTECODE=1; python3 -B tests/parity/review_cli.py`. Independent gaps include retrieval (`entity_anchor.py`), admission confirmation and quota, cognition and remaining file_audit.tsv rows. No measurements pending.

## Signed selections and review order — 092aa06

62 uncached checks and 95 scripts. 143 paired console cases, including repeated limits and JSONL sequence selection, summary filters, guarded experience text exports. Creation queue sorts by last observation with rowid ties. P-CLI-01 remains open. 209 unmapped; mapped does not mean complete. Verified 8de39fa froze eda5e69 at 48 passes and both precede 93817c2. No live changes or judge probes.

Release `704890ff8430c2e66882cb05a2a0cd35a99bc0c2214ce32dbdec6bf32b240063`. [Matched ABBA](matched.json), Python → Blood ms, direct MCP p95 (samples per side): absent (32): 3.91 → 1.16; archive (32): 13.79 → 3.75; broad (128): 12.77 → 3.98; duplicate (32): 4.68 → 4.84; immediate (128): 5.35 → 1.53; restart (128): 4.55 → 1.10; revoked (32): 4.86 → 1.28; startup (4): 326.13 → 10.29; write (128): 13.97 → 8.30. Slower native tails: duplicate. Broad median 5.89 → 1.92, peak KiB 42924 → 13700. Snapshot p95 30.64 → 6.84. No ordered differences. [Indexed cold](indexed_graph.json) median 666.15 → 275.89. [Subsystem probes](subsystem_pairs.json) are individual comparisons, not full coverage. Both indexed arms returned 1 instead of abstaining at index 7 twice. This is a shared quality error, not an approved lab waiver.

## Signed report limits and offline adapter preview — 0993669

`9142972` fixes zero, negative and repeated counts on six read-only analytics commands (116 console comparisons, 180 malformed invocations). `0993669` compares 68 flat configuration previews, normal and fallback, via stdin only. 25 defaults, no implicit home lookup, write, or provider activation. Not a general YAML reader. 209 unverified rows of 427. Release built; 62 uncached checks, console, plugin_drift, builtin_event, adapter_config, cli_remember, context_rank, trace_stream and bge passed. CLI and repeated MCP matched 161 points under synthetic HERMES_HOME. Last full suite and timings below still apply to 49a3992 only. No pending measurements.

## Offline plugin comparison — 49a3992

Release `149306468c6e355f2aed5374491f623e73014a92b8407978423fed31619e87cd`: 62 uncached checks, 94 scripts including synthetic plugin drift. 210 unmapped of 427. Not release parity. No model judge probe.

[Matched ABBA](matched.json), Python → Blood, ms. MCP p95 (samples per side): absent (32): 2.94 → 0.96; archive (32): 7.72 → 2.22; broad (128): 7.27 → 2.88; duplicate (32): 3.75 → 2.47; immediate (128): 3.76 → 1.41; restart (128): 2.91 → 1.20; revoked (32): 2.44 → 0.97; startup (4): 242.77 → 7.18; write (128): 9.35 → 6.25. Broad median 5.28 → 2.03. Snapshot rank p95 27.76 → 8.01. No ordered differences. [Indexed cold](indexed_graph.json) median 722.93 → 307.09; shared false positive at index 7 twice. MCP peak KiB 42960 → 13696. Slower Blood MCP p95: none this run. Previous measurements remain at d45dc52.

## Panel and built-in removal — 539acad

Release `874ac70e762fa6832bcbf136caa035e5dc886663c2496cfa388bf1812dce0c1e`. 62 uncached tests, 93 supporting scripts. **Not a replacement**: P-CLI-01 still open (including model actions and remaining valid switches), 212 unmapped files; mapped files can be partial. No System One probe. Manual review only for built-in removal. Console compares 90 cases including ANSI clipping, receipt colors, terminal defaults and overflow. Panel retains bounded nonnegative inputs.

[Matched ABBA](matched.json), Python → Blood, ms. MCP p95 (samples per side): absent (32): 1.77 → 1.08; archive (32): 8.01 → 1.74; broad (128): 7.32 → 2.57; duplicate (32): 3.55 → 3.05; immediate (128): 3.55 → 1.58; restart (128): 3.35 → 1.08; revoked (32): 3.44 → 1.23; startup (4): 237.26 → 8.39; write (128): 8.57 → 6.41. Broad median 5.52 → 1.94. Snapshot rank p95 29.37 → 7.63. No ordered differences. [Indexed cold](indexed_graph.json) median 729.98 → 312.36; shared false positive at index 7 in both repetitions. MCP peak KiB 42940 → 13704. Slower Blood MCP p95: none this run. Small samples and variable tails; not a speed guarantee. Earlier links refer to evidence at the respective commits.

## Provider events and typed reviews — 7999f3a

Release `155afbe91ae5e2d69321e26932e0fe82dd88680685127d7e9e3d66a311c8e2fa`: 62 uncached tests, 93 passing scripts. Not a release: P-CLI-01 still open (incomplete valid flags and model actions), 212 unmapped files and additional partial mappings. Nonempty System One unverified and not probed.

`709ee8b` state and version history, `03741f3` association evidence, `101b54c` explicit weights, `c126c14` sidecar selection and `7999f3a` built-in pending proposals. [Differences](DIFFERENCES.md) describe the launch and reversal restrictions. Peak direct MCP 42920 → 13680 KiB. No slower Blood p95 this run; previous duplicate/write regressions and variable Python tails preclude a general speed guarantee.

[Matched ABBA](matched.json), Python → Blood, ms. MCP p95 (samples per side): absent (32): 5.39 → 1.96; archive (32): 16.34 → 3.27; broad (128): 8.24 → 3.27; duplicate (32): 15.88 → 4.26; immediate (128): 6.34 → 2.59; restart (128): 3.86 → 1.66; revoked (32): 4.88 → 1.53; startup (4): 257.91 → 9.53; write (128): 17.48 → 10.56. Broad median 5.74 → 2.43. Snapshot rank p95 34.05 → 8.03. No ordered differences on these workloads. [Indexed cold](indexed_graph.json) median 816.90 → 341.22; no top-ID differences, shared index 7 false positive. Earlier links to mutable measurements refer to their original commit, not this build.

[Cold ABBA](subsystem_pairs.json), two fresh processes per side. Includes launch and imports on tiny fixtures. Reference is Python except Rust sleep-status. These are single probes, not subsystem acceptance. Unmapped means no evidence path in the conservative TSV.

Subsystem | Probe | Reference ms | Blood ms | Unmapped | Not covered
---|---|---:|---:|---:|---
cli-api | harness-contract | 234.85 | 3.04 | 0 | remaining flags, custom scoring
provider-hermes | provider | 244.36 | 16.04 | 3 | plugin registration and automatic hooks
storage | stats | 266.41 | 6.36 | 0 | metadata/backfills, Unicode
retrieval | rank | 270.80 | 10.12 | 12 | adaptive vector thresholds and adaptive profiles
admission | write-decisions | 261.97 | 7.57 | 28 | automatic judge, quotas
cognition | plan | 256.23 | 5.24 | 33 | learned policy application
relations-entities | graph | 268.91 | 15.42 | 14 | general graph mutation
lifecycle | pruning-report | 274.82 | 6.83 | 25 | nonempty System One unverified
sync-federation | devices | 265.42 | 7.74 | 1 | replication and transport
viewer | panel | 268.70 | 6.38 | 11 | browser sessions; panel is not HTTP
observability | traces | 307.84 | 11.74 | 0 | legacy component payloads
evaluation | paired | 339.19 | 11.84 | 36 | evaluation beyond hit bootstrap
security-privacy | policy | 315.96 | 3.23 | 0 | broader policy and erasure audit
operations | status | 356.61 | 9.29 | 22 | service lifecycle; no install measured
rust-service | sleep-status | 8.27 | 7.41 | 25 | sessions and other service commands

## Sleep decisions and consolidation — d34b8a9

Release `6c34b6880d60886f2c8d5639f5f46e83a6292fa5de905b0223e454e3ce7f57c7`, 62 uncached checks and 92 scripts passed. P-CLI-01 remains open: valid state and connection approvals, model actions and incomplete CLI shapes. 214 unmapped rows; mapped rows may be partial. Nonempty System One remains unverified, not probed. No release acceptance.

`a89f3e4` handles explicit cutoffs. `c825a92` and `d34b8a9` compare bounded proposal decisions, reasons, ledger snapshots, single-use undo, full-key bulk preview and apply. Late trigger corruption rolled back. See [differences](DIFFERENCES.md). **Regressions:** duplicate median and p95 and new-write p95 exceeded Python. Peak direct MCP 42916 → 13660 KiB.

[Matched ABBA](matched.json), Python → Blood, ms. MCP p95 (samples per side): absent (32): 2.16 → 2.14; archive (32): 8.80 → 8.36; broad (128): 8.64 → 5.61; duplicate (32): 4.53 → 8.44; immediate (128): 3.88 → 2.79; restart (128): 3.89 → 1.48; revoked (32): 4.19 → 3.68; startup (4): 260.33 → 8.89; write (128): 9.27 → 9.95. Broad median 5.82 → 2.58. Snapshot rank p95 27.54 → 7.52. No ordered differences on these workloads. [Indexed cold](indexed_graph.json) median 804.22 → 334.55; no top-ID differences, shared index 7 false positive. Earlier links to mutable measurements refer to their original commit, not this build.

## Explicit archive and evidence lookup — a984d1e

Local synthetic verification only. Release `e8a42793880d6ead9dc8331a89fdc6df028967819eeaba4df1b3d330f16a085c`. CLI `lookup_cli.py` compared ordered IDs and scores with the pinned parser and retriever. The four flag combinations returned one, two, two and four records; repeating default returned one. Revocation, scope and missing approval withheld rows, even with a date. Evidence-only records participate in lexical matching but not feature search. No automatic provider expansion.

[Matched ABBA](matched.json), Python → Blood, ms. MCP p95 (samples per side): absent (32): 2.28 → 1.08; archive (32): 7.18 → 2.88; broad (128): 7.29 → 2.68; duplicate (32): 5.18 → 5.12; immediate (128): 3.94 → 1.84; restart (128): 3.32 → 1.31; revoked (32): 2.71 → 1.09; startup (4): 251.52 → 13.14; write (128): 10.20 → 7.36. Broad median 5.59 → 2.18. Snapshot rank p95 47.47 → 9.97. No ordered differences on these workloads. [Indexed cold](indexed_graph.json) median 753.35 → 321.73; no top-ID differences, shared index 7 false positive. Earlier links to mutable measurements refer to their original commit, not this build.

62 uncached unit checks and 91 scripts passed. Still 50 bounded passes, strict exit 1. The previous absent and duplicate regressions did not repeat; duplicate margin was only 0.06 ms. Nonempty System One remains unverified and was not probed. No release acceptance.

## Run 256 — tested source 4cd536a, offline only

**Not a replacement.** Blood 0.0.19 release `66f558e394f761df70ff402cadda2c6345254e4c926fba139e969e58420e955c`: [62 uncached checks, 90 scripts](suite.txt); strict exit 1 (P-CLI-01). 50 bounded passes, not sign-off. [File audit](file_audit.tsv): 214 of 427 still unverified; mapped rows may be partial. Nonempty offline System One remains unverified, not retried.

`374f577` adds dated CLI search; `4bc776a` executes the pinned module and unchanged MCP smoke client against synthetic stores. `ef7169f` adds opt-in scoped session rewrite. `4cd536a` compares offline sleep controls, replay limits, lifecycle windows, two skipped reflection states, shadow/apply ordering and undo. See [differences](DIFFERENCES.md). The trace and indexed MCP checkpoints are bf16a82 and 0aaa718. Next: valid CLI actions, evidence/archive handling, cataloged file gaps and repeat tail measurements. No live activation.

[Direct ABBA](matched.json): broad MCP median 5.99 → 2.10 ms, p95 7.77 → 2.84 ms, peak 42928 → 13620 KiB (Python → Blood). Ordered results matched. **Regressions**: absent p95 1.90 → 2.07 ms, duplicate p95 5.60 → 6.48 ms (32 samples each). [Cold indexed top-one](indexed_graph.json): 723.52 → 298.62 ms and 270140 → 239232 KiB. All IDs agree twice; **both 7/8**. The [index 7 ablation](model_ablation.json) shows a shared false positive without embeddings. The experimental lab abstains. These timings are not persistent indexed MCP throughput.

## Run 253c — indexed BGE + graph at 1f2753e

`8334d2f` separates direct-write provenance from source context. `cli_remember.py` compared seven normalized tables for seven kinds, duplicate pin and changed proposed kind against real Python CLI invocations. `1f2753e` adds `--model-rank DB QUERY` for approved standalone technical items. Native ONNX embeds the **raw** query, reads normalized 384-float BGE vectors from the same SQLite snapshot as lexical and feature candidates, applies graph votes first, then rank bonus and vector-only lift. The first attempt applied an extra 0.10 to vector-only evidence. After correcting stage order all eight IDs, scores (absolute tolerance 2e-6) and fusion flags matched; corrupted vector, foreign scope and revoked membership were excluded. No automatic backfill or model activation.

Release `06f41567dd229b7ebf730db9e7fe1f6597006a89ae7f874f6a0852a0a25f06d0`: 62 uncached tests and 84 supporting scripts passed. [Indexed ABBA](indexed_graph.json) via `CORTEX_BENCH_INDEXED=yes python3 -B docs/parity/model_graph.py`: all orders matched twice; six BGE hits per arm, same false positive at index 7 (7/8 correct each). Python → Blood cold median 708.34 → 294.39 ms, peak 270156 → 239104 KiB. This resolves the comparison on a like-for-like index, not by changing the lab's abstention rule. [Direct MCP](matched.json) broad 5.32 → 2.18 ms; peaks 42928 → 13436 KiB. Zero ordered differences twice. Absent p95 regressed 1.86 → 1.88 ms. [Subsystem probes](subsystem_pairs.json) refreshed on this build. Historical numbers below refer to earlier binaries; use the named commit for their corresponding artifacts.

Continue CLI option and exit coverage, full trace fidelity, unverified inventory rows and native subsystem gaps. System One still deferred, no probe or simulated pass. Not a release candidate.

## Run 253 — native semantic harness and trace ledgers, not release acceptance

`1b2d6eb` on `teknium/cortex-blood` descends from clean `8de39fa` / `eda5e69`. Blood 0.0.19 `blood build --release -o cortex-bin`, SHA-256 `5ad5d4845dedf9a449288de67575195e5bf9c7b905a9394b18d029190f678f51`. [Integrated log](suite.txt): 62 uncached checks, 82 scripts, no failures. `python3 docs/parity/gates.py docs/parity/suite.txt` verifies 49 bounded passes, `--strict` exits 1 (P-CLI-01, P-OBS-01). Original `.blood/suite249b.log` ended with 74 passes, `.blood/suite251b.log` with 79; verified 48/51 before editing. No pending paired process at startup. Synthetic stores only. No System One probe repeated; nonempty pruning comparison remains unverified.

- `7654d12`, `ffb417f`: `--batch DB remember TEXT` then `begin QUERY 120` and `finish JSON` under the same launch channel/session with writes enabled. `remember_batch.py` compares the pinned public harness to this CLI, including duplicate, exact rendered context after ID mapping, helpful and 12 normalized table projections plus recall run, trace, event and prediction fields. `batch.py` checks all four grades, withholding and empty turns. Excludes generated identifiers/times, compares scores to five decimals, retains trusted access audience and omits query/body from diagnostic traces. Only a candidate projection is compared. Not arbitrary metadata, edits during a turn, or the separate `--db remember` command.
- `eac2c3a`: `CORTEX_BLOOD_TRACE=stderr` sends numeric JSONL without changing stdout. `trace_stream.py` exercises CLI, MCP, brief ranking, provider, contextual/planned/stream rank, batch and event search/recall. `lab.py` checks BGE/graph slots. No universal equivalence: rank selection precedes final filtering/truncation, core-only brief additions and early returns are not captured, lexical SQL limits precede tracing, reasons are coarser than Python. Private operator `traces --jsonl` is a different, potentially sensitive ledger export, not the numeric channel.
- `1b2d6eb`: operator equals flags, positional ordering, missing content rejection and JSONL export with newest-window ordering, task selection, candidate reattachment and credential refusal. Compared parsed JSON, not key order. Existing `context_rank.py` passed 36 ordered cases (absent, partial, wrong, exact; current and inclusive dated boundaries). `bge.py` checked six tokenizer/vector pairs, 384 dimensions and 161 points with zero lexical overlap on CLI and repeated MCP using launch home, not a model override. This is event-store evidence, not default SQLite BGE fusion.

### Measured behavior at 1b2d6eb

[Matched MCP and rank](matched.json): broad median Python → Blood 5.47 → 2.16 ms, max peak 42912 → 13260 KiB. Zero ordered differences in both arms. Absent p95 regressed 1.84 → 1.86 ms; duplicate p95 5.26 → 5.84 ms. Model-off graph-off 1024-row rank, 320 queries per arm, 20.76 → 3.92 ms median. [Cold model+graph](model_graph.json) 732.85 → 378.47 ms, max peak 270120 → 239488 KiB, 7/8 vs 8/8 labeled hits/abstentions. Index 7 differs twice. [Ablation](model_ablation.json) isolates the difference: even without vectors or graph Python selected the lantern at 0.30845 for “quantum hedgehogs”. Blood operator rank matched; graph adds 0.10 in Python and native direct search. Lab has zero token coverage, zero qualifying semantic points and zero graph support, so abstains under its 400/1000 floor. Not a tokenizer failure or approved privacy exception. Keep the challenger separate and count the mismatch.

[Cold probes](subsystem_pairs.json) via `python3 -B docs/parity/subsystem_pairs.py` with suite exports. Medians in ms, two fresh processes per side ABBA, identical seeded SQLite backups outside timing. Includes process and Python package loading; not steady state. Python reference except pinned Rust for sleep-status. Compare parsed outputs or text, normalize independently asserted DB paths, graph to ten decimals, provider plan/IDs/shadow, rank IDs and common bootstrap fields. One probe does not validate a whole subsystem. The [per-file audit](file_audit.tsv) maps 427 paths; 220 lack mapped evidence, not necessarily missing code. Other rows are leads, not sign-offs. `python3 -B docs/parity/file_audit.py` checks the pinned blobs and exact TSV.

Subsystem | Probe | Reference | Blood | Unmapped | Still open / not measured
---|---|---:|---:|---:|---
cli-api | harness-contract | 255.62 | 4.70 | 4 | search output, option matrix
provider-hermes | provider | 253.00 | 18.56 | 5 | plugin registration and automatic hooks
storage | stats | 250.08 | 6.32 | 1 | metadata/backfills, Unicode
retrieval | rank | 257.10 | 10.21 | 15 | shared SQLite semantic fusion
admission | write-decisions | 244.52 | 6.31 | 28 | automatic judge, quotas
cognition | plan | 253.50 | 4.74 | 33 | learned policy application
relations-entities | graph | 258.44 | 18.05 | 14 | general graph mutation
lifecycle | pruning-report | 262.23 | 8.46 | 25 | nonempty System One unverified
sync-federation | devices | 248.88 | 9.15 | 1 | replication and transport
viewer | panel | 275.67 | 7.19 | 11 | browser sessions; panel is not HTTP
observability | traces | 276.35 | 7.90 | 0 | early return traces and full component maps
evaluation | paired | 270.73 | 7.93 | 36 | evaluation beyond hit bootstrap
security-privacy | policy | 271.16 | 3.91 | 0 | broader policy and erasure audit
operations | status | 290.52 | 6.79 | 22 | service lifecycle; no install measured
rust-service | sleep-status | 11.20 | 7.51 | 25 | sessions and other service commands

## Historical checkpoints (superseded)

## Review checkpoint — eda5e69, not release acceptance

Blood 0.0.19 release `08e4163b77f207c0fe33223d180ce97831e2094851ae8f8210e9172010a70bd6`: `.blood/suite251b.log`, 62 uncached checks and 79 supporting scripts. 48 bounded fixture passes, strict fails on P-CLI-01 (flags, exits and nonempty model work), P-CLI-02 (end-to-end public remember and ledger equivalence), P-OBS-01 (every recall surface). Inventory verification checks 427 source hashes across 15 subsystems, not full implementation. Continue independent CLI and trace wiring, then retest whole workflows and audit remaining per-file limitations. System One remains a separate deferred dependency. No activation.

[Matched ABBA](matched.json) broad MCP median Python → Blood 5.65 → 2.18 ms, peak 42916 → 13244 KiB, no ordered differences or slower measured MCP medians/p95s. [Cold model+graph](model_graph.json) median 737.97 → 355.32 ms, peak 270132 → 239488 KiB. Index 7 still disagrees: Python returns a lantern, Blood abstains. No overall parity or speed claim.

## Run 251 — bounded native harness and outcome persistence

`--batch DB begin QUERY [CAP]` and `--batch DB finish '{"task_id":"…","used":[…],"outcome":"helpful"}'` require launch writes, session and channel. `tests/parity/batch.py` compares harness manifest, greeting constraints, rendered bytes and dropped IDs, then four successive outcomes against the pinned adapter. Compared usage, access, counts, experience, general-context feedback and rendered budget fields; wrong audience, withheld credit, late rollback, replay, disabled writes and revocation refused. Fixed second-turn drift by applying channel-local context feedback and stability after graph scoring. 62 checks and two batch runs passed. Current global approved technical rows only; no historical harness, arbitrary metadata, automatic learning rollout, full prediction/trace ledger, or public remember API equivalence. The always-on constraint block has its own ceiling as in Python. System One remains separately deferred.

## Run 251 — hybrid replay, traces and timing

`--hybrid-lines DB` accepts JSONL (`query`, `omit` empty or lexical/feature/named, ISO date `clock`, `deadline_us` zero for unlimited, `limit` 1–10). `tests/parity/hybrid.py` isolated three Python-generated candidate pools by clearing synthetic feature rows for two records. Each ablation removed only its contribution. Fixed-clock replay, warm revocation, timeout returning lexical work and selected/rejected redaction passed. Stage microseconds: setup/lexical, features, neighborhoods, ranking, audit/rollback. Cold denotes first request on the opened session; excludes process launch. Cooperative deadline skips later generators, not a hard interrupt. Trace IDs and ordinal slots separate from returned result IDs. Private operator stream only; no credential neighborhoods, no all-surface trace claim. Release, 62 uncached tests, reader, direct_graph, context_rank, history_rank, planner and provider passed.

## Run 251 — P-RET-04 operator planned recall

`tests/parity/history_rank.py` compares top ID to Python MemoryRetriever and status to dispute.status for current and 2017/2018 boundary queries. Open dispute overrides supersession; resolution clears it. Current pointer penalty 0.35; dated plans use year-end validity and require approval, otherwise withholding. Undated historical requests still refuse; not a reconstruction of deleted versions or provider injection. Release, 62 uncached checks, planner, reader, context_rank, views, provider and entity_merge passed.

## Run 251 — reversible entity merge

`--lifecycle DB merge-entity '{"source":"Old Harbor","target":"Bay","actor":"reviewer"}'` and `undo-entity MERGE_ID` use a single immediate transaction. `tests/parity/entity_merge.py` compares alias rows and all source identities, contents and ordered entity lists to `entity_merge.apply`/`undo`. Includes hit collisions, missing consent, forced late rollback, unrelated alias protection, stale and repeated undo. Existing aliases required; native undo requires intact post-images, does not merge later edits or undo legacy snapshots. Operator only; merge history retains entity labels, not a purge mechanism. Release, 62 uncached checks, entity, lifecycle, erase and context_rank passed. Not counted in the preceding frozen table.

## Integrated source 40ba9c6 — 42 bounded passes, 9 open

62 uncached Blood checks, 75 scripts. [Matched MCP and rank](matched.json): all repeated MCP orders matched, broad median 6.34 → 2.36 ms, peak 42912 → 13012 KiB, duplicate p95 regressed 8.38 → 8.90 ms (Python → Blood). [Cold model+graph](model_graph.json) 868.24 → 430.11 ms and 270136 → 239488 KiB, top-one mismatch at index 7 both times. Updated P-RET-03 and both Rust fixture gates only. System One deferred; no live use.

## Run 251 — native BGE launch home

`storage.blood` now resolves `HERMES_HOME/models/bge-small-en-v1.5` when no explicit `CORTEX_BLOOD_MODEL` is supplied. Event search opts in via explicit model or home plus `CORTEX_ORT_LIB`; lexical mode otherwise unchanged. `tests/parity/bge.py` failed on the prior binary, then matched six token ID sequences and 384-dimensional vectors through `ort.c` and returned 161 semantic points with zero lexical overlap in CLI and repeated MCP calls using a disposable home, no model override and empty executable directory. Explicit override, missing path, restart (`integration.py`), native MCP, storage and 62 unit checks passed. This does not make SQLite direct search a semantic ranker.

## Run 251 — P-RET-03 operator applicability

`tests/parity/context_rank.py` passed 36 ordered comparisons (including eligible scores) against `MemoryRetriever.search` on an approved high-similarity row. `--read-db DB rank-context '{"query":"saffron turbine","systems":["Orchid","Atlas"],"versions":["v1"],"as_of":"2020-01-01"}'` uses the existing lexical/feature pool and one private snapshot. No scope grant: no channel or precondition records, no MCP input. Date is UTC midnight or empty for now. Outside the inclusive interval Blood withholds rather than merely penalizing. Exact ASCII case-insensitive labels only, not Python query inference, punctuation equivalence or entity-only scope. P-RET-04 disputed/superseded history remains open. Release, 62 uncached tests, reader/provider/direct_graph/audience passed. Frozen table pending new matched suite.

## Run 251 — verified 084aa0c before rebuild

No active paired workers. `.blood/suite249b.log` has 62 uncached checks and 74 distinct script passes, zero failures. Release SHA-256 `6eaa18378a80514ca5360b3fc691a088a8b54d7086f01afc90f7c572b7787b52` matches both `.blood/measure249b.json` (rank) and `.blood/graph249b.json`. Matched broad MCP median Python → Blood 6.17 → 2.42 ms, peak 42880 → 12992 KiB, no ordered differences or slower reported MCP medians/p95s. Model+graph cold median 898.90 → 582.40 ms, peak 269880 → 239232 KiB; disagreement at index 7 persists. No duplicate rerun. System One deferred separately.

## Historical checkpoint — source 084aa0c

Reproduced the external dependency with `CORTEX_SRC=../cortex-reference python3 -B docs/parity/offline_judge_probe.py`: exit 2, pinned System One provider unavailable before transport. This empty-home test forbids sockets and HTTP. `mechanics.py` still passes refusal/quiet controls, not actual nonempty judgment. An offline compatible judge or approved recorded synthetic request/response pairs are required; no paid calls or secrets. See the detailed oracle attempts below.

Last frozen 51-gate ledger: f488966, 39 passes, 12 blocked. Subsequent lab and pulse work is recorded below, not automatically promoted. For the combined rerun at 084aa0c verify `.blood/suite249b.log`, `.blood/measure249b.json` and `.blood/graph249b.json` against executable `6eaa18378a80514ca5360b3fc691a088a8b54d7086f01afc90f7c572b7787b52` before freezing a new table. Independent work remains: contextual and dated retrieval, named-neighborhood union, deadlines, reversible entity merge, RecallBatch outcomes, CLI/bootstrap coverage, redacted rejected-candidate traces and stage timing. Next independent test: P-RET-03 on an approved context-dependent record with absent, wrong and exact system/version requirements. Do not expose operator context as an MCP grant. No subsystem sign-off or live activation.


## Headless views, pulse and connection health after b5f0ac4

Integrated reviewed Flash branch `38acacb` with authenticated `/health` and `--db DB pulse --json`. `headless.py` loads the pinned Rust CLI’s literal REQUIRED_SQL + FTS_SQL and compares status, sleep and search JSON; `lexical.py` covers errors. `pulse.py` checks CLI/HTTP agreement, missing/corrupt exit 3, 401, dimensions, freshness, read-only snapshots and health against Python on fresh connections before and after population. `viewer.py --browser` checks HTML/JS types and Chrome at 390/1200 px. Python `store.py:2420` reports a local mutation counter and connection-relative data_version: this is **not** a shared durable generation. Health labels that limitation. No Rust auth/session replacement; errors omit private paths.


## Offline recall lab and matched BGE + graph comparison

`--recall-lab DB bge-graph QUERY` (or `bge` for ablation) is a separate read-only global experiment from ca1bfce. It resolves typed fact revisions, scores real term coverage and prefixed BGE cosine, then applies visible graph weights and an abstaining integer fusion. At most 128 global rows, whole-second intervals, complete chains required. No provider activation. `tests/parity/lab.py` checks graph ablation, a zero-overlap paraphrase, conflict, correction, foreign scope and revocation. The first run exposed nested SQLite JSON where a family string was required; forcing text fixed it.

`python3 -B docs/parity/model_graph.py` with suite exports compares six fictional records and three edges, fresh SQLite backups and processes per query, Python/Blood/Blood/Python. Python uses MemoryRetriever (semantic weight .25, floor .60, depth 1) and preindexed vectors. Blood recomputes all vectors; both include model loading and startup. Python reported nonzero semantic fusion and graph components. [Raw measurements](model_graph.json): cold median 842.71 → 396.06 ms, maximum peak RSS 269780 → 239360 KiB. One top-one difference in eight on both repetitions: Python returned the violet lantern for “quantum hedgehogs”, Blood withheld. Labels 7/8 → 8/8. This is neither behavioral parity nor a general speed or quality claim. The previous model-off gate table is historical until refreshed.


## f488966 — combined verification

39/51 bounded fixture passes, not full parity. Release 0.0.19, 22 unit checks, 72 supporting scripts and 427 inventory hashes. Matched model-off MCP: zero order differences in both runs, broad median 5.96 → 2.17 ms, maximum peak 42884 → 12920 KiB Python → Blood. See BENCHMARK.md and suite.txt. Below, earlier gap lists are historical. Offline System One is still unavailable; recall lab and semantic graph comparison remain separate work.


## Reviewed sharing checkpoint after 27e9067

`tests/parity/review_share.py` uses two private synthetic stores. Run `--sync SOURCE export-v2 FILE '["dock","amber","ID"]'`, then `--sync DEST review-v2 FILE EXPECTED_SHA256` with the independently trusted digest. Inspect the exact record and authorize with `--sync DEST accept-v2 FILE TOKEN`. Digest is integrity, not sender authentication. Review replaces any prior local token for that origin/ID; atomic acceptance consumes it. Verified no recall before approval, original provenance and channel after import, MCP isolation, late rollback, tamper and replay refusal. Only global, non-expiring standalone technical ASCII semantic records may be narrowed to one channel. No transport or v1 import. `federation.py` and 22 Blood checks passed. The previous suite is historical.


## Scoped session checkpoint after 266f277

`tests/parity/audience.py` matched the eligible Python continuity block across MCP → CLI restart. A forged channel, legacy row sharing a session ID, wrong channel, composite scope and revoked approval did not grant access. Global search remained available. `CORTEX_BLOOD_WRITES=yes` plus trusted `CORTEX_BLOOD_CHANNEL` and `CORTEX_BLOOD_SESSION` opt in to the nullable `access_log.blood_channel` extension for technical retrieval and receipt feedback. One block per provider process, no unscoped commitment total. Existing provider, trial, floor, continuity, paired bootstrap, erasure and disclosure controls passed alongside 22 unit checks. No live integration. Reviewed table below is the preceding frozen suite until remeasured.


**Not a replacement.** [Handoff](HANDOFF.md) · [matched workload](BENCHMARK.md) · [exceptions and decisions](DIFFERENCES.md).
Reference `d084c8c95cda32f751a461fd72f43150e3ccfbcd`, read-only. Synthetic stores only.
All 427 production blobs in 15 groups are hash-inventoried, **not** 427 exercised implementations.
`manifest.json` retains the original `0e34d33` planning snapshot under each subsystem;
join `parity.tests[].id` to `verification.gates` for the current reviewed evidence.
See [storage](../../tests/parity/STORAGE.md), [requests](../../tests/parity/REQUESTS.md),
[residual paths](../../tests/parity/INVENTORY.md) and [surfaces](../../tests/parity/SURFACES.md).

Pass means the named observable fixture ran, not all production paths, clocks or flags.
Blocked includes observed failures, missing runtime prerequisites and policy holds.
A reproduced defect is a successful **negative control**, not a passing contract.
Some fixtures use inline synthetic data and compare stable projections rather than freezing
UUIDs and wall time. The harness rules below remain targets for broader sign-off.

From repo root, use the compiler, model and oracle exports in SURFACES.md:

```sh
unset PYTHONOPTIMIZE
set -eo pipefail
bash tests/parity/run-local.sh | tee .blood/suite.log
python3 -B docs/parity/gates.py .blood/suite.log
python3 -B docs/parity/gates.py .blood/suite.log --strict  # nonzero while blocked
```

[Captured suite output](suite.txt) omits the private scratch path. The runner checks unit, inventory, executable hash and every supporting exit before
reporting the reviewed TSV mapping. It never promotes a blocker automatically.
After re-review, regenerate with `python3 -B docs/parity/build_manifest.py "$CORTEX_SRC"`
then `python3 -B docs/parity/gates.py .blood/suite.log --write` and run
`python3 -B docs/parity/verify_coverage.py "$CORTEX_SRC"`. Keep Python assertions enabled.

## 47e2102 — offline verification boundary

37/51 bounded gates, 22 Blood checks and 70 scripts; **not a complete port**.
`tests/parity/erase.py` compares a pinned Python purge with the approved native
extension (FTS, vectors, preview binding, rollback on certificate failure, restart,
ID reuse). A second synthetic Python probe found a held successor was deleted via
`memories.supersedes_id` despite an empty held list. Blood rejects the entire
operation when an unmatched successor refers to a target. ASCII subjects only;
no claim about backups, forensic erasure, other schemas or live migration.

**External verification blocker (P-CLI-01 / admission):** in an empty synthetic home
with transport prohibited, pinned `jev.systemone_call(JevSettings(), synthetic_state,
pruning_questions())` raised `JevError` for an unavailable credential before transport.
`jev.py:436–473` requires a System One provider or an injected response. The pinned
`tests/test_jev_engine.py` explicitly stubs that call; neither tree supplies a recorded
real synthetic exchange. The supplied BGE model and tokenizer produce embeddings,
not judgment responses. `tests/parity/mechanics.py` verified quiet/empty runs and
that a nonempty native pruning request exits 2 without advancing its completion stamp.
A refusal is not parity. No external request, private profile lookup or paid call made.
Need an offline System One-compatible oracle or approved recorded synthetic exchanges
for reproducible nonempty differential evidence. No credentials requested.

Separate implementation gaps remain even with that oracle: complete command/API and
bootstrap contracts, per-access continuity, contextual and dated retrieval, deadlines,
entity merge, v2 import review, candidate traces/timing, HTTP pulse and headless views.
Recall lab `ca1bfce` is still isolated; real adapters and matched BGE+graph timings
are outstanding. See the gate table and inventory for scope; no policy hold remains.

<!-- reviewed gates -->

**50 fixture passes, 1 blocked** at `281adaa`. 166 supporting scripts, including negative controls. No subsystem sign-off.

Gate | Result | Scripts (.py) | Evidence or blocking requirement
---|---|---|---
P-CLI-01 | blocked | surface_inventory, arg_matrix, console, commands, mechanics, cli_flags, cli_remember, vault_flags, review_cli, sleep_cycle, history_rank, bootstrap, lookup_cli, lifecycle, proposal_cli, decisions, dashboard_cli, password_reset, pruning_cli, jev_recorded, pruning_transport | 58 successful command pairs, 79 command/flag pairs (cli_evidence.json), 199 paired console checks, 194 malformed cases. Signed read windows include values outside i64; invalid containers fall back to empty without ledger repair. Includes private dashboard launch and SIGINT, reset, pruning history and undo. No blanket approval. Enabled empty shadow matches. One digest-pinned Jev recording matches under injected engine and score snapshot. Default chat rejects that response. Absent credentials: failed run in Python, native refuses before writing.
P-CLI-02 | pass | remember_batch, cli_remember, batch, provider, belief | Seven public CLI kinds, duplicate pin, late normalized repeat, weighted postings, document frequencies, context refresh and trigger rollback. Default semantic remember and duplicate through scoped batch CLI vs adapter, context, helpful, normalized write/outcome ledgers, predictions and redacted trace projection. Not arbitrary metadata or every component.
P-CLI-03 | pass | surfaces, test_native_mcp, mcp_workload | Five exact schemas; read-only mutation refused. Only trusted launch channel enables scoped core; omitted, spoofed, wrong, composite and changed scopes withheld.
P-CLI-04 | pass | batch, prompt, preamble, session_rewrite, session_preview | Conditional same-session bonus preview only. Harness contract and bounded pre-turn bytes compared with pinned adapter on the fixed technical fixture, including withheld IDs and constraints.
P-PROV-01 | pass | provider, builtin_event, plugin_drift, symbol_drift | Explicit offline provider: non-Git simple symbol comparisons, synthetic module drift, builtin pending writes, initialize, synchronous warm vs queue, ordered core IDs, shutdown and zero network syscalls. Not installed hooks.
P-PROV-02 | pass | provider | One line with three prefixes despite more hits; unlisted, ambiguous, repeated and revoked grades refused; bystanders unchanged.
P-PROV-03 | pass | floor, continuity, paired_hits, provider_boundary, audience | Eligible session matches Python. Approved divergence: withhold legacy, foreign and revoked access. Launch-bound labels only.
P-STO-01 | pass | crud | 21 events over two projects, active rows, versions, indexes, edges and reopen matched.
P-STO-02 | pass | schema, migrate, upgrade, edge_upgrade | 26 legacy evidence rows, valid context preservation and invalid mode rollback; 193 objects, integrity, ledger replay and reversal plus composite upgrade; not every historical schema.
P-STO-03 | pass | test_storage, transactions | Damaged tail, truncated SQLite, independent writers, WAL visibility and timeout without interleaving.
P-STO-04 | pass | snapshot | WAL-aware restore to fresh store, searches, FTS, versions and audit rows compared.
P-STO-05 | pass | vault_storage, vault_flags | Four chunk caps, repeated headings and byte limit. No-op repeat, one stable revised section, old version retained and failed write rolled back.
P-RET-01 | pass | planner, reader, script_rank, preload_density | 48 ordered preload-threshold comparisons. Six active plans with count and cost bounds; none emitted a reason and zero rows without a DB; default plus three ranking budgets.
P-RET-02 | pass | hybrid, reader, graph, direct_graph, model_rank, edge_gate | Contradiction penalty paired on one-shot and persistent readers. Operator hybrid stream: Python lexical, feature and named pools isolated; dropping each removed only its result. No credential neighborhoods.
P-RET-03 | pass | context_rank, reader, provider, entity_rank | 11 whole-name comparisons plus private longer-name controls. Operator only: 36 ordered comparisons including missing, partial, wrong and matching system/version labels and inclusive dates. Ten fractional starts: withhold future facts even when Python only discounts them. No scope grant.
P-RET-04 | pass | history_rank, planner, views | Current superseded pointer demoted; historical top IDs at year boundary and dispute opening/resolution compared with Python.
P-RET-05 | pass | contracts | Four populated claim pairs capped at two; normalized copies collapse. Both ordered queries compared to Python and untyped control checked.
P-RET-06 | pass | hybrid, scale, rank_bench, warm_counts, hint_batch | Pending burst order with real FTS counts. Count-only memo and speculative FTS eviction; no background preload. Fixed date replay; cooperative deadline skipped optional pools, returned lexical result and signalled timeout. No hard interruption.
P-ADM-01 | pass | admission, anchoring_cli, extraction_check | 100 calendar/script comparisons, 34 ordered arrays with relative dates and original source; three distinct oracle proposal keys reproduced twice.
P-ADM-02 | pass | admission | Vault, code and log classified reference with reasons; 11 complete role objects compared and repeated.
P-ADM-03 | pass | preflight, admission, confirmation, quota, rubric, policy_grid, project_plan, dry_run, rejection, prediction, two_pass, corroboration | Paired slot explanations. Dry-run projection, user bypass and learned rejection before duplicates. Read-only project plans and pure policy branches, not judgment. 20 confirmation comparisons; quota and read-only triage. Duplicate action and reasons compared; placeholder, transient and tool output rejected; unsafe stages left no proposal.
P-ADM-04 | pass | admission, provider | Hidden before approval and after undo; remember/reject review records, reversal flag, rollback and repeated attempts checked.
P-COG-01 | pass | planner, abstain | Offline guard and shadow-ledger summary only; 76 complete default plans over seven modes; abstention works with missing store while active search fails there.
P-COG-02 | pass | monitor, provider, trial, procedure_report, shadow_reports, lesson_drift | Use, verify and abstain records match; shadow preserves selected IDs and provider evidence across CLI/MCP.
P-COG-03 | pass | provider, belief, preference, citations, tool_evidence, learning_reports, claim_pair, evidence_counts | Read-only preference strength and revival projections. Explicit used, ignored, helpful, wrong, irrelevant and retrieved deltas vs log_access; bystanders and inert retrieval checked.
P-COG-04 | pass | monitor, trial | 49/50 labels and calibration failures; explicit one-request enforcement audited then returned to shadow.
P-REL-01 | pass | decisions, contracts, relationship_support | Technical relation proposals and episode support. Repeated extend proposal refused without changing witness key, count or weight. Overlap alone left SQLite edges empty.
P-REL-02 | pass | entity_merge, entity, views | Alias collisions, folded list replacement, guarded undo, identity retention and late rollback compared on disposable stores.
P-REL-03 | pass | contracts | Python diagnostics retained separately. Advice requires successful matching chains spanning tasks and sessions; last failure cannot supply steps.
P-LIFE-01 | pass | retention, pruning, lifecycle, expiry, decay, fade, core_plan, compaction, derivations, forget_impact, directive_preview | Read-only review dates and aggregate episode/edge retention. Ten paired shadow proposals plus ten mixed histories (six admitted, four excluded). Ordered metadata, 5001-row scan boundary, pending, protected and held exclusions. No judgment replay.
P-LIFE-02 | pass | sleep_cycle, lifecycle | Repeated shadow and paired apply compare proposals, eligible states and edges; prior-state change row and conflict-aware undo.
P-LIFE-03 | pass | lifecycle | Two members restored, two undo events, second undo restores zero; trigger failure rolls back.
P-LIFE-04 | pass | lifecycle, retention | Oracle ladder plans and reversible state transitions; repeated restore pins, held rows excluded.
P-SYNC-01 | pass | federation, layer_merge | 48 explicit slot merges from separate synthetic searches. Explicit device visibility and neighbor filtering both directions; conflicting reassignment refused, project scope retained. Not authentication.
P-SYNC-02 | pass | offline | Causal replay, failed operation and resume, key suppression on replay and destination binding.
P-SYNC-03 | pass | federation, review_share | Python v1 verified only on receive. Channel-narrowing v2 requires local review; tamper, replay and rollback checked.
P-VIEW-01 | pass | viewer | Eligibility-filtered Recent and paired mobile list DOM. Projected fixture stats, rows and links vs store and Chrome; 401/403 without fixture text.
P-VIEW-02 | pass | viewer | Loopback bearer, explicit confirmation, size rejection, changed action and stale preview refusal, replay checks.
P-VIEW-03 | pass | viewer, entity, views, confidence_summary, viewer_metric, digest_counts | Believed set, changes and two-event timeline compared, including deterministic tie fixtures and browser history.
P-OBS-01 | pass | hybrid, provider, reader, console, trace_stream, lab, model_rank, cli_flags, remember_batch, negative_cues, entity_rank | Numeric JSONL covers CLI, MCP, provider, batch, lab, events, lexical and rank. Python component and reason checks include token budget and rank limit. Focused rejection, exclusion demotions and indexed MCP compared. Threshold vs relevance, hybrid ID linkage, recursive JSONL field masking and fail-closed checks passed. Not legacy payload equivalence.
P-OBS-02 | pass | audit | Python-recorded Unicode block replayed byte-exactly; modified and unknown records refused. Reader only.
P-OBS-03 | pass | hybrid, audit, rank_bench | Operator stream: monotonic stage deltas reconcile to total, first and warm requests labeled. Excludes process startup.
P-EVAL-01 | pass | frozen | Repeated 30-case report digest 27234f49da791caca329483e12288bdbaa54cc503ebd8c656f361072dd0a5694; changed label rejected and re-pinned control loses one hit.
P-EVAL-02 | pass | frozen, silence, eval_metrics, benchmark_reports, experiment_preview, evaluation_counts, paired_reports, ablation_counts, ab_coverage | Separate depth-one calibration, AUC and synthetic report checks. Exact integer-only aggregate and unchanged data_version; 21/24 hits, 6/6 abstentions. Three shared misses.
P-SEC-01 | pass | security_oracle, refusal, write_db, provider, surfaces, transactions, batch | Approved receipt-only divergence: 103 SQLite refusals plus event, provider, direct MCP and decoded batch controls; not Python redacted writes.
P-SEC-02 | pass | policy, consent | 264 policy projections plus per-class grants, wrong grant denial, holds and rollback. See DIFFERENCES for classifier limits.
P-SEC-03 | pass | erase, erasure_oracle, lifecycle, consent | Disposable v34: preview, held successor refusal, rollback, FTS and vector counts, restart, Python certificate read and ID reuse. ASCII subset only.
P-OPS-01 | pass | package_ops, bge, isolated_package, adapter_preflight | Cached BGE digest check; no model install. Isolated package upgrade and repeat install preserve synthetic config and store; installed status executed. Offline package only.
P-OPS-02 | pass | package_ops, unit_audit, release_checks, source_audit | Five inert service rendering comparisons and three timer audits. Static status timer and executable paths checked; extra files and binary drift fail. No unit started.
P-RUST-01 | pass | headless, lexical, pulse, terminal_view, rust_package | 42 one-shot terminal cases against both Rust binaries. Pinned fixture schema-1 status, sleep and recall; structured missing/corrupt errors; headless pulse compared with HTTP.
P-RUST-02 | pass | viewer, pulse, rust_http | 13 complete matched pulse responses; Python proxy not implemented. Unauthorized pulse 401, HTML and JS content types, health revision compared with a fresh pinned Python connection, not a durable generation.

<!-- end gates -->

## Historical plan at 0e34d33 (not current status)

## Parity test harness contract (applies to every test below)

The 51 test IDs are **planned gates**, not passing tests. They belong in `tests/parity/`
when work starts. Every test must:

1. Run in a disposable temp directory against synthetic fixtures committed
   under `tests/parity/fixtures/`; never read a live Cortex DB or the network.
2. Pin the clock and random seed. Compare structured projections (stable IDs,
   ordered result IDs, counts, state transitions, exit codes, JSON fields), not
   prose or timings. Timing assertions are budget assertions with wide bounds.
3. Run the same fixture through Blood and the reference Cortex oracle (or a
   committed expected-output file when the oracle cannot express the case),
   then diff projections. Intentional semantic differences must be listed in
   `docs/parity/DIFFERENCES.md` and asserted explicitly.
4. Assert absence too: no secret in output, no write on a rejected path, no
   candidate when abstaining, no mutation in shadow mode.
5. Be idempotent: rerunning a fixture from scratch produces the same digest.

A test ID in `manifest.json` is the contract. Test names below map one-to-one.

## Original baseline summary

| Subsystem | Files | Blood now | Status | Planned tests |
| --- | ---: | --- | --- | --- |
| cli-api | 10 | flat CLI + 4 MCP tools | partial | P-CLI-01..04 |
| provider-hermes | 14 | none | absent | P-PROV-01..03 |
| storage | 17 | append-only TSV log/replay | partial | P-STO-01..05 |
| retrieval | 46 | lexical + one-hop + optional BGE | partial | P-RET-01..06 |
| admission | 40 | field validation only | absent | P-ADM-01..04 |
| cognition | 46 | feedback level fade only | minimal | P-COG-01..04 |
| relations-entities | 30 | explicit links + derived topic edges | partial | P-REL-01..03 |
| lifecycle | 48 | archive/restore/correct revisions | partial | P-LIFE-01..04 |
| sync-federation | 9 | scopes as partitions only | absent | P-SYNC-01..03 |
| viewer | 30 | none | absent | P-VIEW-01..03 |
| observability | 20 | history/neighbors/discover/copies | partial | P-OBS-01..03 |
| evaluation | 43 | exploratory prototype JSON only | absent | P-EVAL-01..02 |
| security-privacy | 14 | none (plaintext private file assumption) | absent | P-SEC-01..03 |
| operations | 22 | dev wrapper + prototype tests | absent | P-OPS-01..02 |
| rust-service | 38 | unrelated Blood native engine | absent | P-RUST-01..02 |

## Work order and gates

1. **Contract and storage first.** A neutral parity fixture (events, scopes,
   versions, expected active set) is the base for nearly every later test.
   Gate: P-CLI-01/02, P-STO-01/02 pass deterministically.
2. **Safety before broadening writes.** Secret refusal, consent, legal hold and
   rejection paths must hold before admission grows new write paths.
   Gate: P-SEC-01..03, P-ADM-03.
3. **Retrieval gates before ranking tuning.** Applicability, temporal,
   supersession and budget behavior must match before score parity is attempted.
   Gate: P-RET-01..06.
4. **Cognition and lifecycle in shadow.** Planner/metacognition/retention/Sleep
   first record decisions without mutating; only then exercise apply/undo.
   Gate: P-COG-01..04, P-LIFE-01..04.
5. **Surfaces last.** Provider, viewer, sync, service crates and evaluation
   consume a stable core contract; do not build them against prototype shapes.

## Original subsystem plans (all absence statements below describe the baseline)

### cli-api — CLI, public API, MCP (partial)

Blood has 13 flat operations over the log and MCP `memory_search`,
`memory_neighbors`, `memory_evidence`, optional `memory_change`. It lacks the
public `CortexMemory`/`RecallBatch` API, the production command set, MCP tool
schemas/context_brief/remember/forget/stats, doctor/backup, and any harness
contract.

- **P-CLI-01** table-test every command: exit codes, JSON/text output, and
  rejection before append for malformed fields.
- **P-CLI-02** API round trip (remember → recall → outcome) equals CLI records
  for the same fixture.
- **P-CLI-03** validate every advertised tool schema; assert read-only mode
  exposes no mutating tool and rejects injection.
- **P-CLI-04** fixed-fixture prompt/bootstrap compilation is byte-identical and
  bounded.

Concrete gap fixtures needed: `cli_commands.json`, `mcp_tools.json`,
`harness_contract.json`.

### provider-hermes — provider integration (absent)

No MemoryProvider, hooks, receipts, config parsing, continuity, floor context,
bootstrap gate, plugin drift check or background prefetch exists. The Blood
stdio MCP server is not a provider and does not substitute for one.

- **P-PROV-01** drive initialize/preload/queue_prefetch/shutdown; provider
  recall must equal core recall at the same store revision; assert no network
  on the hot path.
- **P-PROV-02** receipt fixture: at most one line, at most three current-turn
  IDs; follow-up feedback reaches only listed IDs.
- **P-PROV-03** floor/continuity blocks byte-identical for a fixed session;
  bootstrap gate refuses activation below threshold.

### storage — persistence (partial)

Blood's TSV log is linear replay with a 32 MiB cap and plaintext full history.
Production uses SQLite/WAL, FTS5, versioned schema/migration ledger, triggers
for cache invalidation, backups and vault indexing. Blood has none of those.

- **P-STO-01** event sequence → active rows/versions/edges must equal reference
  Cortex; replay after reopen must be deterministic.
- **P-STO-02** fresh schema reaches target and passes `integrity_check`;
  migrating a version-N fixture applies each ledger entry once and reverses.
- **P-STO-03** truncated tail is rejected without corrupting prior rows;
  two-process append preserves both writes or fails without interleaving.
- **P-STO-04** backup/restore drill preserves query results and version/audit
  history.
- **P-STO-05** vault re-index of unchanged text is a no-op; changed section
  updates one stable ID with prior version retained.

Fixture: `store_events.jsonl` (~20 events across two scopes and revisions).

### retrieval — ranking and planning (partial)

Blood scores exact term matches + rounded BGE cosine ≥0.60 + feedback level and
expands one stored hop. Production adds FTS5/Porter BM25, semantic features,
personalized graph activation, scope/entity candidates, applicability hard
gates, diversity/caps, temporal/as-of, negative cues, constraints, budgets and
cache invalidation; Blood has none.

- **P-RET-01** mode/budget matrix: each mode respects count/token ceiling;
  `none` returns zero items and an explicit reason.
- **P-RET-02** hybrid union: lexical-only, feature-only and named-neighborhood
  candidates each appear; removing one path removes only its contribution.
- **P-RET-03** context-dependent memory missing a required field is never
  selected despite high similarity; adding the field restores eligibility.
- **P-RET-04** current query demotes superseded fact; as-of query returns the
  then-valid fact; disputed state is surfaced, not hidden.
- **P-RET-05** near-duplicate claim family respects cap; diversity never
  returns two normalized copies.
- **P-RET-06** replay determinism with pinned clock/seed; latency ceiling
  returns best-so-far and records a timeout signal.

Use synthetic queries the fixture author labels; do not reuse Blood's
`fresh.json` exploratory cases as acceptance evidence.

### admission — write decisions (absent)

Blood writes whatever printable non-empty fields arrive. Production requires
extraction, refinery roles, splitting, dedup against neighbours, throttle,
consent, quota, model/promotion gates, staged proposals and dry-run previews.

- **P-ADM-01** transcript → ordered candidates; three-fact message → three
  records with stable keys.
- **P-ADM-02** vault/code/log fixtures classified as reference evidence, never
  canonical memory; reasons deterministic.
- **P-ADM-03** exact duplicate, placeholder and transient status rejected/staged
  with documented reason; tool telemetry never becomes recallable memory.
- **P-ADM-04** staged proposal invisible until approval; approve/reject/undo
  each write an audit row and restore prior state.

### cognition — planning and belief state (minimal)

Blood's only adjacent mechanism is the 0–6 feedback level with decay. No
planner, abstention policy, metacognition, calibration, outcomes, trust,
provenance, contradictions, derived facts or self-correction rules.

- **P-COG-01** cue table → identical plan mode; `none` abstains without
  candidate retrieval.
- **P-COG-02** metacognition fixture yields use/verify/abstain with recorded
  components; shadow mode leaves the evidence block unchanged.
- **P-COG-03** only attributed memories change on used/ignored/helpful/harmful;
  retrieval frequency alone changes nothing.
- **P-COG-04** enforcement stays shadow under 50 labels or failing Brier/ECE;
  passing opens only a bounded, audited trial.

### relations-entities — edges, entities, procedures (partial)

Blood has manual same-scope edges and inferred topic overlap with posting cap.
Production rejects overlap as evidence, quarantines weak edges, resolves and
merges entities, and promotes tool workflows only after distinct-task success.

- **P-REL-01** replaying the same evidence key does not inflate weight/witness;
  overlap alone cannot create a typed default-map edge.
- **P-REL-02** aliases resolve to one ID with alias trail; merge is reversible
  and preserves both source records.
- **P-REL-03** workflow needs success in two distinct task descriptions;
  single-session repetition does not qualify.

### lifecycle — consolidation, Sleep, retention (partial)

Blood supports archive/restore and correction revisions; production adds
retention scoring, Sleep shadow/apply with undo, consolidation rollback,
summaries, forget ladder, pruning and restore protection.

- **P-LIFE-01** retention decision table: expected keep/cool/archive; protected
  kinds and legal holds never auto-prune.
- **P-LIFE-02** shadow records proposals without mutation; apply changes only
  eligible rows and stores prior values.
- **P-LIFE-03** consolidate then undo restores every member; rollback is
  idempotent and audited.
- **P-LIFE-04** cool → archive → tombstone follows last-use/kind rules and
  stays reversible; second restore protects the memory.

### sync-federation — scopes, queue, fleet (absent)

Scopes in Blood are partitions only, explicitly not authentication. There is
no device namespace, offline queue, fleet tenancy, cross-project bridge, share
export redaction or session dedupe.

- **P-SYNC-01** device A writes never appear in B's recall/neighborhood; merge
  reports conflicts instead of overwriting.
- **P-SYNC-02** queued writes replay in causal order once; duplicate replay is
  idempotent by operation key.
- **P-SYNC-03** share export carries provenance and excludes scoped/secret
  material; import cannot widen visibility.

### viewer — dashboard and inspection (absent)

No dashboard, auth/session, review inbox/copilot, phone/terminal views or
entity/as-of/timeline views exist in Blood. The repo has no web assets.

- **P-VIEW-01** fixture store renders the same counts/rows as reference;
  unauthenticated/cross-origin requests get 401/403 with no memory text.
- **P-VIEW-02** review mutation requires authenticated session, explicit
  confirmation and bounded body; changed preview cannot be confirmed.
- **P-VIEW-03** as-of view shows the believed set and changes-since; entity
  timeline order is deterministic.

### observability — traces, receipts, health (partial)

Blood offers history/neighbors/discover/copies inspection only. Production has
trace snapshots/events, score components, recall/write receipts and replay,
per-stage latency, health/storage/usage accounting. No timing numbers in this
repo are production parity evidence.

- **P-OBS-01** every recall emits candidates, component scores, selection and
  rejection reasons plus a trace ID; JSONL parse and redaction pass.
- **P-OBS-02** stored receipt regenerates the injected block exactly; tamper
  detection fails verification.
- **P-OBS-03** stage timings sum within the recorded total; cold/warm reported
  separately.

### evaluation — benchmarks and research (absent)

`before.json`, `result.json`, `fresh.json` and the Python reference are
prototype comparisons, not an evaluation subsystem. No label ledger, frozen
sets, benchmark ledger, ablations, experiments or sanitized reports exist.

- **P-EVAL-01** committed frozen set gives a stable report digest; changing one
  label changes the digest and fails the gate.
- **P-EVAL-02** report contains no query/memory text, IDs or DB path; eval on a
  snapshot never mutates the source store.

### security-privacy — secrets, consent, erasure (absent)

Blood assumes a trusted local log owner and plaintext files; it has no secret
refusal, redaction receipt, sensitive policy, consent gate, legal hold, RTBF or
encryption path.

- **P-SEC-01** credential-like fixture refused before storage/indexes; response
  does not echo it and records only a receipt.
- **P-SEC-02** sensitive-domain fixture requires documented consent before
  write; policy decision table matches.
- **P-SEC-03** RTBF removes subject and derivatives from recall while keeping
  required audit receipts; legal-held records survive all prune paths.

### operations — install, deploy, services (absent)

Blood ships a dev wrapper and five prototype test scripts. Production ships
installers, systemd units/timers (dashboard, serve, sleep, auto-judge, vault),
deploy/live-drift checks and release privacy checks.

- **P-OPS-01** fresh install then upgrade preserves data, exits 0 with PASS
  marker, is idempotent and leaves existing config keys untouched.
- **P-OPS-02** installed unit/timer paths resolve to the expected executable;
  deploy check fails on a detected live-only function/file.

### rust-service — production Rust workspace (absent)

Blood's native engine is a single Blood-language binary for its event log, not
the Cortex Rust workspace (`cortex`, `cortex-store`, `cortex-view`,
`cortex-http`, `cortex-cli`) or its SQLite/JSON/HTTP surfaces.

- **P-RUST-01** headless view JSON matches the committed schema on a fixture
  store; missing/corrupt store exits nonzero with a structured error.
- **P-RUST-02** unauthenticated `/api/pulse` returns 401, static assets return
  expected content types, and health reports the same store revision as Python.

## Risks and non-assumptions

- **Different foundations.** Blood's event log and Cortex's SQLite schema are
  not interchangeable. Parity tests must target observable contracts and
  state transitions, not internal tables or log records.
- **Different scoring.** Blood's linear lexical cosine/feedback formula is not
  production scoring. Do not treat Blood's benchmark wins or synthetic
  retrieval counts as ranking parity.
- **Feedback semantics differ.** Blood's level decay is an experiment; the
  production calibration/metacognition/outcome model is not reducible to it.
- **Unimplemented ≠ equivalent.** `absent` and `minimal` subsystems have zero
  evidence of parity. Any status change requires named tests to pass and the
  manifest's gap list to shrink with a recorded commit.
- **No security claim.** Scopes are not authentication and plaintext logs are
  not an at-rest privacy design.
