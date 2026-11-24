"""Pure saved-resource identity/correlation/refusal checks; no runtime or GPU."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from analyze_resource_probe import analyze


class ResourceAnalysisTests(unittest.TestCase):
    def fixture(self):
        owner={'pid':12,'created':1,'exe':'owned.exe'}
        result={'status':'passed','retired':True,'engine_owner':owner,'declaration':{'gpu_budget_luid_high_low':[0,42]}}
        frames=[{'phase':phase,'at':i+1,'sampled_pages':10,'valid_sampled_pages':8,'cpu':{'user':i*2,'system':i},
            'process_memory':{'num_page_faults':i*100,'wset':4096},'io':{'read_bytes':0}}
            for i,phase in enumerate(('before_request','first_token','after_request'))]
        samples=[{**row,'host':{'available_ram_bytes':10000}} for row in frames]
        def group(usage):return {'available':True,'budget_bytes':100,'current_usage_bytes':usage,
            'current_reservation_bytes':0,'available_for_reservation_bytes':0}
        gpu=[{'at':i+1,'identity':dict(owner),'adapter_luid_high_low':[0,42],'physical_adapter_index':0,'query_seconds':.001,
            'local':group(usage),'nonlocal':group(20)} for i,usage in enumerate((80,120,90))]
        observation={'identity':dict(owner),'error':None,'worker_retired':True,'frames':frames,'samples':samples,
            'gpu_budget_samples':gpu,'selection':{'sampled_pages':10},'target_memory_mutations':False}
        return result,observation

    def test_accounting_is_not_a_model_page_migration_claim(self):
        result,observation=self.fixture();value=analyze(result,observation)
        self.assertEqual(value['local_usage_first_last_bytes'],[80,90])
        self.assertEqual(value['local_usage_min_max_bytes'],[80,120]);self.assertEqual(value['local_over_budget_samples'],1)
        self.assertEqual(value['local_budget_min_max_bytes'],[100,100])
        self.assertEqual(value['local_usage_minus_budget_min_max_bytes'],[-20,20])
        self.assertFalse(value['physical_model_page_migration_proven'])
        self.assertEqual(value['maximum_cpu_gpu_sample_skew_seconds'],0)

    def test_wrong_owner_unknown_binding_gap_and_failed_results_refuse(self):
        for change in (lambda r,o:r.update(status='failed'),lambda r,o:o['identity'].update(created=99),
                lambda r,o:o['gpu_budget_samples'][1].update(adapter_luid_high_low=[0,43]),
                lambda r,o:o['gpu_budget_samples'][1]['local'].update(available=False),
                lambda r,o:o['gpu_budget_samples'][1]['local'].update(current_usage_bytes=-1),
                lambda r,o:o['gpu_budget_samples'][1].update(at=1),
                lambda r,o:o.update(samples=o['samples'][:1])):
            result,observation=copy.deepcopy(self.fixture());change(result,observation)
            with self.assertRaises(ValueError):analyze(result,observation)


if __name__=='__main__':unittest.main()
