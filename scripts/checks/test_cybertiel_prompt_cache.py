"""Prompt-cache managed identity contracts; no model load."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import cybertiel_model as model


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


if __name__ == "__main__":
    unittest.main()
