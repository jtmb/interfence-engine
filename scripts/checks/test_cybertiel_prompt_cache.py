"""Prompt-cache managed identity contracts; no model load."""
import copy
from pathlib import Path
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
from allocation_adapters import COPIED_RESIDENCY_ADAPTER, argv_hash, prepare_interactive_allocation
import cybertiel_model as model
import guarded_qwen_backend as managed


class PromptCacheIdentityTests(unittest.TestCase):
    def test_new_identity_has_cache_and_historical_identities_do_not(self):
        cached = model.managed_profile(model.MANAGED_CACHE)
        args = cached["args"]
        self.assertEqual(cached["cybertiel_managed_profile"], "cpu16-mtp2-cpuvision-cache-v1")
        self.assertEqual(args[args.index("--cache-ram") + 1], "4096")
        self.assertEqual(args[args.index("--ctx-checkpoints") + 1], "8")
        for identity in (model.MANAGED_FAST, model.MANAGED_FALLBACK):
            old = model.managed_profile(identity)["args"]
            self.assertEqual(old[old.index("--cache-ram") + 1], "0")
            self.assertEqual(old[old.index("--ctx-checkpoints") + 1], "0")

    def test_cache_identity_reuses_accepted_cpu16_mtp2_cpuvision_placement(self):
        cached = model.managed_profile(model.MANAGED_CACHE)["args"]
        fast = model.managed_profile(model.MANAGED_FAST)["args"]

        def without_cache_values(args):
            result = []
            skip = False
            for value in args:
                if skip:
                    skip = False
                    continue
                if value in ("--cache-ram", "--ctx-checkpoints"):
                    result.append(value)
                    skip = True
                    continue
                result.append(value)
            return result

        self.assertEqual(without_cache_values(cached), without_cache_values(fast))
        self.assertEqual(cached[cached.index("--spec-draft-n-max") + 1], "2")
        self.assertEqual(cached[cached.index("--ubatch-size") + 1], "512")
        self.assertIn("--no-mmproj-offload", cached)
        self.assertIn("^blk\\.(0|1|2|3|4|5|6|7|8|9|10|11|12|13|14|15)\\.ffn_(gate|up)_exps\\.weight$=CPU", cached)

    def test_history_is_byte_identical(self):
        self.assertNotEqual(model.MANAGED_CACHE, model.MANAGED_FAST)
        self.assertEqual(model.managed_profile(model.MANAGED_FAST)["tradeoff"],
                         "BF16 image encoder on CPU; tight VRAM headroom;74.03TPS measured on8538-token coding prompts")

    def test_copied_ram_identity_preserves_fast_recipe_and_existing_guards(self):
        fast_profile = model.managed_profile(model.MANAGED_FASTEST)
        copied_profile = model.managed_profile(model.MANAGED_COPIED)
        self.assertEqual(copied_profile["args"], fast_profile["args"])
        fast = managed.GuardedQwen(fast_profile, model.NATIVE, 19082, Mock(), "fixture")
        candidate = managed.GuardedQwen(
            copied_profile, model.NATIVE, 19082, Mock(), "fixture"
        )
        self.assertNotIn("allocation_capabilities", fast.plan)
        self.assertNotIn("allocation_policy", fast.plan)
        self.assertEqual(candidate.plan["argv"], fast.plan["argv"])
        self.assertEqual(candidate.plan["exe"], fast.plan["exe"])
        self.assertEqual(candidate.guard_options, fast.guard_options)
        self.assertEqual(
            candidate.plan["allocation_capabilities"]["physical_residency_adapter"],
            COPIED_RESIDENCY_ADAPTER,
        )
        self.assertEqual(
            candidate.plan["allocation_policy"]["original_argv_sha256"],
            argv_hash(fast.plan["argv"]),
        )
        self.assertEqual(
            model.restore_copied_recipe(candidate.plan),
            model.runtime_plan(fast_profile, model.NATIVE, 19082),
        )
        args = candidate.plan["argv"]
        for flag, value in (
            ("--load-mode", "none"),
            ("--fit", "off"),
            ("--ctx-size", "131072"),
            ("--cache-type-k", "q8_0"),
            ("--cache-type-v", "q8_0"),
            ("--spec-type", "draft-mtp"),
            ("--spec-draft-n-max", "3"),
            ("--ubatch-size", "256"),
            ("--threads", "10"),
        ):
            self.assertEqual(args.count(flag), 1)
            self.assertEqual(args[args.index(flag) + 1], value)
        for flag in ("--no-host", "--no-repack", "--no-mmproj-offload"):
            self.assertEqual(args.count(flag), 1)
        with patch.object(
            model, "verify_rebar_memory_capability", return_value={"fixture": True}
        ) as rebar:
            model.verify_artifact(candidate.plan)
        rebar.assert_called_once_with()
        self.assertEqual(candidate.plan["rebar_memory_capability"], {"fixture": True})

    def test_copied_ram_refuses_noncanonical_and_nested_recipes(self):
        profile = model.managed_profile(model.MANAGED_COPIED)
        original = model.runtime_plan(profile, model.NATIVE, 19082)
        for changes in (
            {"placement_capabilities": {}},
            {"placement_policy": {}},
            {"native_workspace_adapter": {}},
            {"native_allocation_adapter": {}},
            {"benchmark_guard": {}},
            {"managed_profile_id": model.MANAGED_FASTEST},
            {"environment_overrides": {}},
            {"exe": "another-llama-server.exe"},
        ):
            modified = {**prepare_interactive_allocation(original), **changes}
            with (
                self.subTest(changes=changes),
                self.assertRaises(model.guard.GuardError),
            ):
                model.environment_for_plan(modified, {})
        forged = copy.deepcopy(original)
        forged["argv"][forged["argv"].index("--threads") + 1] = "4"
        with self.assertRaisesRegex(model.guard.GuardError, "exact canonical"):
            model.verify_artifact(prepare_interactive_allocation(forged))
        with self.assertRaisesRegex(
            model.guard.GuardError, "copied RAM allocation record"
        ):
            managed.GuardedQwen(
                profile, model.NATIVE, 19082, Mock(), "fixture", benchmark_seconds=900
            )


if __name__ == "__main__":
    unittest.main()
