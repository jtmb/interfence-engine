"""Synthetic evidence tests; no model, engine import, GPU or protected prompts."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'benchmarks'))
from analyze import compare, summarize
from run import toronto_stamp

OUTPUT = Path(r'D:\Codex\strata')


class EvidenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory(prefix='analysis-tests-', dir=OUTPUT)
        cls.base = Path(cls.tmp.name)
        if cls.base.resolve().parent != OUTPUT:
            raise RuntimeError('Test output escaped owned root')

    @classmethod
    def tearDownClass(cls):
        size = sum(p.stat().st_size for p in cls.base.rglob('*') if p.is_file())
        receipt = {'removed': [{'path': str(cls.base), 'bytes': size}],
                   'regeneration': 'python -B scripts/checks/test_benchmark_analysis.py',
                   'scope': 'Synthetic test-only JSON created by this process; source and real runs untouched'}
        cls.tmp.cleanup()
        target = OUTPUT / 'evidence' / f'{toronto_stamp()}_benchmark-analysis-tests-cleanup.json'
        with target.open('x', encoding='utf-8') as handle:
            json.dump(receipt, handle, indent=2)

    def fixture(self, name='control', variant='baseline', rate=50):
        path = self.base / self.id().split('.')[-1] / name
        path.mkdir(parents=True)
        manifest = {'run_id': name, 'date': '2026-10-28', 'timezone': 'America/Toronto',
                    'variant': variant, 'task': 'intervals', 'repeat': 2,
                    'source_sha256': {k: 'same-hash' for k in ('run.py', 'experiment.py', 'workloads.py',
                        r'verifiers\verify_intervals.py', r'verifiers\verify_graph_independent.py',
                        r'verifiers\verify_cache_independent.py', r'verifiers\check_context_keys.py')},
                    'profile_sha256': 'profile', 'fixture_sha256': 'fixture', 'engine_sha256': 'engine'}
        requests = []
        for i in range(2):
            requests.append({'usage': {'prompt_tokens': 127955, 'completion_tokens': 500, 'total_tokens': 128455},
                             'engine_request': {'id': str(i), 'prompt_tokens': 127955, 'output_tokens': 500,
                                                'decode_ms': 500000 / rate},
                             'verification': {'exit': 0, 'stdout': '{"passed":true}'},
                             'recall': [True, True, True], 'ordered_retrieval_correct': True,
                             'occupied_context_valid': True, 'finish_reasons': ['stop'],
                             'promptSHA256': 'prompt', 'ttft_s': 100 if i == 0 else .2})
        args = ['--spec', '6' if variant == 'spec6' else '4']
        raw = {'requests': requests, 'promptSHA256': 'prompt', 'engineSHA256': 'engine',
               'status': 'completed-measurement', 'server_stopped': True, 'children_after_unload': [],
               'samples': [{'available': 3 * 2**30, 'processes': [{'name': 'strata.exe', 'rss': 20 * 2**30, 'private': 16 * 2**30}]}],
               'load_wall_s': 12, 'config': {'args': args, 'env': {'safe': '0'}, 'log': str(path)}}
        self.write(path, 'manifest.json', manifest)
        self.write(path, f'strata-{name}.json', raw)
        self.write(path, 'cleanup.json', {'installed_profile_unchanged': True})
        return path, raw

    @staticmethod
    def write(path, name, value):
        (path / name).write_text(json.dumps(value))

    def altered(self, change):
        path, raw = self.fixture()
        change(raw)
        self.write(path, 'strata-control.json', raw)
        return summarize(path)

    def test_complete_pooled_rate(self):
        path, _ = self.fixture()
        self.assertEqual(summarize(path)['correct_coding_tps'], 50)

    def test_one_failure_invalidates_whole_run(self):
        result = self.altered(lambda d: d['requests'][1]['verification'].update(exit=1))
        self.assertIsNone(result['correct_coding_tps'])

    def test_reused_timing_id_rejected(self):
        result = self.altered(lambda d: d['requests'][1]['engine_request'].update(id='0'))
        self.assertIsNone(result['correct_coding_tps'])

    def test_token_mismatch_rejected(self):
        result = self.altered(lambda d: d['requests'][1]['engine_request'].update(output_tokens=999))
        self.assertIsNone(result['correct_coding_tps'])

    def test_truncated_answer_rejected(self):
        result = self.altered(lambda d: d['requests'][1].update(finish_reasons=['length']))
        self.assertIsNone(result['correct_coding_tps'])

    def test_context_overflow_rejected(self):
        result = self.altered(lambda d: d['requests'][1]['usage'].update(total_tokens=131073))
        self.assertIsNone(result['correct_coding_tps'])

    def test_reasoning_not_counted_as_code(self):
        result = self.altered(lambda d: d['requests'][1].update(reasoning_text='thinking'))
        self.assertIsNone(result['correct_coding_tps'])

    def test_unretired_process_rejected(self):
        result = self.altered(lambda d: d.update(server_stopped=False))
        self.assertIsNone(result['correct_coding_tps'])

    def test_matched_candidate_shows_tradeoffs(self):
        left, _ = self.fixture()
        right, _ = self.fixture('candidate', 'spec6', rate=60)
        result = compare(left, right)
        self.assertAlmostEqual(result['pooled_gain_percent'], 20)
        self.assertEqual(result['tradeoffs']['peak_private_gib']['delta'], 0)

    def test_hidden_environment_change_rejected(self):
        left, _ = self.fixture()
        right, data = self.fixture('candidate', 'spec6', rate=60)
        data['config']['env']['safe'] = '1'
        self.write(right, 'strata-candidate.json', data)
        with self.assertRaisesRegex(ValueError, 'configuration'):
            compare(left, right)

    def test_missing_harness_identity_rejected(self):
        left, _ = self.fixture()
        right, _ = self.fixture('candidate', 'spec6', rate=60)
        manifest = json.loads((right / 'manifest.json').read_text())
        manifest['source_sha256'].pop('experiment.py')
        self.write(right, 'manifest.json', manifest)
        with self.assertRaisesRegex(ValueError, 'source changed'):
            compare(left, right)

    def test_engine_manifest_mismatch_rejected(self):
        result = self.altered(lambda d: d.update(engineSHA256='different-engine'))
        self.assertIsNone(result['correct_coding_tps'])


if __name__ == '__main__':
    unittest.main()
