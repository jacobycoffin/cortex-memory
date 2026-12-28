#!/usr/bin/env python3
"""Per-file evidence-gap audit for the pinned 427-file Cortex inventory.

Read-only inputs: docs/parity/manifest.json, the pinned Cortex checkout named by
CORTEX_SRC (default ../cortex-reference), and the reviewed ledgers under
tests/parity/{INVENTORY,REQUESTS,STORAGE,SURFACES}.md plus the reviewed test and
native files they name. Nothing is imported from CORTEX_SRC and no network,
model, build, database or live service is touched.

The TSV has six tab-separated fields and no header, one row per production path
sorted by path:
    path, subsystem, source_symbol_count, native_evidence_paths,
    differential_test_paths, remaining_unverified_behavior

source_symbol_count is the number of AST FunctionDef/AsyncFunctionDef nodes in
a .py blob (blank for non-Python files). Evidence columns are comma-separated
repo-relative paths; an empty evidence pair is paired with the literal
"unverified". Reserve "verified" for a reviewed row with no remaining gap;
never infer this from a passing fixture. Other mapped notes are counted as
limitations by gates.py. Hash/inventory checks, gate statuses and support scripts
are deliberately not treated as implementation evidence. This audit records
evidence gaps; it is not a parity or subsystem claim.

Usage:
    CORTEX_SRC=../cortex-reference python3 -B docs/parity/file_audit.py --write
    CORTEX_SRC=../cortex-reference python3 -B docs/parity/file_audit.py
"""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
DEFAULT_SOURCE = "../cortex-reference"
TSV_PATH = HERE / "file_audit.tsv"
MANIFEST_PATH = HERE / "manifest.json"
EXPECTED_PRODUCTION = 427
EXPECTED_SUBSYSTEMS = 15
EXPECTED_GATES = 51
RESIDUAL_SUBSYSTEMS = (
    "retrieval",
    "relations-entities",
    "lifecycle",
    "observability",
    "evaluation",
    "security-privacy",
    "operations",
    "rust-service",
)
REQUEST_SUBSYSTEMS = ("provider-hermes", "admission", "cognition")
SURFACE_SUBSYSTEMS = ("cli-api", "sync-federation", "viewer")

# Explicit reviewed mapping: differential test -> native Blood evidence paths.
# Derived from the reviewed inventories and the native sources they exercise.
TEST_NATIVE = {
    "tests/parity/admission.py": ("admission.blood", "refinery.blood"),
    "tests/parity/audit.py": ("audit.blood", "reader.blood"),
    "tests/parity/audience.py": ("continuity.blood", "provider.blood", "mcp.blood"),
    "tests/parity/batch.py": ("batch.blood", "harness_contract.blood", "contract.blood"),
    "tests/parity/belief.py": ("belief.blood",),
    "tests/parity/bge.py": ("embedding.blood", "tokenizer.blood", "ort.c", "reader.blood"),
    "tests/parity/commands.py": ("commands.blood", "main.blood", "reports.blood"),
    "tests/parity/consent.py": ("policy.blood", "writer.blood"),
    "tests/parity/console.py": (
        "main.blood", "commands.blood", "reports.blood", "panel.blood",
        "plain.blood", "saved.blood",
    ),
    "tests/parity/context_rank.py": ("reader.blood", "ranking.blood"),
    "tests/parity/continuity.py": ("continuity.blood",),
    "tests/parity/contracts.py": ("ranking.blood", "workflow.blood"),
    "tests/parity/crud.py": (
        "storage.blood", "sqlite.blood", "reader.blood", "writer.blood",
        "features.blood", "views.blood",
    ),
    "tests/parity/decisions.py": ("decisions.blood", "workflow.blood"),
    "tests/parity/direct_graph.py": ("graph.blood", "ranking.blood", "reader.blood"),
    "tests/parity/entity.py": ("entity.blood", "views.blood"),
    "tests/parity/entity_merge.py": ("entity.blood", "lifecycle.blood"),
    "tests/parity/erase.py": ("erase.blood", "lifecycle.blood"),
    "tests/parity/erasure_oracle.py": ("erase.blood",),
    "tests/parity/federation.py": ("federation.blood", "sync.blood"),
    "tests/parity/floor.py": ("floor.blood",),
    "tests/parity/frozen.py": ("ranking.blood", "reader.blood"),
    "tests/parity/graph.py": ("graph.blood",),
    "tests/parity/headless.py": ("headless.blood",),
    "tests/parity/history_rank.py": ("ranking.blood", "reader.blood", "cognition.blood"),
    "tests/parity/hybrid.py": ("reader.blood", "ranking.blood"),
    "tests/parity/lab.py": (
        "lab_adapter.blood", "lab_fusion.blood", "lab_trace.blood",
        "lab_revision.blood", "lab_replay.blood", "lab_contract.blood",
        "lab_evaluation.blood",
    ),
    "tests/parity/lexical.py": ("lexical.blood",),
    "tests/parity/lifecycle.py": ("lifecycle.blood",),
    "tests/parity/limits.py": ("admission_limits.blood",),
    "tests/parity/mechanics.py": ("mechanics.blood",),
    "tests/parity/migrate.py": ("migrations.blood", "schema.blood", "upgrade.blood"),
    "tests/parity/monitor.py": ("monitor.blood", "cognition.blood"),
    "tests/parity/offline.py": ("sync.blood",),
    "tests/parity/package_ops.py": ("package.blood",),
    "tests/parity/paired_hits.py": ("bootstrap.blood",),
    "tests/parity/password_reset.py": ("password.blood", "auth_io.c"),
    "tests/parity/planner.py": ("planner.blood", "cognition.blood"),
    "tests/parity/policy.py": ("policy.blood", "policy_data.blood"),
    "tests/parity/privacy.py": ("privacy.blood", "lifecycle.blood", "erase.blood", "policy.blood", "warm.blood", "writer.blood"),
    "tests/parity/preamble.py": ("preamble.blood",),
    "tests/parity/preflight.py": ("preflight.blood", "refinery.blood"),
    "tests/parity/prompt.py": ("prompt.blood",),
    "tests/parity/provider.py": ("provider.blood", "mcp.blood", "feedback.blood", "continuity.blood"),
    "tests/parity/provider_boundary.py": ("provider.blood", "continuity.blood"),
    "tests/parity/pruning.py": ("pruning.blood", "lifecycle.blood", "reader.blood", "retention.blood"),
    "tests/parity/pulse.py": ("pulse.blood", "viewer.blood"),
    "tests/parity/rank_bench.py": ("ranking.blood", "reader.blood"),
    "tests/parity/reader.py": ("reader.blood", "ranking.blood", "features.blood", "sqlite.blood"),
    "tests/parity/readiness.py": ("readiness.blood",),
    "tests/parity/refusal.py": ("security.blood",),
    "tests/parity/retention.py": ("retention.blood", "ranking.blood"),
    "tests/parity/review_share.py": ("federation.blood", "sync.blood"),
    "tests/parity/scale.py": ("reader.blood", "ranking.blood"),
    "tests/parity/schema.py": ("schema.blood",),
    "tests/parity/selection.py": ("model_selection.blood",),
    "tests/parity/sleep_cycle.py": ("sleep_cycle.blood", "consolidation.blood"),
    "tests/parity/snapshot.py": ("snapshot.blood",),
    "tests/parity/storage_reports.py": ("storage_reports.blood", "reader.blood", "reports.blood"),
    "tests/parity/surface_inventory.py": ("main.blood",),
    "tests/parity/surfaces.py": ("mcp.blood", "surface.blood"),
    "tests/parity/transactions.py": ("writer.blood", "sqlite.blood", "storage.blood"),
    "tests/parity/trial.py": ("monitor.blood", "cognition.blood"),
    "tests/parity/upgrade.py": ("upgrade.blood", "schema.blood"),
    "tests/parity/vault_storage.py": ("vault_index.blood", "vault_storage.blood", "notes_io.c"),
    "tests/parity/viewer.py": ("viewer.blood", "viewer_assets.blood", "views.blood", "entity.blood"),
    "tests/parity/views.py": ("views.blood", "entity.blood"),
    "tests/parity/write_db.py": ("writer.blood", "security.blood", "sqlite.blood"),
}

# Explicit reviewed mapping for the 18 native evidence files named in
# tests/parity/REQUESTS.md cells -> differential scripts that exercise them.
NATIVE_TESTS = {
    "hermes_profile.blood": ("tests/parity/hermes_host.py",),
    "hermes_host.blood": ("tests/parity/hermes_host.py",),
    "hermes_receipts.blood": ("tests/parity/hermes_host.py",),
    "anchoring.blood": ("tests/parity/anchoring_cli.py", "tests/parity/admission.py"),
    "admission.blood": ("tests/parity/admission.py",),
    "admission_limits.blood": ("tests/parity/limits.py",),
    "belief.blood": ("tests/parity/belief.py",),
    "bootstrap.blood": ("tests/parity/paired_hits.py",),
    "cognition.blood": ("tests/parity/monitor.py", "tests/parity/trial.py"),
    "continuity.blood": ("tests/parity/continuity.py",),
    "feedback.blood": ("tests/parity/provider.py", "tests/parity/belief.py"),
    "floor.blood": ("tests/parity/floor.py",),
    "mcp.blood": ("tests/parity/surfaces.py", "tests/parity/provider.py"),
    "model_selection.blood": ("tests/parity/selection.py",),
    "monitor.blood": ("tests/parity/monitor.py", "tests/parity/trial.py"),
    "planner.blood": ("tests/parity/planner.py",),
    "preamble.blood": ("tests/parity/preamble.py",),
    "preflight.blood": ("tests/parity/preflight.py",),
    "prompt.blood": ("tests/parity/prompt.py",),
    "provider.blood": (
        "tests/parity/provider.py", "tests/parity/provider_boundary.py",
        "tests/parity/audience.py",
    ),
    "ranking.blood": ("tests/parity/contracts.py", "tests/parity/retention.py"),
    "refinery.blood": ("tests/parity/admission.py",),
}

# Explicit reviewed storage ledger mapping (tests/parity/STORAGE.md and the
# tests it names). Each entry: native paths, differential scripts, limitation.
STORAGE_ROWS = {}
for _p in ("store.py", "store_read.py", "cortex_records.py"):
    STORAGE_ROWS[_p] = (
        ("storage.blood", "sqlite.blood", "reader.blood", "writer.blood",
         "features.blood", "views.blood"),
        ("tests/parity/crud.py", "tests/parity/reader.py",
         "tests/parity/views.py", "tests/parity/storage_reports.py"),
        "SQLite facade projections only; no arbitrary SQL, full metadata/role/"
        "presentation rules, Unicode case folding or Python session-local cache triggers.",
    )
_native, _checks, _limits = STORAGE_ROWS['store.py']
STORAGE_ROWS['store.py'] = (
    _native + ('upgrade.blood',), _checks + ('tests/parity/edge_upgrade.py',),
    _limits + ' Explicit legacy edge evidence only; not arbitrary ISO timestamps or tied task order.',
)
for _p in ("cortex_schema.py", "migrations.py", "scripts/migrations.py"):
    STORAGE_ROWS[_p] = (
        ("schema.blood", "migrations.blood", "upgrade.blood"),
        ("tests/parity/schema.py", "tests/parity/migrate.py", "tests/parity/upgrade.py"),
        "Default schema objects, ledger apply/reverse and requested composite "
        "upgrade only; not every historical file or implicit upgrade.",
    )
for _p in ("backfill.py", "scripts/backfill.py",
           "scripts/backfill_embeddings.py", "scripts/backfill_short_embeddings.py"):
    STORAGE_ROWS[_p] = (
        ("reader.blood",),
        ("tests/parity/storage_reports.py",),
        "Read-only backfill plan and supplied IDs/models; no inferred scope "
        "writes, live jobs or model execution.",
    )
for _p in ("scripts/core_backup.py", "scripts/backup_restore_drill.py"):
    STORAGE_ROWS[_p] = (
        ("core_restore.blood", "reader.blood", "snapshot.blood", "storage_reports.blood"),
        ("tests/parity/core_restore.py", "tests/parity/snapshot.py", "tests/parity/storage_reports.py"),
        "Private snapshot, filtered export and count-only round trip. No filesystem backup automation, promotion or re-pinning.",
    )
STORAGE_ROWS["core_backup.py"] = (
    ("storage_reports.blood", "reader.blood", "core_restore.blood"),
    ("tests/parity/storage_reports.py", "tests/parity/core_restore.py"),
    "Filtered export, v1 payload, full document and simple Markdown restore counts. "
    "No ambiguous brackets, truncated documents, Unicode matching, pinning, promotion or writes.",
)
STORAGE_ROWS["vault.py"] = (
    ("vault_index.blood", "vault_storage.blood", "notes_io.c"),
    ("tests/parity/vault_storage.py",),
    "Simple ASCII Markdown with distinct top-level headings and regular sections "
    "only; no directory traversal, nested reconciliation or wikilinks.",
)
for _p in ("vault_header.py", "scripts/vault_header.py"):
    STORAGE_ROWS[_p] = (
        ("vault_storage.blood", "vault_index.blood", "notes_io.c"),
        ("tests/parity/vault_storage.py", "tests/parity/storage_reports.py"),
        "Simple ASCII top-level heading projection only; no nested-section "
        "reconciliation, wikilinks or ambiguous header rewrite.",
    )
STORAGE_ROWS["runtime_path.py"] = (
    ("storage.blood", "ort.c"),
    ("tests/parity/bge.py",),
    "Python default and override sidecars versus explicitly selected native libraries. No sys.path or automatic native loading from CORTEX_PYDEPS.",
)

# Explicit reviewed surface-ledger mappings (tests/parity/SURFACES.md and the
# scripts named there). Unlisted surface paths stay unverified.
SURFACE_ROWS = {
    "cli.py": (
        ("main.blood", "commands.blood", "reports.blood"),
        ("tests/parity/console.py", "tests/parity/surface_inventory.py", "tests/parity/cli_flags.py",
         "tests/parity/commands.py", "tests/parity/mechanics.py"),
        "58 parser names routed and 78 paired cases; flags, exits and nonempty "
        "model work remain incomplete.",
    ),
    "mcp_server.py": (
        ("mcp.blood", "surface.blood"),
        ("tests/parity/surfaces.py", "tests/parity/provider.py", "tests/parity/trace_stream.py"),
        "Five public schemas and read-only refusal matched; scoped brief withholds "
        "restricted rows and no full MCP surface parity is claimed.",
    ),
    "mcp_contract.py": (
        ("mcp.blood", "surface.blood"),
        ("tests/parity/surfaces.py", "tests/parity/provider.py"),
        "Five public schemas and read-only refusal matched; not every option or "
        "error envelope.",
    ),
    "harness.py": (
        ("harness_contract.blood", "batch.blood"),
        ("tests/parity/batch.py", "tests/parity/remember_batch.py"),
        "Semantic remember, duplicate, bounded turn and feedback; no arbitrary metadata, open-turn write edits or full candidate component map.",
    ),
    "client.py": (
        ("batch.blood", "cognition.blood"),
        ("tests/parity/remember_batch.py", "tests/parity/batch.py"),
        "Default adapter and grade ledger only; no general client object or complete proposal metadata.",
    ),
    "preturn_contract.py": (
        ("harness_contract.blood", "contract.blood", "prompt.blood"),
        ("tests/parity/batch.py", "tests/parity/prompt.py"),
        "Bounded pre-turn bytes on the fixed fixture only; no complete public "
        "harness contract.",
    ),
    "offline_queue.py": (
        ("sync.blood", "offline_changes.blood"),
        ("tests/parity/offline.py", "tests/parity/tenant_sync.py"),
        "SQLite ordered replay, versioned local changes, parked conflicts and stage-only default JSONL import. No background worker, distributed consensus or arbitrary kinds.",
    ),
    "cross_project.py": (
        ("federation.blood", "tenancy.blood"),
        ("tests/parity/federation.py", "tests/parity/tenant_sync.py"),
        "Operator-authorized project pair and bounded token overlap only. No implicit bridging, FTS pool parity or script flag compatibility.",
    ),
    "scripts/cross_project.py": (
        ("federation.blood", "tenancy.blood"),
        ("tests/parity/federation.py", "tests/parity/tenant_sync.py"),
        "Operator-authorized project pair and bounded token overlap only. No implicit bridging, FTS pool parity or script flag compatibility.",
    ),
    "device_namespaces.py": (
        ("federation.blood", "tenancy.blood"),
        ("tests/parity/federation.py", "tests/parity/tenant_sync.py"),
        "Composite device, namespace and channel checks. No device authentication, implicit sync or scope removal.",
    ),
    "namespace.py": (
        ("federation.blood", "tenancy.blood"),
        ("tests/parity/federation.py", "tests/parity/tenant_sync.py"),
        "Explicit operator namespace sets only. No derived metadata, harness context discovery or permissive empty audience.",
    ),
    "session_dedupe.py": (
        ("federation.blood", "tenancy.blood"),
        ("tests/parity/federation.py", "tests/parity/tenant_sync.py"),
        "Operator admission and unordered pair audit. No script flags or mutation of graph weights.",
    ),
    "scripts/session_dedupe.py": (
        ("federation.blood", "tenancy.blood"),
        ("tests/parity/federation.py", "tests/parity/tenant_sync.py"),
        "Operator admission and unordered pair audit. No script flags or mutation of graph weights.",
    ),
    "share_export.py": (
        ("federation.blood",),
        ("tests/parity/federation.py", "tests/parity/review_share.py"),
        "Redacted v1 export and verify, reviewed channel v2 import and reversible receiver revocation. No sender authentication, remote recall or v1 admission.",
    ),
    "dashboard.py": (
        ("viewer.blood","viewer_assets.blood","viewer_actions.blood","viewer_auth.blood","viewer_brain.blood"),
        ("tests/parity/viewer.py","tests/parity/viewer_sessions.py","tests/parity/viewer_native.py"),
        "Loopback operator snapshot, signed sessions and guarded creation reviews. No TLS, proxy, full control suite or visual parity.",
    ),
    "dashboard.css": (
        ("viewer.blood", "viewer_assets.blood"),
        ("tests/parity/viewer.py",),
        "Loopback diagnostic assets only; layout checked at 390 and 1200 px, not "
        "a full visual-fidelity claim.",
    ),
    "dashboard.html": (
        ("viewer.blood", "viewer_assets.blood"),
        ("tests/parity/viewer.py",),
        "Loopback diagnostic assets only; layout checked at 390 and 1200 px, not "
        "a full visual-fidelity claim.",
    ),
    "dashboard.js": (
        ("viewer.blood", "viewer_assets.blood"),
        ("tests/parity/viewer.py",),
        "Loopback diagnostic script only; tested unlock, history and review flows "
        "are partial, not the complete dashboard.",
    ),
    "dashboard_auth.py": (
        ("password.blood", "auth_io.c", "viewer_auth.blood"),
        ("tests/parity/password_reset.py","tests/parity/viewer_sessions.py"),
        "Owner-only v1 auth file, signed 12-hour sessions and password rotation. ASCII account names, no Basic auth or forwarded proxy trust.",
    ),
    "pulse.html": (
        ("viewer_pulse_assets.blood", "pulse.blood"),
        ("tests/parity/pulse.py",),
        "Authenticated loopback pulse and health revision only; no durable "
        "generation, remote service or installed worker.",
    ),
    "plain_summary.py": (
        ("plain.blood",),
        ("tests/parity/console.py",),
        "Plain status text subset only; formatting, ties, limits and error exits "
        "can differ.",
    ),
    "saved_views.py": (
        ("saved.blood",),
        ("tests/parity/console.py",),
        "Validated saved specs and simple text only; unusual Unicode, legacy "
        "evidence defaults, rounding and invalid JSON can differ.",
    ),
    "entity_page.py": (
        ("entity.blood", "views.blood"),
        ("tests/parity/entity.py", "tests/parity/views.py", "tests/parity/viewer.py"),
        "Read-only alias and timeline projections plus tested browser history; no "
        "alias mutation, merge ledger or historical ranking.",
    ),
    "entity_timeline.py": (
        ("entity.blood", "views.blood"),
        ("tests/parity/entity.py", "tests/parity/views.py", "tests/parity/viewer.py"),
        "Read-only timeline and change projections only; no alias mutation, merge "
        "ledger or historical ranking.",
    ),
    "scripts/entity_timeline.py": (
        ("entity.blood", "views.blood"),
        ("tests/parity/entity.py", "tests/parity/views.py", "tests/parity/viewer.py"),
        "Read-only timeline and change projections only; no alias mutation, merge "
        "ledger or historical ranking.",
    ),
    "timeline_view.py": (
        ("entity.blood", "views.blood"),
        ("tests/parity/entity.py", "tests/parity/views.py", "tests/parity/viewer.py"),
        "Read-only timeline projection only; no alias mutation, merge ledger or "
        "historical ranking.",
    ),
    "asof_view.py": (
        ("views.blood", "entity.blood"),
        ("tests/parity/views.py", "tests/parity/viewer.py"),
        "Read-only believed and change windows at tested timestamps; no as-of "
        "ranking or historical membership.",
    ),
    "audit_view.py": (
        ("audit.blood", "reports.blood"),
        ("tests/parity/audit.py", "tests/parity/commands.py"),
        "Operator audit and report projections only; no automatic capture, full "
        "counter report, dbstat rollup or growth series.",
    ),
    "scripts/audit_view.py": (
        ("audit.blood", "reports.blood"),
        ("tests/parity/audit.py", "tests/parity/commands.py"),
        "Operator audit and report projections only; no automatic capture, full "
        "counter report, dbstat rollup or growth series.",
    ),
    "sources_panel.py": (
        ("panel.blood",),
        ("tests/parity/console.py",),
        "Default terminal panel projection only; no dynamic columns or ANSI parity.",
    ),
    "turn_panel.py": (
        ("panel.blood",),
        ("tests/parity/console.py",),
        "Explicit ANSI, receipt states, clipped lines, overflow and COLUMNS; bounded nonnegative limits and widths.",
    ),
    "explain_memory.py": (
        ("explain.blood",),
        ("tests/parity/console.py",),
        "Operator explain projection only; Python store.explain object identity and "
        "all presets are not guaranteed.",
    ),
    "review_copilot.py": (
        ("review.blood",),
        ("tests/parity/viewer.py",),
        "Explicit review-enabled loopback confirmation only; not a complete "
        "dashboard or automatic approval.",
    ),
}


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def git(base: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    proc = subprocess.run(
        ["git", "-C", str(base), *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    if proc.returncode:
        fail(f"git {' '.join(args)} failed: {proc.stderr.decode(errors='replace').strip()}")
    return proc.stdout


def load_manifest() -> tuple[dict, dict[str, str]]:
    try:
        manifest = json.loads(MANIFEST_PATH.read_text())
    except Exception as exc:  # noqa: BLE001
        fail(f"cannot read manifest: {exc}")
    systems = manifest.get("subsystems")
    totals = manifest.get("totals", {})
    if not isinstance(systems, list) or len(systems) != EXPECTED_SUBSYSTEMS:
        fail("manifest subsystem count mismatch")
    if totals.get("subsystems") != EXPECTED_SUBSYSTEMS:
        fail("manifest totals.subsystems mismatch")
    if totals.get("production_files") != EXPECTED_PRODUCTION:
        fail("manifest totals.production_files mismatch")
    path_subsystem: dict[str, str] = {}
    by_subsystem = {}
    roles = Counter()
    for system in systems:
        sid = system["id"]
        if sid in by_subsystem:
            fail(f"duplicate subsystem id {sid}")
        files = system["files"]
        if system.get("file_count") != len(files):
            fail(f"{sid}: file_count mismatch")
        by_subsystem[sid] = len(files)
        for entry in files:
            path = entry["path"]
            if path in path_subsystem:
                fail(f"duplicate manifest path {path}")
            path_subsystem[path] = sid
            roles[entry["role"]] += 1
    if by_subsystem != totals.get("by_subsystem"):
        fail("manifest by_subsystem totals mismatch")
    if dict(roles) != totals.get("by_role"):
        fail("manifest by_role totals mismatch")
    if len(path_subsystem) != EXPECTED_PRODUCTION:
        fail(f"expected {EXPECTED_PRODUCTION} distinct production paths, got {len(path_subsystem)}")
    excluded = sum(int(entry["count"]) for entry in manifest["scope"]["excluded"])
    if excluded + len(path_subsystem) != totals.get("tracked_files_at_commit"):
        fail("manifest excluded counts do not account for tracked files")
    verification = manifest.get("verification", {})
    gates = verification.get("gates", {})
    test_ids = [t["id"] for s in systems for t in s["parity"]["tests"]]
    if len(test_ids) != EXPECTED_GATES or len(set(test_ids)) != EXPECTED_GATES:
        fail("manifest parity test id count mismatch")
    if len(gates) != EXPECTED_GATES or set(gates) != set(test_ids):
        fail("manifest gate count/id mismatch")
    # Gate statuses are an external reviewed ledger, never per-file evidence here.
    return manifest, path_subsystem


def pinned_blobs(base: Path, commit: str, paths: list[str]) -> dict[str, bytes]:
    actual = git(base, "rev-parse", "HEAD").decode().strip()
    if actual != commit:
        fail(f"pinned checkout mismatch: HEAD {actual} != manifest {commit}")
    request = "".join(f"{commit}:{path}\n" for path in paths).encode()
    raw = git(base, "cat-file", "--batch", input_bytes=request)
    blobs: dict[str, bytes] = {}
    pos = 0
    for path in paths:
        nl = raw.index(b"\n", pos)
        header = raw[pos:nl].decode().split()
        if len(header) < 3 or header[1] != "blob":
            fail(f"pinned blob missing for {path}")
        size = int(header[2])
        start = nl + 1
        blobs[path] = raw[start : start + size]
        pos = start + size + 1
    return blobs


def parse_residual_ledger(path_subsystem: dict[str, str]) -> dict[str, tuple[str, tuple[str, ...], str]]:
    text = (ROOT / "tests/parity/INVENTORY.md").read_text()
    blocks = dict(re.findall(r"^\* \*\*([A-Z]\d+)\*\* — (.+)$", text, re.M))
    sections = re.split(r"^### ([a-z-]+)\n", text, flags=re.M)
    bodies = dict(zip(sections[1::2], sections[2::2]))
    if tuple(bodies) != RESIDUAL_SUBSYSTEMS:
        fail(f"INVENTORY.md subsystem sections mismatch: {tuple(bodies)}")
    rows: dict[str, tuple[str, tuple[str, ...], str]] = {}
    for sid, body in bodies.items():
        entries = re.findall(r"^\| `([^`]+)` \| ([A-Z]\d+) \|$", body, re.M)
        expected = sorted(p for p, s in path_subsystem.items() if s == sid)
        if len(entries) != len(expected) or sorted(p for p, _ in entries) != expected:
            fail(f"INVENTORY.md rows mismatch for {sid}")
        for path, code in entries:
            if code not in blocks:
                fail(f"{path}: unknown blocker code {code}")
            desc = blocks[code]
            diff = tuple(
                f"tests/parity/{name}.py"
                for name in sorted(set(re.findall(r"\b([a-z_][a-z0-9_]*)\.py\b", desc)))
            )
            for script in diff:
                if not (ROOT / script).is_file():
                    fail(f"{path}: named differential script missing: {script}")
            rows[path] = (code, diff, desc)
    if len(rows) != 261:
        fail(f"INVENTORY.md residual row count {len(rows)} != 261")
    return rows


def parse_request_ledger(path_subsystem: dict[str, str]) -> dict[str, tuple[tuple[str, ...], tuple[str, ...], str]]:
    text = (ROOT / "tests/parity/REQUESTS.md").read_text()
    rows: dict[str, tuple[tuple[str, ...], tuple[str, ...], str]] = {}
    expected_counts = {"provider-hermes": 14, "admission": 40, "cognition": 46}
    for sid in REQUEST_SUBSYSTEMS:
        if f"### {sid}\n" not in text:
            fail(f"REQUESTS.md missing section {sid}")
        body = text.split(f"### {sid}\n", 1)[1].split("\n### ", 1)[0]
        entries = re.findall(r"^\| `([^`]+)` \| ([^|]+) \|$", body, re.M)
        expected = sorted(p for p, s in path_subsystem.items() if s == sid)
        if len(entries) != expected_counts[sid] or sorted(p for p, _ in entries) != expected:
            fail(f"REQUESTS.md rows mismatch for {sid}")
        for path, cell in entries:
            native = tuple(sorted(set(
                tok for tok in re.findall(r"\b[A-Za-z0-9_]+\.(?:blood|c)\b", cell)
                if (ROOT / tok).is_file()
            )))
            tests: set[str] = set()
            for token in native:
                if token not in NATIVE_TESTS:
                    fail(f"{path}: no reviewed differential mapping for {token}")
                tests.update(NATIVE_TESTS[token])
            if native:
                remaining = cell.split(":", 1)[1].strip() if ":" in cell else cell.strip()
                rows[path] = (native, tuple(sorted(tests)), remaining)
            else:
                rows[path] = ((), (), "unverified")
    if len(rows) != 100:
        fail(f"REQUESTS.md row count {len(rows)} != 100")
    return rows


def done_row(native: tuple[str, ...], diff: tuple[str, ...], remaining: str) -> tuple[str, ...]:
    native = tuple(sorted(set(native)))
    diff = tuple(sorted(set(diff)))
    if not native and not diff:
        return (), (), "unverified"
    if not remaining or remaining == "unverified":
        fail("evidence row is missing its remaining-unverified description")
    return native, diff, " ".join(remaining.split())


def build_rows(base: Path, manifest: dict, path_subsystem: dict[str, str]) -> list[tuple[str, ...]]:
    commit = manifest["source"]["commit"]
    paths = sorted(path_subsystem)
    blobs = pinned_blobs(base, commit, paths)
    declared = {
        entry["path"]: entry
        for system in manifest["subsystems"]
        for entry in system["files"]
    }
    residual = parse_residual_ledger(path_subsystem)
    requests = parse_request_ledger(path_subsystem)

    storage_paths = sorted(p for p, s in path_subsystem.items() if s == "storage")
    surface_paths = sorted(p for p, s in path_subsystem.items() if s in SURFACE_SUBSYSTEMS)
    if sorted(STORAGE_ROWS) != storage_paths:
        fail("STORAGE_ROWS does not cover the 17 storage paths exactly")
    unknown_surface = sorted(set(SURFACE_ROWS) - set(surface_paths))
    if unknown_surface:
        fail(f"SURFACE_ROWS has unknown paths: {unknown_surface}")

    mapped = set(residual) | set(requests) | set(STORAGE_ROWS) | set(surface_paths)
    if mapped != set(paths):
        fail("reviewed ledger mappings do not partition the production set")
    if (set(residual) & (set(requests) | set(STORAGE_ROWS) | set(surface_paths))
            or set(requests) & (set(STORAGE_ROWS) | set(surface_paths))
            or set(STORAGE_ROWS) & set(surface_paths)):
        fail("reviewed ledger mappings overlap")

    rows = []
    for path in paths:
        blob = blobs[path]
        entry = declared[path]
        if len(blob) != entry["bytes"]:
            fail(f"{path}: pinned byte count mismatch")
        if hashlib.sha256(blob).hexdigest() != entry["sha256"]:
            fail(f"{path}: pinned sha256 mismatch")
        expected_lines = blob.count(b"\n") + (0 if blob.endswith(b"\n") or not blob else 1)
        if expected_lines != entry["lines"]:
            fail(f"{path}: pinned line count mismatch")

        if path.endswith(".py"):
            try:
                tree = ast.parse(blob, filename=path)
            except SyntaxError as exc:
                fail(f"{path}: cannot parse pinned Python: {exc}")
            symbols = str(sum(
                isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                for node in ast.walk(tree)
            ))
        else:
            symbols = ""

        if path in residual:
            code, diff, desc = residual[path]
            native = tuple(
                sorted({n for script in diff for n in TEST_NATIVE.get(script, ())})
            )
            remaining = f"{code}: {desc}"
            native, diff, remaining = done_row(native, diff, remaining)
        elif path in requests:
            native, diff, remaining = requests[path]
            native, diff, remaining = done_row(native, diff, remaining)
        elif path in STORAGE_ROWS:
            native, diff, remaining = STORAGE_ROWS[path]
            native, diff, remaining = done_row(native, diff, remaining)
        else:
            native, diff, remaining = SURFACE_ROWS.get(path, ((), (), "unverified"))
            native, diff, remaining = done_row(native, diff, remaining)

        if path in ('anchoring.py','scripts/anchoring.py','extraction.py'):
            native, diff, remaining = done_row(('anchoring.blood','admission.blood','main.blood'),
                ('tests/parity/anchoring_cli.py','tests/parity/admission.py'),
                'ASCII English relative calendar phrases, UTC default and explicit ISO dates, retained source text. Not Unicode boundaries, general date parsing or all splitter behavior.')
        if path in ('importance_rubric.py','scripts/importance_rubric.py','volatility.py','scripts/volatility.py'):
            native, diff, remaining = done_row(('rubric.blood','reader.blood'), ('tests/parity/rubric.py',),
                '117 paired scoring/classification checks and aggregate report fields against scripts. Technical ASCII previews only; no persisted assignment, fill or bulk backfill.')
        if path in ('quota.py','scripts/quota.py'):
            native, diff, remaining = done_row(('reader.blood',), ('tests/parity/quota.py','tests/parity/limits.py'),
                'Explicit limits, active+cold count, bands, check and report line. Not automatic sweep, environment discovery or all decimal ties.')
        if path in ('triage.py','scripts/triage.py'):
            native, diff, remaining = done_row(('reader.blood','lifecycle.blood'), ('tests/parity/quota.py',),
                'Read-only default queue and first IDs, age, keeps and holds; script queue size. No persistent batch creation, apply, undo or keep mutation.')
        if path in ('procedure_confidence.py','procedure_validation.py'):
            native, diff, remaining = done_row(('procedures.blood','reader.blood'), ('tests/parity/procedure_report.py','tests/parity/decisions.py'),
                'Default success streak, confidence parts, idle decay, missing vs unreadable and sync. No recommendation, batch ranking, failure prose or general timestamp ties.')
        if path in ('autojudge.py','brain_mechanics.py','adaptive_weights.py','adaptive_reconsolidation.py','schema_formation.py'):
            native, diff, remaining = done_row(('mechanics.blood','main.blood'), ('tests/parity/mechanics.py',),
                'CLI disabled early returns, option validation, bounded reports and unchanged pending queue; scheduler guard fixtures only. No enabled inference, provider transport, judgments or full nonempty passes.')
        if path in ('project_detect.py','project_scope.py'):
            native, diff, remaining = done_row(('project_preview.blood','reader.blood'), ('tests/parity/project_preview.py',),
                '128 explicit candidate score maps and strict path decisions. No discovery of stored scopes, automatic capture, backfill or permission changes.')
        if path in ('provenance.py','scripts/provenance.py'):
            native, diff, remaining = done_row(('audit.blood','reader.blood'), ('tests/parity/fact_chain.py',),
                'Step kind/time projection, order, explicit links, supersession, dispute and evidence plus aggregate script output. No raw explanations, source IDs, mutations or recent-body listing.')
        if path == 'scripts/deploy_check.py':
            native, diff, remaining = done_row(('plugin_drift.blood','main.blood'), ('tests/parity/plugin_drift.py',),
                'Compare private flat module trees against explicitly ordered snapshots with classify. No recursive repository collection, automatic history, installed tree, or deploy.')
        if path in ('context_tags.py','scope_capture.py','scripts/context_tags.py','scripts/scope_capture.py'):
            native, diff, remaining = done_row(('context_tags.blood','reader.blood'), ('tests/parity/context_tags.py',),
                '42 compatibility comparisons on explicit tag inputs, coverage summaries vs both scripts. No inferred permissions, personal lexicon, automatic capture, backfill or live ranking hook.')
        if path == 'scripts/slo_check.py':
            native, diff, remaining = done_row(('slo.blood','main.blood'), ('tests/parity/slo_check.py',),
                'JSON via --slo-check stdin including inline budget, exits, recorded cold runs and ties-to-even ranks. Not file arguments, pretty text or permissive invalid inputs.')
        if path in ('negative_facts.py','scripts/negative_facts.py','scripts/constraints.py'):
            native, diff, remaining = done_row(('fact_answer.blood','reader.blood'), ('tests/parity/fact_answer.py',),
                'Read-only four-way claim verdict and distinctive constraint matches plus script checks. Technical global current facts only, no body rendering, polarity writes, detection backfill or promotion.')
        if path == 'scripts/check_negative_cues.py':
            native, diff, remaining = done_row(('negative_cues.blood','surface.blood'), ('tests/parity/negative_cues.py',),
                'Plain and negated top-five IDs, scores and snippets projected from native search into script format by test. No standalone script wrapper.')
        if path in ('precompute.py', 'preload.py'):
            native, diff, remaining = done_row(('warm.blood','main.blood','reader.blood'), ('tests/parity/warm_counts.py',),
                'Read-only count memo and two-slot speculative FTS count cache. Explicit clock, single handle; no background worker, context keys, ranked hits or provider integration.')
        if path == 'scripts/download_embedding_model.py':
            native, diff, remaining = done_row(('main.blood','sqlite_io.c','sqlite.blood','writer.blood'), ('tests/parity/bge.py',),
                'Offline cached artifacts and pinned digests only. Reject final symlinks; no download, replacement or live installation.')
        if path == 'prefetch_service.py':
            native, diff, remaining = done_row(('hints.blood','warm.blood','reader.blood','main.blood'), ('tests/parity/hint_batch.py',),
                'Bounded one-revision burst, demand order, duplicate/replaced/dropped jobs and drained FTS counts. No asynchronous service, active-job deduplication, timeouts, stale reuse or provider wiring.')
        if path in ('abstention.py','abstention_ledger.py','scripts/abstention_ledger_report.py'):
            native, diff, remaining = done_row(('abstention.blood','reader.blood'), ('tests/parity/abstain.py',),
                'Guard decisions and aggregate usage joins only. No policy activation, ledger writes, task lists, exact reason strings or guarantee of Python rounding at decimal ties.')
        if path == 'session_scope.py':
            native, diff, remaining = done_row(('session_scope.blood','batch.blood','provider.blood'), ('tests/parity/session_preview.py',),
                'Read-only ASCII elliptical preview and positional score deltas with trusted channel, session and visibility fences. No automatic ranking change or retention.')
        if path == 'scripts/project_backfill.py':
            native, diff, remaining = done_row(('project_plan.blood','project_preview.blood','provider.blood','reader.blood'), ('tests/parity/project_plan.py',),
                'Read-only active coverage and top-ten name histogram, explicit projects, approved current global facts only. No stored-project discovery, file paths, writes or scope changes.')
        if path == 'jev.py':
            native, diff, remaining = done_row(('policy_grid.blood','main.blood','shadow_record.blood'), ('tests/parity/policy_grid.py','tests/parity/jev_recorded.py'),
                'One pinned shadow replay under test injection; no service, general transport, or live inference.')
        if path == 'relevance_pruning.py':
            native, diff, remaining = done_row(native + ('mechanics.blood','shadow_prune.blood','shadow_record.blood'), diff + ('tests/parity/jev_recorded.py','tests/parity/pruning_transport.py'),
                'Candidate metadata and operator decisions, enabled empty CLI and one test-injected shadow decision. No default nonempty chat, application by model, or strand snapshots.')
        if path == 'fleet.py':
            native, diff, remaining = done_row(('fleet_grants.blood','tenancy.blood','federation.blood','layer_merge.blood','main.blood','surface.blood'), ('tests/parity/layer_merge.py','tests/parity/tenant_sync.py'),
                'Explicit local grants with source revalidation, audit and bounded two-store reads. No daemon, authenticated principals, copied fleet DB, full retrieval scoring or provider wiring.')
        if path == 'latency_budget.py':
            native, diff, remaining = done_row(('reader.blood',), ('tests/parity/hybrid.py',),
                'Explicit disabled, generous and expired hybrid deadlines versus budget_from, best lexical result retained. Not environment resolution or all search paths.')
        if path == 'latency_reconcile.py':
            native, diff, remaining = done_row(('reader.blood','audit.blood'), ('tests/parity/audit.py',),
                '18 stored window comparisons including cache, malformed rows, tied medians, semantic and lexical markers. Not automatic model discovery or arbitrary decimal rounding.')
        if path == 'confirmation.py':
            native, diff, remaining = done_row(('reader.blood',), ('tests/parity/confirmation.py',),
                'Read-only ASCII find_confirmation for technical global current candidates. No kind/exclude parameters, automatic confirmed events or Unicode guarantees.')
        if path in ('dispute.py','scripts/dispute.py','validity.py'):
            native, diff, remaining = done_row(('reader.blood','provider.blood','surface.blood'), ('tests/parity/history_rank.py',),
                'Open/resolved aggregate script header, status precedence and planned undated supersession factor. No pair explanations, mark/resolve mutations or caller-defined penalty. Direct searches withhold superseded IDs.')
        if path == 'entity_anchor.py':
            native, diff, remaining = done_row(('reader.blood','ranking.blood'), ('tests/parity/entity_rank.py',),
                'Default ASCII whole-name anchors, expansion and scoring for global current primary records. Not Unicode casefolding, historical, large pool limits or all context terms.')
        if path == 'hermes_config.py':
            native, diff, remaining = done_row(('adapter_config.blood','main.blood','hermes_host.blood'), ('tests/parity/adapter_config.py','tests/parity/hermes_host.py'),
                'Explicit flat scalar preview plus typed synthetic host options. No general YAML, unknown settings, live discovery, writes or activation.')
        if path in ('scripts/check_live_drift.py',):
            native, diff, remaining = done_row(('symbol_drift.blood', 'notes_io.c', 'main.blood'), ('tests/parity/symbol_drift.py',),
                'Explicit recursive non-Git snapshots, simple ASCII defs, async defs, classes and methods. Lexical subset only; no general Python AST, Git tracking or deployment.')
        if path in ('dry_run.py', 'scripts/dry_run.py'):
            native, diff, remaining = done_row(('dry_run.blood', 'admission.blood', 'reader.blood', 'rubric.blood', 'rejection.blood'), ('tests/parity/dry_run.py','tests/parity/rejection.py'),
                'User-source projection, scoring, dropped spans, scoped duplicate detection and rendered report body. Agent proposal/inference rejection priority. No file input, session throttle or custom reasons. Unsafe inputs refused before preview.')
        if path in ('reject_learn.py', 'scripts/reject_learn.py'):
            native, diff, remaining = done_row(('rejection.blood', 'reader.blood', 'dry_run.blood'), ('tests/parity/rejection.py',),
                'Standard reason lookup, signature matching, aggregate report and user bypass only. No rule mutation, sample disclosure, arbitrary reasons or automated judging.')
        if path in ('expiry_classes.py', 'scripts/expiry_classes.py'):
            native, diff, remaining = done_row(('expiry.blood', 'reader.blood'), ('tests/parity/expiry.py',),
                'Whole UTC second date previews, aggregate assigned/due reports. No body export, assignment, acknowledgement or backfill.')
        if path in ('decay.py',):
            native, diff, remaining = done_row(('decay.blood', 'expiry.blood', 'reader.blood'), ('tests/parity/decay.py',),
                'Default describe reports, explicit on/off projections, not serving rank or class-specific half-life overrides.')
        if path in ('edge_decay.py', 'scripts/edge_decay.py'):
            native, diff, remaining = done_row(('fade.blood', 'expiry.blood', 'reader.blood'), ('tests/parity/fade.py',),
                'Aggregate edge plan and five steepest numeric triples. No endpoint or relation disclosure, apply or restore. SQLite rounding can differ at ties.')
        if path in ('prediction_error.py', 'scripts/prediction_error.py'):
            native, diff, remaining = done_row(('prediction.blood', 'reader.blood', 'provider.blood'), ('tests/parity/prediction.py',),
                'Two strings and eligible --against judgement; scoped/revoked refused. ASCII slot patterns, no multi-candidate selection, version audit or correction action.')
        if path in ('two_pass.py', 'scripts/two_pass.py'):
            native, diff, remaining = done_row(('two_pass.blood', 'reader.blood', 'admission.blood'), ('tests/parity/two_pass.py',),
                'Two deterministic readers, outcomes and queued counts. No model, queue mutations or accepted fact writes.')
        if path in ('promotion.py', 'scripts/core_demote.py', 'scripts/core_promote.py'):
            native, diff, remaining = done_row(('core_plan.blood', 'expiry.blood', 'reader.blood'), ('tests/parity/core_plan.py',),
                'Aggregate promotion and 90-day demotion plans only. No IDs, conflict adjudication, record changes or injection.')
        if path in ('core_diff.py', 'scripts/core_diff.py'):
            native, diff, remaining = done_row(('core_plan.blood', 'reader.blood'), ('tests/parity/core_plan.py',),
                'Ordered snapshot history sizes and member counts. No line, hash or ID disclosure, snapshot recording or diff renderer.')
        if path in ('core_block.py',):
            native, diff, remaining = done_row(('core_plan.blood', 'reader.blood'), ('tests/parity/core_plan.py',),
                'Dedupe caller-supplied technical block lines against supplied recall IDs. No automatic block construction or injection.')
        if path in ('scripts/confirmation_report.py',):
            native, diff, remaining = done_row(('corroboration.blood', 'reader.blood', 'provider.blood'), ('tests/parity/corroboration.py',),
                'Self-excluding full cohorts up to 400 approved active technical rows. No random sample, access writes or mixed eligibility.')
        if path in ('compaction.py', 'scripts/compaction.py'):
            native, diff, remaining = done_row(('compaction.blood', 'reader.blood'), ('tests/parity/compaction.py',),
                'Read-only FK count/size estimates with and without history. No deletion, vacuum, file size, or arbitrary identifiers.')
        if path in ('scripts/abstention_features.py', 'scripts/abstention_metacog.py'):
            native, diff, remaining = done_row(('eval_metrics.blood', 'reader.blood'), ('tests/parity/eval_metrics.py',),
                'Rank AUC including ties. No end-to-end metacognitive feature extraction or label collection.')
        if path in ('scripts/compare_retrieval_reports.py',):
            native, diff, remaining = done_row(('eval_metrics.blood', 'reader.blood'), ('tests/parity/eval_metrics.py',),
                'Synthetic report quality, latency and preload checks only. No private history or activation.')
        if path in ('scripts/evaluate_preload.py',):
            native, diff, remaining = done_row(('eval_metrics.blood', 'reader.blood'), ('tests/parity/eval_metrics.py',),
                'Consumed selection parity and actual comparison count. No predictor, worker, CPU measurement or real-history replay.')
        if path in ('scripts/calibrate_abstention.py',):
            native, diff, remaining = done_row(('evaluation.blood', 'main.blood', 'surface.blood'), ('tests/parity/silence.py',),
                'Nine suppression thresholds on fixed approved labelled cohort. Graph depth one, default budget; single target, no per-query export or live calibration.')
        if path in ('preference_strength.py', 'scripts/preference_strength.py'):
            native, diff, remaining = done_row(('preference.blood', 'reader.blood'), ('tests/parity/preference.py',),
                'Technical preference signal order, descriptions and aggregate counts. No recording, provider effect or hard-rule text export.')
        if path in ('regret.py',):
            native, diff, remaining = done_row(('preference.blood', 'reader.blood'), ('tests/parity/preference.py',),
                'Default 180-day revival counts and on/off multipliers. No window override or policy changes.')
        if path in ('attribution.py',):
            native, diff, remaining = done_row(('citations.blood', 'reader.blood'), ('tests/parity/citations.py',),
                'Reference prefix extraction, receipt parsing and stripping on supplied technical text. No influence scoring, feedback mutation or receipt injection.')
        if path in ('citations.py', 'scripts/citations.py'):
            native, diff, remaining = done_row(('citations.blood', 'reader.blood', 'provider.blood'), ('tests/parity/citations.py',),
                'Eligible candidate IDs, phrase/marker methods and explanation. No stored phrase output, persistence, arbitrary scope, or citation history.')
        if path in ('derived_facts.py', 'scripts/derived_facts.py', 'summaries.py', 'scripts/summaries.py'):
            native, diff, remaining = done_row(('derivations.blood', 'reader.blood'), ('tests/parity/derivations.py',),
                'Aggregate dirty reasons and summary counts only. No create, revalidation, replacement or retraction.')
        if path in ('derived_metadata.py', 'scripts/derived_metadata.py'):
            native, diff, remaining = done_row(('derivations.blood', 'reader.blood'), ('tests/parity/derivations.py',),
                'Field-change projection and counts. No rebuild, fingerprint export or arbitrary Python type coercion.')
        if path in ('summary_regen.py',):
            native, diff, remaining = done_row(('derivations.blood', 'reader.blood'), ('tests/parity/derivations.py',),
                'Aggregate excerpt drift for proposed candidates; ASCII whitespace, intact schema, no proposal mutation.')
        if path_subsystem[path] == 'rust-service' and path.endswith('.rs'):
            service = ('service.blood', 'main.blood', 'package.blood')
            paired = ('tests/parity/service.py',)
            if '/cortex-http/' in path:
                native, diff, remaining = done_row(
                    service + ('service_http.blood', 'service_auth.blood', 'service_io.c', 'auth_io.c',
                               'loopback.c', 'pulse.blood', 'viewer.blood'),
                    paired + ('tests/parity/rust_http.py',),
                    'Loopback only, serial connections, explicit upstream, private standard auth files, '
                    'fresh asset/auth reads instead of caching. No remote deployment or concurrency parity.')
            elif '/cortex-view/' in path or path.endswith('/view.rs'):
                native, diff, remaining = done_row(
                    service + ('terminal_view.blood', 'pulse.blood', 'loopback.c'),
                    paired + ('tests/parity/terminal_view.py',),
                    'Pipe polling, one-shot TTY color and interrupt checks. No continuous TTY stress, '
                    'full timestamp grammar or arbitrary stored labels.')
            else:
                native, diff, remaining = done_row(
                    service + ('headless.blood', 'lexical.blood', 'surface.blood', 'pulse.blood'),
                    paired + ('tests/parity/headless.py', 'tests/parity/lexical.py'),
                    'Explicit service dispatch with private local files. Native gated writes replace writer '
                    'subprocesses. No Rust library ABI, all malformed input diagnostics or writer failure parity.')
        if path.startswith('rust/') and path.endswith('/Cargo.toml'):
            native, diff, remaining = done_row(('package.blood','main.blood','terminal_view.blood','viewer.blood','headless.blood'),
                ('tests/parity/rust_package.py','tests/parity/rust_http.py','tests/parity/terminal_view.py'),
                'Offline workspace: locked build, declared local edges and four executable targets compared with one native entry point. Not Cargo or Rust library ABI compatibility, distribution or installation.')
        if path in ('scripts/cortex-serve.service.in', 'scripts/cortex-auto-judge.service.in', 'scripts/cortex-dashboard.service.in', 'scripts/cortex-sleep.service.in', 'scripts/cortex-vault-index.service.in', 'scripts/install_auto_judge_timer.sh', 'scripts/install_cortex_serve.sh', 'scripts/install_dashboard_service.sh', 'scripts/install_sleep_timer.sh', 'scripts/install_vault_timer.sh'):
            native, diff, remaining = done_row(('unit_audit.blood', 'main.blood'), ('tests/parity/unit_audit.py',),
                'Inert rendered unit digest and directive audit against pinned substitution steps, explicit synthetic paths. No installer execution, environment generation, activation or native scheduled service.')
        if path in ('scripts/cortex-sleep.timer', 'scripts/cortex-auto-judge.timer', 'scripts/cortex-vault-index.timer'):
            native, diff, remaining = done_row(('unit_audit.blood', 'main.blood'), ('tests/parity/unit_audit.py',),
                'Exact template digest, timer directives, target and changed persistence rejection only. No schedule or unit created.')
        if path in ('forget_entity.py', 'scripts/forget_entity.py', 'forget_preview.py', 'scripts/forget_preview.py', 'forget_range.py', 'scripts/forget_range.py'):
            native, diff, remaining = done_row(('forget_impact.blood', 'expiry.blood', 'provider.blood', 'reader.blood'), ('tests/parity/forget_impact.py',),
                'Aggregate eligible range and literal entity impacts and 30-minute preview history only. No connected-only expansion, query replay, envelope writing, ID disclosure, mutation or deletion.')
        if path in ('edge_quarantine.py', 'scripts/edge_quarantine.py'):
            native, diff, remaining = done_row(('edge_gate.blood', 'reader.blood', 'surface.blood', 'ranking.blood'), ('tests/parity/edge_gate.py',),
                'Aggregate epoch report and current approved contradiction penalty across adoption/witness/release changes. No adoption or release writes, no widening supersession, no general graph veto.')
        if path in ('tool_links.py', 'scripts/tool_links.py'):
            native, diff, remaining = done_row(('tool_evidence.blood', 'reader.blood'), ('tests/parity/tool_evidence.py',),
                'Script and link aggregates including duplicate success credit. Separate unique-call summary. No writes or identifiers.')
        if path in ('tool_preference.py',):
            native, diff, remaining = done_row(('tool_evidence.blood', 'reader.blood'), ('tests/parity/tool_evidence.py',),
                'Default three-success preference verdicts, tie and failure. No activation, history export or guidance.')
        if path in ('argument_memory.py',):
            native, diff, remaining = done_row(('tool_evidence.blood', 'reader.blood'), ('tests/parity/tool_evidence.py',),
                'Known-good, known-bad and mixed argv counts only. No argument output, replay, capture or notes.')
        if path in ('tooling.py',):
            native, diff, remaining = done_row(('tool_evidence.blood', 'reader.blood'), ('tests/parity/tool_evidence.py',),
                'Supplied outcome failure flag and category, no automatic execution capture, workflow extraction or attribution.')
        if path in ('episode_facts.py',):
            native, diff, remaining = done_row(('episode_support.blood', 'reader.blood'), ('tests/parity/relationship_support.py',),
                'Aggregate repeated-statement evidence and refusal reasons. No episode export, contradiction action or promotion.')
        if path in ('assoc_feedback.py', 'scripts/assoc_feedback.py', 'relationship_edges.py', 'scripts/relationship_edges.py'):
            native, diff, remaining = done_row(('relationship_support.blood', 'reader.blood', 'provider.blood'), ('tests/parity/relationship_support.py',),
                'Typed relation proposals for eligible names only, aggregate links/feedback and polarity. No aliases, assertions, veto enforcement or feedback writes.')
        if path in ('self_correction.py', 'scripts/self_correction.py', 'correction_memory.py', 'outcome_lessons.py', 'scripts/outcome_lessons.py', 'undo_learned.py', 'scripts/undo_learned.py', 'contradiction_cluster.py', 'scripts/contradiction_cluster.py'):
            native, diff, remaining = done_row(('learning_reports.blood', 'reader.blood'), ('tests/parity/learning_reports.py',),
                'Aggregate coverage, history windows, lesson thresholds and dispute components only. No statement, module, topic, automatic interception, persistence, resolution or undo.')
        if path in ('shadow_rank.py', 'scripts/shadow_rank.py', 'counterfactuals.py', 'scripts/counterfactuals.py'):
            native, diff, remaining = done_row(('shadow_reports.blood', 'reader.blood'), ('tests/parity/shadow_reports.py',),
                'Five policies and nearest-three aggregate replay, 200-trace default only. No ID examples, link writes or policy activation. SQLite rounding at half ties unverified.')
        if path in ('benchmarking.py', 'scripts/benchmark_recall.py', 'scripts/benchmark_cache.py'):
            native, diff, remaining = done_row(('benchmark_reports.blood', 'reader.blood'), ('tests/parity/benchmark_reports.py',),
                'Supplied numeric vectors only: largest-scale score, recommendation states, p50/p95 and warm reduction. No workload orchestration; decimal half ties and prose not covered.')
        if path in ('ab_policy.py', 'research.py'):
            native, diff, remaining = done_row(('experiment_preview.blood', 'reader.blood'), ('tests/parity/experiment_preview.py',),
                'ASCII session splitter, coverage and balanced task assignment previews; no activation, model, assignment writes, outcomes or summary mutation.')
        if path in ('confidence_phrasing.py', 'voice_summary.py', 'watch_surface.py', 'staleness_prompts.py'):
            native, diff, remaining = done_row(('confidence_summary.blood', 'reader.blood'), ('tests/parity/confidence_summary.py',),
                'Aggregate phrase and spoken thresholds, whole-second age and pressure, latest-write freshness. No prompt selection or recording, watch text, speech or delivery.')
        if path in ('extraction_regression.py', 'scripts/extraction_regression.py'):
            native, diff, remaining = done_row(('extraction_check.blood', 'main.blood'), ('tests/parity/extraction_check.py',),
                'Explicit normalized user/assistant turns and contains/kind/forbid checks; numeric counts and 0/1 exits. No default fixture discovery, model calls, saved baselines or raw failure bodies.')
        if path in ('contradiction.py', 'interference_pruning.py'):
            native, diff, remaining = done_row(('claim_pair.blood', 'reader.blood', 'extraction_check.blood'), ('tests/parity/claim_pair.py',),
                'Two supplied ASCII claims only, conflict class and numeric near band. No core write, automatic grouping, survivor or merge authorization.')
        if path in ('quotes.py', 'scripts/quotes.py', 'jev_live.py'):
            native, diff, remaining = done_row(('evidence_counts.blood', 'reader.blood'), ('tests/parity/evidence_counts.py',),
                'Counter arithmetic on supplied metadata with fixed labels; no log access, judgment, streaming or enrichment. Numeric quote coverage and supplied overlaps only; no quote retrieval or adoption.')
        if path in ('core_voice.py',):
            native, diff, remaining = done_row(('directive_preview.blood', 'reader.blood'), ('tests/parity/directive_preview.py',),
                'Supplied ASCII clauses only, no path or section scaffolding, stored-row rewrite, injection or activation.')
        if path in ('scripts/_probe_eval.py', 'scripts/task_class_eval.py', 'scripts/validity_probe.py', 'scripts/cost_per_turn.py'):
            native, diff, remaining = done_row(('evaluation_counts.blood', 'cognition.blood', 'reader.blood'), ('tests/parity/evaluation_counts.py',),
                'Synthetic task-label set, signed CPU arithmetic, counter separation and all-time cost only. Not legacy classifier, private probes, time windows, vault or full validity reports.')
        if path in ('phone.html', 'phone_surface.py'):
            native, diff, remaining = done_row(('viewer.blood','viewer_mobile.blood','viewer_phone_assets.blood'), ('tests/parity/viewer.py',),
                'Authenticated list, search, timeline, detail and sheet. Only eligible technical rows in latest 1000, bare Recent omits confidence. No device testing.')
        if path in ('voice_summary.py','watch_surface.py'):
            native, diff, remaining = done_row(('viewer_glance.blood','viewer_mobile.blood','confidence_summary.blood'), ('tests/parity/viewer.py','tests/parity/confidence_summary.py'),
                'Filtered glance, bounded spoken text, confidence and age. No prompt recording, synthesized audio, hardware or delivery. Token cleanup and prompt wording differ.')
        if path == 'audit_view.py':
            native, diff, remaining = done_row(native+('viewer_evidence.blood',),diff+('tests/parity/viewer_sessions.py',),
                'Operator reports and 20-turn why-memory counts. No complete turn replay or scoring narrative.')
        if path in ('accessibility.py', 'scripts/explain_recall.py', 'telegram_controls.py'):
            native, diff, remaining = done_row(('viewer_metric.blood', 'reader.blood'), ('tests/parity/viewer_metric.py',),
                'Hex WCAG threshold and numeric factors, aggregate prefix collision audit only. No full accessibility audit, keyed explanations, Telegram callbacks or action dispatch.')
        if path in ('weekly_digest.py', 'audit_digest.py'):
            native, diff, remaining = done_row(('digest_counts.blood', 'reader.blood'), ('tests/parity/digest_counts.py',),
                'Seven-day UTC audit totals and five weekly counts only; no topic or entity detail, delivery, prose or custom spans.')
        if path in ('scripts/check_repository.py', 'scripts/model_swap_drill.py'):
            native, diff, remaining = done_row(('release_checks.blood', 'reader.blood'), ('tests/parity/release_checks.py',),
                'Explicit text and relative-path boolean previews, case-insensitive conservative patterns. Three numeric metric differences only. No repository walk, XML validation, model swap or deployment.')
        if path in ('scripts/benchmark_mcp.py',):
            native, diff, remaining = done_row(('mcp.blood', 'surface.blood', 'provider.blood'), ('tests/parity/mcp_workload.py',),
                'Pinned lexical stdio script, fresh 32-row stores. Unreviewed external seeds withheld vs Python disclosure; 16/16 target content after explicit fixture approval. No semantic benchmark claim.')
        if path in ('scripts/benchmark.py', 'scripts/benchmark_compare.py'):
            native, diff, remaining = done_row(('main.blood', 'reader.blood', 'surface.blood'), ('tests/parity/script_rank.py',),
                'Real script workloads replayed on the same synthetic snapshot: 200 calls and 17 including warmup. Ordered IDs, not timing or report rendering. Operator edge-free only.')
        if path in ('lesson_demo.py', 'scripts/lesson_demo.py'):
            native, diff, remaining = done_row(('reader.blood', 'lesson_drift.blood'), ('tests/parity/lesson_drift.py',),
                'Aggregate drift, not causal proof. Latest 20, no edges or session, six requested results, budget below 2000; no stored blocks returned.')
        if path in ('scripts/install.sh', 'scripts/install_local.sh', 'scripts/smoke_install_upgrade.sh', 'scripts/uninstall_local.sh'):
            native, diff, remaining = done_row(('packaging/offline_lifecycle.sh', 'packaging/install_local.sh', 'packaging/deploy_check.sh'), ('tests/parity/isolated_package.py',),
                'Explicit detection signals and synthetic install/reinstall/removal data invariants only. Native retains code by reversible detach; Python smoke includes migration. No plugin installation on a real host, loader, timers or updates.')
        if path in ('scripts/deploy_plugin.py', 'scripts/install_git_hooks.sh'):
            native, diff, remaining = done_row(('packaging/source_audit.sh',), ('tests/parity/source_audit.py',),
                'Trusted disposable repo only. HEAD top-level module inventory counts and configured local pre-push marker; no staging, backup, live deployment, hook execution or native hook installation.')
        if path in ('scripts/verify_hermes_install.py', 'scripts/hermes_python.sh'):
            native, diff, remaining = done_row(('packaging/adapter_preflight.sh', 'main.blood'), ('tests/parity/adapter_preflight.py',),
                'Two fallback verifier failures and four supplied interpreter priorities. Synthetic flat configuration, plugin marker and preloader flag only. No actual Hermes loader, PM detection, hook, semantic or write test.')
        if path in ('scripts/benchmark_e2e.py', 'scripts/benchmark_aggregate.py', 'scripts/benchmark_social_card.py', 'scripts/benchmark_tool_calling.py'):
            native, diff, remaining = done_row(('main.blood', 'paired_reports.blood'), ('tests/parity/paired_reports.py',),
                'Recorded synthetic grade and prompt medians, complete pairing, per-seed and pooled deltas and bar metrics. No tool execution, private grading, model, transport, bootstrap interval or SVG output.')
        if path in ('scripts/benchmark_adaptive.py', 'scripts/ablate_adaptive.py'):
            native, diff, remaining = done_row(('ablation_counts.blood', 'reader.blood'), ('tests/parity/ablation_counts.py',),
                'Numeric summaries of observed synthetic preparation and baseline recall only. No native adaptive retraining, sleep apply or performance claim.')
        if path in ('scripts/ab_recall.py',):
            native, diff, remaining = done_row(('bootstrap.blood', 'main.blood', 'experiment_preview.blood', 'reader.blood'), ('tests/parity/ab_coverage.py',),
                'Seed-7 coverage intervals, three paired cases on an explicit edge-free snapshot and its entity-stripped copy. No live policies, mixed ranking drift or private frozen data.')
        if path in ('density.py',):
            native, diff, remaining = done_row(('ranking.blood', 'reader.blood'), ('tests/parity/preload_density.py',),
                'Edge-free rank-seeds budgets >=2000 use a 0.85 confidence head. Smaller inline and explicit depth-zero fixtures retain ordinary selection. No ratio override, adaptive preloader or alternate density sort.')
        if path in ('plugin_drift.py','scripts/plugin_drift.py'):
            native, diff, remaining = done_row(('plugin_drift.blood','notes_io.c','main.blood'), ('tests/parity/plugin_drift.py',),
                'Four module verdicts, text, limits and exits on explicit synthetic trees. No implicit discovery, deployment or symbol comparison.')
        if path in ('hermes_provider.py','plugin.yaml'):
            native, diff, remaining = done_row(native + ('provider.blood','builtin_event.blood','main.blood'), diff + ('tests/parity/builtin_event.py',),
                'Matched declared name, provider registration and standalone builtin add/replace on pending technical records. No hosted hooks, full API or automatic metadata handling.')
        if path == 'hermes_provider.py':
            native, diff, remaining = done_row(native + ('hermes_host.blood','hermes_receipts.blood','batch.blood'), diff + ('tests/parity/hermes_host.py',),
                'Synthetic host callbacks, one outstanding turn, strict current evidence, staged semantic capture and technical episodes. No live Hermes, fleet, full tool API or embedding fusion.')
        if path == 'serializers.py':
            native, diff, remaining = done_row(native + ('reports.blood',), diff + ('tests/parity/console.py',),
                'Trace and decision list/object fallback for invalid or wrong-shaped JSON. Not all nested values, score rounding or other serializers.')
        if path == 'cli.py':
            native, diff, remaining = done_row(native + ('mechanics.blood','shadow_prune.blood','cli_options.blood','ranking.blood','reader.blood','inbox.blood','inbox_links.blood','lifecycle.blood','consolidation.blood'), diff + ('tests/parity/lifecycle.py','tests/parity/proposal_cli.py','tests/parity/lookup_cli.py','tests/parity/arg_matrix.py','tests/parity/review_cli.py','tests/parity/history_rank.py','tests/parity/sleep_cycle.py','tests/parity/jev_recorded.py'),
                '194 malformed calls across 58 names, search, consolidation cutoffs and bounded Sleep queue decisions; not every flag, invocation or exit. Enabled empty pruning; recorded case uses injected engine and activity.')
        if path == 'vault.py':
            native, diff, remaining = done_row(native, diff + ('tests/parity/vault_flags.py',),
                'Paragraph limits, repeated headings and byte skip for flat private ASCII files. No recursive sweep or wikilink sync.')
        if path == 'retrieval.py':
            native, diff, remaining = done_row(native + ('sqlite_io.c',), diff + ('tests/parity/model_rank.py',),
                'Indexed BGE CLI top-one and MCP limits 1/6 on approved standalone technical rows, not arbitrary calibrated fusion.')
        if path in ('cli.py','cortex_records.py'):
            native, diff, remaining = done_row(native + ('surface.blood','writer.blood'),diff + ('tests/parity/cli_remember.py',),remaining)
        if path in ('__main__.py','scripts/mcp_smoke_test.py'):
            native, diff, remaining = done_row(('main.blood','mcp.blood','surface.blood'), ('tests/parity/bootstrap.py',),
                'Pinned module JSON/exits and unmodified smoke client on both servers; no live-home or Python package installation.')
        if path == '__init__.py':
            native, diff, remaining = done_row(('provider.blood','mcp.blood'), ('tests/parity/provider.py',),
                'Pinned registration and named native provider behavior only; no in-process Python object ABI or host hook install.')
        if path == 'rewrite.py':
            native, diff, remaining = done_row(('rewrite.blood','batch.blood'), ('tests/parity/session_rewrite.py',),
                'ASCII session rewrite, launch bound and membership filtered. Not automatic prefetch or Unicode token equivalence.')
        if path == 'constraints.py':
            native, diff, remaining = done_row(('batch.blood',),('tests/parity/batch.py',),
                'Existing approved constraint rendered against harness before_turn. Not detection, promotion or strength backfill.')
        if path == 'sleep.py':
            native, diff, remaining = done_row(('sleep_cycle.blood','retention.blood'),('tests/parity/sleep_cycle.py',),
                'Shadow, apply, replay caps, retention, witness counts, skipped reflection and undo. No remote reflection, active policy or dependency repair.')
        if path == 'negative_cues.py':
            native, diff, remaining = done_row(('negative_cues.blood','ranking.blood'),('tests/parity/negative_cues.py',),
                'ASCII phrase and term exclusions; Unicode boundaries and nested punctuation unverified.')
        if path == 'scripts/build_frozen_evalset.py':
            native, diff, remaining = done_row(('used_cohort.blood','frozen_replay.blood','main.blood'), ('tests/parity/frozen_replay.py',),
                'Native used-event selection and digest replay, checked against synthetic builder output. ASCII normalization and ordinal keys only, no private file persistence.')
        if path in ('scripts/evaluate_real_history.py', 'scripts/frozen_evalset.py'):
            native, diff, remaining = done_row(native + ('frozen_replay.blood','main.blood','surface.blood','attention.blood','attention_diversity.blood'),
                diff + ('tests/parity/frozen_replay.py',),
                'Multi-label JSONL, retirement, context and fixed aggregate comparisons with and without edges and recorded uses. Restricted adaptive plans, no group outputs or persistent baseline writes.')
        if path in ('label_independence.py', 'scripts/label_independence.py'):
            native, diff, remaining = done_row(('label_agreement.blood','usefulness.blood','main.blood'),
                ('tests/parity/label_agreement.py',),
                'Aggregate independent coverage and Jaccard for one or two named sets. No blind order, adversarial slice, filesystem discovery or per-case exports.')
        if path == 'scripts/ablate_adaptive.py':
            native, diff, remaining = done_row(native + ('frozen_replay.blood','usefulness.blood'),
                diff + ('tests/parity/frozen_replay.py','tests/parity/usefulness.py'),
                'Fixed, adaptive and two lexical ablations on a synthetic subset, plus repeated CLI and MCP sessions. No retraining, live outcome evidence or Sleep apply.')
        if path in ('scripts/benchmark.py','scripts/benchmark_compare.py'):
            native, diff, remaining = done_row(native, diff + ('tests/parity/evaluation_evidence.py','tests/parity/rank_bench.py'),
                remaining + ' Separate matched 48-document rank diagnostic measures process peak RSS, first response and warm tails, not full dashboard scales.')
        for evidence in (*native, *diff):
            if not (ROOT / evidence).is_file():
                fail(f"{path}: evidence path missing: {evidence}")
        for script in diff:
            if not script.startswith("tests/parity/") or not script.endswith(".py"):
                fail(f"{path}: differential test is not a tests/parity script: {script}")
        for field in (path, path_subsystem[path], symbols, ",".join(native),
                      ",".join(diff), remaining):
            if "\t" in field or "\n" in field or "\r" in field:
                fail(f"{path}: invalid TSV field")
        if not remaining:
            fail(f"{path}: empty remaining field")
        rows.append((path, path_subsystem[path], symbols,
                     ",".join(native), ",".join(diff), remaining))

    if len(rows) != EXPECTED_PRODUCTION or len({r[0] for r in rows}) != EXPECTED_PRODUCTION:
        fail("generated rows are not 427 distinct paths")
    if [r[0] for r in rows] != sorted(r[0] for r in rows):
        fail("generated rows are not sorted by path")
    return rows


def render(rows: list[tuple[str, ...]]) -> str:
    return "\n".join("\t".join(row) for row in rows) + "\n"


def check_existing(rows: list[tuple[str, ...]], expected_text: str) -> int:
    if not TSV_PATH.is_file():
        print(f"FAIL: {TSV_PATH.name} is missing; run with --write", file=sys.stderr)
        return 1
    actual_text = TSV_PATH.read_text()
    if actual_text == expected_text:
        print(f"OK: {len(rows)} sorted evidence-gap rows match {TSV_PATH.name}; "
              "hash and inventory coverage are not implementation evidence")
        return 0
    expected = {row[0]: "\t".join(row) for row in rows}
    actual_lines = actual_text.splitlines()
    actual = {}
    duplicates = []
    malformed = []
    for line in actual_lines:
        parts = line.split("\t")
        if len(parts) != 6:
            malformed.append(line[:80])
            continue
        if parts[0] in actual:
            duplicates.append(parts[0])
        actual[parts[0]] = line
    missing = sorted(set(expected) - set(actual))
    extra = sorted(set(actual) - set(expected))
    stale = sorted(p for p in set(expected) & set(actual) if expected[p] != actual[p])
    print("FAIL: file_audit.tsv mismatch", file=sys.stderr)
    print(f"  missing={len(missing)} extra={len(extra)} stale={len(stale)} "
          f"duplicates={len(duplicates)} malformed={len(malformed)}", file=sys.stderr)
    for label, items in (("missing", missing), ("extra", extra), ("stale", stale)):
        if items:
            print(f"  {label}: {items[:10]}", file=sys.stderr)
    if not actual_lines and rows:
        print("  current file is empty", file=sys.stderr)
    return 1


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--write", action="store_true", help="regenerate file_audit.tsv")
    args = parser.parse_args()
    base = Path(os.environ.get("CORTEX_SRC", DEFAULT_SOURCE))
    manifest, path_subsystem = load_manifest()
    rows = build_rows(base, manifest, path_subsystem)
    text = render(rows)
    if args.write:
        TSV_PATH.write_text(text)
        print(f"wrote {len(rows)} sorted rows to {TSV_PATH.name}")
        return 0
    return check_existing(rows, text)


if __name__ == "__main__":
    raise SystemExit(main())
