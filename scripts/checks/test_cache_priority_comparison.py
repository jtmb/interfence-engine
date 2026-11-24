"""Pure saved acceptance/refusal cases; no runtime, GPU or model work."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from cache_priority_comparison import evaluate
import test_native_treatment_comparison as fixtures


class CachePriorityComparisonTests(unittest.TestCase):
    def fixture(self):
        rows=fixtures.TreatmentComparisonTests().fixtures()
        for row,arm in zip(rows,('candidate','control','control','candidate')):
            row['sampler_backup_environment']={'expected':'1','observed':'1'}
            row['openmp_wait_observation']={'environment':{'KMP_BLOCKTIME':'0','OMP_WAIT_POLICY':None,'KMP_SETTINGS':'1'},
                'explicit_blocktime_ms':0,'native_blocktime_ms':0}
            level,value=('low','0.0') if arm=='candidate' else ('high','1.0')
            row['kv_memory_priority_observation']={'environment':{'GGML_VK_ENABLE_MEMORY_PRIORITY':'1',
                'GGML_VK_ENABLE_PAGEABLE_MEMORY':'1','LLAMA_KV_MEMORY_PRIORITY':level},
                'native_cache_owner_hints':[['Vulkan0',value],['Vulkan0',value]],'os_priority_or_residency_readback':False}
            row['observed_native_modules_sha256']={name:'a'*64 for name in
                ('llama.dll','llama-common.dll','llama-server-impl.dll','ggml-vulkan.dll','libomp.dll','ggml-cpu-haswell.dll')}
        return rows

    def test_first_pair_is_not_qualification_or_a_physical_residency_claim(self):
        rows=self.fixture();complete=evaluate(rows);first=evaluate(rows[:2])
        self.assertTrue(complete['qualified']);self.assertTrue(first['first_pair_admits_second'])
        self.assertFalse(first['qualified']);self.assertFalse(complete['os_priority_or_physical_page_readback'])
        self.assertFalse(complete['automatic_public_promotion'])

    def test_missing_changed_or_misrepresented_hint_and_common_cpu_settings_refuse(self):
        changes=[lambda r:r.pop('kv_memory_priority_observation'),
            lambda r:r['kv_memory_priority_observation']['environment'].update(LLAMA_KV_MEMORY_PRIORITY='low'),
            lambda r:r['kv_memory_priority_observation']['environment'].update(GGML_VK_ENABLE_PAGEABLE_MEMORY='0'),
            lambda r:r['kv_memory_priority_observation'].update(native_cache_owner_hints=[]),
            lambda r:r['kv_memory_priority_observation']['native_cache_owner_hints'][1].__setitem__(1,'0.0'),
            lambda r:r['kv_memory_priority_observation'].update(os_priority_or_residency_readback=True),
            lambda r:r['observed_native_modules_sha256'].pop('llama.dll'),
            lambda r:r['observed_native_modules_sha256'].pop('ggml-vulkan.dll'),
            lambda r:r['observed_native_modules_sha256'].update({'llama.dll':'not-a-sha'}),
            lambda r:r['kv_memory_priority_observation']['native_cache_owner_hints'].pop(),
            lambda r:r['openmp_wait_observation']['environment'].update(KMP_BLOCKTIME='200'),
            lambda r:r.update(status='failed')]
        for change in changes:
            rows=copy.deepcopy(self.fixture());change(rows[1])
            with self.assertRaises(ValueError):evaluate(rows)

    def test_finite_timing_and_unchanged_gain_gates(self):
        for value in (None,False,0,-1,float('nan'),float('inf')):
            rows=self.fixture();rows[0]['requests'][0]['ttft_seconds']=value
            with self.assertRaises(ValueError):evaluate(rows)
        rows=self.fixture();rows[0]['requests'][0]['timings']['predicted_ms']=99000
        self.assertFalse(evaluate(rows[:2])['first_pair_admits_second'])
        self.assertFalse(evaluate(rows)['qualified'])
        rows=self.fixture();rows[2]['requests'][0]['timings']['predicted_ms']=120000
        self.assertGreater(evaluate(rows)['control_spread'],1.05)
        self.assertFalse(evaluate(rows)['qualified'])


if __name__=='__main__':unittest.main()
