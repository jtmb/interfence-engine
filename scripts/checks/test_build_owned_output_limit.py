"""CPU-only owned compiler output bounds; all child and Job operations mocked."""
import os
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_host_commit_admission as build
import qwen36_allocation_guard as guard


class OwnedOutputLimitTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='owned-output-contract-',dir=os.environ.get('STRATA_TEST_TMP'))
        self.output=Path(self.temp.name);self.receipt={'attempt_suffix':'-contract'}
        self.owner=Mock();self.owner.contains.return_value=True;self.owner.active.return_value=0
        self.process=Mock(pid=123,returncode=0);self.process.poll.return_value=0
        self.ps=Mock();self.ps.create_time.return_value=456
        self.patches=[patch.object(guard,'DiagnosticOwnership',return_value=self.owner),
            patch.object(build.subprocess,'Popen',return_value=self.process),
            patch.dict(sys.modules,{'psutil':SimpleNamespace(Process=lambda pid:self.ps)})]
        self.mocks=[p.start() for p in self.patches]

    def tearDown(self):
        for p in reversed(self.patches):p.stop()
        self.temp.cleanup()

    def run_owned(self,**kwargs):
        build.run_owned(['mock-compiler'],self.output,'fixture',{},1,self.receipt,**kwargs)

    def test_default_limit_and_exact_job_retirement_preserved(self):
        self.run_owned()
        row=self.receipt['steps']['fixture']
        self.assertEqual(row['maximum_output_bytes'],build.ADDITIONAL_PEAK-32*2**20)
        self.assertEqual(row['status'],'passed');self.assertTrue(row['job_retired'])
        self.owner.retire.assert_called_once_with(self.process);self.owner.close.assert_called_once()

    def test_smaller_bound_refuses_existing_output_before_spawn(self):
        (self.output/'existing').write_bytes(b'12345')
        with self.assertRaisesRegex(RuntimeError,'output stop margin'):self.run_owned(maximum_output_bytes=4)
        self.mocks[1].assert_not_called();self.owner.retire.assert_not_called();self.owner.close.assert_called_once()
        self.assertEqual(self.receipt['peak_observed_output_bytes'],5)

    def test_completed_fast_child_cannot_bypass_final_bound(self):
        with patch.object(build,'bytes_under',side_effect=[0,9]):
            with self.assertRaisesRegex(RuntimeError,'output stop margin'):self.run_owned(maximum_output_bytes=8)
        self.assertEqual(self.receipt['steps']['fixture']['exit'],0)
        self.assertEqual(self.receipt['steps']['fixture']['status'],'failed')
        self.assertTrue(self.receipt['steps']['fixture']['job_retired'])

    def test_invalid_bounds_refuse_before_job_or_process_creation(self):
        for value in (True,False,0,-1,1.5,'8',build.ADDITIONAL_PEAK+1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):self.run_owned(maximum_output_bytes=value)
        self.mocks[0].assert_not_called();self.mocks[1].assert_not_called()


if __name__=='__main__':unittest.main()
