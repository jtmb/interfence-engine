"""IHM AB/BA decision logic on synthetic reports; no model, GPU or network."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
import ihm_abba  # noqa: E402


def report(tps, correct=True, stopped=False, run_id='r'):
    rows = [{'prompt': prompt, 'repeat': 0, 'finish': 'stop', 'correct': correct, 'prompt_n': 50,
             'prefill_tps': 100.0, 'predicted_n': 100, 'predicted_ms': 100 / tps * 1000, 'decode_tps': tps}
            for prompt in ('arith', 'code', 'recall')]
    out = {'run_id': run_id, 'prompts': rows, 'min_available_bytes': 2**30, 'load_s': 20.0}
    if stopped:
        out['stopped_by_guard'] = {'reason': 'ram_floor'}
    return out


def positions(a1, b1, b2, a2):
    return [('A', a1), ('B', b1), ('B', b2), ('A', a2)]


class AbbaDecisionTests(unittest.TestCase):
    def test_candidate_qualifies_and_improves(self):
        result = ihm_abba.analyse(positions(report(20), report(36), report(35), report(21)))
        self.assertTrue(result['decision']['candidate_qualifies_at_target'])
        self.assertTrue(result['decision']['candidate_improves_on_control'])
        self.assertAlmostEqual(result['arms']['B']['pooled_decode_tps'], 2 / (1 / 36 + 1 / 35), places=6)
        self.assertGreater(result['paired_geometric_ratio_b_over_a'], 1.6)

    def test_one_slow_candidate_position_fails_the_target(self):
        result = ihm_abba.analyse(positions(report(20), report(36), report(29.9), report(21)))
        self.assertFalse(result['decision']['candidate_qualifies_at_target'])

    def test_guard_stop_or_wrong_answer_fails(self):
        stopped = ihm_abba.analyse(positions(report(20), report(36), report(35, stopped=True), report(21)))
        self.assertFalse(stopped['decision']['candidate_qualifies_at_target'])
        self.assertFalse(stopped['decision']['candidate_improves_on_control'])
        wrong = ihm_abba.analyse(positions(report(20), report(36, correct=False), report(35), report(21)))
        self.assertFalse(wrong['decision']['candidate_qualifies_at_target'])

    def test_under_five_percent_is_not_an_improvement(self):
        result = ihm_abba.analyse(positions(report(34), report(35), report(35), report(34)))
        self.assertTrue(result['decision']['candidate_qualifies_at_target'])
        self.assertFalse(result['decision']['candidate_improves_on_control'])

    def test_refused_position_counts_as_stopped(self):
        result = ihm_abba.analyse(positions(report(20), {'refused': 'x', 'prompts': []}, report(35), report(21)))
        self.assertFalse(result['decision']['candidate_qualifies_at_target'])


if __name__ == '__main__':
    unittest.main()
