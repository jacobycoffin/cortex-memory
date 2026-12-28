"""Isolated Hermes gateway startup and memory-provider registration smoke.

Run with Hermes's Python and its source tree on PYTHONPATH. Never reads a live
profile: HOME, HERMES_HOME, cwd and all Hermes state live in one temporary
directory. The only platform is a local synthetic adapter plugin; no model
provider, external service or user data is used.
"""
import asyncio
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import textwrap

ROOT = Path(__file__).resolve().parents[2]

FAKE_PLATFORM_PLUGIN = r'''
import os
from pathlib import Path

from gateway.config import Platform
from gateway.platforms.base import BasePlatformAdapter, SendResult


def _note(line):
    with (Path(os.environ["HERMES_HOME"]) / "bloodsmoke-platform.log").open(
            "a", encoding="utf-8") as stream:
        stream.write(line + "\n")


class SmokeAdapter(BasePlatformAdapter):
    def __init__(self, config):
        super().__init__(config, Platform("bloodsmoke"))

    async def connect(self, *, is_reconnect=False):
        self._mark_connected()
        _note("connected")
        return True

    async def disconnect(self):
        self._mark_disconnected()
        _note("disconnected")

    async def send(self, chat_id, content, reply_to=None, metadata=None):
        _note("sent")
        return SendResult(success=True, message_id="bloodsmoke-1")

    async def get_chat_info(self, chat_id):
        return {"name": "Blood Smoke", "type": "dm"}


def register(ctx):
    ctx.register_platform(
        name="bloodsmoke",
        label="Blood Smoke",
        adapter_factory=SmokeAdapter,
        check_fn=lambda: True,
        validate_config=lambda _config: True,
        is_connected=lambda _config: True,
    )
'''


def offline(event, args):
    """Reject external sockets/DNS; loopback and Unix sockets stay available."""
    if event == "socket.getaddrinfo":
        host = args[0]
        if isinstance(host, bytes):
            host = host.decode("utf-8", "replace")
        if host not in (None, "", "localhost", "127.0.0.1", "::1", "0.0.0.0", "::"):
            raise AssertionError(f"external DNS lookup attempted: {host!r}")
    elif event in ("socket.connect", "socket.sendto"):
        address = args[1]
        if isinstance(address, tuple):
            host = address[0]
            if isinstance(host, bytes):
                host = host.decode("utf-8", "replace")
            if host not in ("", "localhost", "127.0.0.1", "::1"):
                raise AssertionError(f"external network connection attempted: {address!r}")


def check(home):
    os.environ.clear()
    os.environ.update(
        HOME=str(home),
        HERMES_HOME=str(home),
        PATH=os.defpath,
        TMPDIR=str(home),
        PYTHONDONTWRITEBYTECODE="1",
        HERMES_STARTUP_WARMUP_TIMEOUT="0",
        HERMES_STARTUP_RESTORE_DRAIN_TIMEOUT="1",
    )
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

    platform_dir = home / "plugins" / "bloodsmoke"
    platform_dir.mkdir(mode=0o700)
    (platform_dir / "plugin.yaml").write_text(
        "name: bloodsmoke\nversion: 0.1.0\ndescription: synthetic local gateway platform\n",
        encoding="utf-8",
    )
    (platform_dir / "__init__.py").write_text(FAKE_PLATFORM_PLUGIN, encoding="utf-8")
    (home / "config.yaml").write_text(textwrap.dedent("""\
        memory:
          provider: cortex
        plugins:
          enabled: [cortex, bloodsmoke]
        gateway:
          multiplex_profiles: false
        platforms:
          bloodsmoke:
            enabled: true
            token: synthetic-local
        telemetry:
          shared_metrics:
            enabled: false
            send: false
        monitoring:
          gateway_health_export:
            enabled: false
          export:
            otlp:
              enabled: false
    """), encoding="utf-8")

    sys.addaudithook(offline)
    # Already running inside the installed Hermes environment. Do not invoke
    # the package manager or re-exec into a temporary managed installation.
    from unittest.mock import patch
    with patch("hermes_cli.venv_sync.prepare_launch", return_value=None), \
         patch("pm.environments.activate_dependencies"):
        import hermes_bootstrap

    from gateway.config import Platform, load_gateway_config
    from gateway.run import GatewayRunner
    from hermes_cli.config import load_config
    from hermes_constants import get_hermes_home

    assert Path(get_hermes_home()).resolve() == home
    config = load_gateway_config()
    assert config.loaded_from_home is True
    assert config.multiplex_profiles is False
    assert Path(config.sessions_dir).resolve().is_relative_to(home)
    platform = Platform("bloodsmoke")
    assert config.platforms[platform].enabled is True

    runner = GatewayRunner(config)

    async def exercise():
        try:
            assert await asyncio.wait_for(runner.start(), timeout=60) is True
            assert runner._running is True
            adapter = runner.adapters.get(platform)
            assert adapter is not None and adapter.is_connected

            from hermes_cli.plugins import get_plugin_manager
            discovered = {entry["name"]: entry for entry in get_plugin_manager().list_plugins()}
            assert discovered["cortex"]["kind"] == "exclusive"
            assert "exclusive" in (discovered["cortex"].get("error") or "").lower()
            assert discovered["bloodsmoke"]["enabled"] is True

            # The gateway computes this per inbound message; it is the real
            # memory-provider registration/load path for memory.provider.
            from gateway.run_agent_cache import GatewayAgentCacheMixin
            loaded_config = load_config()
            assert loaded_config["memory"]["provider"] == "cortex"
            GatewayAgentCacheMixin._MEMORY_IDENTITY_PROVIDER_MEMO.clear()
            GatewayRunner._extract_cache_busting_config(loaded_config)
            provider = GatewayAgentCacheMixin._MEMORY_IDENTITY_PROVIDER_MEMO.get("cortex")
            assert type(provider).__name__ == "BloodProvider"
            assert provider.name == "cortex" and provider.is_available()
            provider.initialize("gateway-smoke", hermes_home=str(home),
                                platform="bloodsmoke", agent_context="primary")
            try:
                assert provider.is_available()
                schemas = provider.get_tool_schemas()
                assert any(schema.get("name") == "cortex_memory" for schema in schemas)
                fact = "The pavilion contains a brass astrolabe."
                def tool(**args):
                    return json.loads(provider.handle_tool_call(
                        "cortex_memory", args, session_id="gateway-smoke"))
                assert tool(action="remember", content=fact)["staged"]
                assert fact not in tool(action="search", query="brass astrolabe")["evidence"]
                with sqlite3.connect(db) as conn:
                    proposal, = conn.execute("select proposal_id from memory_creation_proposals where status='pending'").fetchone()
                native("--db", db, "review", "approve", proposal)
                assert fact in tool(action="search", query="brass astrolabe")["evidence"]
                native("--write-db", db, "review", proposal, "undo")
                assert fact not in tool(action="search", query="brass astrolabe")["evidence"]
            finally:
                provider.shutdown()
        finally:
            await asyncio.wait_for(runner.stop(), timeout=30)

    asyncio.run(exercise())

    marker_lines = (home / "bloodsmoke-platform.log").read_text(encoding="utf-8").splitlines()
    assert "connected" in marker_lines and "disconnected" in marker_lines
    conn = sqlite3.connect(db)
    try:
        assert conn.execute("PRAGMA integrity_check").fetchone() == ("ok",)
    finally:
        conn.close()


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Assertions must be enabled")
    with tempfile.TemporaryDirectory() as tmp:
        check(Path(tmp).resolve())
    print("PASS: Hermes gateway startup, synthetic platform connect, cortex exclusive plugin discovery "
          "and memory-provider registration")
