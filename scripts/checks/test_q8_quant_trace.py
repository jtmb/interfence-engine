"""CPU-only exact arithmetic observation hook boundaries; no native/GPU load."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_q8_quant_trace_native as build
from analyze_q8_quant_trace import decode,runtime_fp16_controls
import struct


class QuantTraceTests(unittest.TestCase):
    def test_runtime_shader_comparison_requires_exact_existing_FP16_insertions(self):
        raw=struct.pack('<16I',0x07230203,0x10000,0,5,0,(2<<16)|17,1,(4<<16)|15,5,4,0,(3<<16)|16,4,17,(2<<16)|19,1)
        result=runtime_fp16_controls(raw)
        self.assertEqual(len(result),len(raw)+76)
        self.assertIn(struct.pack('<4I',(4<<16)|16,4,4459,16),result)
        self.assertIn(struct.pack('<4I',(4<<16)|16,4,4462,16),result)
        with self.assertRaises(ValueError):runtime_fp16_controls(bytes(20))
    def test_trace_reader_requires_exact_owned_extent_and_complete_magic(self):
        for raw in (b'',bytes(4096),struct.pack('<8I',0x51543831,1,608,19,512,16,32,8)):
            with self.assertRaises(ValueError):decode(raw)
    def test_trace_does_not_replace_original_Q8_store_or_math(self):
        source='#include "types.glsl"\n#if defined(DATA_A_Q8_0)\nvoid quantize(uint dst_idx, uint src_idx)\n        data_q[dst_idx].qs[j] = int8_t(round(x0));'
        result=build.patch_shader(source)
        self.assertEqual(result.count('data_q[dst_idx].qs[j] = int8_t(round(x0));'),1)
        self.assertIn('floatBitsToUint(amax)',result);self.assertIn('floatBitsToUint(d)',result);self.assertIn('floatBitsToUint(id)',result)
        self.assertIn('floatBitsToUint(x0)',result);self.assertIn('STRATA_Q8_QUANT_TRACE',result)
        self.assertNotIn('precise ',result)
        with self.assertRaises(ValueError):build.patch_shader('unknown')

    def test_separate_shader_variant_and_readback_require_owned_fixture(self):
        result=build.patch_generator('    auto get_type_str = [](bool f16) {')
        self.assertIn('set_rows_f32_q8_0_i64_trace',result)
        text=(build.REPO/'scripts/runtime/patches/native_q8_quant_trace.hpp').read_text()
        for token in ('STRATA_Q8_QUANT_TRACE','STRATA_VK_SPARSE_KV_FIXTURE','count!=1024','selected%32','selected+32>',
            'ctx->strata_q8_trace_buffer','ggml_backend_synchronize(backend)','0x51543831'):
            self.assertIn(token,text)
        self.assertIn('if (!strata_q8_trace_enabled()',text)

    def test_fixture_capture_is_after_synchronized_write_not_a_replacement_compute(self):
        result=build.patch_fixture('        check_outputs(actual,count,"full-builder",own.contexts[0]->get_n_kv());')
        self.assertIn('strata_q8_quant_trace_read_v1',result);self.assertIn('capture("quantizer-intermediates"',result)
        self.assertIn('check_outputs(actual,count,"full-builder"',result)
        self.assertNotIn('ggml_backend_graph_compute',result)
