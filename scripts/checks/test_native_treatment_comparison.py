"""Saved-result admission only; no model/server/runtime imports."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from native_treatment_comparison import evaluate,openmp_wait_environment


class TreatmentComparisonTests(unittest.TestCase):
    def test_wait_adapter_reuses_matched_gates_and_requires_real_runtime_readback(self):
        rows=self.fixtures()
        for row,arm in zip(rows,('candidate','control','control','candidate')):
            candidate=arm=='candidate';row['sampler_backup_environment']={'expected':'1','observed':'1'}
            row['openmp_wait_observation']={'environment':{'KMP_BLOCKTIME':'0' if candidate else '200',
                'OMP_WAIT_POLICY':None,'KMP_SETTINGS':'1'},'explicit_blocktime_ms':0 if candidate else 'default',
                'native_blocktime_ms':0 if candidate else 200}
        self.assertTrue(evaluate(rows,validate_environment=openmp_wait_environment)['qualified'])
        rows[0]['openmp_wait_observation']['native_blocktime_ms']=200
        with self.assertRaises(ValueError):evaluate(rows,validate_environment=openmp_wait_environment)

    def fixtures(self):
        rows=[]
        for index,arm in enumerate(('candidate','control','control','candidate')):
            flag='1' if arm=='candidate' else None
            rows.append({'status':'passed','retired':True,'exact_engine_retired':True,'guard_settings_unchanged':True,
                'protected_files_unchanged':True,'frozen_reference_matched':True,'load_wall_seconds':30,
                'declaration':{'maximum_output_tokens_each':8192,'sources_sha256':{'runner':'same'},
                    'reference_inputs_sha256':'same','guard_settings_before':{'values':{'floor':200000000}}},
                'sampler_backup_environment':{'expected':flag,'observed':flag},'observed_native_modules_sha256':{'server':'same'},
                'engine_owner':{'pid':index+10,'created':index+1},
                'requests':[{'request_id':str(index),'content':'correct code','reasoning':'unchanged reasoning','finish':'stop',
                    'correct':True,'ordered_retrieval_correct':True,'oracle':{'exit':0},'wall_seconds':120,'ttft_seconds':20,
                    'usage':{'prompt_tokens':8538,'completion_tokens':6000},
                    'timings':{'prompt_n':8538,'predicted_n':6000,'predicted_ms':90000 if flag else 100000,
                        'prompt_ms':20000,'cache_n':0,'draft_n':6100,'draft_n_accepted':4000}}]})
        return rows

    def test_complete_identical_token_interleaved_gain_and_first_pair_are_distinct(self):
        rows=self.fixtures();self.assertTrue(evaluate(rows)['qualified'])
        partial=evaluate(rows[:2]);self.assertFalse(partial['qualified']);self.assertTrue(partial['first_pair_admits_second'])
        rows[0]['requests'][0]['timings']['predicted_ms']=105000
        self.assertFalse(evaluate(rows)['qualified']);self.assertFalse(evaluate(rows[:2])['first_pair_admits_second'])

    def test_failures_alias_binaries_policy_duplicate_or_output_changes_refuse(self):
        changes=[lambda r:r.update(status='failed'),lambda r:r.update(retired=False),
            lambda r:r['sampler_backup_environment'].update(observed='1'),
            lambda r:r['declaration']['sources_sha256'].update(runner='changed'),
            lambda r:r['declaration']['guard_settings_before']['values'].update(floor=0),
            lambda r:r['observed_native_modules_sha256'].update(server='other'),
            lambda r:r['engine_owner'].update(pid=10,created=1),
            lambda r:r['requests'][0].update(content='other correct answer'),
            lambda r:r['requests'][0].update(finish='length'),
            lambda r:r['requests'][0]['timings'].update(cache_n=1)]
        for change in changes:
            rows=copy.deepcopy(self.fixtures());change(rows[1])
            with self.assertRaises(ValueError):evaluate(rows)
        with self.assertRaises(ValueError):evaluate(self.fixtures()[:3])


if __name__=='__main__':unittest.main()
