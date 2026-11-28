from __future__ import annotations

import os
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tests._bootstrap import ROOT  # noqa: F401

from cortex.autojudge import AutoJudgeConfig
from cortex.brain_mechanics import brain_mechanics_config, run_due_brain_mechanics
from cortex.store import CortexStore


class BrainMechanicsSchedulerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.store = CortexStore(Path(self.tmp.name) / "cortex.db")
        self.config = AutoJudgeConfig(
            enabled=True,
            endpoint="http://127.0.0.1:9999/v1/chat/completions",
            model="synthetic-mechanics",
            api_key_env="",
            credential_file=None,
            timeout_seconds=5.0,
        )

    def tearDown(self) -> None:
        self.store.close()
        self.tmp.cleanup()

    def test_every_mechanic_is_opt_in_by_default(self) -> None:
        names = [
            "CORTEX_AUTO_JUDGE_RECONSOLIDATE",
            "CORTEX_AUTO_JUDGE_PRUNE",
            "CORTEX_AUTO_JUDGE_CONSOLIDATE",
            "CORTEX_AUTO_JUDGE_SCHEMAS",
            "CORTEX_AUTO_JUDGE_TUNE_WEIGHTS",
        ]
        with patch.dict(os.environ, {name: "false" for name in names}, clear=False):
            report = run_due_brain_mechanics(self.store, self.config)

        self.assertTrue(
            all(item["status"] == "disabled" for item in report["passes"].values())
        )

    def test_separate_model_override_is_bounded_to_mechanics(self) -> None:
        with patch.dict(
            os.environ,
            {
                "CORTEX_BRAIN_MECHANICS_MODEL": "qwen3.7-plus",
                "CORTEX_BRAIN_MECHANICS_TIMEOUT_SECONDS": "120",
            },
            clear=False,
        ):
            overridden = brain_mechanics_config(self.config)

        self.assertEqual(overridden.model, "qwen3.7-plus")
        self.assertEqual(overridden.timeout_seconds, 120.0)
        self.assertEqual(self.config.model, "synthetic-mechanics")
        self.assertEqual(self.config.timeout_seconds, 5.0)

    def test_mechanics_provider_overrides_are_scoped_to_the_pass(self) -> None:
        with patch.dict(
            os.environ,
            {
                "CORTEX_BRAIN_MECHANICS_MODEL": "deepseek-v4.1-flash",
                "CORTEX_BRAIN_MECHANICS_ENDPOINT": "https://opencode.ai/zen/go/v1/chat/completions",
                "CORTEX_BRAIN_MECHANICS_API_KEY_ENV": "OPENCODE_GO_API_KEY",
            },
            clear=False,
        ):
            overridden = brain_mechanics_config(self.config)

        self.assertEqual(overridden.model, "deepseek-v4.1-flash")
        self.assertEqual(
            overridden.endpoint, "https://opencode.ai/zen/go/v1/chat/completions"
        )
        self.assertEqual(overridden.api_key_env, "OPENCODE_GO_API_KEY")
        # The admission judge's own provider stays untouched.
        self.assertEqual(self.config.model, "synthetic-mechanics")
        self.assertEqual(self.config.endpoint, "http://127.0.0.1:9999/v1/chat/completions")
        self.assertEqual(self.config.api_key_env, "")

    def test_invalid_mechanics_timeout_is_rejected(self) -> None:
        with patch.dict(
            os.environ,
            {"CORTEX_BRAIN_MECHANICS_TIMEOUT_SECONDS": "forever"},
            clear=False,
        ):
            with self.assertRaisesRegex(ValueError, "must be numeric"):
                brain_mechanics_config(self.config)

    def test_due_pass_is_reserved_once_and_always_stays_shadow(self) -> None:
        env = {
            "CORTEX_AUTO_JUDGE_RECONSOLIDATE": "false",
            "CORTEX_AUTO_JUDGE_PRUNE": "true",
            "CORTEX_AUTO_JUDGE_CONSOLIDATE": "false",
            "CORTEX_AUTO_JUDGE_SCHEMAS": "false",
            "CORTEX_AUTO_JUDGE_TUNE_WEIGHTS": "false",
        }
        with (
            patch.dict(os.environ, env, clear=False),
            patch(
                "cortex.brain_mechanics.run_adaptive_pruning",
                return_value={"mode": "shadow", "proposals": 1},
            ) as pruning,
        ):
            first = run_due_brain_mechanics(self.store, self.config)
            second = run_due_brain_mechanics(self.store, self.config)

        self.assertEqual(first["passes"]["pruning"]["status"], "completed")
        self.assertEqual(first["passes"]["pruning"]["result"]["mode"], "shadow")
        self.assertEqual(second["passes"]["pruning"]["status"], "not_due")
        self.assertEqual(pruning.call_count, 1)
        self.assertFalse(pruning.call_args.kwargs["apply"])

    def test_shadow_pruning_does_not_need_the_judge_global_switch(self) -> None:
        # `config.enabled` false made the pass return before it even queried candidates, so it wrote
        # no run row for six weeks and nothing reported that it had stopped. Shadow cannot change a
        # memory, so its own flag is enough to run it.
        env = {
            "CORTEX_AUTO_JUDGE_RECONSOLIDATE": "false",
            "CORTEX_AUTO_JUDGE_PRUNE": "true",
            "CORTEX_AUTO_JUDGE_CONSOLIDATE": "false",
            "CORTEX_AUTO_JUDGE_SCHEMAS": "false",
            "CORTEX_AUTO_JUDGE_TUNE_WEIGHTS": "false",
        }
        disabled = replace(self.config, enabled=False)
        with (
            patch.dict(os.environ, env, clear=False),
            patch(
                "cortex.brain_mechanics.run_adaptive_pruning",
                return_value={"mode": "shadow", "selected": 12},
            ) as pruning,
        ):
            report = run_due_brain_mechanics(self.store, disabled)

        self.assertEqual(report["passes"]["pruning"]["status"], "completed")
        passed_config = pruning.call_args.args[1]
        self.assertTrue(passed_config.enabled, "the pruning pass receives an enabled config")
        self.assertFalse(pruning.call_args.kwargs["apply"], "and it stays shadow-only")

    def test_schema_scheduler_waits_for_a_completed_sleep_cycle(self) -> None:
        env = {
            "CORTEX_AUTO_JUDGE_RECONSOLIDATE": "false",
            "CORTEX_AUTO_JUDGE_PRUNE": "false",
            "CORTEX_AUTO_JUDGE_CONSOLIDATE": "false",
            "CORTEX_AUTO_JUDGE_SCHEMAS": "true",
            "CORTEX_AUTO_JUDGE_TUNE_WEIGHTS": "false",
        }
        with (
            patch.dict(os.environ, env, clear=False),
            patch("cortex.brain_mechanics.run_schema_formation") as schemas,
        ):
            report = run_due_brain_mechanics(self.store, self.config)

        self.assertEqual(report["passes"]["schemas"]["status"], "awaiting_sleep")
        schemas.assert_not_called()

    def test_failed_pass_releases_claim_for_next_timer_tick(self) -> None:
        env = {
            "CORTEX_AUTO_JUDGE_RECONSOLIDATE": "false",
            "CORTEX_AUTO_JUDGE_PRUNE": "false",
            "CORTEX_AUTO_JUDGE_CONSOLIDATE": "true",
            "CORTEX_AUTO_JUDGE_SCHEMAS": "false",
            "CORTEX_AUTO_JUDGE_TUNE_WEIGHTS": "false",
        }
        with (
            patch.dict(os.environ, env, clear=False),
            patch(
                "cortex.brain_mechanics.run_semantic_consolidation",
                side_effect=[RuntimeError("synthetic failure"), {"mode": "shadow"}],
            ) as consolidation,
        ):
            first = run_due_brain_mechanics(self.store, self.config)
            second = run_due_brain_mechanics(self.store, self.config)

        self.assertEqual(first["passes"]["consolidation"]["status"], "failed")
        self.assertEqual(second["passes"]["consolidation"]["status"], "completed")
        self.assertEqual(consolidation.call_count, 2)


if __name__ == "__main__":
    unittest.main()
