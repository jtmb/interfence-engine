"""Prompt-cache suite registration and prompt contracts; no model load."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import benchmark_registry as registry


class PromptCacheSuiteTests(unittest.TestCase):
    def test_suite_is_registered_and_model_agnostic(self):
        suite = registry.SUITES["prompt-cache-v1"]
        self.assertEqual(suite.name, "Prompt cache · multi-turn TTFT")
        self.assertEqual(suite.max_samples, 4)
        self.assertEqual(suite.count_label, "Turns/model")
        self.assertIsNone(suite.dataset)
        self.assertIn("text_chat", suite.requirements)
        document = suite.document()
        self.assertTrue(document["scored"])

    def test_prompt_is_long_repeatable_and_scores_ok(self):
        suite = registry.SUITES["prompt-cache-v1"]
        first = suite.make_prompt({})
        second = suite.make_prompt({})
        self.assertEqual(first, second)
        self.assertGreater(len(first), 40000)
        self.assertIn("Reply with exactly OK.", first)
        self.assertTrue(suite.evaluate("OK", None))
        self.assertFalse(suite.evaluate("not ok", None))

    def test_existing_suites_unchanged(self):
        for suite in ("speed-v1", "mmlu-0shot-v1", "gsm8k-0shot-v1"):
            self.assertIn(suite, registry.SUITES)


if __name__ == "__main__":
    unittest.main()
