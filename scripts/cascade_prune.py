#!/usr/bin/env python3
"""Preview, apply, or verify a cascade prune from the command line.

Always point ``--db`` at a copy of the live database; the tool refuses to run
against ``/root/.hermes/cortex/cortex.db`` or a ``.hermes`` path unless
``--i-know-this-is-live`` is also supplied.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_package() -> None:
    spec = importlib.util.spec_from_file_location(
        "cortex", ROOT / "__init__.py", submodule_search_locations=[str(ROOT)]
    )
    if spec is None or spec.loader is None:
        raise RuntimeError("could not load the cortex package")
    module = importlib.util.module_from_spec(spec)
    sys.modules["cortex"] = module
    spec.loader.exec_module(module)


_load_package()

from cortex.cascade_prune import apply as apply_prune  # noqa: E402
from cortex.cascade_prune import preview as preview_prune  # noqa: E402
from cortex.cascade_prune import verify as verify_prune  # noqa: E402
from cortex.store import CortexStore  # noqa: E402


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Cascade prune (preview is the default)")
    parser.add_argument("command", choices=("preview", "apply", "verify"))
    parser.add_argument("--db", required=True)
    parser.add_argument("memory_id", nargs="?")
    parser.add_argument("--run-id")
    parser.add_argument("--approved", nargs="*", default=None)
    parser.add_argument("--actor", default="cascade-prune-cli")
    parser.add_argument("--limit", type=int, default=0)
    parser.add_argument("--allow-live", action="store_true", help="permit a path under .hermes")
    args = parser.parse_args(argv)

    db_path = Path(args.db).expanduser().resolve()
    if ".hermes" in db_path.parts and not args.allow_live:
        parser.error("refusing a live .hermes database; develop against a copy")

    store = CortexStore(db_path)
    try:
        if args.command == "preview":
            if not args.memory_id:
                parser.error("preview requires a memory id")
            result = preview_prune(store, args.memory_id, limit=args.limit)
        elif args.command == "apply":
            if not args.memory_id:
                parser.error("apply requires a memory id")
            result = apply_prune(
                store,
                args.memory_id,
                approved=args.approved,
                actor=args.actor,
                run_id=args.run_id,
            )
        else:
            if not args.run_id:
                parser.error("verify requires --run-id")
            result = verify_prune(store, args.run_id)
    finally:
        store.close()
    json.dump(result, sys.stdout, indent=2, ensure_ascii=True, sort_keys=True)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
