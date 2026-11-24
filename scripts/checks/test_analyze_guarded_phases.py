"""Pure saved-counter ownership, phase coverage and reset refusal checks."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from analyze_guarded_phases import analyze


class GuardPhaseTests(unittest.TestCase):
    def fixture(self):
        owner={'pid':10,'created':1,'exe':'Owned.exe'}
        result={'status':'passed','retired':True,'engine_owner':owner,'requests':[{'correct':True,'finish':'stop',
            'request_id':'unique','started_monotonic':1,'first_token_monotonic':11,'finished_monotonic':21}]}
        report={'retired':True,'action_worker_retired':True,'telemetry_worker_retired':True,'ownership':{**owner,'exe':'owned.exe'},
            'samples':[{'at':i,'pages_input':2,'owned_process_memory':{'num_page_faults':i*10,'wset':100,'private':200}} for i in range(1,22)]}
        return result,report

    def test_counter_deltas_use_only_complete_inside_phase_windows(self):
        result,report=self.fixture();value=analyze(result,report)
        for phase in value['requests'][0]['phases']:
            self.assertEqual(phase['process_fault_delta_including_soft'],100)
            self.assertEqual(phase['process_faults_per_second'],10)
            self.assertEqual(phase['inside_phase_coverage_fraction'],1)

    def test_wrong_owner_partial_coverage_and_counter_reset_refuse(self):
        changes=[lambda r:r['ownership'].update(pid=11),lambda r:r.update(retired=False),
            lambda r:r['samples'][5]['owned_process_memory'].update(num_page_faults=0),
            lambda r:r.update(samples=r['samples'][3:]),lambda r:r['samples'][5].update(at=0)]
        for change in changes:
            result,report=copy.deepcopy(self.fixture());change(report)
            with self.assertRaises(ValueError):analyze(result,report)


if __name__=='__main__':unittest.main()
