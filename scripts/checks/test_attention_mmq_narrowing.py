"""Pure arithmetic/source-hook tests; no GPU/native initialization."""
import math
from pathlib import Path
import sys
import unittest

from audit_attention_mmq_narrowing import f16, scaled_dot
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from build_attention_mmq_native import patch_shader
from analyze_attention_dispatch import compare_subgroup_runs
from analyze_attention_capture import expected_inputs
from analyze_q8_lifecycle import numeric_outputs
from analyze_q8_attention import reference_values


class MMQNarrowingTests(unittest.TestCase):
    def test_grown_capture_oracle_adds_only_the_declared_distant_row(self):
        before=expected_inputs();after=expected_inputs(True)
        for key in before:
            if key.startswith('write-') or key=='gather-ids':
                self.assertTrue(after[key].startswith(before[key]))
            else:self.assertEqual(after[key],before[key])
        self.assertEqual(len(after['write-ids']),19*8)

    def test_lifecycle_numeric_checks_include_materialized_controls(self):
        values=[0.0]*512
        for (b,h,c),(value,lo,hi) in reference_values().items():values[(b*2+h)*64+c]=value
        data={name:dict(values=list(values),sha256='witness') for name in ('padded','q8','f32')}
        self.assertTrue(all(r['failed']==0 for r in numeric_outputs(data).values()))
        data['f32']['values'][0]=64
        with self.assertRaises(ValueError):numeric_outputs(data)

    def test_large_integer_partial_must_be_scaled_before_half_conversion(self):
        # An independent high-range signed packed-dot witness (not an output oracle).
        for acc in (71181,-71181,8*127*127):
            self.assertFalse(math.isfinite(f16(acc)))
            actual=scaled_dot(acc,f16(14/1024/127),1/64)
            self.assertTrue(math.isfinite(actual));self.assertLess(abs(actual),1)

    def test_patch_narrows_scaled_product_without_altering_accumulator_or_flags(self):
        old='Sf[r][c] += ACC_TYPE(acc) * ACC_TYPE(Qf[qib].ds.x) * k_dm.x;'
        result=patch_shader(old)
        self.assertIn('ACC_TYPE(float(acc) * float(Qf[qib].ds.x) * float(k_dm.x))',result)
        for invalid in ('unknown',old+old,result):
            with self.assertRaises(ValueError):patch_shader(invalid)
        self.assertNotIn('#define ACC_TYPE',result)

    def test_dispatch_comparison_refuses_changes_besides_declared_subgroup(self):
        def row(size):return dict(path='test',specialization=[0]*8+[size]+[0]*7,specialized_subgroup=size,
            subgroup_contract_matches=size==64,push_words=[0]*32,descriptor_offsets=[0],descriptor_ranges=[1],
            descriptor_reused=False,shader_abi={'sha256':'same'},required_subgroup=0,reference_failed=1)
        a={'rows':[row(32)]};b={'rows':[row(64)]}
        self.assertTrue(compare_subgroup_runs(a,b)['only_specialization_id_8_changed'])
        b['rows'][0]['push_words'][0]=1
        with self.assertRaises(ValueError):compare_subgroup_runs(a,b)


if __name__=='__main__':unittest.main()
