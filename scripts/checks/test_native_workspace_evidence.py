"""CPU-only evidence admission; no native DLL, GPU, model or controller calls."""
import unittest

from analyze_native_workspace import summarize_rounds


class NativeWorkspaceEvidenceTests(unittest.TestCase):
    def rounds(self):
        return [dict(round=index, settle_ms=6000, retained_before_bytes=64,
            retained_after_bytes=0, released_buffers=1, private_before_bytes=100,
            private_after_bytes=100, private_after_settle_bytes=40,
            host_commit_before_bytes=500, host_commit_after_bytes=500,
            host_commit_after_settle_bytes=600, host_limit_before_bytes=1000,
            host_limit_after_settle_bytes=1000, full_output_hash=123,
            independent_reference_samples=64, persistent_inputs_unchanged=True) for index in range(3)]

    def test_private_reduction_does_not_hide_an_increase_in_system_commit_or_sum_rounds(self):
        rows=summarize_rounds(self.rounds(),6000)
        self.assertEqual(rows[0]['private_settled_reduction_bytes'],60)
        self.assertEqual(rows[0]['system_commit_settled_reduction_bytes'],-100)
        self.assertTrue(rows[0]['host_limit_unchanged'])
        self.assertEqual(len(rows),3)
        self.assertNotIn('total_savings',rows[0])

    def test_missing_host_metadata_incomplete_or_differently_timed_rounds_are_not_zero_savings(self):
        for field in ('host_limit_before_bytes','host_commit_before_bytes','private_after_settle_bytes'):
            rows=self.rounds();del rows[0][field]
            with self.assertRaises(ValueError):summarize_rounds(rows,6000)
        for count in (0,1,2):
            with self.assertRaises(ValueError):summarize_rounds(self.rounds()[:count],6000)
        for value in (0,10001,True):
            with self.assertRaises(ValueError):summarize_rounds(self.rounds(),value)
        with self.assertRaises(ValueError):summarize_rounds(self.rounds(),1000)

    def test_unknown_limits_bad_outputs_and_unverified_data_are_refused(self):
        for field,value in (('host_limit_before_bytes',0),('host_commit_before_bytes',1001),
                ('private_after_settle_bytes',None),('released_buffers',0),
                ('independent_reference_samples',0),('persistent_inputs_unchanged',False)):
            rows=self.rounds();rows[1][field]=value
            with self.assertRaises(ValueError):summarize_rounds(rows,6000)
        rows=self.rounds();rows[1]['full_output_hash']=124
        with self.assertRaises(ValueError):summarize_rounds(rows,6000)

    def test_limit_movement_is_reported_and_cannot_be_mislabelled_unchanged(self):
        rows=self.rounds();rows[1]['host_limit_after_settle_bytes']+=100
        result=summarize_rounds(rows,6000)
        self.assertFalse(result[1]['host_limit_unchanged'])
        self.assertTrue(result[0]['host_limit_unchanged'])


if __name__=='__main__':unittest.main()
