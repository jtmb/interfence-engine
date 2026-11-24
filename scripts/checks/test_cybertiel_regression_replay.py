"""Focused synthetic contracts for the finite CyberTiel regression driver; no model load."""
import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS / "runtime"))
sys.path.insert(0, str(SCRIPTS / "benchmarks"))

import benchmark_registry
import benchmark_service
import cybertiel_model as model
import cybertiel_regression_replay as replay
import qwen36_allocation_guard as guard


class CandidateTests(unittest.TestCase):
    def test_every_candidate_is_a_finite_single_parameter_child(self):
        for candidate in model.REGRESSION_CANDIDATES:
            plan = model.regression_candidate_plan(candidate, port=19083)
            base = model.managed_candidate_plan(model.REGRESSION_CANDIDATES[candidate][0])
            changed = {key for key in plan if key not in ("port", "purpose", "regression_candidate_id",
                                                          "regression_base_identity", "managed_profile_id")
                       and plan.get(key) != base.get(key)}
            if candidate in ("historical-8k", "current-8k", "current-12k",
                             "current-cache-8k", "current-cache-15k"):
                self.assertEqual(changed, set())
            else:
                self.assertTrue(changed)
                if not candidate.startswith("cpu18-"):
                    self.assertLessEqual(len(changed), 1)
            self.assertEqual(plan["regression_candidate_id"], candidate)

    def test_unknown_candidate_is_rejected(self):
        with self.assertRaises(guard.GuardError):
            model.regression_candidate_plan("not-a-candidate")

    def test_verifier_accepts_exact_candidate_and_rejects_mutation(self):
        plan = model.regression_candidate_plan("t12-b12", port=19083)
        model.verify_artifact(plan)
        plan["argv"][plan["argv"].index("--threads") + 1] = "16"
        with self.assertRaises(guard.GuardError):
            model.verify_artifact(plan)


class MetricTests(unittest.TestCase):
    def case(self, predicted_n, predicted_ms, prompt_n, prompt_ms, cache_n):
        return {"finish": "stop", "request_id": "r", "output_tokens": predicted_n,
                "decode_seconds": predicted_ms / 1000.0, "prefill_tps": None,
                "predicted_n": predicted_n, "predicted_ms": predicted_ms,
                "prompt_n": prompt_n, "prompt_ms": prompt_ms, "cache_n": cache_n,
                "correct": None, "wall_seconds": 1.0, "ttft_seconds": 0.1}

    def test_native_metrics_use_n_minus_one_and_keep_legacy_raw(self):
        rows = [self.case(3, 1000, 100, 1000, 0), self.case(3, 1000, 4, 1000, 96)]
        result = benchmark_service.aggregate(rows, 2, "speed-v1")
        self.assertAlmostEqual(result["native_decode_steps"], 4.0)
        self.assertAlmostEqual(result["native_decode_tps"], 2.0)
        self.assertAlmostEqual(result["native_prefill_tps"], 52.0)
        self.assertAlmostEqual(result["raw_tps"], 3.0)
        self.assertEqual(result["cache_reused_tokens"], 96.0)
        self.assertEqual(result["cold_cases"], 1)
        self.assertEqual(result["warm_cases"], 1)
        self.assertEqual(result["metrics_version"], 2)

    def test_adapter_retains_raw_timing_and_cache_fields(self):
        adapter = benchmark_registry.OpenAIChatAdapter("llamacpp")
        event = adapter.event({"id": "r", "choices": [{"delta": {"content": "x"}, "finish_reason": "stop"}],
                               "timings": {"predicted_n": 3, "predicted_ms": 1000,
                                           "predicted_per_second": 2, "prompt_n": 100,
                                           "prompt_ms": 100, "cache_n": 96,
                                           "draft_n": 4, "draft_n_accepted": 3},
                               "usage": {"prompt_tokens": 100, "completion_tokens": 3}})
        self.assertEqual(event["predicted_n"], 3.0)
        self.assertEqual(event["predicted_ms"], 1000.0)
        self.assertEqual(event["cache_n"], 96.0)
        self.assertEqual(event["draft_n_accepted"], 3.0)


class DriverTests(unittest.TestCase):
    def test_declare_prepare_and_schedule_without_model(self):
        with tempfile.TemporaryDirectory() as temporary:
            run = Path(temporary) / "run"
            with contextlib.redirect_stdout(io.StringIO()):
                replay.declare(str(run))
                replay.prepare_inputs(str(run / "manifest.json"), True)
                replay.schedule(str(run / "manifest.json"))
            manifest = json.loads((run / "manifest.json").read_text())
            self.assertTrue(manifest["sealed"])
            self.assertEqual(set(manifest["fixtures"]), set(replay.FIXTURES))
            for name, digest in manifest["fixtures"].items():
                self.assertEqual(replay.fixture_hash(name), digest)

    def test_unsealed_manifest_cannot_run(self):
        with tempfile.TemporaryDirectory() as temporary:
            run = Path(temporary) / "run"
            with contextlib.redirect_stdout(io.StringIO()):
                replay.declare(str(run))
            with self.assertRaises(SystemExit):
                replay.run_arm(str(run / "manifest.json"), "current-8k", False)

    def test_rollback_refuses_concurrent_change(self):
        with tempfile.TemporaryDirectory() as temporary:
            target = Path(temporary) / "catalog.json"
            target.write_text("before")
            receipt = Path(temporary) / "activation.json"
            receipt.write_text(json.dumps({"before": {str(target): "expected-before"},
                                           "after": {str(target): "expected-after"}}))
            with self.assertRaises(SystemExit):
                replay.rollback(str(receipt))


if __name__ == "__main__":
    unittest.main()
