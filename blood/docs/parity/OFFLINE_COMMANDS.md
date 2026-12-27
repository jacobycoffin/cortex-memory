# Offline parity operator reference

Local synthetic data only. These additions do **not** install a service, enable a provider, select a live profile or change sharing permissions. Build the release as in `HANDOFF.md`. `DB` below means an absolute path to an existing disposable, private schema-34 fixture. Do not use a production database or a copy of personal records.

## Local artifact check and aggregate caching

`--verify-bge /absolute/model/directory` checks both fixed filenames against the pinned Qdrant revision, prints its ID only on success, and never downloads, replaces or loads a model. Final file symlinks are refused. This is a point-in-time check; inference does not enforce it or keep verified handles open.

`--warm-counts DB` reads newline-delimited JSON. Example:

```json
{"tick":0,"op":"prime","query":""}
{"tick":30,"op":"count","query":""}
{"tick":30,"op":"warm","query":"violet"}
{"tick":31,"op":"search","query":"violet"}
{"tick":32,"op":"clear","query":""}
```

The operator supplies a nondecreasing replay clock in seconds. Count is the whole store size, search is a raw FTS count capped at 40, not a scoped answer. Output is `[value, memo_hits, memo_misses, memo_keys, hits, misses, speculative_hits, entries]`, with `-1` on clear. The memo accepts age 30; the two-entry LRU rejects age 45. An external commit invalidates reuse, and a revision race or file replacement fails closed rather than returning an uncertain count. No cache is shared with the provider. `tests/parity/warm_counts.py` runs both Python cache implementations against the same temporary store.

`--hint-batch DB` takes an explicit, single-revision pending burst via stdin, e.g. `{"capacity":2,"hints":[{"session":"demo","query":"violet","demand":false,"limit":6,"token_budget":700,"graph_depth":1}]}`. Search options are validated and participate in identity. The drain executes **raw FTS counts**, not configured retrieval. Outputs acceptance flags, queue counters, zero-based input positions in drain order and counts. No sessions are persisted. The differential test holds an actual Python worker in a separate active job until the pending burst is ready. No stale fallback or concurrent serving is enabled.

`--read-db DB abstention-summary DAYS` reads the optional shadow ledger, counting later `used` evidence once per decision. `--read-db DB abstention-check JSON` previews the protective guards for supplied numeric fields (see `tests/parity/abstain.py`). A shadow score below threshold is **not** a decision to withhold a pinned or corroborated result. No ranking changes or shadow writes.

`--batch DB session-preview '{"query":"do that","ids":["example"]}'` requires the existing trusted batch launch gate (writes enabled, explicit channel and session), but opens only a read handle. The output contains an elliptical-query flag and bonus per supplied position, not history or memory bodies. ASCII queries up to 240 bytes, 64 IDs maximum. Recency uses only visible, current global facts with matching session and channel; absent channel metadata grants nothing. This does not alter ranking or record any new channels.

`--read-db DB project-plan '{"candidates":["Orchid","Amber"],"limit":0}'` reports active, scoped and missing totals, plus how many visible global rows have an unambiguous project path. It returns at most ten project counts, never IDs, paths or an apply token. Limit zero selects all, negative limits drop the final rows. Restricted records are not project evidence. At most 1,000 active rows and 64 explicitly supplied names; no discovery or apply.

`--policy-grid` is a stateless stdin arithmetic check. `tests/parity/policy_grid.py` compares typed numeric unit inputs with Python `admission_path_for`, `map_admission` and `map_pruning`. It emits branch labels, not actionable decisions. In particular it cannot satisfy the missing nonempty judgment comparison. No wire payloads, inference, store access or mutations.

## Named approvals

`--db DB review approve-all` is intentionally rejected even with a prefix or list limit. `review approve PREFIX` is a single existing decision. For multiple proposals use full IDs, never a list filter:

```sh
./cortex-bin --db "$DB" review preview-approve arch basin --limit=2 --reason='verified offline'
# Inspect every ID and body. Only after explicit confirmation of this exact preview:
./cortex-bin --db "$DB" review confirm-approve "$DIGEST" arch basin --limit=2 --reason='verified offline'
```

`DIGEST` is the `confirmation` string on the one-element response array. It is a freshness check, **not authentication**. Never pipe a preview into an automatic approval. A changed selected record, target order, reason, path, effective bound or outstanding legal hold invalidates the batch. Unselected rows do not join it. The transaction checks again after writing and rolls back on a failed readback. A built-in removal is not authorization for any of these operations.

## Read-only diagnostics

Run `./cortex-bin --read-db "$DB" OP ARG`. For a default or no-argument request supply the literal empty argument `''`. Numeric summaries and returned IDs are local diagnostic projections, not permissions for a provider.

| OP | ARG | Result and limits |
|---|---|---|
| `confirmation` | statement | nearest eligible restatement or `[]`; corrections excluded, no counters written |
| `fact-answer` | statement | support and denial IDs plus `affirmative`, `negative`, `both` or `unknown` for previously recorded polarity |
| `constraint-check` | action | IDs sharing a distinctive term with a stored eligible rule; not an enforcement decision |
| `fact-chain` | ID | ordered step kinds and timestamps, not source prose or related IDs |
| `provenance-report`, `dispute-summary` | empty | aggregate linked steps or open pairs and distinct affected memories |
| `quota`, `quota-check`, `quota-report` | optional limit | status, dashboard projection or description; no sweep |
| `triage` | optional positive limit | ordered preview of never-recalled eligible IDs, no persistent batch |
| `write-rubric` | JSON object with `content`, `kind`, `source`, `corroboration` | independent importance and volatility assessments, no backfill |
| `importance-distribution`, `volatility-report` | empty | aggregate existing assignments only |
| `procedure-report` | JSON array `[procedure_id,ISO_timestamp]` | independent streak and confidence diagnostics. A reference verdict called `offered` does not inject a workflow |
| `project-preview` | JSON object with `content`, `query`, `cwd`, `messages`, `candidates` | scores, winner or null and strict path match. No scans of a real working directory |
| `context-fit` | JSON `[tags,context]` | bounded multiplier and dimension names only; no ID lookup |
| `context-tags`, `scope-coverage` | empty | active-row dimension density vs. nondeleted-row global share; distinct denominators |
| `latency-profile` | optional window (default 500) | stored timing profile, including cache hits; unlike `timings`, distinguishes a missing semantic stage |

The ports above have explicit bounds and incomplete Unicode handling. See `file_audit.tsv` for remaining behavior. None of the previews is a live capture hook.

## Isolated inputs

* `--slo-check`: JSON on stdin, `cases` plus optional `budget`. Cases carry `retrieval_latency_ms` and `returned_memories`. Exit 0 within budget, 1 for breaches, 2 on invalid input. This uses the frozen evaluation percentile definition, not the ABBA benchmark estimator.
* `--merge-slots`: JSON on stdin with `limit`, `token_budget`, `shared_max_share`, `hits`. Each supplied hit needs `layer` (`local` or `shared`), `content`, `score`, `estimated_tokens`. Output is zero-based input slots. Callers must already be authorized to see all candidates. No shared-store connection or network.
* `--module-history HEAD_DIR TEST_DIR [LABEL PRIOR_DIR ...]`: explicit private, flat synthetic module snapshots, newest first. No git collection, discovery or copying. A matching snapshot is not permission to deploy.

## Evidence and reproduction

`tests/parity/run-local.sh` reports a private log directory. `cli_evidence.json` there records **only** command names, recognized option names, return codes, fixture names and binary digest. The observer runs in the test interpreter, not the native executable. It uses Python 3.12+ monitoring to observe `cli.main` returns and the subprocess result for Blood. The dashboard test starts real, authenticated loopback children on disposable stores and verifies Ctrl-C shutdown. The observer does not compare output values; the fixtures do. Zero exit for an explicitly disabled pass is not an enabled model result.

Use the log and evidence bundle matching the exact binary. The strict gate still rejects a missing nonempty model-backed comparison. Neither inventory hashes nor a successful local suite count as release approval.

## Source drift and admission previews

`--symbol-drift /absolute/repo-snapshot /absolute/plugin-snapshot` accepts two private, caller-owned **non-Git** directories. No environment discovery, imports, Git commands, or copying. Recursion is limited to 16 levels, 4096 visited entries and 4 MiB of name/body pairs per tree. Git trees, links, writable-by-others sources and unsupported inputs fail closed (exit 2). For simple one-line ASCII declarations it compares top-level classes and functions and direct methods with all repository declaration names, just like the non-Git oracle fallback. Exit 1 lists unmatched names; exit 0 means none found **by this lexical check**. It does not validate syntax or parse general Python. Do not use it to approve a deployment. See `tests/parity/symbol_drift.py`.

`--read-db DB dry-run '{"text":"The server runs on the harbor bridge every evening.","source":"USER_EXPLICIT","role":"user"}'` returns one projection including the report body in `render`. The split for assessing skipped facts differs from the extraction split: only extraction breaks on semicolons. The role may be user or assistant. The four user source categories bypass learned rules. AGENT_PROPOSED and AGENT_INFERENCE consult the rule before duplicate checking. The caller supplies the source; this is a read-only what-if, not authentication, a write or a model call. No file input, session throttling, credential redaction preview, or automatic action. Do not put private content on a command line.

`--read-db DB rejection-check TEXT` applies the learned rejection signature to synthetic technical text. `rejection-summary` returns `[code, rule count, hit count]` rows with decimal strings. Neither command records a hit, creates a missing table, forgets a rule, exports stored samples or emits arbitrary reasons. Custom matches fail closed. Python compares a new raw similarity with a rounded incumbent, so a later equal 5/7 can win where an equal 1 cannot. Paired checks: `tests/parity/rejection.py` and `tests/parity/dry_run.py`.

## Review, lifecycle and comparison reports

All commands below use `--read-db DB OP ARG` with a private synthetic fixture. No writes, installs, model invocation, capture, injection, or permission changes. Omit ARG when not specified. `AT` must be a whole-second UTC timestamp such as `2024-02-29T10:05:30+00:00`.

- `expiry-preview '{"kind":"episode","volatility":"seasonal","at":"2024-02-29T10:05:30+00:00"}'` and `expiry-summary AT` project the review date and count assignments. Like Python's report, overdue counts include assignments without a currently active memory. They are not a list of deletable rows.
- `decay-on AT` and `decay-off AT` compare default episode strength reports, not a serving setting. `edge-fade AT` returns aggregate counts and up to five `[base, target, idle days]` triples, not endpoints or relationship descriptions. SQLite timestamps and rounding can differ at subsecond boundaries and exact decimal ties. No changes are applied.
- `core-plan AT` counts pending promotion reasons and stale reasons for the default 90-day window. `core-history-counts 5` reads the five most recent snapshot sizes and membership counts. No stored text, hashes, reasons or IDs are returned. `core-dedupe '["- [M:12345678] example","12345678-abc"]'` operates on supplied text, never an implicit core block.
- `compaction-plan` and `compaction-history` return the pinned estimate excluding or including use evidence. A row with two references to retired memories can be counted twice. The byte estimate is proportional table space, not reclaimable disk space. Ordinary FK-bearing tables and simple identifiers only, with DBSTAT available. No apply, vacuum or erasure.
- `compare-facts '["The ferry uses port 8100","The ferry uses port 8200"]'` returns the deterministic slot explanation. `judge-fact '["ID","observation"]'` requires a current eligible root. No model or automatic replacement. ASCII patterns, case folding and time formats are narrower than arbitrary Unicode Python. `confirmation-report` checks at most 400 active technical records and rejects a mixed-eligibility cohort instead of silently changing its denominator. No access events are recorded.
- `passes-user TEXT` and `passes-assistant TEXT` compare candidate lists using sentence splitting and the local deterministic extractor, not a model. `disagreements` reproduces the default disabled-mode totals over at most 10,000 existing entries. No queue text, persistence, resolution or approval. See the paired scripts `expiry`, `decay`, `fade`, `core_plan`, `compaction`, `prediction`, `corroboration`, and `two_pass` in `tests/parity`.

## Synthetic evaluation and evidence diagnostics

`--calibrate-silence DB SHA256` takes the same bounded, pinned label array on stdin as `--frozen`. Use only an approved synthetic cohort. Calibration uses graph depth one with eligibility filtering, not the frozen regression's graph depth zero. Each result row is `[threshold, suppressed, lost_hits, precision_of_silence]`. In `tests/parity/silence.py` skipping the restart votes at 0.40 suppressed 13 and lost four hits; Python suppressed eight and lost none. Depth one matches all nine thresholds. No serving threshold was changed.

`--read-db DB OP ARG` operators (aggregate-only unless noted):

- `compare-reports [before,after,tolerance_percent]` compares supplied synthetic recall performance reports, not private history. Require the same corpus settings and at least 20 repetitions. `preload-check` takes `{"control":[["a"]],"warmed":[["a"]],"consumed":[true]}`; zero consumed cases cannot pass. `abstention-auc` takes numeric score/Boolean hit pairs, with half credit on ties. `eval_metrics.py` exercises the two original AUC functions and two actual synthetic benchmark reports; it does not measure the speed of a native preload worker.
- `preference-check TEXT` returns the ordered signals and explanation for technical text. `preference-summary` returns counts, never hard-rule bodies. `regret-on KIND` and `regret-off KIND` preview the 180-day revival factor, not new retention windows. See `preference.py`.
- `citation-check [reply,id,...]` requires eligible unique full IDs. Returns matching IDs and methods, not quoted bodies. Markers do not override scope: Python accepted a marker for a channel-only target; native refused. `receipt-preview TEXT` returns parsed prefixes and stripped caller text without applying feedback. Nothing enables receipts. See `citations.py`.
- `derived-summary`, `summary-status`, `metadata-summary` inspect existing dependencies, recorded hashes, supersession direction and snapshot availability without returning bodies or IDs. `summary-drift LIMIT` compares normalized 320-character excerpts for proposed summaries. `metadata-changes [before,after]` compares supplied scalar fields and returns changed authoritative field names. Python's derivation report notices a missing snapshot set but does not prove a partial set complete. The checks are diagnostics, not authority to approve, regenerate or retract. See `derivations.py`.

## Rust executable and one-shot terminal checks

With `CORTEX_SRC` pointing to the pinned checkout, `bash tests/parity/rust-oracles.sh` builds all four comparison executables from a `git archive` of the pinned `rust/` tree. Requires a prepopulated Cargo registry and lockfile. No installation, online resolution or edits to the reference checkout. The runner checks the digests in `.blood/rust-target` before use. `export ORACLE="$PWD/.blood/rust-target/debug/cortex-cli"` for the subsystem comparison as well. Re-run the build if the scratch tree was removed. This establishes the existing entry-point mapping, not a port of Rust's package ABI.

`--terminal DB pulse --once [--ascii] [--cols N] [--rows N]` renders the usage grid and 60-minute recall sparkline. `--terminal DB dream --once [--run-id ID] [--ascii]` renders run counts, not a scheduler. Neither starts a watch loop. Explicit absolute private v34 databases only, pipe mode, no interval or ANSI refresh. See `tests/parity/terminal_view.py` for byte and exit comparisons against both the standalone and combined binaries. `tests/parity/rust_http.py` uses three temporary loopback ports and disposable authentication. No externally accessible listener or live upstream. Rust sessions and native bearer tokens remain different. The root HTML headers and `/api/pulse` response comparisons do not establish arbitrary asset-serving or proxy parity.

## Inert units, impact counts and trust decisions

`--unit-audit JSON` accepts the original pinned template bytes in `template`, its basename in `name`, and explicit synthetic absolute `home`, `binary`, `settings`, `vault` values and numeric `port`. Output is a digest, size and selected directives, never executable content. `unit_audit.py` isolates the final substitutions from five pinned scripts and parses three timer definitions; it does not execute the installers, run service management or enable a job.

`--read-db DB` operations:

- `period-impact YYYY-MM`, `period-impact YYYY-MM-DD..YYYY-MM-DD`, or `entity-impact NAME`: eligible counts only; no returned IDs, query history write, envelope generation or action. A missing match is not proof of erasure. `preview-history AT` counts the latest 20 recorded previews at a whole-second UTC clock with a 30-minute lifetime. The Python preview scripts wrote one envelope per range or entity to disposable clones; native created none. See `forget_impact.py`.
- `edge-quarantine` reports epoch totals. The ranking path now reads contradiction evidence in the request transaction. Before this fix a trusted contradiction scored 0.66213 instead of 0.51213. `edge_gate.py` checks this on CLI and an already-open stream through adoption, repeated same-type evidence, reverse and direct release and a second independent witness. Restricted peers cannot influence visible scores. This does not change supersession, adopt a policy, release edges or generalize the rule to every association.
- `command-evidence NAME`, `tool-choice TASK`, `tool-outcome TEXT`: bounded comparisons, no invocation or argument disclosure. `tool-links` is the reference **link-credit** diagnostic, not a probability. With one successful call associated with two memories, the Python script and compatibility view report 200%. `tool-call-summary` counts unique successful calls and reports 100% on the same ledger. No outcome changes. See `tool_evidence.py`.

### Read-only relationship, learning and replay reports

`--read-db DB` with an explicit private synthetic v34 copy, never a provider route:

- `relation-proposals TEXT`, `relations-report`, `association-polarity TEXT`, `association-report`, `episode-support`: eligible named technical matches, evidence counts and distinct session support only. No promotion or linking.
- `correction-coverage`, `correction-history` (latest 1,000), `learned-counts` (latest 100), `lesson-counts`, `dispute-counts`: ignore absent optional tables without creating them. Failure share is tested **after** the 50-row shortlist. Component membership follows missing winner, not missing resolution time. No statements, target IDs, module names, topics, interception, undo or resolution.
- `shadow-counts`, `counterfactual-preview` and `counterfactual-counts`: five fixed ablations, latest 200 traces, top six for a single selection; nearest three rejected alternatives by rank. Counts only, no saved examples or links. Mean absolute gap rounded with SQLite; exact decimal half ties not established.
- `latency-percentiles [ms,...]`, `cache-reduction [baseline,candidate]` and `benchmark-summary REPORT` process numeric inputs only. Supply a JSON object with `results` containing the numeric dashboard fields. These compute nearest-rank p95, warm reduction or largest-scale scores and recommendation states. SQLite decimal half ties can differ from Python. The numeric vectors are arithmetic tests, never a timing result.

### Additional offline checks (ef4b6a3)

`--extraction-check` consumes a JSON array on stdin, not a fixture path. Each object has `turns` (`role` and `text`), `expect` (`contains` and `kind`, empty for any kind), and `forbid` strings. Exit 0 for pass, 1 for failed expectations, 2 for invalid input. Counts only, no saved baseline. See `extraction_check.py`.

With `--read-db DB` on an explicit synthetic copy:

- `session-policy [session]`, `coverage-check [context,needle,...]`, `assignment-preview [session,query,task_type]` take ASCII JSON arrays. Assignment previews use the active experiment in the copy but never enroll or activate. Coverage does not imply answer correctness.
- `confidence-summary`, `refresh-pressure UTC_TIMESTAMP` report tied quartiles, voice threshold and stale pressure before eligibility checks. UTC clock uses whole seconds ending Z. No prompt recording. `directive-preview TEXT` is isolated from prompt construction and rejects path/section scaffolding. `claim-pair [left,right]` requires id, content, subject, predicate and object_value on each row. Near-duplicate overlap does not authorize a merge.
- `event-counts ARRAY` accepts a fixed metadata vocabulary, never opens a log. Unit event tags are not judgments. `quote-overlap [body,quote,...]` and `quote-counts` do not retrieve raw quotes or make an adoption decision.
- `task-label QUERY`, `counter-separation`, `turn-cost` (all time) and `preload-cpu [control_ms,warm_ms,count]` are diagnostics. All 53 scored task predictions matched Python, only 44 correct on the pinned synthetic set. Cost differs from benchmark p95: round the rank to even. Mixed token sources use rendered counts even on rows with zero rendered tokens. Native previously rounded the 40-turn mean 15.25 to 15.3 instead of 15.2; the test now covers ten half-step means and preservation of signed CPU changes.

### Operator evidence after 086d16d

- `--read-db DB rank-seeds QUERY LIMIT BUDGET` applies depth-one self votes to an edge-free operator fixture. The existing `rank` is depth zero. On the comparison workload that distinction changed membership on one of 17 requests; `script_rank.py` observes actual calls and replays them on the same snapshot, not as timings. `lesson-drift` summarizes at most 20 unscoped six-result recorded turns, reports newly empty selections separately, and refuses sessions and graphs. No causal attribution.
- `--read-db DB digest-counts UTC_TIMESTAMP` keeps the since-only audit separate from weekly windows. Weekly retirements exclude the end instant; writes include it. `rank-factors [TASK]`, `prefix-coverage` and `contrast-check [foreground,background,px,bold]` report numeric contributions, ten-character collision counts or hex WCAG contrast. No actions. Recent uses local bearer auth, not proxy sessions; see DIFFERENCES.md.
- `--read-db DB public-file-check [relative_path,snippet]` is a conservative diagnostic for supplied synthetic text only, not a secret scanner for live content. `swap-metrics [before,after]` compares three reported retrieval metrics without a model. `packaging/source_audit.sh`, `offline_lifecycle.sh` and `adapter_preflight.sh` only target trusted disposable fixtures. Never use these against installed profiles. Detach moves a checked package to an unoccupied sibling. No provider load is inferred from a config file.
- `--paired-reports` consumes a JSON array of like-for-like schema-2 synthetic reports on stdin. Requires matched condition pairs and distinct seeds. Test evidence uses the pinned generated-fact seeds 7, 17 and 27. Only numeric grade, latency, token and chart projections; no new measurements, request replay or judge response. `--ab-coverage LEFT RIGHT` takes paired binary coverage strings (seed 7); not a replacement for `--paired-hits` governance.
- `--read-db DB preparation-counts ROWS` takes `[class,tokens,abstained,available]` rows. `adaptive-counts ROWS` takes `[needed,hit_at_3,rendered,selected_count,tokens]` rows. Tested against 72 observed provider preparations and five adaptive baseline calls; not proof that Blood reproduces adaptive training, sleep or activation.
`rank-seeds` retains ordinary diversity below 2,000 tokens. At 2,000 and above it selects the 85% confidence head, skipping items that do not fit, and falls back if empty. `preload_density.py` checks 48 ordered comparisons. This does not change depth-zero `rank` or enable speculative serving.

`cli_remember.py` additionally compares weighted feature postings and document frequencies after every write. A normalized late duplicate exposed a stale context posting order. Blood now refreshes the exact direct standalone term inside the write transaction; an aborting trigger test checks that the entire store remains unchanged on failure.
