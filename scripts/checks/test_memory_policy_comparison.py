"""Pure saved policy comparison gates; no model/runtime/GPU work."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from memory_policy_comparison import evaluate,validator
import test_cache_priority_comparison as parent


class MemoryPolicyComparisonTests(unittest.TestCase):
    def fixture(self):
        rows=parent.CachePriorityComparisonTests().fixture()
        for row,arm in zip(rows,('candidate','control','control','candidate')):
            row.pop('kv_memory_priority_observation')
            normal=arm=='candidate';priority='default' if normal else 'high'
            row['buffer_packing_observation']={'environment':{'GGML_VK_SUBALLOCATION_BLOCK_SIZE':str(256*2**20),
                'LLAMA_KV_OBSERVE_OWNERS':'1','GGML_VK_ENABLE_MEMORY_PRIORITY':None if normal else '1',
                'GGML_VK_ENABLE_PAGEABLE_MEMORY':None if normal else '1','LLAMA_KV_MEMORY_PRIORITY':None if normal else 'high'},
                'vulkan_memory_policy':'default' if normal else 'pageable-kv-high','requested_suballocation_bytes':256*2**20,
                'model_effective_cap_queried':False,'os_priority_or_residency_readback':False,
                'native_cache_buffers':[{'backend':'Vulkan0','priority_hint':priority,'backing_owners':7,'reported_size_mib':'1360.00'},
                    {'backend':'Vulkan0','priority_hint':priority,'backing_owners':1,'reported_size_mib':'136.00'}]}
        return rows

    def test_complete_fresh_gain_and_first_pair_are_distinct(self):
        rows=self.fixture();self.assertTrue(evaluate(rows,packing_bytes=256*2**20)['qualified'])
        first=evaluate(rows[:2],packing_bytes=256*2**20)
        self.assertTrue(first['first_pair_admits_second']);self.assertFalse(first['qualified'])
        self.assertFalse(first['automatic_public_promotion'])

    def test_changed_topology_hidden_priority_incomplete_modules_or_failure_refuse(self):
        changes=[lambda r:r.update(status='failed'),lambda r:r['buffer_packing_observation']['environment'].update(LLAMA_KV_MEMORY_PRIORITY='high'),
            lambda r:r['buffer_packing_observation']['environment'].update(GGML_VK_ENABLE_PAGEABLE_MEMORY='0'),
            lambda r:r['buffer_packing_observation'].update(os_priority_or_residency_readback=True),
            lambda r:r['buffer_packing_observation']['native_cache_buffers'][0].update(backing_owners=2),
            lambda r:r['buffer_packing_observation']['native_cache_buffers'][0].update(reported_size_mib='1359.00'),
            lambda r:r['observed_native_modules_sha256'].pop('llama.dll'),
            lambda r:r['requests'][0].update(ttft_seconds=float('nan'))]
        for change in changes:
            rows=self.fixture();change(rows[0])
            with self.assertRaises(ValueError):evaluate(rows,packing_bytes=256*2**20)
        for size in (False,0,3*2**30,8*2**30):
            with self.assertRaises(ValueError):validator(size)


if __name__=='__main__':unittest.main()
