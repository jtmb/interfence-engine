"""Pure metadata refusals and a tiny owned Linux child; no model or GPU."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'runtime'),str(Path(__file__).resolve().parents[1]/'benchmarks')]
from host_pressure_probe import bucket,movement
from native_client_memory import memory_status,observe,process_stat,sample


class NativeMemoryObservationTests(unittest.TestCase):
    def test_host_movement_separates_pid_reuse_and_never_labels_residual_driver_charge(self):
        first=[{'pid':2,'created':1,'bucket':'other','private_bytes':100,'wset_bytes':80}]
        second=[{'pid':2,'created':2,'bucket':'wsl_vm','private_bytes':250,'wset_bytes':90}]
        value=movement(first,second)
        self.assertEqual(value['observed_private_sum_bytes'],250)
        self.assertEqual([row['private_delta_bytes'] for row in value['largest_private_changes']],[250,-100])
        self.assertEqual(value['buckets']['wsl_vm']['private_bytes'],250)
        self.assertIn('Never add',value['caveat'])
        with self.assertRaises(ValueError):movement(first,second+second)
        self.assertEqual(bucket('vmmemWSL'),'wsl_vm');self.assertEqual(bucket('UnrelatedApp.exe'),'other')

    def test_linux_metadata_validates_units_and_exact_session_not_names(self):
        value=memory_status('Name:\tprivate\nVmRSS:\t12 kB\nVmSize:\t400 kB\nVmSwap:\t5 kB\n')
        self.assertEqual(value,{'VmRSS_bytes':12288,'VmSize_bytes':409600,'VmSwap_bytes':5120})
        for bad in ('','VmRSS: -1 kB','VmRSS: 2 MB','VmRSS: 2'):
            with self.assertRaises(ValueError):memory_status(bad)
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as temp:
            root=Path(temp);pid=root/'10';pid.mkdir()
            fields=['S','1','10','10']+['0']*15+['55']+['0']*5
            (pid/'stat').write_text('10 (name with ) delimiter) '+' '.join(fields))
            (pid/'status').write_text('VmRSS: 12 kB\n')
            owner={'pid':10,'pgid':10,'sid':10,'start_ticks':'55'}
            self.assertEqual(sample(owner,root)['session_rss_sum_bytes'],12288)
            with self.assertRaises(RuntimeError):sample({**owner,'start_ticks':'54'},root)
            with self.assertRaises(RuntimeError):sample({**owner,'sid':9},root)

    @unittest.skipUnless(sys.platform=='linux','Linux private-session native metadata test')
    def test_bounded_actual_child_metadata_retains_exit_and_has_no_page_reads(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as temp:
            child=subprocess.Popen([sys.executable,'-B','-c','import time;data=bytearray(16*2**20);time.sleep(.4)'],start_new_session=True)
            try:
                owner={'pid':child.pid,**process_stat(Path('/proc',str(child.pid),'stat').read_text())}
                self.assertEqual(observe(child,temp,owner,interval=.03,maximum_seconds=5),0)
                result=json.loads((Path(temp)/'client-memory-summary.json').read_text())
                self.assertEqual(result['status'],'observed_client_exit');self.assertGreater(result['samples'],2)
                self.assertGreater(result['peak_session_rss_sum_bytes'],16*2**20)
                self.assertFalse(result['reads_page_contents']);self.assertFalse(result['memory_mutations'])
            finally:
                if child.poll() is None:child.terminate()
                child.wait(timeout=5)


if __name__=='__main__':unittest.main()
