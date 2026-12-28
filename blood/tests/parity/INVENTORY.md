# Security, lifecycle and residual inventory — local only

Reference `d084c8c95cda32f751a461fd72f43150e3ccfbcd`. This is an accounting
of partial work **not** subsystem sign-off. See `docs/parity/DIFFERENCES.md`.
The manifest assigns 261 paths here (including retrieval and Rust). Other lanes:
17 storage, 100 request, 49 CLI/sync/viewer. The BGE change is part of retrieval,
not another disjoint group. Python used only for tests, never by these commands.

## Operator contract

Use a synthetic, owner-only, single-link v34 file at an absolute path. Never
expose these to provider clients: caller is a trusted local operator. A failed
lifecycle transaction exits 1 without a success payload. Changes and their audit
records share BEGIN IMMEDIATE; no schema-version bump, automatic jobs or new
access scope. `moves`, `guarded`, etc. are connection-local temporary tables.

* `--lifecycle DB plan` previews; `walk` recomputes under lock, advances one rung,
  records versions, events and a prune receipt. `restore ID` counts actual returns
  and pins at two. `suppress ID`, `unsuppress ID`, `hold ID`, `release ID` are
  explicit. Release leaves the pin. No permanent deletion.
* `--lifecycle DB shadow` persists only consolidation run and member rows;
  `consolidate` recomputes, adds lineage evidence and cools members. `undo RUN`
  returns changed count; inspect current states for skipped stale members.
* `--lifecycle DB propose-cool|propose-archive|propose-keep|propose-quarantine ID`
  uses the supplied operator judgment for an eligible low-relevance memory.
  `prune DECISION` rechecks hash/state and protections; `unprune DECISION`
  reverses supported decisions. No automatic model, edge detachment or deletion.
* `--read-db DB replay TASK` verifies and returns the stored block as a JSON
  string; `provenance ' ["A","B","related"]'` accepts an optional third field.
  `timings ''` and `storage-cost ''` are aggregate projections. Do not inject
  diagnostic replay. `--encryption-readiness DB KEY_FILE` returns metadata only;
  exit 1 not ready, 2 inspection failure. No key read or encryption performed.
* `--frozen DB SHA256 < tests/parity/fixtures/frozen.json` uses one read snapshot,
  top six, 700 tokens, graph/model off, pairs of query and single expected ID
  (empty for abstention). The pin must come from the trusted fixture manifest/test,
  not be recomputed from an untrusted input. Output is counts only.

## Reproduction (Blood 0.0.19, from repository root)

```sh
export PATH="$TMPDIR/b019/tool/usr/lib/llvm-18/bin:$TMPDIR/b019:$PATH"
export LD_LIBRARY_PATH="$TMPDIR/b019/tool/usr/lib/x86_64-linux-gnu"
export CORTEX_SRC=../cortex-reference
export ORACLE="$TMPDIR/cortex-blood-rust-oracle/debug/cortex-cli"
blood build --release -o cortex-bin && blood test || exit 1
python3 -B docs/parity/verify_coverage.py "$CORTEX_SRC" || exit 1
for t in inventory lifecycle pruning audit readiness frozen policy refusal consent security_oracle erasure_oracle retention reader graph entity views headless lexical write_db transactions crud schema snapshot provider; do
  python3 -B "tests/parity/$t.py" || exit 1
done
```

Release at bcd2740: 22 Blood tests, 23 scripts above (excluding inventory).
`security_oracle` and `erasure_oracle` reproduce Python differences, not parity.
P-LIFE-01..04 exercised dry retention, shadow records, five paired decisions,
three downward rungs, two restorations, a two-member cluster, no-op repeat undo,
hold after proposal and trigger rollback. P-SEC-01/02: 138 CLI/MCP refusals,
34 stream, 103 SQLite, 264 policy projections. Eight readiness projections.
P-OBS-02: exact Unicode block, tampering refused. P-EVAL-01/02: 21 of 24 targets,
all six expected abstentions, changed label refused, unchanged data_version.
Repeated stdout SHA-256 `27234f49da791caca329483e12288bdbaa54cc503ebd8c656f361072dd0a5694`.
Not a claim of model quality, complete privacy coverage or deployment readiness.

## Blockers and dependencies

Codes identify the missing prerequisite for the **unported** part of each path.
Technical dependencies are engineering gaps, not owner decisions. Script rows
also require their command envelope and exit behavior in the CLI integration;
testing a kernel is not testing an installer or the script. The only owner
holds here are the deletion and channel decisions already in DIFFERENCES.

* **D1** — Python plugin discovery, interpreter selection and deploy comparison target a Python installation. Native artifact/package layout has no installed Hermes adapter (REQUESTS.md); no profile or host changes authorized.
* **D2** — Unit and timer requires an installed executable and working worker/service command. No deployment, timer activation, model invocation or background hooks in this workspace.
* **D3** — Repository and git-hook checks assume the Python plugin tree/install manifest. No native release/install manifest to validate yet; inventory verification is not a release check.
* **E1** — Frozen single-target aggregate gate (frozen.py); no multi-label JSONL retirement, independent label provenance or external dataset loader. Private history excluded.
* **E2** — No interchangeable model/adaptive retrieval policy and shadow worker to run the second arm; frozen score measures fixed policy only.
* **E3** — Needs complete trace/outcome labels and admission extractor from request lane; synthetic fixed cases do not establish calibration or learning.
* **E4** — Needs complete request surfaces, cache, tool accounting and stable cross-run report schema. Matched performance lane (historical) owns comparisons; no publication.
* **G1** — Bidirectional provenance projection (audit.py); no full citation/edge-explanation renderer or script contract.
* **G2** — No shared evidence-key mutation and reversal API for typed edges. Consolidation records lineage; it cannot stand in for corroboration or feedback.
* **G3** — Read-only alias and timeline projection (entity.py); no reversible node merge ledger and resolver for identity, profiles and topics.
* **G4** — Missing episode/tool execution ingestion and distinct task witness aggregation; provider hooks not wired. No inferred workflow promotion.
* **L1** — Default windows, receipt and second restore pin (lifecycle.py, retention.py); custom settings, family ageing, compacted feature regeneration and receipt expiry need policy/derived-index integration.
* **L2** — No approved permanent erase scope (P-SEC-03). Bulk selection needs the same subject and derivative inventory as the preview; no purge or derived-row compaction.
* **L3** — Feature consolidation and run undo (lifecycle.py) are not semantic decisions. Missing model source snapshots, semantic review queue, night rollback and experiment runner.
* **L4** — Only core membership reads; missing reviewed promotion/demotion and versioned core rendering. Provider has no installed core hook.
* **L5** — Missing expiry/learned suppression ledgers and retrieval-time decay integration. Ladder clocks are not a substitute for learned rejection or its inverse.
* **L6** — Ordered private candidate metadata, mixed outcomes, 5000-row scan and reversible operator decisions (pruning.py); provider judgment, confidence gating and strand edge snapshots unsupported. No external judge calls.
* **L7** — No background scheduler or durable episode consumer with per-run trial, proposal and undo records. headless.py reads status only.
* **L8** — No summary claim generator and source-snapshot validator; invalidating dependent rows does not regenerate summaries.
* **O1** — Verified stored blocks, stage distributions and kind sizes (audit.py); no automatic capture, pruning, complete counter report, dbstat rollup or growth time series.
* **O2** — No full provider trace writer, candidate/rejection stream or stable trace serialization. Explicit feedback and inline receipts (provider.py) cannot reconstruct omitted history.
* **O3** — Offline status only (headless.py); no installed workers or live probes against which to verify service health.
* **R1** — Entity and historical reads (entity.py, views.py); no alias mutation or historical ranking. Needs dated membership and alias-write contracts.
* **R2** — Missing contextual eligibility and query transformation chain before ranking. The unscoped provider cannot supply or authorize these fields (REQUESTS.md).
* **R3** — Budget, recency and family features are partial (reader.py); no configurable density, adaptive task budget or post-render selection trace to replay.
* **R4** — Single-root graph scores only (graph.py). No authorized multi-root path and near-miss traversal or co-retrieval evidence writer.
* **R5** — Native encoder and FTS/feature ranking exist (bge.py, reader.py); SQLite vector fusion and cross-encoder selection lack a shared model-backed candidate pool.
* **R6** — No request worker, revision-keyed background cache or deadline cancellation channel; timings is retrospective only.
* **R7** — Local model only; network acquisition and profile installation excluded.
* **S1** — P-SEC-01 refusal counters and fixed-label legacy memory receipts with scrub (refusal.py, write_db.py, privacy.py). No secret-bearing capture, arbitrary labels or per-subject refusal log.
* **S2** — P-SEC-03 transactional local erase covers FTS, vectors and linked receipts (erase.py, erasure_oracle.py, privacy.py). No backup wiping, ambiguous Unicode matching or scoped deletion.
* **S3** — Atomic holds, UTC dates, explicit expiry, reversible suppression and confirmed deletion (audit.py, lifecycle.py, privacy.py). No scheduler, custom reasons or protection override.
* **S4** — Explicit class grants and v3 receipt audit (policy.py, consent.py, privacy.py). Owner-selected store only. No ambient grants or provider configuration discovery.
* **S5** — Native readiness metadata (readiness.py); no discovery, unsafe file inspection or raw header echo. SQLCipher-enabled target not available for a positive readiness test.
* **U1** — Headless status and lexical subset only (headless.py, lexical.py). Full CLI routing, output modes and viewer entry points depend on the viewer workstream.
* **U2** — No HTTP listener, authenticated proxy, assets or pulse endpoint. Viewer/API integration the viewer workstream must define the local serving boundary; no live service authorization.
* **U3** — Terminal rendering, refresh loop and interactive navigation depend on downstream viewer integration the viewer workstream; status JSON is not a TUI.
* **U4** — Blood package and linked SQLite replace Cargo for native builds. Rust packaging and cross-platform distribution cannot be certified against an incomplete CLI/service surface.

### retrieval

| Pinned path | Blocker |
| --- | --- |
| `aliases.py` | R1 |
| `anchoring.py` | R2 |
| `as_of.py` | R1 |
| `boost_caps.py` | R3 |
| `co_retrieval.py` | R4 |
| `constraints.py` | R2 |
| `context_tags.py` | R2 |
| `degree_caps.py` | R3 |
| `density.py` | R3 |
| `diversity.py` | R3 |
| `embeddings.py` | R5 |
| `entity_anchor.py` | R2 |
| `fusion.py` | R5 |
| `graph_expand.py` | R4 |
| `latency_budget.py` | R6 |
| `latency_reconcile.py` | R6 |
| `near_miss.py` | R4 |
| `negative_cues.py` | R2 |
| `path_finder.py` | R4 |
| `path_query.py` | R4 |
| `precompute.py` | R6 |
| `prefetch_service.py` | R6 |
| `preload.py` | R6 |
| `redundancy.py` | R3 |
| `render_budget.py` | R3 |
| `rerank.py` | R5 |
| `retrieval.py` | R5 |
| `rewrite.py` | R2 |
| `scripts/aliases.py` | R1 |
| `scripts/anchoring.py` | R2 |
| `scripts/as_of.py` | R1 |
| `scripts/boost_caps.py` | R3 |
| `scripts/co_retrieval.py` | R4 |
| `scripts/constraints.py` | R2 |
| `scripts/context_tags.py` | R2 |
| `scripts/degree_caps.py` | R3 |
| `scripts/download_embedding_model.py` | R7 |
| `scripts/near_miss.py` | R4 |
| `scripts/path_query.py` | R4 |
| `scripts/redundancy_report.py` | R3 |
| `scripts/serial_position.py` | R3 |
| `semantics.py` | R5 |
| `serial_position.py` | R3 |
| `task_budget.py` | R3 |
| `task_class.py` | R3 |
| `temporal.py` | R3 |

### relations-entities

| Pinned path | Blocker |
| --- | --- |
| `argument_memory.py` | G4 |
| `assoc_feedback.py` | G2 |
| `edge_decay.py` | G2 |
| `edge_explain.py` | G1 |
| `edge_provenance.py` | G1 |
| `edge_quarantine.py` | G2 |
| `entity_hygiene.py` | G3 |
| `entity_merge.py` | G3 |
| `entity_nodes.py` | G3 |
| `entity_resolve.py` | G3 |
| `episode_facts.py` | G4 |
| `merge_diff.py` | G3 |
| `merge_review.py` | G3 |
| `person_profiles.py` | G3 |
| `relationship_edges.py` | G2 |
| `scripts/assoc_feedback.py` | G2 |
| `scripts/edge_decay.py` | G2 |
| `scripts/edge_explain.py` | G1 |
| `scripts/edge_provenance.py` | G1 |
| `scripts/edge_quarantine.py` | G2 |
| `scripts/entity_nodes.py` | G3 |
| `scripts/entity_resolve.py` | G3 |
| `scripts/merge_review.py` | G3 |
| `scripts/relationship_edges.py` | G2 |
| `scripts/tool_links.py` | G4 |
| `scripts/topic_nodes.py` | G3 |
| `tool_links.py` | G4 |
| `tool_preference.py` | G4 |
| `tooling.py` | G4 |
| `topic_nodes.py` | G3 |

### lifecycle

| Pinned path | Blocker |
| --- | --- |
| `compaction.py` | L2 |
| `consolidation_ab.py` | L3 |
| `consolidation_queue.py` | L3 |
| `consolidation_rollback.py` | L3 |
| `core_block.py` | L4 |
| `core_diff.py` | L4 |
| `core_voice.py` | L4 |
| `decay.py` | L5 |
| `dormancy.py` | L1 |
| `expiry_classes.py` | L5 |
| `forget_entity.py` | L2 |
| `forget_ladder.py` | L1 |
| `forget_preview.py` | L2 |
| `forget_range.py` | L2 |
| `idle_window.py` | L7 |
| `interference_pruning.py` | L5 |
| `prune_receipts.py` | L1 |
| `reject_learn.py` | L5 |
| `relevance_pruning.py` | L6 |
| `replay_schedule.py` | L7 |
| `restore_ladder.py` | L1 |
| `scripts/compaction.py` | L2 |
| `scripts/consolidation_queue.py` | L3 |
| `scripts/core_demote.py` | L4 |
| `scripts/core_diff.py` | L4 |
| `scripts/core_promote.py` | L4 |
| `scripts/dormancy.py` | L1 |
| `scripts/expiry_classes.py` | L5 |
| `scripts/forget_entity.py` | L2 |
| `scripts/forget_ladder.py` | L1 |
| `scripts/forget_preview.py` | L2 |
| `scripts/forget_range.py` | L2 |
| `scripts/idle_window.py` | L7 |
| `scripts/prune_receipts.py` | L1 |
| `scripts/reject_learn.py` | L5 |
| `scripts/restore_ladder.py` | L1 |
| `scripts/retention_check.py` | L1 |
| `scripts/summaries.py` | L8 |
| `scripts/undo_learned.py` | L5 |
| `semantic_consolidation.py` | L3 |
| `sleep.py` | L7 |
| `sleep_diff.py` | L7 |
| `sleep_journal.py` | L7 |
| `sleep_priority.py` | L7 |
| `sleep_proposals.py` | L7 |
| `summaries.py` | L8 |
| `summary_regen.py` | L8 |
| `undo_learned.py` | L5 |

### observability

| Pinned path | Blocker |
| --- | --- |
| `archaeology.py` | O2 |
| `cortex_trace.py` | O2 |
| `health.py` | O3 |
| `recall_events.py` | O2 |
| `recall_explain.py` | O2 |
| `recall_receipt.py` | O2 |
| `recall_replay.py` | O1 |
| `recall_timing.py` | O1 |
| `scripts/archaeology.py` | O2 |
| `scripts/cortex_trace_report.py` | O2 |
| `scripts/recall_events.py` | O2 |
| `scripts/recall_replay.py` | O1 |
| `scripts/storage_cost.py` | O1 |
| `scripts/storage_forecast.py` | O1 |
| `scripts/write_receipts.py` | O2 |
| `serializers.py` | O2 |
| `storage_cost.py` | O1 |
| `trace_components.py` | O2 |
| `usage_weight.py` | O2 |
| `write_receipts.py` | O2 |

### evaluation

| Pinned path | Blocker |
| --- | --- |
| `ab_policy.py` | E2 |
| `benchmarking.py` | E4 |
| `counterfactuals.py` | E2 |
| `evaluation.py` | E1 |
| `extraction_regression.py` | E3 |
| `label_independence.py` | E1 |
| `lesson_demo.py` | E3 |
| `research.py` | E2 |
| `scripts/_probe_eval.py` | E3 |
| `scripts/ab_recall.py` | E2 |
| `scripts/ablate_adaptive.py` | E2 |
| `scripts/abstention_features.py` | E3 |
| `scripts/abstention_ledger_report.py` | E3 |
| `scripts/abstention_metacog.py` | E3 |
| `scripts/benchmark.py` | E4 |
| `scripts/benchmark_adaptive.py` | E2 |
| `scripts/benchmark_aggregate.py` | E4 |
| `scripts/benchmark_cache.py` | E4 |
| `scripts/benchmark_compare.py` | E4 |
| `scripts/benchmark_e2e.py` | E4 |
| `scripts/benchmark_mcp.py` | E4 |
| `scripts/benchmark_recall.py` | E4 |
| `scripts/benchmark_social_card.py` | E4 |
| `scripts/benchmark_tool_calling.py` | E4 |
| `scripts/build_frozen_evalset.py` | E1 |
| `scripts/calibrate_abstention.py` | E3 |
| `scripts/check_negative_cues.py` | E3 |
| `scripts/compare_retrieval_reports.py` | E2 |
| `scripts/cost_per_turn.py` | E4 |
| `scripts/counterfactuals.py` | E2 |
| `scripts/evaluate_preload.py` | E2 |
| `scripts/evaluate_real_history.py` | E1 |
| `scripts/extraction_regression.py` | E3 |
| `scripts/frozen_evalset.py` | E1 |
| `scripts/label_independence.py` | E1 |
| `scripts/lesson_demo.py` | E3 |
| `scripts/locomo_retrieval_eval.py` | E1 |
| `scripts/model_swap_drill.py` | E2 |
| `scripts/shadow_rank.py` | E2 |
| `scripts/slo_check.py` | E4 |
| `scripts/task_class_eval.py` | E2 |
| `scripts/validity_probe.py` | E2 |
| `shadow_rank.py` | E2 |

### security-privacy

| Pinned path | Blocker |
| --- | --- |
| `consent_gate.py` | S4 |
| `legal_hold.py` | S3 |
| `redaction_receipt.py` | S1 |
| `rtbf.py` | S2 |
| `scripts/encryption_readiness.py` | S5 |
| `scripts/legal_hold.py` | S3 |
| `scripts/redaction_receipt.py` | S1 |
| `scripts/rtbf.py` | S2 |
| `scripts/secret_refusal.py` | S1 |
| `scripts/suppression.py` | S3 |
| `secret_refusal.py` | S1 |
| `security.py` | S1 |
| `sensitive_policy.py` | S4 |
| `suppression.py` | S3 |

### operations

| Pinned path | Blocker |
| --- | --- |
| `scripts/check_repository.py` | D3 |
| `scripts/cortex-auto-judge.service.in` | D2 |
| `scripts/cortex-auto-judge.timer` | D2 |
| `scripts/cortex-dashboard.service.in` | D2 |
| `scripts/cortex-serve.service.in` | D2 |
| `scripts/cortex-sleep.service.in` | D2 |
| `scripts/cortex-sleep.timer` | D2 |
| `scripts/cortex-vault-index.service.in` | D2 |
| `scripts/cortex-vault-index.timer` | D2 |
| `scripts/deploy_check.py` | D1 |
| `scripts/deploy_plugin.py` | D1 |
| `scripts/hermes_python.sh` | D1 |
| `scripts/install.sh` | D1 |
| `scripts/install_auto_judge_timer.sh` | D2 |
| `scripts/install_cortex_serve.sh` | D2 |
| `scripts/install_dashboard_service.sh` | D2 |
| `scripts/install_git_hooks.sh` | D3 |
| `scripts/install_local.sh` | D1 |
| `scripts/install_sleep_timer.sh` | D2 |
| `scripts/install_vault_timer.sh` | D2 |
| `scripts/smoke_install_upgrade.sh` | D1 |
| `scripts/uninstall_local.sh` | D1 |

### rust-service

| Pinned path | Blocker |
| --- | --- |
| `rust/Cargo.toml` | U4 |
| `rust/crates/cortex-cli/Cargo.toml` | U4 |
| `rust/crates/cortex-cli/src/args.rs` | U1 |
| `rust/crates/cortex-cli/src/commands.rs` | U1 |
| `rust/crates/cortex-cli/src/lib.rs` | U1 |
| `rust/crates/cortex-cli/src/main.rs` | U1 |
| `rust/crates/cortex-cli/src/output.rs` | U1 |
| `rust/crates/cortex-http/Cargo.toml` | U4 |
| `rust/crates/cortex-http/src/assets.rs` | U2 |
| `rust/crates/cortex-http/src/auth.rs` | U2 |
| `rust/crates/cortex-http/src/config.rs` | U2 |
| `rust/crates/cortex-http/src/lib.rs` | U2 |
| `rust/crates/cortex-http/src/main.rs` | U2 |
| `rust/crates/cortex-http/src/proxy.rs` | U2 |
| `rust/crates/cortex-http/src/pulse.rs` | U2 |
| `rust/crates/cortex-http/src/reply.rs` | U2 |
| `rust/crates/cortex-http/src/serve.rs` | U2 |
| `rust/crates/cortex-http/src/state.rs` | U2 |
| `rust/crates/cortex-http/src/util.rs` | U2 |
| `rust/crates/cortex-store/Cargo.toml` | U4 |
| `rust/crates/cortex-store/src/error.rs` | U1 |
| `rust/crates/cortex-store/src/lexical.rs` | U1 |
| `rust/crates/cortex-store/src/lib.rs` | U1 |
| `rust/crates/cortex-store/src/open.rs` | U1 |
| `rust/crates/cortex-store/src/queries.rs` | U1 |
| `rust/crates/cortex-store/src/timeutil.rs` | U1 |
| `rust/crates/cortex-view/Cargo.toml` | U4 |
| `rust/crates/cortex-view/src/cli.rs` | U3 |
| `rust/crates/cortex-view/src/dream.rs` | U3 |
| `rust/crates/cortex-view/src/glyphs.rs` | U3 |
| `rust/crates/cortex-view/src/lib.rs` | U3 |
| `rust/crates/cortex-view/src/main.rs` | U3 |
| `rust/crates/cortex-view/src/pulse.rs` | U3 |
| `rust/crates/cortex-view/src/run.rs` | U3 |
| `rust/crates/cortex/Cargo.toml` | U4 |
| `rust/crates/cortex/src/main.rs` | U1 |
| `rust/crates/cortex/src/route.rs` | U1 |
| `rust/crates/cortex/src/view.rs` | U3 |
