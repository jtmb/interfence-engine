"""Pure budget decisions and one bounded synthetic Windows child; no model/GPU."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import psutil

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import physical_residency as physical
import interactive_guard_settings as settings
import qwen36_allocation_guard as guard
from allocation_adapters import prepare_interactive_allocation
from test_allocation_adapters import copied_recipe
from test_qwen36_allocation_guard import sample


class BudgetTests(unittest.TestCase):
    def test_startup_waits_for_transient_pressure_but_does_not_add_an_admission_floor(self):
        window=physical.StartupResidencyWindow(settings.defaults())
        self.assertFalse(window.observe(sample(available_ram=925941760),100.))
        self.assertFalse(window.observe(sample(available_ram=3*2**30),101.))
        self.assertTrue(window.observe(sample(available_ram=3*2**30),103.1))
        self.assertEqual(window.snapshot()['state'],'settled')
        window=physical.StartupResidencyWindow(settings.defaults())
        self.assertFalse(window.observe(sample(available_ram=925941760),100.))
        self.assertTrue(window.observe(sample(available_ram=925941760),130.))
        self.assertEqual(window.state,'wait_expired_original_admission_applies')
        policy=guard.Policy(sample(130.),130.,interactive_policy=settings.defaults())
        self.assertIsNone(policy.check(sample(130.,available_ram=925941760),130.,admission=True))
        self.assertIn('RAM',policy.check(sample(130.,available_ram=73474048),130.))

    def test_startup_healthy_path_is_immediate_and_unknown_telemetry_refuses(self):
        window=physical.StartupResidencyWindow(settings.defaults())
        self.assertTrue(window.observe(sample(),100.));self.assertEqual(window.state,'initially_healthy')
        with self.assertRaises(ValueError):physical.StartupResidencyWindow(settings.defaults()).observe(sample(available_ram=float('nan')),100.)
        self.assertIsNone(physical.startup_residency_window({},settings.defaults()))
        plan={'allocation_capabilities':{'physical_residency_adapter':physical.OwnedWorkingSetControl.id},
            'allocation_policy':{'effective_mode':'mmap'}}
        self.assertIsInstance(physical.startup_residency_window(plan,settings.defaults()),physical.StartupResidencyWindow)
        with self.assertRaises(ValueError):physical.startup_residency_window({**plan,'benchmark_guard':{}},settings.defaults())

    def test_owned_startup_cap_precedes_execution_and_is_not_relaxed_before_native_ready(self):
        verify=Mock();api=Mock();control=physical.OwnedWorkingSetControl(SimpleNamespace(pid=123),
            settings.defaults(),verify,api_factory=lambda _:api)
        api.bound.return_value={'minimum_bytes':204800,'maximum_bytes':2**30,'flags':6}
        state=control.prepare_start(sample(),{'rss':16*2**20},100.)
        self.assertTrue(state['startup_bound_active']);self.assertEqual(state['verified_adjustments'],1)
        self.assertEqual(api.bound.call_args.args,(2**30,))
        for now in (101.,104.):control.observe(sample(available_ram=10*2**30),{'rss':2**30},now)
        api.restore.assert_not_called()
        control.mark_ready()
        control.observe(sample(available_ram=10*2**30),{'rss':2**30},105.)
        control.observe(sample(available_ram=10*2**30),{'rss':2**30},107.1)
        api.restore.assert_called_once();self.assertFalse(control.startup)
        self.assertIsNone(control.budget.cap);control.close()

    def test_real_incident_triggers_action_before_emergency_and_keeps_stop(self):
        budget=physical.WorkingSetBudget(settings.defaults())
        action=budget.decide(1239220224,round(7.75*2**30),100.)
        self.assertEqual(action['operation'],'bound')
        self.assertLess(action['maximum_bytes'],7*2**30)
        budget.committed(action,100.)
        self.assertGreaterEqual(budget.cap,2**30)
        policy=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
        self.assertIsNone(policy.check(sample(available_ram=1239220224),100.))
        self.assertIn('RAM',policy.check(sample(available_ram=95903744),100.))
        self.assertEqual(policy.violation['limit_bytes'],200000000)

    def test_budget_never_reserves_a_giant_minimum_or_repeatedly_raises_cap(self):
        budget=physical.WorkingSetBudget(settings.defaults())
        self.assertIsNone(budget.decide(100*2**20,512*2**20,100.))
        action=budget.decide(2**30,8*2**30,100.);budget.committed(action,100.)
        self.assertIsNone(budget.decide(3*2**30,budget.cap,100.5))
        raised=budget.decide(3*2**30,budget.cap,101.,commit_headroom=2**30)
        self.assertEqual(raised['maximum_bytes']-budget.cap,128*2**20)
        self.assertIsNone(budget.decide(3*2**30,2**30,102.))

    def test_recovery_restores_original_limits_only_after_healthy_settling(self):
        budget=physical.WorkingSetBudget(settings.defaults())
        action=budget.decide(2**30,8*2**30,100.);budget.committed(action,100.)
        self.assertIsNone(budget.decide(6*2**30,budget.cap,101.,commit_headroom=2**30))
        self.assertEqual(budget.decide(6*2**30,budget.cap,103.1,commit_headroom=2**30),{'operation':'restore'})
        budget.decide(2**30,budget.cap,103.2)
        self.assertIsNone(budget.decide(6*2**30,budget.cap,103.3))

    def test_own_reclaimed_ram_does_not_authorize_an_unbounded_refill(self):
        budget=physical.WorkingSetBudget(settings.defaults())
        # Counterexample: original heuristic restored at >4.2GiB, although the
        # model can refill7GiB and immediately consume all that free memory.
        budget.decide(2**30,8*2**30,100.)
        budget.committed({'operation':'bound','maximum_bytes':2**30},100.)
        for now in (101.,104.,110.):
            action=budget.decide(5*2**30,2**30,now,commit_headroom=2**30)
            self.assertNotEqual(action,{'operation':'restore'})
            if action:
                self.assertLessEqual(action['maximum_bytes']-budget.cap,128*2**20)
                budget.committed(action,now)
        self.assertEqual(budget.demand_reference,8*2**30)
        self.assertGreater(budget.restore_headroom,9*2**30)
        self.assertIsNone(budget.decide(11*2**30,2**30,111.,commit_headroom=2**30))
        self.assertEqual(budget.decide(11*2**30,2**30,113.1,commit_headroom=2**30),{'operation':'restore'})

    def test_unknown_low_commit_and_paging_cannot_relax_a_bound(self):
        for commit,paging in ((None,False),(300000000,False),(2**30,True)):
            budget=physical.WorkingSetBudget(settings.defaults())
            action=budget.decide(2**30,8*2**30,100.);budget.committed(action,100.)
            for available in (3*2**30,12*2**30):
                for now in (101.,104.):
                    self.assertIsNone(budget.decide(available,budget.cap,now,
                        commit_headroom=commit,paging_pressure=paging))
            self.assertIsNotNone(budget.recovery_deferred)
            # Low physical RAM can still tighten the cap with low commit.
            self.assertEqual(budget.decide(512*2**20,budget.cap,105.,
                commit_headroom=commit,paging_pressure=paging)['operation'],'bound')

    def test_recovery_settling_restarts_after_a_verified_limit_change(self):
        budget=physical.WorkingSetBudget(settings.defaults())
        action=budget.decide(2**30,8*2**30,100.);budget.committed(action,100.)
        budget.decide(12*2**30,budget.cap,101.,commit_headroom=2**30)
        budget.committed({'operation':'bound','maximum_bytes':6*2**30},102.)
        self.assertIsNone(budget.decide(12*2**30,budget.cap,103.,commit_headroom=2**30))
        self.assertEqual(budget.decide(12*2**30,budget.cap,105.1,commit_headroom=2**30),{'operation':'restore'})

    def test_invalid_or_nonfinite_observations_do_not_reach_an_actuator(self):
        budget=physical.WorkingSetBudget(settings.defaults())
        for bad in (-1,float('nan'),float('inf'),None,False):
            with self.assertRaises(ValueError):budget.decide(bad,8*2**30,100.)

    def test_registry_is_metadata_driven_and_benchmarks_or_unreviewed_backends_are_not_changed(self):
        process=SimpleNamespace(pid=123);verify=Mock();policy=settings.defaults();factory=Mock(return_value='registered')
        plan={'allocation_capabilities':{'physical_residency_adapter':'fixture-future'},
              'allocation_policy':{'effective_mode':'mmap'}}
        with patch.dict(physical.ADAPTERS,physical.ADAPTERS.copy()):
            physical.register_physical_residency_adapter('fixture-future',factory)
            self.assertEqual(physical.create_physical_residency(plan,policy,process,verify),'registered')
            self.assertIsNone(physical.create_physical_residency({},policy,process,verify))
            self.assertIsNone(physical.create_physical_residency(plan,None,process,verify))
            self.assertIsNone(physical.create_physical_residency(plan,{**policy,'adaptive_residency_enabled':False},process,verify))
            self.assertIsNone(physical.create_physical_residency(plan,{**policy,'physical_residency_headroom_bytes':0},process,verify))
            for invalid in ({**plan,'benchmark_guard':{}},{**plan,'allocation_policy':{'effective_mode':'none'}}):
                with self.assertRaises(ValueError):physical.create_physical_residency(invalid,policy,process,verify)
        with self.assertRaisesRegex(ValueError,'Unsupported'):
            physical.create_physical_residency(plan,policy,process,verify)

    def test_copied_attachment_requires_opt_in_native_readiness_and_a_verified_recipe(
        self,
    ):
        plan = prepare_interactive_allocation(copied_recipe())
        policy = settings.defaults()
        process = SimpleNamespace(pid=123)
        verify = Mock()
        with patch.object(physical, "ReadyCopiedWorkingSetControl") as factory:
            self.assertIsNone(physical.startup_residency_window(plan, policy))
            self.assertIsNone(
                physical.create_physical_residency(plan, policy, process, verify)
            )
            self.assertIsNone(
                physical.create_ready_physical_residency(
                    plan,
                    policy,
                    process,
                    verify,
                    native_ready=False,
                    resolved_load_mode="none",
                )
            )
            self.assertIsNone(
                physical.create_ready_physical_residency(
                    {"argv": plan["argv"]},
                    policy,
                    process,
                    verify,
                    native_ready=True,
                    resolved_load_mode="none",
                )
            )
            self.assertIsNone(
                physical.create_ready_physical_residency(
                    plan,
                    {**policy, "physical_residency_headroom_bytes": 0},
                    process,
                    verify,
                    native_ready=True,
                    resolved_load_mode="none",
                )
            )
            for mode in (None, "mmap", "mmap_disabled_other_mode_unknown"):
                with (
                    self.subTest(mode=mode),
                    self.assertRaisesRegex(ValueError, "native confirmation"),
                ):
                    physical.create_ready_physical_residency(
                        plan,
                        policy,
                        process,
                        verify,
                        native_ready=True,
                        resolved_load_mode=mode,
                    )
            for invalid in (
                copied_recipe(),
                {**plan, "benchmark_guard": {}},
                {**plan, "argv": plan["argv"] + ["--threads", "4"]},
            ):
                with self.assertRaises(ValueError):
                    physical.create_ready_physical_residency(
                        invalid,
                        policy,
                        process,
                        verify,
                        native_ready=True,
                        resolved_load_mode="none",
                    )
            factory.assert_not_called()
            control = physical.create_ready_physical_residency(
                plan,
                policy,
                process,
                verify,
                native_ready=True,
                resolved_load_mode="none",
            )
            self.assertIs(control, factory.return_value)
            factory.assert_called_once_with(process, policy, verify)

    def test_ready_copied_control_uses_saved_headroom_and_checks_owner_at_mutation(
        self,
    ):
        verify = Mock()
        api = Mock()
        policy = {**settings.defaults(), "physical_residency_headroom_bytes": 3 * 2**30}
        control = physical.ReadyCopiedWorkingSetControl(
            SimpleNamespace(pid=123),
            policy,
            verify,
            api_factory=lambda pid: api if pid == 123 else self.fail("Wrong process"),
        )
        try:
            memory = {"wset": 8 * 2**30}
            healthy = sample(available_ram=4 * 2**30)
            with self.assertRaisesRegex(ValueError, "startup cap"):
                control.prepare_start(healthy, memory, 100.0)
            state = control.observe(healthy, memory, 100.0)
            self.assertEqual(state["state"], "os_default")
            self.assertFalse(state["startup_bound_active"])
            api.bound.assert_not_called()
            low_ram = sample(available_ram=2 * 2**30)
            verify.side_effect = [None, RuntimeError("Job identity changed")]
            with self.assertRaisesRegex(RuntimeError, "Job identity"):
                control.observe(low_ram, memory, 101.0)
            api.bound.assert_not_called()
            verify.side_effect = None
            state = control.observe(low_ram, memory, 102.0)
            api.bound.assert_called_once_with(7 * 2**30)
            self.assertEqual(state["effective_maximum_working_set_bytes"], 7 * 2**30)
            self.assertEqual(state["verified_adjustments"], 1)
        finally:
            control.close()
        api.close.assert_called_once()

    def test_identity_is_rechecked_before_every_mutation_and_failed_readback_is_not_success(self):
        verify=Mock();api=Mock();control=physical.OwnedWorkingSetControl(
            SimpleNamespace(pid=123),settings.defaults(),verify,api_factory=lambda _:api)
        api.bound.return_value={'minimum_bytes':204800,'maximum_bytes':7*2**30,'flags':6}
        result=control.observe(sample(available_ram=2**30),{'rss':8*2**30},100.)
        self.assertEqual(result['verified_adjustments'],1);self.assertEqual(verify.call_count,3)
        verify.side_effect=RuntimeError('Job identity changed')
        with self.assertRaisesRegex(RuntimeError,'Job identity'):
            control.observe(sample(available_ram=512*2**20),{'rss':7*2**30},101.)
        self.assertEqual(api.bound.call_count,1)
        verify.side_effect=None;api.bound.side_effect=OSError('Readback failed')
        with self.assertRaisesRegex(OSError,'Readback'):
            control.observe(sample(available_ram=512*2**20),{'rss':7*2**30},102.)
        self.assertEqual(control.changes,1)
        control.close();api.close.assert_called_once()


CHILD = r'''
import hashlib,json,mmap,psutil,sys
from pathlib import Path
path=Path(sys.argv[1]);size=64*2**20
with path.open('xb') as file:file.truncate(size)
with path.open('r+b') as file,mmap.mmap(file.fileno(),0) as writable:
    for offset in range(0,size,4096):writable[offset]=offset//4096%251
    writable.flush()
private=bytearray(b'x'*(16*2**20));process=psutil.Process()
with path.open('rb') as file,mmap.mmap(file.fileno(),0,access=mmap.ACCESS_READ) as mapped:
    def status():return {'mapped_sha256':hashlib.sha256(mapped).hexdigest(),
        'private_sha256':hashlib.sha256(private).hexdigest(),'memory':process.memory_info()._asdict()}
    print(json.dumps(status()),flush=True)
    for command in sys.stdin:
        if command.strip()=='quit':break
        print(json.dumps(status()),flush=True)
'''


class WindowsMechanismTests(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt','Windows suspended-child working-set ABI')
    def test_initial_cap_is_verified_while_suspended_then_child_runs_with_original_data(self):
        with tempfile.TemporaryDirectory(prefix='physical-startup-',dir=os.environ.get('STRATA_TEST_TMP')) as directory:
            child=control=None
            try:
                child=subprocess.Popen([sys.executable,'-B','-c',CHILD,str(Path(directory)/'synthetic.bin')],
                    stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,
                    creationflags=0x4|0x08000000)
                process=psutil.Process(child.pid);created=process.create_time()
                def verify():
                    self.assertIsNone(child.poll());self.assertEqual(psutil.Process(child.pid).create_time(),created)
                control=physical.OwnedWorkingSetControl(process,settings.defaults(),verify)
                original=dict(control.api.original)
                state=control.prepare_start(sample(),process.memory_info()._asdict(),100.)
                self.assertEqual(state['effective_maximum_working_set_bytes'],2**30)
                self.assertTrue(control.api.read()['flags']&4)
                process.resume();before=json.loads(child.stdout.readline())
                child.stdin.write('hash\n');child.stdin.flush();after=json.loads(child.stdout.readline())
                for key in ('mapped_sha256','private_sha256'):self.assertEqual(before[key],after[key])
                self.assertEqual(control.api.restore(),original)
                child.stdin.write('quit\n');child.stdin.flush();child.wait(timeout=15)
                self.assertEqual(child.returncode,0,child.stderr.read())
                print(json.dumps({'cap_verified_before_resume':True,'cap_bytes':2**30,
                    'mapped_private_hashes_preserved':True,'original_limits_restored':True,'child_retired':True}))
            finally:
                if control:control.close()
                if child:
                    if child.poll() is None:
                        self.assertEqual(psutil.Process(child.pid).create_time(),created)
                        child.terminate();child.wait(timeout=15)
                    for stream in (child.stdin,child.stdout,child.stderr):stream.close()

    @unittest.skipUnless(os.name=='nt','Windows owned-child working-set ABI')
    def test_native_cap_and_restore_preserve_mapped_and_private_data_without_commit_growth(self):
        with tempfile.TemporaryDirectory(prefix='physical-residency-fixture-',dir=os.environ.get('STRATA_TEST_TMP',r'D:\Codex\strata\state\tmp')) as directory:
            child=None;api=None
            try:
                path=Path(directory)/'synthetic.bin'
                child=subprocess.Popen([sys.executable,'-B','-c',CHILD,str(path)],stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,creationflags=0x08000000)
                process=psutil.Process(child.pid);identity=process.create_time()
                before=json.loads(child.stdout.readline());self.assertIsNone(child.poll())
                self.assertEqual(process.create_time(),identity);api=physical.WindowsWorkingSetAPI(child.pid)
                maximum=32*2**20;actual=api.bound(maximum)
                self.assertEqual(actual['maximum_bytes'],maximum);self.assertTrue(actual['flags']&4)
                child.stdin.write('hash\n');child.stdin.flush();after=json.loads(child.stdout.readline())
                for key in ('mapped_sha256','private_sha256'):self.assertEqual(before[key],after[key])
                self.assertLess(after['memory']['wset'],maximum+16*2**20)
                self.assertLess(abs(after['memory']['private']-before['memory']['private']),4*2**20)
                restored=api.restore();self.assertEqual(restored,api.original)
                print(json.dumps({'synthetic_working_set_before':before['memory']['wset'],
                    'synthetic_working_set_after':after['memory']['wset'],'verified_cap':maximum,
                    'mapped_and_private_data_unchanged':True,'original_limits_restored':True}))
                child.stdin.write('quit\n');child.stdin.flush();child.wait(timeout=15)
                self.assertEqual(child.returncode,0,child.stderr.read())
            finally:
                if api:api.close()
                if child:
                    if child.poll() is None:
                        self.assertEqual(psutil.Process(child.pid).create_time(),identity)
                        child.terminate();child.wait(timeout=15)  # Only this exact synthetic child.
                    for stream in (child.stdin,child.stdout,child.stderr):stream.close()


if __name__=='__main__':unittest.main()
