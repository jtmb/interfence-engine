"""Pure saved pair/refusal tests; no native runtime or GPU work."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from analyze_vulkan_working_set import PHASES,analyze


class VulkanWorkingSetAnalysisTests(unittest.TestCase):
    def fixture(self):
        rows=[]
        for pid,arm in enumerate(('ordinary','bounded'),1):
            owner={'pid':pid,'created':1,'exe':'fixture.exe'}
            phases=[{'native':{'phase':name},'host':{'at':i+1,'committed_bytes':10000-i*10},
                'process_memory':{'private':100,'wset':80-i},'gpu':{'identity':owner,
                    'local':{'available':True,'current_usage_bytes':100},'nonlocal':{'available':True,'current_usage_bytes':0}}}
                for i,name in enumerate(PHASES)]
            rows.append({'arm':arm,'status':'passed','job_retired':True,'ownership':owner,'phases':phases,
                'native_result':{'passed':True,'payload_bytes':512*2**20,'complete_gpu_byte_checks':4,'original_limits_restored':True}})
        return {'status':'passed_synthetic_gpu_copy_and_working_set_pair_not_model_or_speed','positions':rows}

    def test_signed_movement_is_not_a_model_or_speed_claim(self):
        value=analyze(self.fixture());self.assertFalse(value['qualified_model_fix_or_speed_gain'])
        self.assertEqual(value['positions'][0]['policy_step']['host_commit_delta_bytes'],-10)

    def test_incomplete_data_retirement_unknown_gpu_or_changed_owner_refuse(self):
        for mutate in (lambda r:r.update(job_retired=False),lambda r:r['native_result'].update(complete_gpu_byte_checks=3),
                lambda r:r['phases'][0]['gpu']['local'].update(available=False),
                lambda r:r['phases'].pop(),lambda r:r.update(status='failed')):
            value=self.fixture();mutate(value['positions'][1])
            with self.assertRaises(ValueError):analyze(value)

    def test_coarse_equal_adjacent_ticks_need_positive_window_and_ordered_protocol(self):
        value=self.fixture();value['positions'][0]['phases'][2]['host']['at']=2
        self.assertFalse(analyze(value)['qualified_model_fix_or_speed_gain'])
        for times in ([1]*9,[1,2,1,4,5,6,7,8,9]):
            value=self.fixture()
            for phase,at in zip(value['positions'][0]['phases'],times):phase['host']['at']=at
            with self.assertRaises(ValueError):analyze(value)


if __name__=='__main__':unittest.main()
