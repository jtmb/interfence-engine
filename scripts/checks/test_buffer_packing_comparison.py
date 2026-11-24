"""Pure finite topology comparison and refusal tests; no GPU/runtime work."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from buffer_packing_comparison import evaluate,validator
import test_cache_priority_comparison as parent

SIZES={'candidate':2*2**30,'control':2**30}


class BufferPackingComparisonTests(unittest.TestCase):
    def fixture(self):
        rows=parent.CachePriorityComparisonTests().fixture()
        for row,arm in zip(rows,('candidate','control','control','candidate')):
            row['kv_memory_priority_observation']['environment']['LLAMA_KV_MEMORY_PRIORITY']='high'
            row['kv_memory_priority_observation']['native_cache_owner_hints']=[['Vulkan0','1.0'],['Vulkan0','1.0']]
            row['buffer_packing_observation']={'environment':{'GGML_VK_SUBALLOCATION_BLOCK_SIZE':str(SIZES[arm])},
                'requested_suballocation_bytes':SIZES[arm],'model_effective_cap_queried':False,
                'native_cache_buffers':[{'backend':'Vulkan0','priority_hint':'1.0','backing_owners':1 if arm=='candidate' else 2,
                    'reported_size_mib':'1360.00'},{'backend':'Vulkan0','priority_hint':'1.0','backing_owners':1,'reported_size_mib':'136.00'}]}
        return rows

    def test_complete_and_first_pair_have_distinct_unchanged_speed_gates(self):
        rows=self.fixture();complete=evaluate(rows,sizes=SIZES);first=evaluate(rows[:2],sizes=SIZES)
        self.assertTrue(complete['qualified']);self.assertFalse(first['qualified'])
        self.assertTrue(first['first_pair_admits_second'])
        self.assertEqual(complete['cache_backing_owners_by_position'],[[1,1],[2,1],[2,1],[1,1]])
        self.assertFalse(complete['physical_page_recovery_or_memory_savings_proven'])
        rows[0]['requests'][0]['timings']['predicted_ms']=99000
        self.assertFalse(evaluate(rows,sizes=SIZES)['qualified'])

    def test_unknown_unchanged_or_inconsistent_topology_and_environment_refuse(self):
        changes=[lambda r:r.pop('buffer_packing_observation'),
            lambda r:r['buffer_packing_observation']['environment'].update(GGML_VK_SUBALLOCATION_BLOCK_SIZE='0'),
            lambda r:r['buffer_packing_observation'].update(requested_suballocation_bytes=0),
            lambda r:r['buffer_packing_observation'].update(model_effective_cap_queried=True),
            lambda r:r['buffer_packing_observation']['native_cache_buffers'][0].update(backing_owners=0),
            lambda r:r['buffer_packing_observation']['native_cache_buffers'][0].update(backing_owners=1),
            lambda r:r['buffer_packing_observation']['native_cache_buffers'][0].update(reported_size_mib='1000.00'),
            lambda r:r['kv_memory_priority_observation']['environment'].update(LLAMA_KV_MEMORY_PRIORITY='low')]
        for change in changes:
            rows=self.fixture();change(rows[1])
            with self.assertRaises(ValueError):evaluate(rows,sizes=SIZES)
        rows=self.fixture();rows[3]['buffer_packing_observation']['native_cache_buffers'][0]['backing_owners']=3
        with self.assertRaises(ValueError):evaluate(rows,sizes=SIZES)

    def test_only_explicit_bounded_distinct_layout_sizes_are_admitted(self):
        for sizes in ({},{'candidate':2**30,'control':2**30},{'candidate':True,'control':2**30},
                {'candidate':8*2**30,'control':2**30},{'candidate':3*2**30,'control':2**30}):
            with self.assertRaises(ValueError):validator(sizes)


if __name__=='__main__':unittest.main()
