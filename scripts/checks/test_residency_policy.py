"""CPU-only incident replay and adaptive-residency contracts; never model inference."""
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as guard
import interactive_guard_settings as settings
from guarded_qwen_backend import GuardedQwen
from model_controller import Busy
from native_log_observer import NativeLogObserver
from test_qwen36_allocation_guard import sample


class ResidencyTests(unittest.TestCase):
    def test_saved_shared_growth_stop_replayed_without_weakening_emergency_limits(self):
        # Actual preserved abort values; shared reference reconstructed from its
        # recorded observed delta, not mislabelled as a retained baseline sample.
        aborted=sample(100.,available_ram=9293930496,committed=53698830336,
            commit_limit=55693332480,gpu_total=21458059264,gpu_dedicated=20216938496,
            gpu_shared=1162629120,pages_input=67.72044698504808,pages_output=0)
        baseline={**aborted,'gpu_shared':1162629120-290426880}
        old=guard.Policy(baseline,100.,interactive_policy={**settings.defaults(),'adaptive_residency_enabled':False})
        new=guard.Policy(baseline,100.,interactive_policy=settings.defaults())
        self.assertEqual(old.check(aborted,100.),'shared GPU growth hard limit')
        self.assertIsNone(new.check(aborted,100.))
        self.assertEqual(new.residency.current['state'],'settling_shared_memory')
        self.assertFalse(new.residency.current['accepting_requests'])
        self.assertIsNone(new.check({**aborted,'at':102.1},102.1))
        self.assertTrue(new.residency.current['accepting_requests'])
        self.assertEqual(new.residency.current['shared_reference_bytes'],aborted['gpu_shared'])
        self.assertEqual(new.residency.current['learned_shared_references'],1)
        self.assertFalse(new.residency.current['capabilities']['live_gpu_layer_resize'])
        for change in ({'available_ram':199999999},{'committed':55693332480-199999999},
                       {'new_errors':[{'provider':'Display','id':4101}]}):
            self.assertIsNotNone(new.check({**aborted,**change},100.))

    def test_low_vram_is_admission_rejection_but_live_request_backpressure(self):
        p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
        low=sample(gpu_dedicated=19.5*guard.GIB)
        self.assertIn('GPU',p.check(low,100.,admission=True))
        self.assertIsNone(p.check(low,100.))
        self.assertEqual(p.residency.current['state'],'waiting_for_headroom')
        self.assertIsNone(p.check(sample(101.),101.))
        self.assertEqual(p.residency.current['state'],'recovering_headroom')
        self.assertIsNone(p.check(sample(103.1),103.1))
        self.assertTrue(p.residency.current['accepting_requests'])

    def test_new_requests_wait_before_ram_commit_emergency_without_changing_hard_limits(self):
        for change,signal in [({'available_ram':300000000},'low_ram_headroom'),
                              ({'committed':48*guard.GIB-300000000},'low_commit_headroom')]:
            p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
            self.assertIsNone(p.check(sample(**change),100.))
            self.assertIn(signal,p.residency.current['signals'])
            self.assertEqual(p.interactive_policy['ram_stop_bytes'],200000000)

    def test_only_sustained_writes_trigger_paging_backpressure(self):
        p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
        for t in (100.,103.):
            self.assertIsNone(p.check(sample(t,available_ram=guard.GIB,pages_input=20000),t))
            self.assertTrue(p.residency.current['accepting_requests'])
        for t in (104.,106.1):
            self.assertIsNone(p.check(sample(t,pages_input=3000,pages_output=300),t))
        self.assertIn('sustained_system_paging',p.residency.current['signals'])

    def test_reference_is_not_learned_when_headroom_is_low_or_shared_keeps_moving(self):
        p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
        for t in range(100,110):
            self.assertIsNone(p.check(sample(t,gpu_shared=(400+20*(t-100))*2**20),t))
        self.assertEqual(p.residency.current['learned_shared_references'],0)
        for t in range(110,120):
            p.check(sample(t,gpu_shared=800*2**20,gpu_dedicated=19.99*guard.GIB),t)
        self.assertEqual(p.residency.current['learned_shared_references'],0)
        self.assertLessEqual(len(p.residency.current['recent_transitions']),32)

    def test_stable_gpu_target_shortfall_does_not_permanently_starve_requests(self):
        p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
        # Observed live shortfall after successful mmap load: ~23MiB below a
        # performance reserve despite healthy host commit/RAM and no errors.
        free=1049735168
        for t in (100.,102.1,104.2):
            self.assertIsNone(p.check(sample(t,gpu_dedicated=20*guard.GIB-free,gpu_shared=319*2**20),t))
        feedback=p.residency.current
        self.assertTrue(feedback['accepting_requests'])
        self.assertEqual(feedback['gpu_target_adjustments'],1)
        self.assertLess(feedback['effective_gpu_request_headroom_bytes'],free)
        self.assertEqual(feedback['configured_gpu_admission_reserve_bytes'],guard.GIB)
        self.assertEqual(feedback['learned_shared_references'],1)
        self.assertIn('GPU',p.check(sample(105.,gpu_dedicated=20*guard.GIB-free),105.,admission=True))

    def test_gpu_minimum_and_unstable_pressure_cannot_be_learned_away(self):
        for low_host in ({},{'available_ram':300000000},{'committed':48*guard.GIB-300000000}):
            p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
            for t in (100.,103.,106.):
                self.assertIsNone(p.check(sample(t,gpu_dedicated=20*guard.GIB-32*2**20,**low_host),t))
            self.assertFalse(p.residency.current['accepting_requests'])
            self.assertEqual(p.residency.current['gpu_target_adjustments'],0)
        p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
        for t,free in ((100.,400),(101.,600),(102.,400),(103.,600)):
            p.check(sample(t,gpu_dedicated=20*guard.GIB-free*2**20),t)
        self.assertEqual(p.residency.current['gpu_target_adjustments'],0)

    def test_benchmark_and_legacy_interactive_options_remain_strict(self):
        for kwargs in ({},{'interactive_physical_ram_floor_bytes':200000000},
                       {'interactive_policy':{**settings.defaults(),'adaptive_residency_enabled':False}}):
            p=guard.Policy(sample(),100.,**kwargs)
            self.assertIn('shared',p.check(sample(gpu_shared=400*2**20),100.))
            self.assertIn('GPU',p.check(sample(gpu_dedicated=19.5*guard.GIB),100.))
        with self.assertRaises(guard.GuardError):
            guard.run_guard({},Path('unused'),interactive_policy=settings.defaults())

    def test_telemetry_and_hardware_are_never_waived_by_feedback(self):
        p=guard.Policy(sample(),100.,interactive_policy=settings.defaults())
        for changed in ({'at':98.},{'gpu_shared':None},{'events_ok':False}):
            with self.assertRaises(guard.GuardError):p.check(sample(**changed),100.)
        self.assertIn('error',p.check(sample(new_errors=[{'provider':'Microsoft-Windows-WHEA-Logger','id':18}]),100.))

    def test_capacity_wait_never_unloads_or_uses_stale_feedback(self):
        s=SimpleNamespace(plan={'effective_interactive_policy':{**settings.defaults(),'pressure_wait_seconds':0}},
            residency_lock=threading.Lock(),done=threading.Event(),residency=None,
            rejection_message=lambda:'emergency stop')
        for feedback in (None,{'sampled_at':time.monotonic()-10,'accepting_requests':True},
                         {'sampled_at':time.monotonic(),'accepting_requests':False}):
            s.residency=feedback
            with self.assertRaisesRegex(Busy,'kept loaded'):GuardedQwen.wait_for_capacity(s)
        s.residency={'sampled_at':time.monotonic(),'accepting_requests':True}
        self.assertIsNone(GuardedQwen.wait_for_capacity(s))
        s.done.set()
        with self.assertRaisesRegex(guard.GuardError,'emergency'):GuardedQwen.wait_for_capacity(s)


class LogTests(unittest.TestCase):
    def test_logs_beyond_old_limit_are_incremental_and_native_errors_are_not_skipped(self):
        with tempfile.TemporaryDirectory(prefix='residency-logs-',dir=r'D:\Codex\strata\state\tmp') as tmp:
            path=Path(tmp)/'stderr.log'
            with path.open('wb') as stream:
                stream.write(b'load_mode = none\nCPU model buffer size = 10 MiB\n')
                stream.write(b'normal native progress\n'*450000)
                stream.write(b'0.12 E ggml VK_ERROR_OUT_OF_DEVICE_MEMORY\n')
            original=path.stat().st_size;self.assertGreater(original,8*2**20)
            observer=NativeLogObserver([path],guard.observe_allocations)
            for _ in range(original//observer.budget+2):observer.read()
            self.assertEqual(observer.bytes_read,original)
            self.assertEqual(observer.backlog,0)
            self.assertLessEqual(len(observer.tail),observer.tail_bytes)
            self.assertTrue(observer.allocations['native_errors'])
            self.assertTrue(observer.allocations['cpu_model'])
            self.assertFalse(observer.snapshot()['log_size_alone_ejects_model'])
            self.assertEqual(path.stat().st_size,original)

    def test_split_native_error_and_unexpected_log_truncation_are_detected(self):
        with tempfile.TemporaryDirectory(prefix='residency-logs-',dir=r'D:\Codex\strata\state\tmp') as tmp:
            path=Path(tmp)/'stderr.log';path.write_text('0.12 E ggml VK_ER')
            observer=NativeLogObserver([path],guard.observe_allocations,budget=4)
            for _ in range(4):observer.read()
            with path.open('a') as f:f.write('ROR_OUT_OF_DEVICE_MEMORY\n')
            for _ in range(10):observer.read()
            self.assertTrue(observer.allocations['native_errors'])
            path.write_text('')
            with self.assertRaisesRegex(RuntimeError,'identity/size'):observer.read()


if __name__=='__main__':unittest.main()
