"""Independent layout examples and overflow/bounds refusals; no model/runtime."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from cache_capacity_cost import estimate


class CacheCostTests(unittest.TestCase):
    def layout(self):
        return {'capacity_cells':1024,'row_bytes':34,'storage_roots':4,
            'read_padding_cells':32,'allocation_alignment_bytes':4096}

    def test_padded_envelope_and_per_root_alignment_preserve_capacity(self):
        value=estimate([self.layout()],64,additional_cells=1)
        self.assertEqual(value['layouts'][0]['padded_covered_cells'],96)
        self.assertEqual(value['dense_layout_bytes'],36864*4)
        self.assertEqual(value['covered_layout_bytes'],4096*4)
        self.assertFalse(value['logical_capacity_reduced'])
        self.assertIn('not observed',value['scope'])

    def test_empty_and_full_occupancy_do_not_invent_permanent_savings(self):
        empty=estimate([self.layout()],0);self.assertEqual(empty['covered_layout_bytes'],0)
        full=estimate([self.layout()],1024);self.assertEqual(full['unused_layout_bytes'],0)
        with self.assertRaises(ValueError):estimate([self.layout()],1024,additional_cells=1)

    def test_invalid_geometry_unknown_fields_and_uint64_overflow_refuse(self):
        for key,value in [('row_bytes',True),('storage_roots',1025),('read_padding_cells',3),
                ('capacity_cells',1000),('allocation_alignment_bytes',3),('row_bytes',1<<63),('unknown',1)]:
            layout=copy.deepcopy(self.layout());layout[key]=value
            with self.assertRaises(ValueError):estimate([layout],1)
        for occupied,extra in [(-1,0),(True,0),(0,-1),(0,True),(1<<64,0)]:
            with self.assertRaises(ValueError):estimate([self.layout()],occupied,additional_cells=extra)


if __name__=='__main__':unittest.main()
