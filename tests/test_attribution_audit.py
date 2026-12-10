"""Unit tests for the pure helpers in ``scripts/attribution_audit.py``.

No database is opened here: the audit's decision-making is all in the sampling,
scoring and verdict-validation helpers, so those are what get pinned.
"""

from __future__ import annotations

import importlib.util
import json
import sys
import tempfile
import unittest
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[1]


def _load_audit_module():
    path = _REPO_ROOT / "scripts" / "attribution_audit.py"
    spec = importlib.util.spec_from_file_location("attribution_audit_under_test", path)
    if spec is None or spec.loader is None:  # pragma: no cover - defensive
        raise RuntimeError(f"could not load {path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


audit = _load_audit_module()


def _rows(count: int, judgeable: int | None = None) -> list[dict]:
    judgeable = count if judgeable is None else judgeable
    return [
        {"rid": rid, "memory_id": f"m{rid}", "episode_id": 1 if rid <= judgeable else None}
        for rid in range(1, count + 1)
    ]


class SelectSampleTests(unittest.TestCase):
    def test_sample_is_deterministic_and_order_independent(self):
        rows = _rows(50)
        first = audit.select_sample(rows, 10)
        shuffled = list(reversed(rows))
        second = audit.select_sample(shuffled, 10)
        self.assertEqual([r["rid"] for r in first], [r["rid"] for r in second])

    def test_sample_skips_rows_without_a_turn(self):
        rows = _rows(30, judgeable=5)
        sample = audit.select_sample(rows, 10)
        self.assertTrue(all(r["episode_id"] is not None for r in sample))
        self.assertEqual(len(sample), 5)

    def test_sample_is_capped(self):
        self.assertEqual(len(audit.select_sample(_rows(100), 20)), 20)

    def test_stable_key_ignores_python_hash_randomisation(self):
        self.assertEqual(audit.stable_key(12345), audit.stable_key(12345))
        self.assertNotEqual(audit.stable_key(12345), audit.stable_key(12346))


class ClipTests(unittest.TestCase):
    def test_collapses_whitespace(self):
        self.assertEqual(audit.clip("a\n\n b\tc", 50), "a b c")

    def test_truncates_with_ellipsis_within_limit(self):
        out = audit.clip("x" * 100, 10)
        self.assertEqual(len(out), 10)
        self.assertTrue(out.endswith("…"))

    def test_handles_none(self):
        self.assertEqual(audit.clip(None, 10), "")


class FalseNegativeTests(unittest.TestCase):
    def test_zero_misses_uses_rule_of_three(self):
        result = audit.false_negative(0, 20)
        self.assertEqual(result["rate"], 0.0)
        self.assertAlmostEqual(result["upper_95"], 0.15)

    def test_misses_use_a_bound_above_the_point_estimate(self):
        result = audit.false_negative(4, 20)
        self.assertAlmostEqual(result["rate"], 0.2)
        self.assertGreater(result["upper_95"], 0.2)
        self.assertLessEqual(result["upper_95"], 1.0)

    def test_empty_review_does_not_divide_by_zero(self):
        self.assertEqual(audit.false_negative(0, 0)["upper_95"], 1.0)


class ProjectGateTests(unittest.TestCase):
    def test_no_extra_credit_leaves_the_gate_unchanged(self):
        gate = audit.project_gate(275, 3550, 0.0)
        self.assertAlmostEqual(gate["active_used_30d_share"], 0.07746, places=4)
        self.assertEqual(gate["active_used_30d_share"], gate["projected_share"])

    def test_extra_credit_raises_the_share(self):
        gate = audit.project_gate(100, 1000, 50)
        self.assertAlmostEqual(gate["projected_share"], 0.15)

    def test_empty_store_is_zero_not_an_error(self):
        self.assertEqual(audit.project_gate(0, 0, 0)["projected_share"], 0.0)


class VerdictTests(unittest.TestCase):
    def _sheet(self) -> list[dict]:
        return [{"rid": 1}, {"rid": 2}]

    def _load(self, payload) -> list[dict]:
        with tempfile.NamedTemporaryFile("w", suffix=".json", delete=False) as handle:
            json.dump(payload, handle)
            path = handle.name
        return audit.load_verdicts(path, self._sheet())

    def test_accepts_a_complete_sheet(self):
        verdicts = self._load([{"rid": 1, "used": False}, {"rid": 2, "used": True}])
        self.assertEqual(len(verdicts), 2)

    def test_rejects_a_rid_that_is_not_in_the_sheet(self):
        with self.assertRaises(SystemExit):
            self._load([{"rid": 1, "used": False}, {"rid": 9, "used": False}])

    def test_rejects_a_missing_verdict(self):
        with self.assertRaises(SystemExit):
            self._load([{"rid": 1, "used": False}])

    def test_rejects_a_duplicate(self):
        with self.assertRaises(SystemExit):
            self._load([{"rid": 1, "used": False}, {"rid": 1, "used": True}, {"rid": 2, "used": False}])

    def test_rejects_a_non_boolean_verdict(self):
        with self.assertRaises(SystemExit):
            self._load([{"rid": 1, "used": "no"}, {"rid": 2, "used": False}])

    def test_accepts_the_wrapped_document_shape(self):
        verdicts = self._load({"verdicts": [{"rid": 1, "used": False}, {"rid": 2, "used": False}]})
        self.assertEqual(len(verdicts), 2)


if __name__ == "__main__":
    unittest.main()
