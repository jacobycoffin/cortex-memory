#!/usr/bin/env python3
"""Build docs/parity/manifest.json from a read-only Cortex checkout.

Usage:
    python3 docs/parity/build_manifest.py ../cortex-reference

The manifest is committed output. This script is kept so the inventory can be
re-derived and audited; it never writes outside docs/parity/.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SOURCE = "../cortex-reference"


def git(base: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(base), *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    ).stdout


# --- subsystem -> root/scripts module stems -------------------------------
# Every root *.py and every scripts/*.py must appear exactly once here, except
# for the explicit script_extra assignments below. The build fails otherwise.
SUBSYSTEMS = {
    "cli-api": {
        "title": "CLI, public API and MCP surface",
        "purpose": "Local inspect/write commands, harness-neutral memory API, stdio MCP contract and tool schemas.",
        "modules": "__init__ __main__ cli client mcp_server mcp_contract harness preturn_contract".split(),
        "extra_scripts": "mcp_smoke_test".split(),
    },
    "provider-hermes": {
        "title": "Hermes provider and prompt bootstrap",
        "purpose": "Hermes MemoryProvider adapter, hooks, receipts, prompt compilation, continuity and bootstrap gates.",
        "modules": "hermes_provider hermes_config hermes_hooks hermes_receipts plugin_drift prompt_compiler bootstrap_block bootstrap_gate floor_context continuity".split(),
        "extra_scripts": "check_live_drift verify_hermes_install".split(),
    },
    "storage": {
        "title": "SQLite store, schema, migrations and vault ingestion",
        "purpose": "Persistence facade, records/version history, schema+ledger, reversible migrations, backfill, backups and Obsidian vault indexing.",
        "modules": "store store_read cortex_records cortex_schema migrations backfill core_backup vault vault_header runtime_path".split(),
        "extra_scripts": "backfill_embeddings backfill_short_embeddings backup_restore_drill".split(),
    },
    "retrieval": {
        "title": "Retrieval, ranking and query shaping",
        "purpose": "FTS5/feature candidates, graph expansion, hybrid fusion, temporal/as-of views, budgets, caching and prefetch.",
        "modules": "retrieval rerank embeddings semantics fusion graph_expand entity_anchor path_finder path_query temporal as_of rewrite aliases near_miss co_retrieval serial_position diversity density redundancy degree_caps boost_caps anchoring context_tags negative_cues constraints task_class task_budget render_budget precompute prefetch_service preload latency_budget latency_reconcile".split(),
        "extra_scripts": "download_embedding_model redundancy_report".split(),
    },
    "admission": {
        "title": "Write admission, extraction and proposal staging",
        "purpose": "Deterministic candidate extraction, refinery roles, dedup/throttle, consent, promotion gates, auto-judge/Jev staging and review previews.",
        "modules": "extraction refinery splitting write_dedup write_throttle confirmation prediction_error quota importance_rubric volatility scope_capture project_scope project_detect session_scope promotion promotion_gate model_gate model_choice autojudge jev jev_live triage dry_run two_pass schema_formation procedure_validation".split(),
        "extra_scripts": "confirmation_report project_backfill".split(),
    },
    "cognition": {
        "title": "Recall planning, metacognition and belief state",
        "purpose": "Planner modes, abstention, calibration, outcomes, validity/supersession, contradiction, trust/provenance and policy scoring.",
        "modules": "cognition metacognition abstention abstention_ledger adaptive_weights adaptive_reconsolidation brain_mechanics calibration outcomes outcome_lessons regret preference_strength procedure_confidence stability staleness_prompts negative_facts contradiction contradiction_cluster dispute validity derived_facts derived_metadata fact_families provenance citations attribution source_weight source_authority trust_score confidence_phrasing self_correction correction_memory".split(),
        "extra_scripts": "".split(),
    },
    "relations-entities": {
        "title": "Typed relations, entities and procedural evidence",
        "purpose": "Evidence-bearing edges, quarantine/decay/explain, entity resolution/merge/hygiene, topic nodes, tool links and merge review.",
        "modules": "relationship_edges assoc_feedback topic_nodes entity_resolve entity_nodes entity_merge entity_hygiene argument_memory episode_facts tool_links tool_preference tooling person_profiles edge_provenance edge_quarantine edge_explain edge_decay merge_diff merge_review".split(),
        "extra_scripts": "".split(),
    },
    "lifecycle": {
        "title": "Consolidation, Sleep, retention and reversal",
        "purpose": "Offline consolidation/Sleep passes, summaries, decay/retention, forget ladders, pruning, restore/undo and core-block maintenance.",
        "modules": "sleep sleep_diff sleep_journal sleep_priority sleep_proposals replay_schedule semantic_consolidation consolidation_queue consolidation_rollback consolidation_ab compaction summaries summary_regen forget_ladder forget_preview forget_range forget_entity prune_receipts restore_ladder undo_learned reject_learn relevance_pruning interference_pruning decay dormancy expiry_classes core_block core_diff core_voice idle_window".split(),
        "extra_scripts": "core_demote core_promote retention_check".split(),
    },
    "sync-federation": {
        "title": "Offline queue, scopes, fleet and export",
        "purpose": "Scoped namespaces/devices, offline write queue, cross-project bridges, share export and session dedupe.",
        "modules": "offline_queue fleet share_export cross_project namespace device_namespaces session_dedupe".split(),
        "extra_scripts": "".split(),
    },
    "viewer": {
        "title": "Dashboard, phone and inspectable views",
        "purpose": "Authenticated local dashboard, front-end assets, phone/terminal views, entity/as-of/audit views, saved views and review copilot.",
        "modules": "dashboard dashboard_auth phone_surface telegram_controls audit_view asof_view entity_page entity_timeline sources_panel timeline_view turn_panel watch_surface plain_summary voice_summary quotes explain_memory accessibility saved_views weekly_digest audit_digest review_copilot".split(),
        "extra_scripts": "explain_recall".split(),
    },
    "observability": {
        "title": "Tracing, receipts, latency and health",
        "purpose": "Structured traces, recall/write receipts and replay, timing, storage/usage accounting and health reporting.",
        "modules": "cortex_trace trace_components recall_events recall_replay recall_receipt recall_timing write_receipts serializers health storage_cost usage_weight archaeology recall_explain".split(),
        "extra_scripts": "cortex_trace_report storage_forecast".split(),
    },
    "evaluation": {
        "title": "Benchmarks, evaluation and research ledgers",
        "purpose": "Private real-history evaluation, benchmark runs, frozen extraction/retrieval sets, ablations and controlled research evidence.",
        "modules": "evaluation benchmarking research extraction_regression lesson_demo shadow_rank ab_policy label_independence counterfactuals".split(),
        "extra_scripts": "_probe_eval ab_recall ablate_adaptive abstention_features abstention_ledger_report abstention_metacog benchmark benchmark_adaptive benchmark_aggregate benchmark_cache benchmark_compare benchmark_e2e benchmark_mcp benchmark_recall benchmark_social_card benchmark_tool_calling build_frozen_evalset calibrate_abstention check_negative_cues compare_retrieval_reports cost_per_turn evaluate_preload evaluate_real_history frozen_evalset locomo_retrieval_eval model_swap_drill slo_check task_class_eval validity_probe".split(),
    },
    "security-privacy": {
        "title": "Secrets, sensitive domains and erasure",
        "purpose": "Secret refusal/redaction, sensitive-domain policy, consent, suppression, legal hold, RTBF erasure and encryption readiness.",
        "modules": "security secret_refusal sensitive_policy redaction_receipt legal_hold rtbf consent_gate suppression".split(),
        "extra_scripts": "encryption_readiness".split(),
    },
    "operations": {
        "title": "Install, deploy and service configuration",
        "purpose": "Shell installers, systemd units/timers, deploy checks and repository release checks.",
        "modules": [],
        "extra_scripts": "check_repository deploy_check deploy_plugin".split(),
    },
    "rust-service": {
        "title": "Rust workspace service (cortex, cortex-store, view, http, cli)",
        "purpose": "Headless JSON contract, SQLite read path, terminal views, authenticated HTTP service and pulse dashboard.",
        "modules": [],
        "extra_scripts": [],
    },
}

# Shell/systemd/package/web/rust files live outside the module-stem mapping.
WEB_ASSETS = {
    "dashboard.css": "viewer",
    "dashboard.html": "viewer",
    "dashboard.js": "viewer",
    "phone.html": "viewer",
    "pulse.html": "viewer",
    "plugin.yaml": "cli-api",
}

# Parity metadata stays in the manifest so consumers can machine-read it.
PARITY = {
    "cli-api": {
        "status": "partial",
        "gaps": [
            "Blood exposes a flat command set (recall, search, discover, copies, history, feedback, neighbors, link, unlink, archive, restore, remember, correct); 13 production CLI modules and the harness-neutral CortexMemory/RecallBatch API are not present.",
            "MCP server is Blood-specific with memory_search, memory_neighbors, memory_evidence and optional memory_change; the production MCP contract, tool schemas, context_brief/remember/forget/stats surface and doctor/backup commands are absent.",
            "No public Python API, no stable JSON contract version, no adapter-independent Harness contract or prompt compiler.",
        ],
        "tests": [
            {"id": "P-CLI-01", "title": "CLI command/exit contract", "asserts": ["each production command returns the documented exit code and machine-readable output on fixtures", "unknown command and malformed fields are rejected before any append"]},
            {"id": "P-CLI-02", "title": "Public API round trip", "asserts": ["remember -> recall -> outcome feedback on a disposable store matches the documented contract", "API and CLI produce equivalent records for the same synthetic input"]},
            {"id": "P-CLI-03", "title": "MCP schema conformance", "asserts": ["every advertised tool's input/output validates against the committed schema", "read-only mode exposes no mutating tool and injection attempts are rejected"]},
            {"id": "P-CLI-04", "title": "Harness contract", "asserts": ["compiled system block from a fixed fixture is deterministic and bounded", "bootstrap/pre-turn contract fields are emitted identically for the same fixture"]},
        ],
    },
    "provider-hermes": {
        "status": "absent",
        "gaps": [
            "No Hermes MemoryProvider, hook bridge, receipt targeting, plugin drift check, config parsing, continuity, floor context or bootstrap gate in Blood.",
            "No prefetch/background behavior or provider-owned cache invalidation; Blood's optional stdio MCP is not a provider integration.",
            "Prompt compiler and always-on floor/continuity contract have no counterpart.",
        ],
        "tests": [
            {"id": "P-PROV-01", "title": "Provider lifecycle", "asserts": ["initialize/preload/queue_prefetch/shutdown against a fixture provider", "recall from the provider equals direct core recall for the same store revision", "no network call occurs on the hot path"]},
            {"id": "P-PROV-02", "title": "Receipts and hooks", "asserts": ["one quiet receipt line per qualifying turn listing at most three current-turn IDs", "follow-up wrong/irrelevant feedback targets only listed IDs"]},
            {"id": "P-PROV-03", "title": "Bootstrap and continuity", "asserts": ["floor block and continuity pointer are byte-identical for a fixed session fixture", "bootstrap gate refuses activation below the documented evidence threshold"]},
        ],
    },
    "storage": {
        "status": "partial",
        "gaps": [
            "Blood has an append-only POSIX TSV event log (32 MiB cap) replayed in linear time; production has a SQLite schema (schema version 20+), WAL, FTS5 and connection-local triggers.",
            "No SQLite tables for memories, versions, episodes, tools, traces, policies, benchmarks or review ledgers; no migration ledger, backup/restore or vault indexing.",
            "Blood's history exposes all texts by design; production has read-only store paths, retention/legal hold and reversible migrations not yet modeled.",
        ],
        "tests": [
            {"id": "P-STO-01", "title": "Event-to-record fidelity", "asserts": ["a fixture sequence of remember/correct/archive/restore/link/feedback yields the same active rows, versions and edges as SQLite Cortex", "replay is deterministic across log reopening"]},
            {"id": "P-STO-02", "title": "Schema/migration gate", "asserts": ["fresh store reaches the target schema version and passes integrity_check", "migrating a version-N fixture applies each ledger entry once and is reversible"]},
            {"id": "P-STO-03", "title": "Crash/partial-write handling", "asserts": ["truncated final line is rejected cleanly without corrupting prior rows", "concurrent append from two processes preserves both writes or fails without interleaving"]},
            {"id": "P-STO-04", "title": "Backup and restore drill", "asserts": ["backup of a populated store restores byte-equivalent query results", "restore into a fresh path preserves version history and audit rows"]},
            {"id": "P-STO-05", "title": "Vault indexing", "asserts": ["re-indexing an unchanged section is a no-op", "changing a section updates one stable memory ID and retains prior version"]},
        ],
    },
    "retrieval": {
        "status": "partial",
        "gaps": [
            "Blood implements lexical term scoring plus optional BGE cosine and one-hop adjacency; production adds FTS5/Porter BM25, dependency-free semantic features, personalized graph activation, explicit project/entity/scope candidates and semantic neighborhoods.",
            "No planner-driven modes or token budgets; Blood returns at most 10 hits with heuristic scores, not bounded evidence blocks.",
            "No temporal/as-of recall, supersession demotion, negative cues, constraints, diversity/claim-family caps, degree/boost caps or query rewrite.",
            "Blood semantic candidate set skips vector scores below 0.60; production fusion, rerank and latency budgets are not implemented or measured.",
        ],
        "tests": [
            {"id": "P-RET-01", "title": "Mode/budget matrix", "asserts": ["each recall mode returns at most its fixture ceiling and token budget", "abstention cue returns zero items with an explicit reason"]},
            {"id": "P-RET-02", "title": "Hybrid candidate union", "asserts": ["a lexicon-only hit, a feature-only hit and a directly named neighborhood all appear in candidates", "removing one path removes only its contribution, not unrelated candidates"]},
            {"id": "P-RET-03", "title": "Applicability hard gate", "asserts": ["context-dependent memory missing required scope/precondition/system/version is never selected despite high similarity", "matching context restores eligibility"]},
            {"id": "P-RET-04", "title": "Temporal and supersession", "asserts": ["current query demotes superseded fact; historical as-of query returns the fact valid at that date", "disputed memory is surfaced with its state rather than silently treated as current"]},
            {"id": "P-RET-05", "title": "Diversity and caps", "asserts": ["near-duplicate claim family consumes at most its cap", "diversity selection never returns two copies of one normalized memory"]},
            {"id": "P-RET-06", "title": "Determinism and latency budget", "asserts": ["same store revision, query, seed and clock produce identical ordered results", "configured latency ceiling returns best-so-far and records a timeout signal"]},
        ],
    },
    "admission": {
        "status": "absent",
        "gaps": [
            "Blood only validates field shape and revision preconditions; it has no extraction, refinery role classification, splitting, dedup, consent gate, write throttle or quota.",
            "No staged proposals, review queue, auto-judge/Jev bridge, model gate or promotion gate; writes are immediate and caller-trusted.",
            "No dry-run/preflight explanation, schema formation, procedure validation or independent-review requirement.",
        ],
        "tests": [
            {"id": "P-ADM-01", "title": "Extraction and splitting", "asserts": ["fixture transcript yields the same ordered candidate records as production", "one message with three facts becomes three candidates with stable keys"]},
            {"id": "P-ADM-02", "title": "Refinery role classification", "asserts": ["vault section/code/log fixtures are classified as reference evidence, not canonical memory", "classification reasons are recorded and deterministic across runs"]},
            {"id": "P-ADM-03", "title": "Preflight rejection", "asserts": ["exact duplicate, sparse placeholder and transient status are rejected or staged with documented reason", "tool telemetry is not admitted as recallable memory"]},
            {"id": "P-ADM-04", "title": "Proposal consent boundary", "asserts": ["staged candidates are invisible to recall until approved", "approval, rejection and undo each write an audit row and restore prior state"]},
        ],
    },
    "cognition": {
        "status": "minimal",
        "gaps": [
            "Blood has only a feedback level (0-6, decays) and revision state; it has no recall planner, abstention policy, metacognitive prediction, calibration or outcome attribution.",
            "No contradiction/dispute resolution, derived facts with dependencies, trust/source weight, confidence phrasing or self-correction supersession rules.",
            "Cognition-related production modules number 34; none are ported beyond heuristic feedback in main.blood.",
        ],
        "tests": [
            {"id": "P-COG-01", "title": "Planner modes", "asserts": ["fixture cue table maps to the same none/lean/focused/procedural/deep plan", "none records an abstention without retrieving candidates"]},
            {"id": "P-COG-02", "title": "Metacognition shadow", "asserts": ["fixture recall produces use/verify/abstain with the documented components", "shadow mode does not alter the evidence block"]},
            {"id": "P-COG-03", "title": "Outcome attribution", "asserts": ["used/ignored/helpful/harmful outcomes update only attributed memories", "retrieval frequency alone never increases utility or confidence"]},
            {"id": "P-COG-04", "title": "Calibration gate", "asserts": ["enforce mode stays shadow below 50 explicit labels or failing Brier/ECE", "crossing the gate permits only a bounded trial and is audited"]},
        ],
    },
    "relations-entities": {
        "status": "partial",
        "gaps": [
            "Blood stores explicit same-scope edges and infers topic-overlap edges (two shared non-filler terms, posting cap 32); production requires evidence-bearing typed edges and rejects token overlap alone.",
            "No entity records/resolution/merge/hygiene, topic nodes, tool links/preferences, procedural workflow evidence or edge quarantine/decay.",
            "Blood unlink suppresses inference for one revision pair, but there is no evidence provenance, edge explanation or merge review/consent.",
        ],
        "tests": [
            {"id": "P-REL-01", "title": "Evidence-bearing edges", "asserts": ["replaying the same evidence key does not inflate weight or witness count", "token overlap alone cannot create a typed edge in the default map"]},
            {"id": "P-REL-02", "title": "Entity resolution and merge", "asserts": ["alias fixture resolves to one entity ID with the alias trail retained", "merge is reversible and preserves both source records"]},
            {"id": "P-REL-03", "title": "Workflow evidence threshold", "asserts": ["a tool sequence is not promoted until it succeeds in two distinct task descriptions", "single-session repetition never qualifies a workflow"]},
        ],
    },
    "lifecycle": {
        "status": "partial",
        "gaps": [
            "Blood supports archive/restore and correction-created revisions with feedback fade; production has retention scoring, Sleep replay, consolidation with rollback, summarization, forget ladder, pruning and restore protection.",
            "No offline cycle, shadow proposals, reversible member states, decay policy or core-block promotion/demotion.",
            "No retention/legal-hold interaction or prune receipts.",
        ],
        "tests": [
            {"id": "P-LIFE-01", "title": "Retention decision table", "asserts": ["fixture table of importance/confidence/use/harm yields the documented keep/cool/archive outcome", "protected kinds and legal holds are never automatically pruned"]},
            {"id": "P-LIFE-02", "title": "Sleep shadow and apply", "asserts": ["shadow records proposals without mutating edges/state", "apply changes only eligible rows and records prior values for undo"]},
            {"id": "P-LIFE-03", "title": "Consolidation rollback", "asserts": ["consolidate then undo restores every member to its prior state", "rollback is idempotent and audited"]},
            {"id": "P-LIFE-04", "title": "Forget ladder and restore protection", "asserts": ["cool -> archive -> tombstone follows last-use/kind rules and remains reversible", "repeatedly restored memory becomes protected on the documented second restore"]},
        ],
    },
    "sync-federation": {
        "status": "absent",
        "gaps": [
            "Blood has scope partitions and a single private log; scopes are explicitly not authentication and there is no multi-device or multi-tenant model.",
            "No offline write queue, device namespaces, fleet tenancy, cross-project bridge, share export redaction or session dedupe.",
            "No conflict/replay reconciliation or export provenance.",
        ],
        "tests": [
            {"id": "P-SYNC-01", "title": "Device isolation", "asserts": ["writes in device namespace A never appear in B's recall or neighborhood", "merging namespaces reports conflicts instead of silently overwriting"]},
            {"id": "P-SYNC-02", "title": "Offline queue replay", "asserts": ["queued writes replay in causal order once the store returns", "duplicate replay is idempotent by stable operation key"]},
            {"id": "P-SYNC-03", "title": "Share export safety", "asserts": ["export includes provenance and excludes scoped/secret material by fixture", "imported export cannot expand visibility beyond declared scope"]},
        ],
    },
    "viewer": {
        "status": "absent",
        "gaps": [
            "No dashboard, phone surface, authentication/sessions, saved views, entity/timeline/as-of pages or terminal turn panel in Blood.",
            "No read-only localhost API, review inbox, guided review mutations, review copilot or weekly digest.",
            "The Blood repo has no HTML/CSS/JS assets; its only inspection surface is CLI/MCP.",
        ],
        "tests": [
            {"id": "P-VIEW-01", "title": "Read-only dashboard contract", "asserts": ["fixture store renders the same counts and memory rows as the reference fixture", "unauthenticated and cross-origin requests receive 401/403 and no memory text"]},
            {"id": "P-VIEW-02", "title": "Review confirmation boundary", "asserts": ["review mutation requires authenticated session, explicit confirmation and bounded body", "a changed preview cannot be confirmed and no state changes on rejection"]},
            {"id": "P-VIEW-03", "title": "As-of and entity views", "asserts": ["as-of date fixture shows the same believed set and changes-since diff", "entity timeline orders changes deterministically"]},
        ],
    },
    "observability": {
        "status": "partial",
        "gaps": [
            "Blood exposes history, neighbors, discover and copies inspection commands, but no per-recall trace, score-component dump, write/recall receipt, replay verification or timing ledger.",
            "No health/storage/usage accounting or structured JSONL export.",
            "Feedback and revision state are the only durable evidence of past behavior.",
        ],
        "tests": [
            {"id": "P-OBS-01", "title": "Trace completeness", "asserts": ["every retrieval fixture emits candidate scores, selection/rejection reasons and a trace ID", "trace export parses as JSONL and redacts configured fields"]},
            {"id": "P-OBS-02", "title": "Receipt replay", "asserts": ["stored recall receipt regenerates the injected block byte-for-byte", "tampered receipt fails verification"]},
            {"id": "P-OBS-03", "title": "Latency accounting", "asserts": ["per-stage timings sum within the recorded total budget", "cold vs warm cache timings are reported separately"]},
        ],
    },
    "evaluation": {
        "status": "absent",
        "gaps": [
            "Blood's before/result/fresh JSON files are exploratory prototype comparisons, not a production evaluation subsystem.",
            "No private real-history labeling, frozen eval sets, benchmark ledger, ablations, research experiments or policy shadow evaluation.",
            "The Python reference in this repo is a narrow reimplementation of Blood's algorithm, not production Cortex.",
        ],
        "tests": [
            {"id": "P-EVAL-01", "title": "Frozen set reproducibility", "asserts": ["the committed frozen retrieval set produces a stable report digest", "changing one fixture answer changes the digest and fails the gate"]},
            {"id": "P-EVAL-02", "title": "Sanitized report", "asserts": ["exported report contains no query text, memory text, IDs or database path", "eval on a disposable snapshot never mutates the source store"]},
        ],
    },
    "security-privacy": {
        "status": "absent",
        "gaps": [
            "Blood trusts the local log owner, uses POSIX file permissions and plaintext logs, and explicitly disclaims secrets/encryption policy.",
            "No secret refusal, redaction receipt, sensitive-domain policy, consent gate, legal hold or RTBF erasure.",
            "Scopes are partitions, not access control; there is no authentication or at-rest encryption implementation.",
        ],
        "tests": [
            {"id": "P-SEC-01", "title": "Secret refusal", "asserts": ["fixture credential-like strings are refused before storage and indexes", "refusal response does not echo the secret and records only a receipt"]},
            {"id": "P-SEC-02", "title": "Sensitive policy and consent", "asserts": ["sensitive-domain fixture requires the documented consent before any write", "policy table outcome matches the reference decision table"]},
            {"id": "P-SEC-03", "title": "Erasure and legal hold", "asserts": ["RTBF removes the subject and derivatives from recall but preserves required audit receipts", "legal-held records survive every retention/prune path"]},
        ],
    },
    "operations": {
        "status": "absent",
        "gaps": [
            "Blood ships a dev wrapper and five prototype test scripts; production has installers, systemd units/timers, deploy and live-drift checks and release privacy checks.",
            "No service lifecycle, timer scheduling for Sleep/auto-judge/vault indexing or dashboard/serve unit configuration.",
            "No production deployment path for a Blood-backed store.",
        ],
        "tests": [
            {"id": "P-OPS-01", "title": "Install and upgrade smoke", "asserts": ["fresh install then upgrade preserves data and exits 0 with the PASS marker", "re-run is idempotent and leaves config keys untouched"]},
            {"id": "P-OPS-02", "title": "Service unit dry run", "asserts": ["installed unit/timer paths resolve and point at the expected executable", "deploy check fails when a live-only function or file is detected"]},
        ],
    },
    "rust-service": {
        "status": "absent",
        "gaps": [
            "Blood's native engine is a single Blood-language binary for the event log, not the production Rust workspace (cortex, cortex-store, cortex-view, cortex-http, cortex-cli).",
            "No SQLite read path, JSON contract, terminal views, authenticated HTTP/pulse service or systemd smoke coverage in Blood.",
            "No claim of parity or shared implementation between the Blood engine and these crates.",
        ],
        "tests": [
            {"id": "P-RUST-01", "title": "Headless JSON contract", "asserts": ["pulse/search view output on a fixture store matches the committed JSON schema", "view exits nonzero with a structured error on a missing/corrupt store"]},
            {"id": "P-RUST-02", "title": "HTTP service auth and assets", "asserts": ["unauthenticated /api/pulse returns 401 while static assets return the expected content type", "health endpoint reports the same store revision as the Python reader"]},
        ],
    },
}


def production_paths(base: Path, commit: str) -> list[str]:
    """Return the production source set at *commit* by explicit path rules."""
    tracked = git(base, "ls-tree", "-r", "--name-only", commit).decode().splitlines()
    out = []
    for path in tracked:
        name = Path(path).name
        if path.endswith(".py") and "/" not in path:
            out.append(path)
        elif path == "plugin.yaml":
            out.append(path)
        elif path in WEB_ASSETS:
            out.append(path)
        elif path.startswith("scripts/") and (
            path.endswith(".py") or path.endswith(".sh") or path.endswith(".service.in") or path.endswith(".timer")
        ):
            out.append(path)
        elif path.startswith("rust/") and (
            path.endswith("/Cargo.toml") or (path.endswith(".rs") and "/src/" in path and name != "tests.rs")
        ):
            out.append(path)
    return sorted(set(out))


def build(base: Path) -> dict:
    commit = git(base, "rev-parse", "HEAD").decode().strip()
    prod = production_paths(base, commit)

    # Map stems to subsystems for root and script Python modules.
    stem_to_subsystem: dict[str, str] = {}
    for sid, meta in SUBSYSTEMS.items():
        for stem in meta["modules"]:
            if stem in stem_to_subsystem:
                raise SystemExit(f"duplicate root module assignment: {stem}")
            stem_to_subsystem[stem] = sid
    script_stem_map: dict[str, str] = {}
    for sid, meta in SUBSYSTEMS.items():
        for stem in meta["extra_scripts"]:
            if stem in script_stem_map:
                raise SystemExit(f"duplicate script assignment: {stem}")
            script_stem_map[stem] = sid

    # Explicit script names that collide with a root module name get the same
    # subsystem as the root module; others must be in extra_scripts.
    subsystem_files: dict[str, list[str]] = {sid: [] for sid in SUBSYSTEMS}
    for path in prod:
        if path.startswith("scripts/") and path.endswith(".py"):
            stem = Path(path).stem
            sid = stem_to_subsystem.get(stem) or script_stem_map.get(stem)
            if sid is None:
                raise SystemExit(f"unmapped script: {path}")
        elif path.startswith("scripts/") or path.startswith("rust/"):
            sid = "operations" if path.startswith("scripts/") else "rust-service"
        elif path in WEB_ASSETS:
            sid = WEB_ASSETS[path]
        elif path.endswith(".py"):
            sid = stem_to_subsystem.get(Path(path).stem)
            if sid is None:
                raise SystemExit(f"unmapped root module: {path}")
        else:
            raise SystemExit(f"unmapped production path: {path}")
        subsystem_files[sid].append(path)

    # Resolve paths to blob object IDs at the pinned commit, then read all
    # blob contents in one cat-file --batch call.
    tree = git(base, "ls-tree", "-r", "-z", commit).decode("utf-8")
    path_to_oid: dict[str, str] = {}
    for entry in tree.split("\0"):
        if not entry:
            continue
        meta, path = entry.split("\t", 1)
        _mode, _type, oid = meta.split()
        path_to_oid[path] = oid
    blob = git(base, "cat-file", "--batch", input_bytes="".join(path_to_oid[p] + "\n" for p in prod).encode())
    pos = 0
    oid_to_blob: dict[str, bytes] = {}
    for _ in prod:
        nl = blob.index(b"\n", pos)
        header = blob[pos:nl].decode()
        parts = header.split()
        if parts[1] == "missing":
            raise SystemExit(f"missing blob at {commit}: {parts[0]}")
        size = int(parts[2])
        start = nl + 1
        oid_to_blob[parts[0]] = blob[start : start + size]
        pos = start + size + 1
    blobs = {p: oid_to_blob[path_to_oid[p]] for p in prod}

    subsystems = []
    for sid, meta in SUBSYSTEMS.items():
        files = []
        for path in subsystem_files[sid]:
            data = blobs[path]
            if path.startswith("scripts/") and path.endswith(".py"):
                role = "operator-script"
            elif path.startswith("scripts/"):
                role = "service-config" if path.endswith((".service.in", ".timer")) else "install-script"
            elif path.startswith("rust/"):
                role = "build-manifest" if path.endswith("Cargo.toml") else "rust-source"
            elif path in WEB_ASSETS:
                role = "web-asset"
            else:
                role = "core-module"
            files.append(
                {
                    "path": path,
                    "role": role,
                    "bytes": len(data),
                    "lines": data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1),
                    "sha256": hashlib.sha256(data).hexdigest(),
                }
            )
        parity = PARITY.get(sid)
        if parity is None:
            raise SystemExit(f"missing parity metadata: {sid}")
        subsystems.append(
            {
                "id": sid,
                "title": meta["title"],
                "purpose": meta["purpose"],
                "file_count": len(files),
                "files": files,
                "parity": parity,
            }
        )

    # Explicitly account for every tracked file that is not production.
    tracked = git(base, "ls-tree", "-r", "--name-only", commit).decode().splitlines()
    prod_set = set(prod)
    excluded_patterns = [
        ("tests/**", "test suite; not production source", lambda p: p.startswith("tests/")),
        ("benchmarks/**", "benchmark harness, not shipped production code", lambda p: p.startswith("benchmarks/")),
        ("benchmark-results/**", "recorded benchmark artifacts", lambda p: p.startswith("benchmark-results/")),
        ("evalsets/**", "evaluation fixture data", lambda p: p.startswith("evalsets/")),
        ("docs/**", "documentation and SVG assets", lambda p: p.startswith("docs/")),
        ("design/**", "design notes and task specs", lambda p: p.startswith("design/")),
        ("vendor/**", "third-party browser libraries", lambda p: p.startswith("vendor/")),
        ("rust/**/tests/**", "Rust integration tests", lambda p: p.startswith("rust/") and "/tests/" in p),
        ("rust/**/src/tests.rs", "Rust unit-test modules compiled only under cfg(test)", lambda p: p.endswith("/src/tests.rs")),
        ("rust/Cargo.lock", "generated lock file", lambda p: p == "rust/Cargo.lock"),
        ("**/__pycache__/**", "generated bytecode", lambda p: "__pycache__/" in p),
        ("CHANGELOG.md", "release history", lambda p: p == "CHANGELOG.md"),
        ("*.md (other)", "repository documentation", lambda p: p.endswith(".md") and "/" not in p and p != "CHANGELOG.md"),
        ("root assets/config", "license, icons, logos and repo metadata outside code scope", lambda p: p in {"LICENSE", "apple-touch-icon.png", "favicon.ico", "favicon.svg", "pyproject.toml", ".gitattributes", ".gitignore"} or p.startswith(".github/") or p.startswith(".githooks/")),
    ]
    excluded = []
    for pattern, reason, pred in excluded_patterns:
        matches = [p for p in tracked if p not in prod_set and pred(p)]
        excluded.append({"pattern": pattern, "reason": reason, "count": len(matches)})
    accounted = set().union(*[
        {p for p in tracked if p not in prod_set and pred(p)} for _, _, pred in excluded_patterns
    ])
    unaccounted = sorted(set(tracked) - prod_set - accounted)
    if unaccounted:
        raise SystemExit(f"unaccounted tracked files: {unaccounted}")

    return {
        "schema_version": 1,
        "source": {
            "name": "cortex-memory (original Cortex)",
            "repository": str(base),
            "commit": commit,
            "note": "Read-only reference checkout. This manifest pins exact blobs at this commit.",
        },
        "scope": {
            "definition": "Tracked production source: root Python modules, plugin.yaml, scripts (*.py, *.sh, *.service.in, *.timer), production web assets, and Rust workspace manifests/sources excluding tests.",
            "included_rules": [
                "*.py at repository root",
                "plugin.yaml",
                "dashboard.css, dashboard.html, dashboard.js, phone.html, pulse.html",
                "scripts/*.py, scripts/*.sh, scripts/*.service.in, scripts/*.timer",
                "rust/**/Cargo.toml, rust/crates/*/src/**/*.rs except src/tests.rs",
            ],
            "excluded": excluded,
        },
        "totals": {
            "tracked_files_at_commit": len(tracked),
            "production_files": len(prod),
            "subsystems": len(subsystems),
            "by_subsystem": {s["id"]: s["file_count"] for s in subsystems},
            "by_role": {
                role: sum(1 for s in subsystems for f in s["files"] if f["role"] == role)
                for role in sorted({f["role"] for s in subsystems for f in s["files"]})
            },
        },
        "parity_baseline": {
            "blood_commit": "0e34d33",
            "claim": "No subsystem is at parity. Statuses are: partial = narrow prototype slice exists; minimal = adjacent heuristic only; absent = no Blood implementation.",
            "status_values": ["absent", "minimal", "partial", "parity"],
        },
        "subsystems": subsystems,
    }


def main() -> None:
    base = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SOURCE)
    from gates import reviewed
    manifest = build(base)
    manifest["verification"] = reviewed(manifest["subsystems"])
    out = HERE / "manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"wrote {out} ({manifest['totals']['production_files']} production files, {manifest['totals']['subsystems']} subsystems)")


if __name__ == "__main__":
    main()
