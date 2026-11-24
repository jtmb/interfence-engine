"""Pure display-rounding, frame-boundary and no-partial-promotion tests."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from analyze_vulkan_timings import parse


class VulkanTimingTests(unittest.TestCase):
    def test_complete_groups_and_display_rounding_reconcile_without_wall_claims(self):
        text='Vulkan Timings:\nMUL_MAT_ID q4_k m=8192 n=4: 3 x 3.33333 us = 10 us\nFLASH_ATTN_EXT: 1 x 2 us = 2 us\nTotal time: 12 us.\n'
        value=parse(text);self.assertEqual(value['complete_frames'],1)
        self.assertEqual(value['reported_group_microseconds'],12)
        self.assertEqual(value['groups'][0]['records'],3)
        self.assertIn('not normal wall',value['scope'])

    def test_partial_corrupt_or_missing_frames_refuse(self):
        row='MUL_MAT: 1 x 10 us = 10 us\n'
        for text in ('', 'Vulkan Timings:\n'+row,'Vulkan Timings:\n'+row+'Total time: 20 us.\n',
                'Vulkan Timings:\n'+row+'Vulkan Timings:\n',
                'Vulkan Timings:\nMUL_MAT: 0 x 0 us = 0 us\nTotal time: 1 us.\n'):
            with self.assertRaises(ValueError):parse(text)


if __name__=='__main__':unittest.main()
