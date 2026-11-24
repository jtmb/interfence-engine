"""Tests for offline evidence analysis; no runtime imports, model calls or GPU."""
import json
from pathlib import Path
import tempfile
import unittest
import audit_ornith_interval_failures as audit


class AuditTests(unittest.TestCase):
    def test_frozen_prompt_is_read_without_importing_benchmark_modules(self):
        prompt = audit.literal(audit.BENCHMARKS/'experiment.py', 'SHORT_PROMPT')
        prompt += audit.literal(audit.BENCHMARKS/'qwen36_performance_screen.py', 'EXPLICIT_CONTRACT')
        self.assertEqual(audit.sha(prompt.encode()), audit.PROMPT_SHA256)

    def test_all_new_counterexample_inputs_have_valid_endpoints(self):
        self.assertEqual(len(audit.CASES), 12)
        for _, base, cuts, expected in audit.CASES:
            self.assertTrue(all(lo <= hi for lo, hi in base+cuts))
            self.assertTrue(all(lo < hi for lo, hi in expected))

    def test_handwritten_control_passes_both_independent_checks(self):
        with tempfile.TemporaryDirectory(prefix='interval-audit-fixture-') as folder:
            path = Path(folder)/'control.py';path.write_text(audit.REFERENCE)
            self.assertTrue(all(row['passed'] for row in audit.probe(path)))
            result = audit.frozen_oracle(path)
            self.assertEqual(result['exit'], 0, result['stderr'])
            self.assertEqual(json.loads(result['stdout'])['randomized_cases'], 600)

    def test_semantic_failure_is_distinct_from_normalization(self):
        with tempfile.TemporaryDirectory(prefix='interval-audit-fixture-') as folder:
            path = Path(folder)/'wrong.py'
            path.write_text('def subtract_intervals(base, cuts):\n    return []\n')
            rows = {row['case']: row for row in audit.probe(path)}
            self.assertFalse(rows['internal-cut']['semantic_correct'])
            self.assertTrue(rows['internal-cut']['normalized'])
            path.write_text('def subtract_intervals(base, cuts):\n    return [(1, 0)]\n')
            rows = {row['case']: row for row in audit.probe(path)}
            self.assertTrue(rows['covering-cut']['semantic_correct'])
            self.assertFalse(rows['covering-cut']['normalized'])

    def test_untrusted_import_is_rejected_in_isolated_child(self):
        with tempfile.TemporaryDirectory(prefix='interval-audit-fixture-') as folder:
            path = Path(folder)/'wrong.py';path.write_text('import os\n')
            with self.assertRaisesRegex(RuntimeError,'permits no imports'):
                audit.probe(path)


if __name__ == '__main__':
    unittest.main()
