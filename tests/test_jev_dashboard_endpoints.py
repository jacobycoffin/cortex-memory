"""Dashboard Jev endpoints: decisions-only admission + pruning engine routing.

Both dashboard endpoints used to call functions that did not exist
(``AutoJudge.judge_pending_decisions_only`` and an ``engine`` argument on
``run_adaptive_pruning``). These tests pin the shapes that make them work:

* decisions-only judging pages the pending backlog (limit/offset), honours
  ``exclude_ids``, stops between pages, and reports judged/applied/skipped/
  deferred/failed;
* pruning accepts ``engine`` and, when the configured Jev endpoint cannot
  serve the System One protocol (or the call fails), falls back to the chat
  engine and says so in the report. Nothing is applied.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from tests._bootstrap import ROOT  # noqa: F401 - loads the flat ``cortex`` package

from cortex import jev
from cortex.autojudge import AutoJudge, AutoJudgeConfig
from cortex.relevance_pruning import run_adaptive_pruning
from cortex.store import CortexStore

OPENCODE_CHAT_ENDPOINT = "https://opencode.ai/zen/go/v1/chat/completions"


def _config(**kwargs: object) -> AutoJudgeConfig:
    return AutoJudgeConfig(
        **dict(
            dict(
                enabled=True,
                endpoint="http://127.0.0.1:1/v1/chat/completions",
                model="synthetic",
                api_key_env="",
                minimum_age_seconds=0,
            ),
            **kwargs,
        )
    )


class _ChatJudgeStub:
    """OpenAI-shaped stub: remembers every decision it was asked to make."""

    def __init__(self) -> None:
        self.calls: list[dict] = []
        self.seen_ids: list[str] = []

    def __call__(self, endpoint: str, api_key: str, payload: dict, timeout: float) -> dict:
        self.calls.append(payload)
        candidates = json.loads(payload["messages"][1]["content"]).get("candidates") or []
        decisions = []
        for candidate in candidates:
            self.seen_ids.append(str(candidate["proposal_id"]))
            decisions.append(
                {
                    "proposal_id": str(candidate["proposal_id"]),
                    "action": "remember",
                    "confidence": 0.95,
                    "reason": "durable synthetic candidate",
                }
            )
        return {
            "choices": [{"message": {"content": json.dumps({"decisions": decisions})}}],
            "usage": {"total_tokens": 10},
        }


class DecisionsOnlyJudgeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def _propose(self, count: int) -> list[str]:
        ids: list[str] = []
        for index in range(count):
            content = f"Synthetic backlog note {index} records a durable decision."
            self.store.propose_memory_creation(content, kind="operational")
            rows = [
                proposal
                for proposal in self.store.list_memory_creation_proposals(status="pending", limit=200)
                if proposal["content"] == content
            ]
            ids.append(str(rows[0]["proposal_id"]))
        return ids

    def _status(self, proposal_id: str) -> str:
        with self.store._lock:
            row = self.store._conn.execute(
                "SELECT status FROM memory_creation_proposals WHERE proposal_id=?",
                (proposal_id,),
            ).fetchone()
        return str(row["status"])

    def test_pages_the_backlog_and_reports_shape(self) -> None:
        ids = self._propose(12)
        stub = _ChatJudgeStub()
        judge = AutoJudge(_config(max_proposals=50), provider_call=stub)
        report = judge.judge_pending_decisions_only(self.store)
        self.assertEqual(report["mode"], "decisions_only")
        self.assertEqual(report["total"], 12)
        # Every candidate produced a verdict; the write cap may still hold some
        # back (a throttled write is deferred, never dropped).
        self.assertEqual(report["judged"], 12)
        self.assertEqual(
            report["judged"],
            report["applied"] + report["deferred"] + report["throttled"],
        )
        self.assertGreaterEqual(report["applied"], 1)
        self.assertEqual(report["failed"], 0)
        self.assertFalse(report["stopped"])
        self.assertEqual(report["pages"], 2)  # 10 per page
        self.assertGreaterEqual(len(stub.calls), 2)
        for key in ("judged", "applied", "skipped", "deferred", "failed"):
            self.assertIn(key, report)
        remembered = [pid for pid in ids if self._status(pid) == "remembered"]
        self.assertEqual(len(remembered), report["applied"])
        self.assertTrue(all(self._status(pid) in {"remembered", "pending"} for pid in ids))

    def test_limit_and_offset_select_a_window(self) -> None:
        ids = self._propose(4)
        stub = _ChatJudgeStub()
        judge = AutoJudge(_config(max_proposals=50), provider_call=stub)
        report = judge.judge_pending_decisions_only(self.store, limit=2, offset=1)
        self.assertEqual(report["judged"], 2)
        self.assertEqual(sorted(stub.seen_ids), sorted(ids[1:3]))
        self.assertEqual(self._status(ids[0]), "pending")
        self.assertEqual(self._status(ids[3]), "pending")
        self.assertEqual(self._status(ids[1]), "remembered")
        self.assertEqual(self._status(ids[2]), "remembered")

    def test_exclude_ids_are_skipped(self) -> None:
        ids = self._propose(3)
        stub = _ChatJudgeStub()
        judge = AutoJudge(_config(max_proposals=50), provider_call=stub)
        report = judge.judge_pending_decisions_only(self.store, exclude_ids=[ids[1]])
        self.assertEqual(report["excluded"], 1)
        self.assertNotIn(ids[1], stub.seen_ids)
        self.assertEqual(self._status(ids[1]), "pending")
        self.assertEqual(self._status(ids[0]), "remembered")
        self.assertEqual(self._status(ids[2]), "remembered")

    def test_should_stop_halts_between_pages(self) -> None:
        ids = self._propose(12)
        stub = _ChatJudgeStub()
        judge = AutoJudge(_config(max_proposals=50), provider_call=stub)
        polls = {"count": 0}

        def should_stop() -> bool:
            polls["count"] += 1
            return polls["count"] > 1

        report = judge.judge_pending_decisions_only(self.store, should_stop=should_stop)
        self.assertTrue(report["stopped"])
        self.assertEqual(report["pages"], 1)
        self.assertEqual(report["judged"], 10)
        self.assertEqual(self._status(ids[10]), "pending")
        self.assertEqual(self._status(ids[11]), "pending")

    def test_progress_callback_receives_done_and_total(self) -> None:
        self._propose(3)
        updates: list[tuple[int, int]] = []
        judge = AutoJudge(_config(max_proposals=50), provider_call=_ChatJudgeStub())
        judge.judge_pending_decisions_only(
            self.store, progress=lambda done, total: updates.append((done, total))
        )
        self.assertEqual(updates[0], (0, 3))
        self.assertEqual(updates[-1], (3, 3))

    def test_jev_protocol_mismatch_routes_to_chat_and_says_so(self) -> None:
        ids = self._propose(2)
        chat = _ChatJudgeStub()
        jev_calls: list[dict] = []

        def jev_call(endpoint: str, api_key: str, payload: dict, timeout: float) -> dict:
            jev_calls.append(payload)
            raise jev.JevError("the chat endpoint cannot answer System One")

        settings = jev.JevSettings(endpoint=OPENCODE_CHAT_ENDPOINT, decision_log=None)
        judge = AutoJudge(
            _config(engine="jev", jev_fallback=False),
            provider_call=chat,
            jev_call=jev_call,
            jev_settings=settings,
        )
        report = judge.judge_pending_decisions_only(self.store)
        self.assertEqual(jev_calls, [])
        self.assertEqual(report["engine"], "jev")
        self.assertEqual(report["engine_used"], "chat")
        self.assertIn("System One", str(report["engine_note"]))
        self.assertEqual(report["failed"], 0)
        self.assertEqual(report["judged"], 2)
        self.assertGreaterEqual(report["applied"], 1)
        self.assertTrue(all(self._status(pid) in {"remembered", "pending"} for pid in ids))

    def test_failed_page_is_reported_without_crashing_the_run(self) -> None:
        self._propose(2)

        def broken(endpoint: str, api_key: str, payload: dict, timeout: float) -> dict:
            raise RuntimeError("synthetic provider outage")

        judge = AutoJudge(_config(max_proposals=50), provider_call=broken)
        report = judge.judge_pending_decisions_only(self.store)
        self.assertEqual(report["failed"], 2)
        self.assertEqual(report["applied"], 0)
        self.assertEqual(len(report["errors"]), 1)
        self.assertTrue(report["errors"][0].startswith("AutoJudgeError"))


class PruningEngineTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    @staticmethod
    def config() -> AutoJudgeConfig:
        return AutoJudgeConfig(
            enabled=True,
            endpoint="http://127.0.0.1:9999/v1/chat/completions",
            model="synthetic-pruning-judge",
            api_key_env="",
            credential_file=None,
            timeout_seconds=5.0,
            max_output_tokens=1200,
            max_proposals=12,
            minimum_age_seconds=0,
        )

    def old_memory(self) -> str:
        memory_id, _ = self.store.add_memory(
            "Legacy staging note for an unused service.",
            kind="operational",
            confidence=0.45,
            importance=0.15,
            trust=0.5,
        )
        with self.store._lock:
            self.store._conn.execute(
                """UPDATE memories SET created_at='2020-01-01T00:00:00+00:00',
                   updated_at='2020-01-01T00:00:00+00:00',
                   observed_at='2020-01-01T00:00:00+00:00'
                   WHERE id=?""",
                (memory_id,),
            )
            self.store._conn.commit()
        return memory_id

    @staticmethod
    def chat_provider(action: str = "cool", confidence: float = 0.9):
        def provider(_endpoint, _key, payload, _timeout):
            candidate = json.loads(payload["messages"][1]["content"])["candidates"][0]
            return {
                "choices": [
                    {
                        "message": {
                            "content": json.dumps(
                                {
                                    "decisions": [
                                        {
                                            "memory_id": candidate["memory_id"],
                                            "action": action,
                                            "confidence": confidence,
                                            "reason": "Old, unused, and low-confidence.",
                                        }
                                    ]
                                }
                            )
                        }
                    }
                ]
            }

        return provider

    def test_engine_chat_is_the_default_and_uses_the_provider(self) -> None:
        memory_id = self.old_memory()
        report = run_adaptive_pruning(
            self.store,
            self.config(),
            provider_call=self.chat_provider(),
            relevance_threshold=0.8,
            max_candidates=1,
            engine="chat",
        )
        self.assertEqual(report["engine"], "chat")
        self.assertEqual(report["engine_used"], "chat")
        self.assertEqual(report["engine_note"], "")
        self.assertEqual(report["judged"], 1)
        self.assertFalse(report["applied"])
        self.assertEqual(self.store.get_memory(memory_id)["state"], "active")

    def test_engine_jev_falls_back_to_chat_when_the_call_fails(self) -> None:
        memory_id = self.old_memory()

        def failing_jev(_endpoint, _key, payload, _timeout):
            raise jev.JevError("synthetic jev outage")

        report = run_adaptive_pruning(
            self.store,
            self.config(),
            provider_call=self.chat_provider(),
            relevance_threshold=0.8,
            max_candidates=1,
            apply=False,
            engine="jev",
            jev_settings=jev.JevSettings(
                endpoint="https://api.typesafe.ai/v1/systemone", decision_log=None
            ),
            jev_call=failing_jev,
        )
        self.assertEqual(report["engine"], "jev")
        self.assertEqual(report["engine_used"], "chat")
        self.assertIn("jev engine failed", str(report["engine_note"]))
        self.assertIn("JevError", str(report["engine_note"]))
        self.assertEqual(report["judged"], 1)
        self.assertFalse(report["applied"])
        self.assertEqual(self.store.get_memory(memory_id)["state"], "active")
        self.assertEqual(self.store.adaptive_pruning_snapshot()["counts"]["proposed"], 1)

    def test_engine_jev_skips_a_chat_completions_endpoint_without_calling_it(self) -> None:
        self.old_memory()
        calls: list[dict] = []

        def jev_call(_endpoint, _key, payload, _timeout):
            calls.append(payload)
            raise AssertionError("a chat-completions endpoint must never receive System One")

        report = run_adaptive_pruning(
            self.store,
            self.config(),
            provider_call=self.chat_provider(),
            relevance_threshold=0.8,
            max_candidates=1,
            engine="jev",
            jev_settings=jev.JevSettings(endpoint=OPENCODE_CHAT_ENDPOINT, decision_log=None),
            jev_call=jev_call,
        )
        self.assertEqual(calls, [])
        self.assertEqual(report["engine_used"], "chat")
        self.assertIn("System One", str(report["engine_note"]))
        self.assertEqual(report["judged"], 1)

    def test_engine_jev_is_used_when_the_endpoint_can_serve_systemone(self) -> None:
        self.old_memory()

        def jev_call(_endpoint, _key, payload, _timeout):
            self.assertIn("state", payload)
            self.assertIn("questions", payload)
            return {
                "model": "jev-synthetic",
                "answers": {
                    "still_useful": {"type": "noul", "noul": 0.1},
                    "foundational": {"type": "noul", "noul": 0.1},
                    "harmful": {"type": "noul", "noul": 0.05},
                    "action": {"type": "choice", "choice": "cool", "confidence": 0.88},
                },
            }

        report = run_adaptive_pruning(
            self.store,
            self.config(),
            relevance_threshold=0.8,
            max_candidates=1,
            engine="jev",
            jev_settings=jev.JevSettings(
                endpoint="https://api.typesafe.ai/v1/systemone", decision_log=None
            ),
            jev_call=jev_call,
        )
        self.assertEqual(report["engine_used"], "jev")
        self.assertEqual(report["engine_note"], "")
        self.assertEqual(report["judged"], 1)
        self.assertEqual(report["actions"]["cool"], 1)
        self.assertEqual(report["engine_model"], jev.JevSettings().model)

    def test_unknown_engine_is_rejected(self) -> None:
        with self.assertRaises(Exception):
            run_adaptive_pruning(self.store, self.config(), engine="gpt5")


if __name__ == "__main__":
    unittest.main()
