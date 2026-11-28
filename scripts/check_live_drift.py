#!/usr/bin/env python3
"""Report code that exists in the live plugin but not in the repo.

Why this exists: the live `dashboard.py` carries a whole subsystem of functions the repo has never
seen (the Jev admission/prune runners). Deploying the repo version - the obvious meaning of "ship the
UI" - silently deletes them, and nothing warns you. That is a landmine, not a bug: it detonates at the
moment you are least suspicious, on a deploy that looks like a copy step.

This compares the live plugin against the repository by *symbol*, not by file: a file can differ
legitimately (the repo may be newer in other ways), but a function that exists live and nowhere in the
repo is code that dies on the next install.

Exit 0 = no live-only code. Exit 1 = live carries code the repo lacks. Exit 2 = could not compare.
"""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
from pathlib import Path

# No absolute home paths: the release check rejects them in tracked files, and they break anyone
# running this from a different account. Override with CORTEX_LIVE_PLUGIN / CORTEX_REPO.
HOME = Path(os.environ.get("HOME", "~")).expanduser()
LIVE = Path(os.environ.get("CORTEX_LIVE_PLUGIN", HOME / ".hermes" / "plugins" / "cortex"))
REPO = Path(os.environ.get("CORTEX_REPO", HOME / "src" / "hermes-cortex-memory"))
# Modules whose live copy is the running code. Tests and caches are irrelevant to drift.
SKIP = {"__pycache__", "tests", "node_modules", "vendor"}


def symbols(path: Path) -> set[str]:
    """Top-level function and class names, plus class methods as Type.method."""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8", errors="replace"))
    except (SyntaxError, OSError):
        return set()
    found: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            found.add(node.name)
        elif isinstance(node, ast.ClassDef):
            found.add(node.name)
            for child in node.body:
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    found.add(f"{node.name}.{child.name}")
    return found


def repo_source(name: str) -> str:
    """Every .py file in the repo, concatenated, so a symbol that moved still counts as present."""
    try:
        result = subprocess.run(
            ["git", "-C", str(REPO), "grep", "-h", "-E", "-e", r".", "--", "*.py"],
            capture_output=True, text=True, timeout=120,
        )
        if result.returncode == 0:
            return result.stdout
    except (subprocess.SubprocessError, OSError):
        pass
    return ""


def main() -> int:
    if not LIVE.is_dir() or not REPO.is_dir():
        print(f"cannot compare: live={LIVE.is_dir()} repo={REPO.is_dir()}")
        return 2

    repo_text = repo_source("")
    if not repo_text:
        # Fall back to reading the working tree so the check still works without git.
        for path in sorted(REPO.rglob("*.py")):
            if any(part in SKIP for part in path.parts):
                continue
            try:
                repo_text += path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                continue

    repo_names = set(re.findall(r"^\s*(?:async\s+)?def\s+([A-Za-z_]\w*)", repo_text, re.M))
    repo_names |= set(re.findall(r"^\s*class\s+([A-Za-z_]\w*)", repo_text, re.M))

    drifted: dict[str, list[str]] = {}
    for path in sorted(LIVE.rglob("*.py")):
        if any(part in SKIP for part in path.parts):
            continue
        live_only = {s for s in symbols(path) if s.split(".")[-1] not in repo_names}
        if live_only:
            drifted[str(path.relative_to(LIVE))] = sorted(live_only)

    if not drifted:
        print("no drift: every live symbol exists in the repo")
        return 0

    total = sum(len(v) for v in drifted.values())
    print(f"DRIFT: {total} live symbol(s) the repo does not have, in {len(drifted)} file(s).")
    print("A deploy of the repo version deletes these. Port them into the repo first.\n")
    for name, items in drifted.items():
        print(f"  {name}")
        for item in items:
            print(f"      {item}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
