"""Readback checks only; no runtime, model or GPU action."""
from pathlib import Path
import sys
import unittest

sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'benchmarks'),str(Path(__file__).resolve().parents[1]/'runtime')]
from current_condition_coding import host_ram_admission_observation
from interactive_guard_settings import defaults
from native_allocation_runtime import ENV,RAM_ENV


class HostRamObservationTests(unittest.TestCase):
    def test_enabled_saved_policy_and_actual_wait_not_called_recovery(self):
        env={ENV:'1;200000000;200000000;30000',RAM_ENV:'1;200000000;200000000;30000'}
        row=host_ram_admission_observation({'host_ram_admission':True},env,defaults(),'host_ram_admission: waiting allocation_bytes=64')
        self.assertTrue(row['enabled']);self.assertEqual(row['native_ram_wait_events'],1)
        self.assertNotIn('recovery_passed',row)

    def test_disabled_path_requires_absent_ram_flag_and_no_wait(self):
        env={ENV:'1;200000000;200000000;30000'}
        self.assertFalse(host_ram_admission_observation({'host_ram_admission':False},env,defaults(),'')['enabled'])
        with self.assertRaises(RuntimeError):host_ram_admission_observation({'host_ram_admission':False},env,defaults(),'host_ram_admission: waiting allocation_bytes=64')

    def test_changed_or_missing_limits_and_nonboolean_selection_refuse(self):
        correct={ENV:'1;200000000;200000000;30000',RAM_ENV:'1;200000000;200000000;30000'}
        for key in (ENV,RAM_ENV):
            for value in (None,'1;0;0;0','1;200000000;200000000;30001'):
                with self.assertRaises(RuntimeError):host_ram_admission_observation({'host_ram_admission':True},{**correct,key:value},defaults(),'')
        for value in (0,1,None,'true'):
            with self.assertRaises(RuntimeError):host_ram_admission_observation({'host_ram_admission':value},correct,defaults(),'')


if __name__=='__main__':unittest.main()
