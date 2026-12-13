"""Catalog-configurable backend read timeout for long prefill; no model load."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
from model_controller import Controller  # noqa: E402


def catalog(**extra):
    return {"default_model": "a", "models": {"a": {"name": "a", "profile": "a"}}, **extra}


class BackendReadTimeoutTests(unittest.TestCase):
    def test_default_is_unchanged(self):
        self.assertEqual(Controller(catalog(), object(), "k").backend_read_seconds, 600)

    def test_catalog_may_raise_it_within_bounds(self):
        self.assertEqual(Controller(catalog(backend_read_timeout_seconds=3600), object(), "k").backend_read_seconds, 3600)

    def test_out_of_bounds_or_non_integer_values_are_refused(self):
        for value in (0, 59, 7201, 600.0, "3600", True, None):
            with self.assertRaises(ValueError):
                Controller(catalog(backend_read_timeout_seconds=value), object(), "k")

    def test_the_proxy_uses_the_controller_value(self):
        source = (Path(__file__).resolve().parents[1] / "runtime" / "model_controller.py").read_text("utf-8")
        self.assertIn("timeout=controller.backend_read_seconds", source)
        self.assertNotIn("self.command, self.path, body, headers, timeout=600", source)


if __name__ == "__main__":
    unittest.main()
