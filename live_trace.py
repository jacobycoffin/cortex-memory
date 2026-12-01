"""Fire-and-forget live trace events for the Cortex visualizer.

The visualizer is a consumer, never a dependency. ``emit`` builds a small,
content-free envelope and hands it to a daemon thread. When
``CORTEX_LIVE_URL`` is unset, or is not an http(s) URL, every call is a no-op
and no thread is started. Recall and write paths therefore never wait on a
listening socket, and a slow or missing visualizer cannot fail them.

Contract for schema version 1 (all keys are always present in ``emit``):
``schema_version``, ``trace_id``, ``span_id``, ``seq``, ``ts``, ``event``,
``memory_ids``, ``edge``, ``score``, ``latency_ms``, ``query_hash`` and
``session_id``. State-transition events may add ``from_state``, ``to_state``,
``created`` and ``archived``. Memory content, query strings, reasons and
message bodies are deliberately not accepted: callers pass identifiers,
scores, timings and a truncated hash only. Unknown keyword arguments are
dropped rather than serialized.

``ts`` is Unix epoch milliseconds. ``seq`` is trace-scoped and starts at 1.
Delivery is best effort and concurrent posts may reach the receiver out of
order; consumers should order events by ``(trace_id, seq)``. ``trace_id`` and
``span_id`` are lower-case hex strings.
"""

from __future__ import annotations

import hashlib
import json
import math
import os
import re
import threading
import time
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
from typing import Any, Iterator, Mapping

SCHEMA_VERSION = 1
LIVE_URL_ENV = "CORTEX_LIVE_URL"
LIVE_TOKEN_ENV = "CORTEX_LIVE_TOKEN"
LIVE_DISCOVERY_ENV = "CORTEX_LIVE_DISCOVERY"

# The visualizer gets a quarter second. The caller never waits for it.
TIMEOUT_SECONDS = 0.25
MAX_MEMORY_IDS = 100
MAX_ID_LENGTH = 128
MAX_SESSION_LENGTH = 160

_EVENT_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_.-]{0,63}$")
_RELATION_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")
_QUERY_HASH_RE = re.compile(r"^[0-9a-f]{16}$")
_STATE_RE = re.compile(r"^[a-z][a-z0-9_-]{0,31}$")


def new_trace_id() -> str:
    """Return a fresh trace identifier."""

    return uuid.uuid4().hex


def new_span_id() -> str:
    """Return a fresh span identifier."""

    return uuid.uuid4().hex[:16]


def hash_query(query: Any) -> str:
    """Deterministic, truncated sha256 of a query string.

    The hash is the only query-derived value allowed on the wire. It is
    computed from the exact UTF-8 text; callers that need whitespace-insensitive
    correlation should normalise before hashing.
    """

    text = "" if query is None else str(query)
    return hashlib.sha256(text.encode("utf-8", "surrogatepass")).hexdigest()[:16]


@dataclass
class _Sequence:
    """A lock-protected counter shared by spans of one trace."""

    value: int = 0
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False, compare=False)

    def next(self) -> int:
        with self._lock:
            self.value += 1
            return self.value


@dataclass
class TraceContext:
    """The ambient trace and span for events emitted on this context."""

    trace_id: str
    session_id: str | None = None
    span_id: str = field(default_factory=new_span_id)
    _sequence: _Sequence = field(default_factory=_Sequence, repr=False, compare=False)

    def next_seq(self) -> int:
        """Return the next sequence number for this trace."""

        return self._sequence.next()


_current: ContextVar[TraceContext | None] = ContextVar("cortex_live_trace", default=None)


def current_trace() -> TraceContext | None:
    """Return the active trace context, if any."""

    return _current.get()


@contextmanager
def trace_context(
    trace_id: str | None = None,
    session_id: str | None = None,
) -> Iterator[TraceContext]:
    """Activate a trace context for the duration of the ``with`` block.

    With no explicit ``trace_id``, a nested block inherits the outer trace and
    its sequence counter but gets a fresh span id. A top-level block starts a
    new trace. Passing a different ``trace_id`` starts an independent trace.
    """

    parent = _current.get()
    resolved_trace = str(trace_id).strip() if trace_id else ""
    if not resolved_trace:
        resolved_trace = parent.trace_id if parent else new_trace_id()
    if session_id is not None:
        resolved_session = _clean_session(session_id)
    else:
        resolved_session = parent.session_id if parent else None
    sequence = (
        parent._sequence
        if parent is not None and parent.trace_id == resolved_trace
        else _Sequence()
    )
    context = TraceContext(
        trace_id=resolved_trace,
        session_id=resolved_session,
        _sequence=sequence,
    )
    token = _current.set(context)
    try:
        yield context
    finally:
        _current.reset(token)


def _clean_id(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    if not text:
        return None
    return text[:MAX_ID_LENGTH]


def _clean_memory_ids(values: Any) -> list[str]:
    if values is None:
        return []
    if isinstance(values, (str, bytes)):
        values = [values]
    try:
        items = list(values)
    except TypeError:
        return []
    cleaned: list[str] = []
    for value in items[:MAX_MEMORY_IDS]:
        item = _clean_id(value)
        if item and item not in cleaned:
            cleaned.append(item)
    return cleaned


def _clean_session(value: Any) -> str | None:
    if value is None:
        return None
    text = " ".join(str(value).split())
    if not text:
        return None
    return text[:MAX_SESSION_LENGTH]


def _clean_event(value: Any) -> str | None:
    text = str(value or "").strip()
    return text if _EVENT_RE.fullmatch(text) else None


def _clean_state(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    return text if _STATE_RE.fullmatch(text) else None


def _clean_score(value: Any) -> float | list[float] | None:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (list, tuple)):
        scores: list[float] = []
        for item in list(value)[:MAX_MEMORY_IDS]:
            if isinstance(item, bool):
                continue
            try:
                number = float(item)
            except (TypeError, ValueError):
                continue
            if math.isfinite(number):
                scores.append(number)
        return scores
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if math.isfinite(number) else None


def _clean_latency(value: Any) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 0:
        return None
    return number


def _clean_query_hash(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip().lower()
    return text if _QUERY_HASH_RE.fullmatch(text) else None


def _clean_edge(value: Any) -> dict[str, str] | None:
    if not isinstance(value, Mapping):
        return None
    edge: dict[str, str] = {}
    for key in ("src", "dst", "src_id", "dst_id"):
        item = _clean_id(value.get(key))
        if item:
            edge[key] = item[:MAX_ID_LENGTH]
    relation = str(value.get("relation") or "").strip()
    if _RELATION_RE.fullmatch(relation):
        edge["relation"] = relation
    return edge or None


def _clean_bool(value: Any) -> bool | None:
    return value if isinstance(value, bool) else None


def build_event(
    event: str,
    *,
    trace_id: str,
    span_id: str,
    seq: int,
    ts: int | None = None,
    memory_ids: Any = None,
    edge: Any = None,
    score: Any = None,
    latency_ms: Any = None,
    query_hash: Any = None,
    session_id: Any = None,
    from_state: Any = None,
    to_state: Any = None,
    created: Any = None,
    archived: Any = None,
) -> dict[str, Any] | None:
    """Build a sanitized schema-1 envelope, or return ``None`` if invalid.

    Only the documented fields are copied. ``content``, ``query``, ``reason``
    and any other caller-supplied key never reach the envelope.
    """

    clean_event = _clean_event(event)
    clean_trace = _clean_id(trace_id)
    clean_span = _clean_id(span_id)
    if not clean_event or not clean_trace or not clean_span:
        return None
    envelope: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "trace_id": clean_trace,
        "span_id": clean_span,
        "seq": max(0, int(seq)),
        "ts": int(time.time() * 1000) if ts is None else max(0, int(ts)),
        "event": clean_event,
        "memory_ids": _clean_memory_ids(memory_ids),
        "edge": _clean_edge(edge),
        "score": _clean_score(score),
        "latency_ms": _clean_latency(latency_ms),
        "query_hash": _clean_query_hash(query_hash),
        "session_id": _clean_session(session_id),
    }
    from_value = _clean_state(from_state)
    to_value = _clean_state(to_state)
    if from_value is not None:
        envelope["from_state"] = from_value
    if to_value is not None:
        envelope["to_state"] = to_value
    created_value = _clean_bool(created)
    if created_value is not None:
        envelope["created"] = created_value
    archived_value = _clean_bool(archived)
    if archived_value is not None:
        envelope["archived"] = archived_value
    return envelope


_discovery_lock = threading.Lock()
_discovery_cache: tuple[float, str | None, str | None] = (0.0, None, None)


def _discovery_path() -> Path:
    override = os.environ.get(LIVE_DISCOVERY_ENV, "").strip()
    if override:
        return Path(override).expanduser()
    return Path.home() / ".cortex" / "live.json"


def _valid_local_url(raw: Any) -> str | None:
    text = str(raw or "").strip()
    if not text:
        return None
    try:
        parsed = urllib.parse.urlsplit(text)
    except ValueError:
        return None
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return None
    if parsed.hostname not in {"127.0.0.1", "localhost", "::1"}:
        return None
    return text


def _discovered() -> tuple[str | None, str | None]:
    """Read the app's local discovery file, cached briefly."""

    now = time.monotonic()
    with _discovery_lock:
        cached_at, cached_url, cached_token = _discovery_cache
        if now - cached_at < 5.0:
            return cached_url, cached_token
        url = None
        token = None
        try:
            path = _discovery_path()
            if path.is_file():
                mode = path.stat().st_mode & 0o777
                if mode & 0o077 == 0:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    pid = int(data.get("pid") or 0)
                    if pid > 0:
                        try:
                            os.kill(pid, 0)
                        except OSError:
                            pid = 0
                    if pid > 0:
                        url = _valid_local_url(data.get("url"))
                        raw_token = data.get("token")
                        token = str(raw_token).strip() if raw_token else None
        except Exception:  # noqa: BLE001 - discovery is best effort
            url = None
            token = None
        globals()["_discovery_cache"] = (now, url, token)
        return url, token


def _live_url() -> str | None:
    raw = os.environ.get(LIVE_URL_ENV, "").strip()
    if raw:
        return _valid_local_url(raw)
    url, _token = _discovered()
    return url


def _live_token() -> str | None:
    token = os.environ.get(LIVE_TOKEN_ENV, "").strip()
    if token:
        return token
    _url, discovered = _discovered()
    return discovered


_threads_lock = threading.Lock()
_threads: set[threading.Thread] = set()


def _post(payload: dict[str, Any], url: str, token: str | None) -> None:
    """Deliver one event. Every failure is intentionally swallowed."""

    try:
        body = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
        headers = {"Content-Type": "application/json"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(url, data=body, headers=headers, method="POST")
        with urllib.request.urlopen(request, timeout=TIMEOUT_SECONDS) as response:
            response.read(1)
    except Exception:  # noqa: BLE001 - the visualizer must never affect Cortex
        pass


def _run(payload: dict[str, Any], url: str, token: str | None) -> None:
    try:
        _post(payload, url, token)
    finally:
        with _threads_lock:
            _threads.discard(threading.current_thread())


def _dispatch(payload: dict[str, Any], url: str, token: str | None) -> None:
    thread = threading.Thread(
        target=_run,
        args=(payload, url, token),
        name="cortex-live-trace",
        daemon=True,
    )
    with _threads_lock:
        _threads.add(thread)
        try:
            thread.start()
        except Exception:  # noqa: BLE001 - thread creation is not allowed to break recall
            _threads.discard(thread)


def emit(event: str, **fields: Any) -> dict[str, Any] | None:
    """Queue one content-free event and return immediately.

    ``fields`` accepts ``memory_ids``, ``edge``, ``score``, ``latency_ms``,
    ``query_hash``, ``session_id``, ``from_state``, ``to_state``, ``created``
    and ``archived``. Other keys are ignored. Returns the envelope when it was
    queued, or ``None`` when live tracing is not configured or the payload
    could not be built. This function never raises.
    """

    try:
        return _emit(event, **fields)
    except Exception:  # noqa: BLE001 - tracing must never affect a caller
        return None


def _emit(event: str, **fields: Any) -> dict[str, Any] | None:
    url = _live_url()
    if url is None:
        return None
    context = _current.get()
    if context is None:
        context = TraceContext(
            trace_id=new_trace_id(),
            session_id=_clean_session(fields.get("session_id")),
        )
    session_value = fields.get("session_id")
    if session_value is None:
        session_value = context.session_id
    payload = build_event(
        event,
        trace_id=context.trace_id,
        span_id=context.span_id,
        seq=context.next_seq(),
        memory_ids=fields.get("memory_ids"),
        edge=fields.get("edge"),
        score=fields.get("score"),
        latency_ms=fields.get("latency_ms"),
        query_hash=fields.get("query_hash"),
        session_id=session_value,
        from_state=fields.get("from_state"),
        to_state=fields.get("to_state"),
        created=fields.get("created"),
        archived=fields.get("archived"),
    )
    if payload is None:
        return None
    try:
        _dispatch(payload, url, _live_token())
    except Exception:  # noqa: BLE001 - queueing is best effort
        pass
    return payload


def flush(timeout: float = 1.0) -> None:
    """Best-effort wait for queued events, mainly for scripts and tests."""

    deadline = time.monotonic() + max(0.0, float(timeout))
    while True:
        with _threads_lock:
            pending = list(_threads)
        if not pending:
            return
        for thread in pending:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return
            thread.join(remaining)
