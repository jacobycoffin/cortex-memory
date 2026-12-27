#!/usr/bin/env python3
"""Verify docs/parity/manifest.json against the pinned Cortex commit.

Usage:
    python3 docs/parity/verify_coverage.py [../cortex-reference]

Independently discovers the production source set at the manifest's pinned
commit, then checks that the manifest maps every production file exactly once,
that file metadata matches the pinned git blobs, and that parity metadata is
complete. Exit 0 only when every check passes.
"""
from __future__ import annotations

import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_SOURCE = "../cortex-reference"
WEB_ASSETS = {"dashboard.css", "dashboard.html", "dashboard.js", "phone.html", "pulse.html"}
ROLES = {"core-module", "operator-script", "install-script", "service-config", "web-asset", "rust-source", "build-manifest"}
STATUSES = {"absent", "minimal", "partial", "parity"}


def git(base: Path, *args: str, input_bytes: bytes | None = None) -> bytes:
    return subprocess.run(
        ["git", "-C", str(base), *args],
        input=input_bytes,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        check=True,
    ).stdout


def discover_production(base: Path, commit: str) -> list[str]:
    """Independent restatement of the manifest scope rules."""
    tracked = git(base, "ls-tree", "-r", "--name-only", commit).decode().splitlines()
    out = []
    for path in tracked:
        name = Path(path).name
        if path.endswith(".py") and "/" not in path:
            out.append(path)
        elif path == "plugin.yaml" or path in WEB_ASSETS:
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


def fail(errors: list[str], message: str) -> None:
    errors.append(message)


def main() -> int:
    base = Path(sys.argv[1] if len(sys.argv) > 1 else DEFAULT_SOURCE)
    manifest_path = HERE / "manifest.json"
    errors: list[str] = []
    try:
        manifest = json.loads(manifest_path.read_text())
    except Exception as exc:  # noqa: BLE001
        print(f"FAIL: cannot read manifest: {exc}")
        return 1

    commit = manifest["source"]["commit"]
    try:
        actual = git(base, "rev-parse", "HEAD").decode().strip()
    except subprocess.CalledProcessError:
        print(f"FAIL: {base} is not a git checkout")
        return 1
    if actual != commit:
        fail(errors, f"source commit mismatch: manifest {commit} vs checkout {actual}")

    production = discover_production(base, commit)
    declared = [f["path"] for s in manifest["subsystems"] for f in s["files"]]
    declared_counts = Counter(declared)

    # 1. Exact one-to-one coverage of the production set.
    missing = sorted(set(production) - set(declared))
    extra = sorted(set(declared) - set(production))
    duplicates = sorted(p for p, n in declared_counts.items() if n > 1)
    if missing:
        fail(errors, f"{len(missing)} production files missing from manifest: {missing[:10]}")
    if extra:
        fail(errors, f"{len(extra)} manifest files not in production set: {extra[:10]}")
    if duplicates:
        fail(errors, f"{len(duplicates)} duplicate file entries: {duplicates[:10]}")

    # 2. Declared totals must agree with discovered reality.
    if manifest["totals"]["production_files"] != len(production):
        fail(errors, f"total production_files {manifest['totals']['production_files']} != {len(production)}")
    if manifest["totals"]["subsystems"] != len(manifest["subsystems"]):
        fail(errors, "subsystem count mismatch")
    if manifest["totals"]["by_subsystem"] != {s["id"]: s["file_count"] for s in manifest["subsystems"]}:
        fail(errors, "by_subsystem totals do not match subsystem file lists")
    for s in manifest["subsystems"]:
        if s["file_count"] != len(s["files"]):
            fail(errors, f"{s['id']}: file_count {s['file_count']} != len(files) {len(s['files'])}")

    # 3. Subsystem/parity metadata integrity.
    ids = [s["id"] for s in manifest["subsystems"]]
    if len(ids) != len(set(ids)):
        fail(errors, "duplicate subsystem ids")
    roles = Counter(f["role"] for s in manifest["subsystems"] for f in s["files"])
    unknown_roles = sorted(set(roles) - ROLES)
    if unknown_roles:
        fail(errors, f"unknown roles: {unknown_roles}")
    if manifest["totals"]["by_role"] != dict(roles):
        fail(errors, "by_role totals do not match file roles")

    test_ids: list[str] = []
    for s in manifest["subsystems"]:
        for key in ("title", "purpose", "parity"):
            if not s.get(key):
                fail(errors, f"{s['id']}: missing {key}")
        p = s["parity"]
        if p.get("status") not in STATUSES:
            fail(errors, f"{s['id']}: invalid parity status {p.get('status')!r}")
        if p.get("status") != "parity" and not p.get("gaps"):
            fail(errors, f"{s['id']}: non-parity status without documented gaps")
        if p.get("status") == "parity" and p.get("gaps"):
            fail(errors, f"{s['id']}: parity claimed while gaps are listed")
        if not p.get("tests"):
            fail(errors, f"{s['id']}: no parity tests")
        for t in p.get("tests", []):
            if not t.get("id") or not t.get("title") or not t.get("asserts"):
                fail(errors, f"{s['id']}: malformed test entry {t}")
            test_ids.append(t["id"])
            if not all(isinstance(a, str) and a for a in t["asserts"]):
                fail(errors, f"{s['id']}: test {t['id']} has empty assertion")
    dup_tests = [t for t, n in Counter(test_ids).items() if n > 1]
    if dup_tests:
        fail(errors, f"duplicate parity test ids: {dup_tests}")

    # 4. Byte fidelity against the pinned git blobs.
    tree = git(base, "ls-tree", "-r", "-z", commit).decode("utf-8")
    path_to_oid = {}
    for entry in tree.split("\0"):
        if entry:
            meta, path = entry.split("\t", 1)
            path_to_oid[path] = meta.split()[2]
    blob = git(base, "cat-file", "--batch", input_bytes="".join(path_to_oid[p] + "\n" for p in declared).encode())
    pos = 0
    oid_to_blob = {}
    for _ in declared:
        nl = blob.index(b"\n", pos)
        parts = blob[pos:nl].decode().split()
        size = int(parts[2])
        start = nl + 1
        oid_to_blob[parts[0]] = blob[start : start + size]
        pos = start + size + 1
    for s in manifest["subsystems"]:
        for f in s["files"]:
            data = oid_to_blob[path_to_oid[f["path"]]]
            if len(data) != f["bytes"]:
                fail(errors, f"{f['path']}: bytes mismatch ({f['bytes']} != {len(data)})")
            if hashlib.sha256(data).hexdigest() != f["sha256"]:
                fail(errors, f"{f['path']}: sha256 mismatch")
            lines = data.count(b"\n") + (0 if data.endswith(b"\n") or not data else 1)
            if lines != f["lines"]:
                fail(errors, f"{f['path']}: lines mismatch ({f['lines']} != {lines})")

    review = manifest.get('verification', {})
    rows = review.get('gates', {})
    if len(rows) != 51 or set(rows) != set(test_ids):
        fail(errors, 'expected one reviewed result per gate')
    if dict(Counter(row.get('status') for row in rows.values())) != review.get('counts'):
        fail(errors, 'review totals mismatch')
    for key, row in rows.items():
        if (row.get('status') not in ('pass', 'blocked') or not row.get('evidence')
                or not row.get('scripts') or not all((HERE.parents[1]/x).is_file() for x in row['scripts'])):
            fail(errors, f'{key}: incomplete evidence or missing script')

    # 5. Exclusions must partition the non-production tracked files.
    prod = set(production)
    excluded_sum = sum(e["count"] for e in manifest["scope"]["excluded"])
    if excluded_sum + len(prod) != manifest["totals"]["tracked_files_at_commit"]:
        fail(
            errors,
            "excluded counts overlap or do not sum: "
            f"{excluded_sum} excluded + {len(prod)} production != {manifest['totals']['tracked_files_at_commit']} tracked",
        )

    if errors:
        print(f"FAIL: {len(errors)} coverage error(s)")
        for e in errors:
            print(f"  - {e}")
        return 1

    print(
        f"PASS: {len(production)} production files across {len(ids)} subsystems at {commit[:9]}; "
        f"{len(test_ids)} parity tests; {excluded_sum} tracked non-production files explicitly excluded"
    )
    for s in manifest["subsystems"]:
        print(f"  {s['id']:<18} {s['file_count']:>3} files  baseline={s['parity']['status']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
