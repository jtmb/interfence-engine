"""CPU-only native attention I/O diagnostic boundaries, not GPU qualification."""
from pathlib import Path
import unittest
import struct
from analyze_rotation_attention_io import tensor,split_result


class AttentionIOTests(unittest.TestCase):
    def test_tensor_reader_respects_recorded_strides_and_bounds(self):
        raw=struct.pack('<4f',1,2,3,4);m=dict(type=0,bytes=16,ne=[2,2,1,1],nb=[8,4,16,16]);get=tensor(raw,m)
        self.assertEqual(get(1,0,0,0),3);self.assertEqual(get(0,1,0,0),2)
        with self.assertRaises(ValueError):get(2,0,0,0)
        with self.assertRaises(ValueError):tensor(raw,{**m,'nb':[16,4,16,16]})
        with self.assertRaises(ValueError):tensor(raw,{**m,'type':8})

    def test_split_reader_reconstructs_only_an_observed_layout_not_a_passing_oracle(self):
        # Two zero-mass splits and one active numerator; small independent layout.
        raw=struct.pack('<12f',2,4,0,0,0,0,2,0,0,-1e30,0,-1e30)
        result=split_result(raw,[1,2],heads=1,queries=1,width=2,splits=3,head=0,query=0)
        self.assertEqual(result['max_difference_to_actual_flash'],0)
        with self.assertRaises(ValueError):split_result(raw,[1,3],heads=1,queries=1,width=2,splits=3,head=0,query=0)

    def test_capture_retains_original_node_io_without_rebuilding_attention(self):
        checks=Path(__file__).resolve().parent;text=(checks/'llama_rotation_cache_fixture.hpp').read_text()
        section=text[text.index('        ggml_tensor * captured_attention=nullptr;'):text.index('        require(ggml_backend_sched_alloc_graph(sched,own.result.get_gf())')]
        self.assertIn('STRATA_ROTATION_ATTN_CAPTURE',section);self.assertIn('GGML_OP_FLASH_ATTN_EXT',section)
        self.assertIn('ggml_set_output(captured_attention->src[0])',section)
        self.assertNotIn('ggml_flash_attn_ext(',section);self.assertNotIn('ggml_prec_set_acc(',section)
        self.assertIn('bytes<=4*1024*1024',text);self.assertIn('"attention-output-before-inverse-V"',text)

    def test_runner_clears_wide_shuffle_and_other_trace_flags_before_explicit_manifest_selection(self):
        text=(Path(__file__).resolve().parent/'verify_sparse_capacity.py').read_text()
        clear=text.index("environment.pop(name,None)");select=text.index("if manifest.get('attention_tensor_capture') is True:")
        self.assertLess(clear,select);self.assertIn("'STRATA_VK_ATTENTION_WIDE_SHUFFLE'",text[:clear])
        self.assertNotIn("environment['STRATA_VK_ATTENTION_WIDE_SHUFFLE']=",text)
        self.assertIn("if manifest.get('capture_protocol')!='rotation-inputs-v1':raise",text)
