"""Standalone real-Cortex benchmark arm (synthetic, lexical-only).

Method
------
``run(folder, documents, queries)`` opens a fresh SQLite store via the real
``CortexStore`` loaded from the read-only checkout named by ``CORTEX_SRC``. It
writes every supplied document with ``CortexStore.add_memory``, timing the
whole write loop. It then builds the public ``MemoryRetriever`` and calls
``search`` once per query, timing each call. Query results are the top ten
memory IDs mapped back to the exact input document strings.

Configuration
-------------
* Loads Cortex through ``importlib`` from ``CORTEX_SRC`` (expected to point at
  the Cortex package root); no live profile, configuration, or discovery path.
* Explicitly disables embeddings: ``CORTEX_MODEL_DIR`` and ``CORTEX_PYDEPS``
  point at nonexistent paths under the disposable folder, ``CORTEX_LIVE_DISCOVERY``
  is ``0``, and ``MemoryRetriever`` is constructed with ``semantic_weight=0.0``
  so semantic candidate injection is inert.
* Retrieval is lexical-only: ``graph_depth=0`` disables graph expansion (the
  store has no edges anyway) and the large ``token_budget`` with density
  redistribution disabled keeps up to ten lexical hits. No network is used.
"""

from __future__ import annotations

import importlib
import importlib.util
import os
import sys
import time
from pathlib import Path
from typing import Any


_PACKAGE = "_cortex_bench_src"


def _cortex_modules() -> tuple[Any, Any]:
    raw = os.environ.get("CORTEX_SRC", "").strip()
    if not raw:
        raise RuntimeError("CORTEX_SRC must point at the Cortex package checkout")
    src = Path(raw).expanduser().resolve()
    if not (src / "__init__.py").is_file():
        raise RuntimeError(f"CORTEX_SRC is not a Cortex package root: {src}")

    if _PACKAGE not in sys.modules:
        spec = importlib.util.spec_from_file_location(
            _PACKAGE,
            src / "__init__.py",
            submodule_search_locations=[str(src)],
        )
        if spec is None or spec.loader is None:
            raise ImportError(f"cannot load Cortex package from {src}")
        module = importlib.util.module_from_spec(spec)
        sys.modules[_PACKAGE] = module
        spec.loader.exec_module(module)

    store_module = importlib.import_module(f"{_PACKAGE}.store")
    retrieval_module = importlib.import_module(f"{_PACKAGE}.retrieval")
    return store_module.CortexStore, retrieval_module.MemoryRetriever


def run(folder: Path, documents: list[str], queries: list[str]) -> dict[str, Any]:
    """Write documents to a new Cortex store and time lexical top-10 queries."""

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)

    # Explicitly prevent optional embedding/model or sidecar discovery.
    os.environ["CORTEX_LIVE_DISCOVERY"] = "0"
    os.environ["CORTEX_SEMANTIC_WEIGHT"] = "0"
    os.environ["CORTEX_MODEL_DIR"] = str(folder / "_embeddings_disabled")
    os.environ["CORTEX_PYDEPS"] = str(folder / "_embeddings_disabled_pydeps")

    CortexStore, MemoryRetriever = _cortex_modules()
    store = CortexStore(folder / "cortex.db")
    try:
        document_by_id: dict[str, str] = {}
        write_start = time.perf_counter()
        for document in documents:
            text = str(document)
            memory_id, _created = store.add_memory(
                text,
                source_type="benchmark",
                source_category="TOOL_VERIFIED",
                storage_policy="explicit",
            )
            assert _created and str(memory_id) not in document_by_id
            document_by_id[str(memory_id)] = text
        write_ms = (time.perf_counter() - write_start) * 1000.0

        retriever = MemoryRetriever(
            store,
            semantic_weight=0.0,
            semantic_pool=1,
            semantic_model_id=None,
            semantic_floor=0.0,
        )
        # Keep the full lexical top-10 ordering instead of preload density
        # redistribution at large token budgets.
        retriever.density_budget_enabled = False

        results: list[list[str]] = []
        query_ms: list[float] = []
        for query in queries:
            start = time.perf_counter()
            hits = retriever.search(
                str(query),
                limit=10,
                token_budget=1_000_000,
                graph_depth=0,
            )
            query_ms.append((time.perf_counter() - start) * 1000.0)
            results.append(
                [
                    document_by_id.get(
                        str(hit.memory["id"]), str(hit.memory.get("content", ""))
                    )
                    for hit in hits[:10]
                ]
            )

        return {"results": results, "write_ms": write_ms, "query_ms": query_ms}
    finally:
        store.close()
