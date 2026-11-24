"""CPU-only policy/source invariants; native numeric acceptance stays separate."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_attention_value_native as build
from analyze_attention_math_trace import decode,tree,f16


class ValueAccumulationTests(unittest.TestCase):
    def test_new_manifest_cannot_inherit_any_diagnostic_selection(self):
        names=('capture_protocol','quant_trace_source_block','attention_tensor_capture','attention_partial_capture','attention_math_trace','attention_math_trace_abi')
        original={n:1 for n in names};original['keep']='geometry'
        result=build.qualification_manifest(original)
        self.assertFalse(any(n in result for n in names));self.assertEqual(result['keep'],'geometry')
        self.assertTrue(all(n in original for n in names));self.assertTrue(result['diagnostics_disabled_for_qualification'])

    def test_policy_transform_keeps_operand_storage_and_existing_precision_selection(self):
        text=(build.REPO/'scripts/runtime/patches/attention_value_accumulation.py').read_text()
        for token in ('ACC_TYPEV4 Of','shared ACC_TYPEV4 tmpshv4','ACC_TYPEV4(Pf[r]) * ACC_TYPEV4(Vf)',
            'col_tid == 0','D_TYPEV4(Of[r][d])'):
            self.assertIn(token,text)
        for token in ('ggml_prec_set_acc','GGML_PREC_F32','double','const float qd =','FLOAT_TYPE Pf[rows_per_thread]'):
            self.assertNotIn(token,text)

    def test_arithmetic_reader_rejects_partial_evidence_and_tree_checks_all_operands(self):
        for raw in (b'',bytes(128*1024)):
            with self.assertRaises(ValueError):decode(raw)
        self.assertEqual(tree([1.0,2.0,3.0,4.0],f16),10.0)
