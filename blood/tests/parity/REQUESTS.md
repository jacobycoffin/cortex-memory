# Provider, admission and cognition — request-path evidence

Reference d084c8c95cda32f751a461fd72f43150e3ccfbcd, synthetic v34 databases only.
Inventory coverage is not implementation coverage. This is not a complete
Hermes replacement. No installation, automatic admission, hosted inference,
channel retention, live injection, deletion or activation is authorized.

## Reproduce on Linux (Blood 0.0.19, prepared native libraries, strace)

```bash
export PATH="$TMPDIR/b019/tool/usr/lib/llvm-18/bin:$TMPDIR/b019:$PATH" LD_LIBRARY_PATH="$TMPDIR/b019/tool/usr/lib/x86_64-linux-gnu" CORTEX_SRC=../cortex-reference
set -eu
blood build --release -o cortex-bin
blood test
python3 -B docs/parity/verify_coverage.py "$CORTEX_SRC"
for t in request_inventory selection provider paired_hits preamble floor prompt continuity provider_boundary admission preflight limits belief planner monitor trial retention reader graph crud write_db consent refusal transactions; do python3 -B "tests/parity/$t.py"; done
for t in test_log test_storage test_native_mcp; do python3 -B "$t.py"; done
sha256sum cortex-bin
git diff --check 83705ce..HEAD
git status -sb
export CORTEX_BLOOD_MODEL="$HERMES_HOME/models/bge-small-en-v1.5" CORTEX_ORT_LIB="$HERMES_HOME/cortex/pydeps/py3.14/onnxruntime/capi/libonnxruntime.so.1.32.0"; python3 -B tests/parity/bge.py
```

At f675830, release SHA-256 `b553edff97a5522a7ca68518c2a005c5ca923dca96bf963e549e627ce9897bfd`.
22 Blood tests passed. The scripts above passed; `provider_boundary` is a
**negative oracle**, not a green light to resume legacy sessions. `reader`
shows 13 order differences for raw FTS but zero for the full tested two-pool
ranker on the 30-query fixture. BGE checks the existing native tokenizer,
embedding and event search; the new provider uses the reference default
semantic fusion weight zero. No SQLite vector fusion claim. Python is for
verification only. No production binary discovers a Python installation.

## Request contracts and gates

- P-PROV-01: `--provider cortex ABS_DB QUERY` and `--mcp --provider cortex ABS_DB`
  share a read-only snapshot per recall. Bare `--mcp` remains the prior event
  backend; unknown names never fall back. `initialize` validates the store and
  prepares statements, `memory_prefetch` warms candidates synchronously without
  recording use, `memory_search` returns plan, rows, evidence and assessment,
  `shutdown` clears receipt state and requires reinitialization. `provider.py`
  registers the pinned Python provider, drives its queue and compares its core
  retriever against both native entry points. Empty native PATH and strace
  with no network syscalls. It does not compare final LLM-generated answers.
- P-PROV-02 / P-COG-03: explicit `CORTEX_BLOOD_RECEIPTS=yes` produces one
  legacy plain line in the structured result, not a chat footer. Also set
  `CORTEX_BLOOD_WRITES=yes` for one-shot `memory_feedback` using a listed
  M: prefix. Recheck body and eligibility before committing. Wrong (harmful),
  irrelevant, used, ignored, helpful and retrieved deltas matched `log_access`;
  no bystander changes. An explicit ID is supplied, not inferred attribution.
  `--write-db DB outcome ID TASK:success` (or failure/neutral) replaces one
  task verdict. `--read-db DB outcomes ID` and `belief ID` expose history and
  trust. No claim of full reconsolidation side effects.
- P-PROV-03: `--paired-hits LEFT_BITS RIGHT_BITS` matched 30 paired bootstrap
  projections including exact intervals. Below 30 cases stays undecided.
  `--read-db DB preamble 900`, `floor`, `continuity` and `prompt` are isolated
  operator projections, not additional evidence. `floor.py` matched 41 blocks,
  `prompt.py` 84 objects and `continuity.py` 10 diagnostic cases.
- P-ADM-01..03: `--preview user TEXT` / `assistant` and `--preview-keys`;
  `--preview conversation TEXT` / `vault_markdown` for role assessment.
  Compared 22 candidate arrays, three distinct keys across repeated runs and
  11 role objects. `--read-db DB preflight TEXT` returns duplicate action or
  refusal reason. `promotion TEXT`, `quota ''`, `write-budget '["s","t","20250101T12"]'`
  apply default gates without mutating. `--choose-model PIN` (empty for no pin)
  and `--model-gate MODEL` matched 128 resolver and 124 write projections.
- P-ADM-04: `memory_preview` is read-only. With writes explicitly enabled,
  `memory_stage` accepts only a single `query` statement and never approves it.
  `--write-db DB stage ID TEXT` provides the explicit operator equivalent.
  `--write-db DB review ID remember` (or reject/undo) uses one transaction with
  the existing writer. Verified invisible → visible → invisible in the same MCP
  process; matched recurrence, keys, statuses, approval and reversal fields.
  As in Python undo stamps the audit row reversed, archives the created memory
  with a lifecycle event and reopens the proposal. Trigger failure rolled back.
- P-COG-01/02/04: `planner.py` matched 76 plan objects and none bypassed the
  candidate DB. `monitor.py` covers prior decisions and calibration thresholds.
  `trial.py` checks task classification, learned probabilities, every feature
  audited, 49 vs 50 labels, poor calibration, removal of abstaining rows and
  the next request back in shadow. Only `--trial-once cortex ABS_DB QUERY`
  explicitly requests a single audited evaluation, never MCP or a setting.
  With no candidates there is no per-memory prediction to persist.

## Manifest ledger

One row per source under the three assigned IDs. The manifest is the immutable
planning baseline. Each row describes the tested subset or an unported gap.
No script entry implies a Python runtime bridge or identical command syntax.

### provider-hermes

| Pinned file | Native coverage or gap |
|---|---|
| `bootstrap_block.py` | preamble.blood + hermes_profile.blood: opt-in approved pins and constraints. No project counts in host context |
| `bootstrap_gate.py` | bootstrap.blood: --paired-hits and --paired-values bounded decimal vectors up to 4096. No policy replay, custom resampling or activation |
| `continuity.py` | continuity.blood + hermes_host.blood: first-turn synthetic injection from audience-labeled access only. No legacy attribution or open commitment count |
| `floor_context.py` | floor.blood: explicit channel floor projection only, not a permission check |
| `hermes_config.py` | `adapter_config.py`: stdin-only `--adapter-preview [--fallback]` compares 25 known defaults and flat overrides; no general YAML, profile discovery, write or application |
| `hermes_hooks.py` | provider.blood + mcp.blood + hermes_host.blood: synthetic session routing and separate warm worker. No live hook registration, fleet or full plugin API |
| `hermes_provider.py` | provider.blood + mcp.blood + hermes_host.blood: synthetic session routing and separate warm worker. No live hook registration, fleet or full plugin API |
| `hermes_receipts.py` | feedback.blood + hermes_receipts.blood: plain or simple HTTPS trace receipt, grade hint and next-turn feedback. No arbitrary URL query merging or dashboard verification |
| `plugin_drift.py` | Gap: install/drift tooling; no live profile or installed plugin inspection |
| `prompt_compiler.py` | prompt.blood + hermes_profile.blood: bounded host profile and operator compile. No unrestricted working or commitment sections in the host |
| `scripts/bootstrap_gate.py` | bootstrap.blood: --paired-hits and --paired-values bounded decimal vectors up to 4096. No policy replay, custom resampling or activation |
| `scripts/check_live_drift.py` | Gap: install/drift tooling; no live profile or installed plugin inspection |
| `scripts/plugin_drift.py` | Gap: install/drift tooling; no live profile or installed plugin inspection |
| `scripts/verify_hermes_install.py` | Gap: install/drift tooling; no live profile or installed plugin inspection |

### admission

| Pinned file | Native coverage or gap |
|---|---|
| `autojudge.py` | Gap: hosted judgment, billing, batching, relation and kind application; no network calls or auto-admission |
| `confirmation.py` | Gap: confirmation reporting and corroboration writes |
| `dry_run.py` | --preview / --read-db preflight projections only, no full episode replay report |
| `extraction.py` | admission.blood, anchoring.blood: normalized ASCII turn candidates, UTC relative-date anchors and original source, default keys; no standalone custom splitter or full Unicode casefold |
| `importance_rubric.py` | Gap: rubric scoring beyond extraction priors |
| `jev.py` | Gap: hosted judgment, billing, batching, relation and kind application; no network calls or auto-admission |
| `jev_live.py` | Gap: hosted judgment, billing, batching, relation and kind application; no network calls or auto-admission |
| `model_choice.py` | model_selection.blood: resolver + class and write eligibility only; no provider invocation or automatic application |
| `model_gate.py` | model_selection.blood: resolver + class and write eligibility only; no provider invocation or automatic application |
| `prediction_error.py` | Gap: prediction-error reports and surprise updates |
| `procedure_validation.py` | Gap: validation of executable procedures |
| `project_detect.py` | Gap: scope inference, backfill and session capture. Explicit project storage remains separate; provider excludes scoped rows |
| `project_scope.py` | Gap: scope inference, backfill and session capture. Explicit project storage remains separate; provider excludes scoped rows |
| `promotion.py` | Gap: core-memory promotion on pins, use, confirmations and explicit requests |
| `promotion_gate.py` | admission_limits.blood: default episode/session/day support projection; no promotion writes or citation attachment |
| `quota.py` | admission_limits / reader: default band only; no sweeps or custom limit |
| `refinery.py` | refinery.blood: structural and clarity classification of plain semantic input, basic vault prefixes. No category/dependency overrides, long multi-claim flag, complete presentation rewrite or split/merge apply |
| `schema_formation.py` | Gap: schema proposals |
| `scope_capture.py` | Gap: scope inference, backfill and session capture. Explicit project storage remains separate; provider excludes scoped rows |
| `scripts/confirmation_report.py` | Gap: confirmation reporting and corroboration writes |
| `scripts/dry_run.py` | --preview / --read-db preflight projections only, no full episode replay report |
| `scripts/importance_rubric.py` | Gap: rubric scoring beyond extraction priors |
| `scripts/prediction_error.py` | Gap: prediction-error reports and surprise updates |
| `scripts/project_backfill.py` | Gap: scope inference, backfill and session capture. Explicit project storage remains separate; provider excludes scoped rows |
| `scripts/promotion_gate.py` | admission_limits.blood: default episode/session/day support projection; no promotion writes or citation attachment |
| `scripts/quota.py` | admission_limits / reader: default band only; no sweeps or custom limit |
| `scripts/scope_capture.py` | Gap: scope inference, backfill and session capture. Explicit project storage remains separate; provider excludes scoped rows |
| `scripts/splitting.py` | admission.blood: normalized ASCII turn candidates, default keys; no relative-date anchoring, standalone custom splitter, full Unicode casefold or script formatting |
| `scripts/triage.py` | Gap: automatic triage and archival batches |
| `scripts/two_pass.py` | Gap: delayed two-pass extraction |
| `scripts/volatility.py` | Extraction priors only; no learned volatility estimates or report |
| `scripts/write_dedup.py` | preflight.blood: operator nearest verdict only; no destructive merge, exclusion override or neighbor content dump |
| `scripts/write_throttle.py` | admission_limits.blood: read default budgets at explicit UTC hour; no automatic reservation, reset, pruning or env overrides |
| `session_scope.py` | Gap: scope inference, backfill and session capture. Explicit project storage remains separate; provider excludes scoped rows |
| `splitting.py` | admission.blood: normalized ASCII turn candidates, default keys; no relative-date anchoring, standalone custom splitter, full Unicode casefold or script formatting |
| `triage.py` | Gap: automatic triage and archival batches |
| `two_pass.py` | Gap: delayed two-pass extraction |
| `volatility.py` | Extraction priors only; no learned volatility estimates or report |
| `write_dedup.py` | preflight.blood: operator nearest verdict only; no destructive merge, exclusion override or neighbor content dump |
| `write_throttle.py` | admission_limits.blood: read default budgets at explicit UTC hour; no automatic reservation, reset, pruning or env overrides |

### cognition

| Pinned file | Native coverage or gap |
|---|---|
| `abstention.py` | Planner none and empty results; no configurable score override or persistent abstention ledger |
| `abstention_ledger.py` | Planner none and empty results; no configurable score override or persistent abstention ledger |
| `adaptive_reconsolidation.py` | Gap: adaptive updates, replay/rollback and model-driven mechanics |
| `adaptive_weights.py` | Gap: adaptive updates, replay/rollback and model-driven mechanics |
| `attribution.py` | Provider listed ID targeting and plain receipt only; no answer overlap inference or linked traces |
| `brain_mechanics.py` | Gap: adaptive updates, replay/rollback and model-driven mechanics |
| `calibration.py` | monitor.blood and cognition.blood: metacognitive calibration and gate from store; not the standalone confidence calibration report |
| `citations.py` | Gap: evidence citation formatting and verification |
| `cognition.py` | planner.blood: default recall plans; no custom profile overrides, historical provider search or tool/workflow guidance |
| `confidence_phrasing.py` | Gap: confidence wording, age-aware reminders and stale review queue |
| `contradiction.py` | Gap: contradiction detection, clustering and dispute workflows |
| `contradiction_cluster.py` | Gap: contradiction detection, clustering and dispute workflows |
| `correction_memory.py` | Gap: correction learning; operator revision storage is not propagation |
| `derived_facts.py` | Gap: derived claim generation and metadata inference |
| `derived_metadata.py` | Gap: derived claim generation and metadata inference |
| `dispute.py` | Gap: contradiction detection, clustering and dispute workflows |
| `fact_families.py` | ranking.blood family diversity only; no family formation/report |
| `metacognition.py` | monitor.blood/cognition.blood: current default assessment, learned calibration, isolated one-request trial; no live enforcement |
| `negative_facts.py` | Gap: negative fact extraction and matching |
| `outcome_lessons.py` | Gap: cross-task lessons and regret scoring |
| `outcomes.py` | belief.blood: one task per ID, track record; no bulk verdicts, detail, leaderboard or optional ranking override |
| `preference_strength.py` | Gap: preference and procedure confidence classifiers and updates |
| `procedure_confidence.py` | Gap: preference and procedure confidence classifiers and updates |
| `provenance.py` | Stored source and assessment features only, no end-to-end provenance chains |
| `regret.py` | Gap: cross-task lessons and regret scoring |
| `scripts/calibration.py` | monitor.blood and cognition.blood: metacognitive calibration and gate from store; not the standalone confidence calibration report |
| `scripts/citations.py` | Gap: evidence citation formatting and verification |
| `scripts/contradiction_cluster.py` | Gap: contradiction detection, clustering and dispute workflows |
| `scripts/derived_facts.py` | Gap: derived claim generation and metadata inference |
| `scripts/derived_metadata.py` | Gap: derived claim generation and metadata inference |
| `scripts/dispute.py` | Gap: contradiction detection, clustering and dispute workflows |
| `scripts/fact_families.py` | ranking.blood family diversity only; no family formation/report |
| `scripts/negative_facts.py` | Gap: negative fact extraction and matching |
| `scripts/outcome_lessons.py` | Gap: cross-task lessons and regret scoring |
| `scripts/outcomes.py` | belief.blood: one task per ID, track record; no bulk verdicts, detail, leaderboard or optional ranking override |
| `scripts/preference_strength.py` | Gap: preference and procedure confidence classifiers and updates |
| `scripts/provenance.py` | Stored source and assessment features only, no end-to-end provenance chains |
| `scripts/self_correction.py` | Gap: correction learning; operator revision storage is not propagation |
| `scripts/source_weight.py` | belief.blood: operator score components on stored rows; no conflict cap rerank, confidence rewrites, stale override, full notes or reports |
| `self_correction.py` | Gap: correction learning; operator revision storage is not propagation |
| `source_authority.py` | belief.blood: operator score components on stored rows; no conflict cap rerank, confidence rewrites, stale override, full notes or reports |
| `source_weight.py` | belief.blood: operator score components on stored rows; no conflict cap rerank, confidence rewrites, stale override, full notes or reports |
| `stability.py` | belief.blood: operator score components on stored rows; no conflict cap rerank, confidence rewrites, stale override, full notes or reports |
| `staleness_prompts.py` | Gap: confidence wording, age-aware reminders and stale review queue |
| `trust_score.py` | belief.blood: operator score components on stored rows; no conflict cap rerank, confidence rewrites, stale override, full notes or reports |
| `validity.py` | Current validity and supersession exclusion; no configurable demotion factor |
