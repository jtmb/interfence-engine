"""CPU-only no-cherry-picking checks for native workflow comparisons."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from native_review_comparison import evaluate


class NativeReviewComparisonTests(unittest.TestCase):
    def fixture(self):
        rows=[]
        for placement in ('initial-system','post-test-system','post-test-system','initial-system'):
            candidate=placement=='initial-system'
            rows.append({'status':'passed','retired':True,'independent_passed':True,
                'assessment':{'final_marker':True,'tool_errors':0},'guard_settings_unchanged':True,
                'protected_runtime_unchanged':True,'fixture_protected_unchanged':True,
                'wire_parameters_verified':True,'context_isolation_verified':True,
                'declaration':{'model':'registered','marker':'frozen','fixture_prompt_sha256':'same',
                    'independent_verifier_sha256':'same','protected_runtime':{'profile':'same'},
                    'reference_fixture_sha256':'same','protected_fixture':dict.fromkeys(('README.md','test_events.py','read-marker.txt'),'same'),
                    'review_placement':placement,'maximum_completion_requests':10,'maximum_output_tokens_each':8192,
                    'maximum_final_self_corrections':1,'maximum_contract_review_reminders':1},
                'workflow_seconds':50 if candidate else 80,'final_native_timings':[{'timings':{
                    'prompt_n':6000 if candidate else 12000,'prompt_ms':20000 if candidate else 40000,
                    'predicted_ms':20000},'usage':{'completion_tokens':1000}}]})
        return rows

    def test_two_fresh_pairs_can_qualify_task_time_but_never_kernel_tps(self):
        result=evaluate(self.fixture())
        self.assertTrue(result['prefill_work_reduction_qualified']);self.assertTrue(result['workflow_latency_improvement_qualified'])
        self.assertFalse(result['native_kernel_tps_improvement_claimed'])

    def test_any_failed_changed_missing_or_regressing_position_prevents_promotion(self):
        for field,value in [('status','failed'),('independent_passed',False),('retired',False)]:
            rows=self.fixture();rows[2][field]=value
            with self.assertRaises(ValueError):evaluate(rows)
        rows=self.fixture();rows[1]['declaration']['marker']='different'
        with self.assertRaises(ValueError):evaluate(rows)
        with self.assertRaises(ValueError):evaluate(self.fixture()[:3])
        rows=self.fixture();rows[3]['workflow_seconds']=90
        self.assertFalse(evaluate(rows)['workflow_latency_improvement_qualified'])


if __name__=='__main__':unittest.main()
