"""CPU-only arithmetic trace source/ownership boundaries; never GPU/model load."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_attention_math_trace as build


class AttentionMathTraceTests(unittest.TestCase):
    def test_trace_preserves_original_quantizer_score_and_weighted_store_expressions(self):
        text=(build.REPO/'scripts/runtime/build_attention_math_trace.py').read_text()
        for source in ('vals = round(vals * qd_inv);','Lf[r] += Pf[r];','Of[r][d] += FLOAT_TYPEV4(Pf[r] * Vf);'):
            self.assertIn(source,text)
        self.assertIn('STRATA_ATTN_MATH_TRACE',text);self.assertIn('strata_words[2304+key*8]',text)
        self.assertIn('key<14',text);self.assertIn('128*1024',text)

    def test_trace_reuses_unused_sink_binding_only_with_explicit_refusal_and_sync(self):
        text=(build.REPO/'scripts/runtime/build_attention_math_trace.py').read_text()
        self.assertIn('if (sinks || q->type!=GGML_TYPE_F32',text)
        self.assertIn('split_k!=4 || split_kv!=64',text)
        self.assertIn('ggml_vk_sync_buffers(ctx,subctx)',text)
        self.assertIn('Ordinary attention compiled bytes changed',text)
        header=(build.REPO/'scripts/runtime/patches/native_attention_math_trace.hpp').read_text()
        self.assertIn('STRATA_VK_SPARSE_KV_FIXTURE',header);self.assertIn('bytes!=128*1024',header)
        self.assertIn('ggml_backend_synchronize(backend)',header)
