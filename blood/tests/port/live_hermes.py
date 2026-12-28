"""Run with Hermes's Python and its source on PYTHONPATH. Never uses a live profile."""
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def check(home):
    os.environ.clear()
    os.environ.update(HOME=str(home), HERMES_HOME=str(home), PATH=os.defpath)
    os.chdir(home)
    binary = ROOT / "cortex-bin"
    db = home / "test.db"

    def native(*args):
        subprocess.run([binary, *args], check=True, timeout=10, stdout=subprocess.DEVNULL,
                       env=dict(HOME=str(home), PATH="", CORTEX_BLOOD_WRITES="yes"))

    native("--init-db", db)
    subprocess.run(["bash", ROOT.parent / "scripts/install.sh", "--blood", "install",
                    "--home", home, "--binary", binary, "--db", db, "--auto-capture"],
                   check=True, timeout=15, stdout=subprocess.DEVNULL)
    (home / "config.yaml").write_text("memory:\n  provider: cortex\nplugins:\n  enabled: [cortex]\n")
    from plugins.memory import load_memory_provider
    from agent.memory_manager import MemoryManager
    from agent.memory_provider import MemoryProvider
    from tools.memory_tool import load_on_disk_store, memory_tool

    provider = load_memory_provider("cortex")
    assert isinstance(provider, MemoryProvider) and type(provider).__name__ == "BloodProvider"
    manager = MemoryManager()
    manager.add_provider(provider)
    conn = sqlite3.connect(db)
    try:
        manager.initialize_all("first")
        assert "fallible" in manager.build_system_prompt()
        fact = "The observatory project uses a golden sextant."
        manager.prefetch_all(fact, session_id="first")
        manager.sync_all(fact, "ok", session_id="first")
        assert manager.flush_pending(timeout=10)
        proposal, = conn.execute("SELECT proposal_id FROM memory_creation_proposals WHERE status='pending'").fetchone()
        manager.on_session_switch("second")
        query = "golden sextant"
        assert fact not in manager.prefetch_all(query, session_id="second")
        assert provider.is_available()
        manager.sync_all(query, "ok", session_id="second")
        assert manager.flush_pending(timeout=10)
        native("--write-db", db, "review", proposal, "remember")
        manager.queue_prefetch_all(query, session_id="second")
        assert manager.flush_pending(timeout=10)
        assert provider._future.result(timeout=5)
        assert fact in manager.prefetch_all(query, session_id="second")
        assert manager.has_tool("cortex_memory")
        before = conn.execute("SELECT count(*) FROM usage_records").fetchone()
        lookup = {"action": "search", "query": query}
        result = manager.handle_tool_call("cortex_memory", lookup, session_id="second")
        assert fact in json.loads(result)["evidence"]
        assert conn.execute("SELECT count(*) FROM usage_records").fetchone() == before
        assert "error" in json.loads(provider.handle_tool_call("cortex_memory", lookup, session_id="alien"))
        manager.sync_all(query, fact, session_id="second")
        assert manager.flush_pending(timeout=10)
        assert conn.execute("SELECT count(*) FROM usage_records WHERE used=1").fetchone() == (1,)
        native("--write-db", db, "review", proposal, "undo")
        manager.on_session_switch("third")
        assert fact not in manager.prefetch_all(query, session_id="third")
        assert provider.is_available()
        manager.sync_all(query, "ok", session_id="third")
        assert manager.flush_pending(timeout=10)

        # Hermes owns the built-in tool. Only its committed writes may be
        # mirrored to Blood, where they still require independent approval.
        explicit = "The pavilion contains a brass astrolabe."
        args = dict(action="add", target="memory", content=explicit)
        count = "SELECT count(*) FROM memory_creation_proposals WHERE source_type='builtin_memory'"
        for result in ({"success": False}, {"success": True, "staged": True}):
            manager.notify_memory_tool_write(result, args)
        assert conn.execute(count).fetchone() == (0,)
        result = memory_tool(store=load_on_disk_store(), **args)
        assert json.loads(result)["success"]
        manager.notify_memory_tool_write(result, args, build_metadata=lambda: {"session_id": "third"})
        assert conn.execute(count).fetchone() == (1,)
        proposal, = conn.execute(
            "SELECT proposal_id FROM memory_creation_proposals WHERE source_type='builtin_memory' "
            "AND status='pending' AND content=? AND session_id='third'", (explicit,)
        ).fetchone()
        assert explicit not in manager.prefetch_all("brass astrolabe", session_id="third")
        manager.sync_all("brass astrolabe", "ok", session_id="third")
        assert manager.flush_pending(timeout=10)
        native("--db", db, "review", "approve", proposal)
        manager.on_session_switch("fourth")
        assert explicit in manager.prefetch_all("brass astrolabe", session_id="fourth")
        manager.sync_all("brass astrolabe", explicit, session_id="fourth")
        assert manager.flush_pending(timeout=10)
        native("--write-db", db, "review", proposal, "undo")
        assert conn.execute("SELECT state FROM memories WHERE content=? AND source_type='builtin_memory'",
                            (explicit,)).fetchone() == ("archived",)
        request = {"action": "remember", "content": "The orchard uses a copper rain gauge."}
        response = manager.handle_tool_call("cortex_memory", request, session_id="fourth")
        assert json.loads(response) == {"staged": True, "requires_review": True}
        assert conn.execute("SELECT status FROM memory_creation_proposals WHERE content=?",
                            (request["content"],)).fetchone() == ("pending",)
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    finally:
        manager.shutdown_all()
        conn.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp).resolve())
    print("PASS: Hermes loader, built-in write, Blood capture, review, cross-session recall, attribution and undo")
