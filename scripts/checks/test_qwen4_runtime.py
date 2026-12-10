"""CPU-only checks for the pinned Qwen4 plan. Never loads a model."""

import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))

import qwen4_runtime as runtime


class Qwen4PlanTests(unittest.TestCase):
    def test_reviewed_plan_is_pinned_and_mtp_is_off(self):
        config = runtime.profile()
        plan = runtime.runtime_plan(config, config["model_name"], 19082)
        self.assertEqual(plan["artifact_kind"], runtime.KIND)
        self.assertFalse(plan["mtp_enabled"])
        self.assertEqual(plan["mtp_depth"], 0)
        self.assertNotIn("--spec-draft-model", plan["argv"])
        self.assertEqual(plan["argv"][plan["argv"].index("--spec-type") + 1], "none")
        self.assertEqual(plan["context_capacity"], 131072)
        self.assertEqual(plan["target_kv"], "q8_0")
        # The resident PLE table is the single biggest speed decision.
        self.assertEqual(plan["argv"][plan["argv"].index("--load-mode") + 1], "none")
        self.assertEqual(plan["argv"][plan["argv"].index("--lazy-mode") + 1], "off")

    def test_verify_artifact_refuses_speculative_decoding(self):
        config = runtime.profile()
        plan = runtime.runtime_plan(config, config["model_name"], 19082)
        for field, value in (("mtp_enabled", True), ("mtp_depth", 3)):
            tampered = copy.deepcopy(plan)
            tampered[field] = value
            with self.assertRaisesRegex(RuntimeError, "speculative"):
                runtime.verify_artifact(tampered)

    def test_wrong_port_or_edited_argv_is_refused(self):
        config = runtime.profile()
        with self.assertRaisesRegex(RuntimeError, "binding"):
            runtime.runtime_plan(config, config["model_name"], 8082)
        tampered = copy.deepcopy(config)
        index = tampered["args"].index("--ctx-size") + 1
        tampered["args"][index] = "4096"
        with self.assertRaisesRegex(RuntimeError, "differs"):
            runtime.runtime_plan(tampered, config["model_name"], 19082)
        with self.assertRaisesRegex(RuntimeError, "alias"):
            runtime.runtime_plan(config, config["model_name"] + "-other", 19082)

    def test_expert_override_matches_the_reviewed_pattern(self):
        pattern = runtime.expert_override(15)
        self.assertTrue(pattern.startswith("per_layer_token_embd.weight=CPU,"))
        self.assertIn(
            r"^blk\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14)\.ffn_(gate|up)_exps\.weight$=CPU",
            pattern,
        )
        with self.assertRaisesRegex(RuntimeError, "expert split"):
            runtime.expert_override(41)

    def test_guarded_backend_dispatches_the_kind(self):
        import guarded_qwen_backend

        config = runtime.profile()
        plan = guarded_qwen_backend.runtime_plan(config, config["model_name"], 19082)
        self.assertEqual(plan["artifact_kind"], runtime.KIND)
        self.assertEqual(plan["expert_override"], runtime.expert_override())


if __name__ == "__main__":
    unittest.main()
