"""CPU-only saved-log analysis; no model/GPU/process memory activity."""
import unittest

from audit_persistent_allocations import parse_announcements


class PersistentAllocationAuditTests(unittest.TestCase):
    def test_repeated_announcements_are_not_summed_into_fake_live_commit(self):
        result=parse_announcements('I sched_reserve: GPU_X compute buffer size = 200.00 MiB\n'
            'I sched_reserve: GPU_X compute buffer size = 200.00 MiB\n'
            'I sched_reserve: GPU_X compute buffer size = 10.00 MiB\n')
        self.assertEqual(len(result['announcements']),3)
        self.assertEqual(result['max_announced_by_kind_and_backend'][0]['approximate_announced_bytes'],200*2**20)
        self.assertNotIn('total_commit',result)

    def test_future_backend_and_allocation_kinds_remain_visible_without_model_branches(self):
        result=parse_announcements('some_owner: Future.Device novel KV state buffer size = 1.25 MiB')
        row=result['announcements'][0]
        self.assertEqual(row['backend'],'Future.Device')
        self.assertEqual(row['kind'],'novel KV state')
        self.assertEqual(row['approximate_announced_bytes'],1310720)

    def test_missing_announcements_are_unknown_not_zero(self):
        with self.assertRaises(ValueError):parse_announcements('Model loading failed before allocation')


if __name__=='__main__':unittest.main()
