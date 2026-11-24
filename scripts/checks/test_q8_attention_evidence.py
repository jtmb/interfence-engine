"""CPU-only numeric witness checks; no native runtime or resource changes."""
import unittest

from analyze_q8_attention import analyze_trace, reference_values


class Q8AttentionEvidenceTests(unittest.TestCase):
    def trace(self):
        return '\n'.join(f'Q8_ATTN_REFERENCE b={b} h={h} c={c} actual={v} expected={v} abs_error=0 '
            f'materialized_q8={v} materialized_f32={v}' for (b,h,c),(v,lo,hi) in reference_values().items())

    def test_independent_softmax_obeys_constant_V_and_componentwise_convex_hull(self):
        for (b,h,c),(value,lo,hi) in reference_values().items():
            self.assertGreaterEqual(value,lo-1e-12);self.assertLessEqual(value,hi+1e-12)
            if c%32==0:self.assertAlmostEqual(value,127/64)
        result=analyze_trace(self.trace())
        self.assertTrue(all(p['independent_reference_passed'] for p in result['paths'].values()))
        self.assertFalse(result['model_acceptance'])

    def test_materialized_control_failure_is_not_hidden_by_a_passing_primary_path(self):
        trace=self.trace();first=trace.splitlines()[0]
        changed=first.rsplit('materialized_f32=',1)[0]+'materialized_f32=64'
        result=analyze_trace(trace.replace(first,changed))
        self.assertTrue(result['paths']['padded_Q8']['independent_reference_passed'])
        self.assertEqual(result['paths']['materialized_F32']['failed_absolute_tolerance'],1)
        self.assertEqual(result['paths']['materialized_F32']['outside_componentwise_V_convex_hull'],1)

    def test_missing_duplicate_wrong_or_nonfinite_witnesses_are_refused(self):
        trace=self.trace();first=trace.splitlines()[0]
        for broken in ('\n'.join(trace.splitlines()[:-1]),trace+'\n'+first,
                trace.replace('expected=1.984375','expected=0',1),trace.replace('actual=1.984375','actual=nan',1)):
            with self.assertRaises(ValueError):analyze_trace(broken)

    def test_large_failed_values_keep_failure_despite_printed_error_rounding(self):
        trace=self.trace();first=trace.splitlines()[0]
        changed='Q8_ATTN_REFERENCE b=0 h=0 c=0 actual=-65504 expected=1.984375 abs_error=65505.9844 materialized_q8=-65504 materialized_f32=-65504'
        result=analyze_trace(trace.replace(first,changed))
        self.assertEqual(result['absolute_tolerance'],0.002)
        self.assertTrue(all(p['failed_absolute_tolerance']==1 for p in result['paths'].values()))


if __name__=='__main__':unittest.main()
