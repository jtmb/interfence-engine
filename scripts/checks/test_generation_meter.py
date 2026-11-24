"""No inference: exercise real token metadata and partial network framing."""
import json
from pathlib import Path
import sys
import unittest
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'runtime'))
from generation_meter import GenerationMeter


class MeterTests(unittest.TestCase):
    def test_mtp_multi_token_chunks_count_tokens_not_chunks_and_exclude_prefill(self):
        now = [100]
        meter = GenerationMeter(lambda: now[0])
        event = {'choices': [{'delta': {'content': 'multiple tokens'},
                             'logprobs': {'content': [{}, {}, {}]}}]}
        raw = b'data: '+json.dumps(event).encode()+b'\n\n'
        meter.observe(raw[:17]); meter.observe(raw[17:])
        self.assertIsNone(meter.snapshot(True)['tok_s'])
        now[0] += .02
        meter.observe(raw)
        self.assertAlmostEqual(meter.snapshot(True)['tok_s'], 150)
        self.assertIsNone(meter.snapshot(False)['tok_s'])
        now[0] += 4
        self.assertIsNone(meter.snapshot(True)['tok_s'])

    def test_engine_timings_override_and_missing_token_counts_never_estimate(self):
        meter = GenerationMeter()
        meter.event({'choices': [{'delta': {'content': 'a long text fragment'}}]})
        self.assertIsNone(meter.snapshot(True)['tok_s'])
        meter.event({'timings': {'predicted_per_second': 151.5}})
        self.assertEqual(meter.snapshot(True)['tok_s'], 151.5)
        meter.reset()
        self.assertEqual(meter.snapshot(True)['state'], 'reading')


if __name__ == '__main__': unittest.main()
