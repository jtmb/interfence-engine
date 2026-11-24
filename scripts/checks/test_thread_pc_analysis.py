"""Pure saved-PC accounting; no model, snapshot API or runtime imports."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from analyze_thread_pcs import analyze


class ThreadPcAnalysisTests(unittest.TestCase):
    def fixture(self):
        return {'error':None,'thread_pc_observation':{'error':None,'worker_retired':True,'capture_flags':0x180,
            'context_flags':0x100001,'frames':[{'at':i+1,'capture_seconds':.001,'threads':[
                {'thread_id':10,'thread_created_ticks':100,'pc':0x1010,'module':r'\Device\Volume\cpu.dll',
                    'module_offset':16,'user_ticks':i*10000000,'system_ticks':i*2000000},
                {'thread_id':20,'thread_created_ticks':200,'pc':0x2020,'module':None,
                    'module_offset':None,'user_ticks':0,'system_ticks':0}]} for i in range(3)]}}

    def test_waiting_pc_counts_are_separate_from_independent_cpu_deltas(self):
        value=analyze(self.fixture())
        self.assertEqual(value['observed_thread_user_system_seconds'],[2,.4])
        self.assertEqual(value['module_observation_counts'],{'cpu.dll':3,'unknown':3})
        self.assertEqual(value['pc_counts_at_end_of_intervals_with_thread_cpu_growth'],
            [{'module':'cpu.dll','module_offset':16,'observations':2}])
        self.assertIn('not CPU-weighted',value['scope'])

    def test_incomplete_reset_duplicate_and_scope_changes_refuse(self):
        for change in (lambda p:p.update(error='capture failed'),lambda p:p.update(worker_retired=False),
                lambda p:p.update(capture_flags=0x181),lambda p:p['frames'][1].update(at=1),
                lambda p:p['frames'][1]['threads'][0].update(user_ticks=-1),
                lambda p:p['frames'][1]['threads'].append(copy.deepcopy(p['frames'][1]['threads'][0]))):
            value=self.fixture();change(value['thread_pc_observation'])
            with self.assertRaises(ValueError):analyze(value)


if __name__=='__main__':unittest.main()
