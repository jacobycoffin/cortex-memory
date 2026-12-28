"""Explicit local Hermes bridge. No discovery, automatic registration or network."""
import json
import os
import select
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor

try:
    from agent.memory_provider import MemoryProvider
except ImportError:  # synthetic headless host
    MemoryProvider = object


class _Pipe:
    def __init__(self, binary, db, channel, sid, options):
        self.process = subprocess.Popen(
            [binary, "--hermes-host", db], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, env=dict(PATH="", CORTEX_BLOOD_WRITES="yes",
                CORTEX_BLOOD_CHANNEL=channel, CORTEX_BLOOD_SESSION=sid))
        if self.send(options) is not True:
            self.close()
            raise OSError("unavailable native host")

    def send(self, value):
        try:
            data = json.dumps(value, ensure_ascii=False).encode() + b"\n"
            if len(data) > 65536:
                return None
            self.process.stdin.write(data)
            self.process.stdin.flush()
            if select.select([self.process.stdout], [], [], 3)[0]:
                return json.loads(self.process.stdout.readline(131072))
        except (ValueError, OSError):
            pass
        self.close()
        return None

    def close(self):
        try:
            self.process.stdin.close()
        except OSError:
            pass
        try:
            self.process.wait(timeout=0.5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
        self.process.stdout.close()


class BloodProvider(MemoryProvider):
    name = "cortex"

    def __init__(self, binary, db, *, channel, hooks=None, **options):
        if not os.path.isabs(binary) or not os.path.isabs(db):
            raise ValueError("explicit absolute binary and store paths required")
        self._launch = binary, db, channel
        self._hooks = hooks
        self._config = dict(top_k=6, token_budget=700, memory_receipts=True,
            memory_feedback_hint=True, memory_receipt_url="", cross_session_continuity=True,
            auto_capture=False, background_preload=False, query_cache_ttl_seconds=45,
            primary_memory=True, include_profile=False)
        if options.keys() - self._config.keys():
            raise ValueError("unsupported Hermes option")
        self._config.update(options)
        self._lock = threading.RLock()
        self._sid = ""
        self._pending = False
        self._host = self._warm = self._executor = self._future = None

    def is_available(self):
        return os.access(self._launch[0], os.X_OK) and os.path.isfile(self._launch[1])

    def initialize(self, session_id, **kwargs):
        with self._lock:
            self.shutdown()
            if kwargs.get("agent_context", "") not in ("", "primary"):
                return
            self._sid = session_id or "default"
            try:
                self._host = _Pipe(*self._launch, self._sid, self._config)
                if self._hooks:
                    self._hooks.bind(self)
                if self._config["background_preload"] and self._config["query_cache_ttl_seconds"]:
                    self._warm = _Pipe(*self._launch, self._sid, self._config)
                    self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix="blood-warm")
            except OSError:
                return

    def _call(self, op, first="", second="", session_id=""):
        with self._lock:
            if self._host and (not session_id or self._sid == session_id):
                return self._host.send([op, first, second])

    def system_prompt_block(self):
        return self._call("system") or ""

    def prefetch(self, query, *, session_id=""):
        with self._lock:
            context = self._call("prefetch", query, session_id=session_id)
            if isinstance(context, str):
                self._pending = True
                return context
            return ""

    def queue_prefetch(self, query, *, session_id=""):
        with self._lock:
            if self._executor and (not session_id or self._sid == session_id):
                if not self._future or self._future.done():
                    self._future = self._executor.submit(self._warm.send, ["warm", query, ""])

    def preload_stats(self):
        with self._lock:
            done = self._future is not None and self._future.done()
            return dict(enabled=self._executor is not None,
                        worker=dict(completed=bool(done and self._future.result())), cache={})

    def transform_llm_output(self, response_text, *, session_id="", **kwargs):
        return self._call("output", response_text, session_id=session_id)

    def sync_turn(self, user_content, assistant_content, *, session_id="", messages=None):
        with self._lock:
            if not self._pending or (session_id and self._sid != session_id):
                return None
            result = self._call("sync", user_content, assistant_content, session_id)
            self._pending = False
            if result is None:
                # A failed write must never leave a receipt or attribution
                # target attached to the next answer. Do not replay the turn.
                self.initialize(self._sid)
            return result

    def on_memory_write(self, action, target, content, metadata=None):
        if action in ("add", "replace") and target in ("user", "memory"):
            return self._call(action, target, content, (metadata or {}).get("session_id", ""))

    def on_pre_compress(self, messages):
        count = 0
        for item in messages[-24:]:
            if item.get("role") in ("user", "assistant") and isinstance(item.get("content"), str):
                count += self._call("capture", item["role"], item["content"]) or 0
        return f"Cortex staged {count} memory candidates for review before compression; none became recallable automatically."

    def on_session_switch(self, new_session_id, **kwargs):
        self.initialize(new_session_id, **kwargs)

    def on_session_end(self, messages):
        self.shutdown()

    def get_tool_schemas(self):
        return []

    def handle_tool_call(self, tool_name, args, **kwargs):
        return '{"error":"unsupported"}'

    def shutdown(self):
        with self._lock:
            if self._hooks:
                self._hooks.unbind(self)
            if self._executor:
                self._executor.shutdown(wait=True, cancel_futures=True)
            if self._warm:
                self._warm.close()
            if self._host:
                self._call("end")
                self._host.close()
            self._host = self._warm = self._executor = self._future = None
            self._sid = ""
            self._pending = False


class OutputHooks:
    """One dispatcher per supplied host. The host owns registration and teardown."""

    def __init__(self):
        self._providers = {}
        self._lock = threading.RLock()

    def bind(self, provider):
        with self._lock:
            self.unbind(provider)
            if provider._sid:
                self._providers[provider._sid] = provider

    def unbind(self, provider):
        with self._lock:
            self._providers = {sid: p for sid, p in self._providers.items() if p is not provider}

    def transform_llm_output(self, response_text, *, session_id="", **kwargs):
        sid = session_id or "default"
        with self._lock:
            provider = self._providers.get(sid)
        if provider is not None:
            return provider.transform_llm_output(response_text, session_id=sid, **kwargs)
