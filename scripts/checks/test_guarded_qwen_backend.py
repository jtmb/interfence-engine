"""Focused managed-Qwen admission/retirement checks; no model, GPU or exhaustion."""
import contextlib
import copy
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import guarded_qwen_backend as managed
import qwen36_allocation_guard as guard
import interactive_guard_settings as settings
from model_controller import Busy, WindowsOwnership
import bonsai_model
import cybertiel_model
from routing_backend import scoped_thinking

CLEANUP=[]
CONFIG=json.loads(Path(r'D:\Codex\strata\profiles\qwen36-uncensored-guarded.json').read_text())


@contextlib.contextmanager
def fixture(config=None, *, benchmark_seconds=None):
    scratch=Path(os.environ.get('STRATA_TEST_TMP',guard.ROOT)).resolve()
    root=Path(tempfile.mkdtemp(prefix='managed-guard-fixture-',dir=scratch)).resolve()
    session=None
    try:
        config=CONFIG if config is None else config
        session=managed.GuardedQwen(config,config['model_name'],19082,Mock(),'public-fixture-key',
                                    benchmark_seconds=benchmark_seconds)
        session.marker=root/'admission.json';session.output=root
        yield session,root
    finally:
        if not root.is_relative_to(scratch) or root.is_symlink():
            raise RuntimeError('Fixture cleanup containment failed; retained: '+str(root))
        files=list(root.iterdir())
        if any(not p.is_file() or p.name not in ('admission.json','admission-retired.json','result.json',
                                                'admission-retired-on-retry.json','admission-retry-review.json',
                                                'stdout.log','stderr.log') for p in files):
            raise RuntimeError('Unexpected fixture contents; retained: '+str(root))
        if session is not None and session.process is not None and session.process.poll() is None:
            raise RuntimeError('Fixture process still active; retained: '+str(root))
        size=sum(p.stat().st_size for p in files)
        shutil.rmtree(root)
        CLEANUP.append({'path':str(root),'removed_bytes':size,'inactive':True,
                        'regeneration':'test_guarded_qwen_backend.py synthetic marker/mock or benign suspended child'})


class ManagedGuardTests(unittest.TestCase):
    def test_known_telemetry_timing_stop_archives_retired_admission_without_automatic_restart(self):
        with fixture() as (s,root):
            identity={'pid':123,'created':1,'exe':'fixture','argv':['fixture']}
            s.process=Mock();s.process.poll.return_value=0
            s.marker_bytes=json.dumps({'state':'admitted','process':identity}).encode()
            s.marker.write_bytes(s.marker_bytes)
            report={'status':'stopped','reason':'Stale/future telemetry','retired':True,
                'ownership':identity,'telemetry_worker_retired':True,'action_worker_retired':True,
                'telemetry_errors':[],'samples':[{'events_ok':True,'new_errors':[]}],
                'allocations':{'native_errors':None}}
            with patch.object(guard,'run_guard',return_value=report) as run:s.work()
            self.assertEqual(run.call_count,1)
            self.assertFalse(s.marker.exists())
            self.assertEqual((root/'admission-retired.json').read_bytes(),s.marker_bytes)
            self.assertEqual(json.loads((root/'result.json').read_text())['reason'],'Stale/future telemetry')
            for change in ({'retired':False},{'action_worker_retired':False},
                           {'telemetry_errors':['unavailable sensor']},
                           {'samples':[{'events_ok':True,'new_errors':[{'provider':'Display'}]}]},
                           {'allocations':{'native_errors':['VK_ERROR_DEVICE_LOST']}}):
                original=s.report;s.report={**report,**change}
                self.assertFalse(s.verified_resource_retirement());s.report=original
    def test_interactive_ram_and_commit_cutoffs_reach_guard_and_status(self):
        with fixture() as (s,root):
            self.assertEqual(s.guard_options['interactive_policy']['ram_stop_bytes'],200_000_000)
            self.assertEqual(s.plan['hard_ram_floor_bytes'],200_000_000)
            self.assertEqual(s.snapshot()['early_stop_bytes'],200_000_000)
            self.assertEqual(s.guard_options['interactive_policy']['commit_stop_bytes'],200_000_000)
            for key in ('hard_commit_floor_bytes','commit_early_stop_bytes','startup_commit_admission_bytes'):
                self.assertEqual(s.snapshot()[key],200_000_000)
            with patch.object(guard,'run_guard',return_value={'status':'bounded_inference_completed','retired':True}) as run:
                s.work()
            self.assertEqual(run.call_args.kwargs['interactive_policy']['ram_stop_bytes'],200_000_000)
            self.assertEqual(run.call_args.kwargs['interactive_policy']['commit_stop_bytes'],200_000_000)
            self.assertIsNone(run.call_args.kwargs['action_timeout'])
    def test_work_preserves_resource_stop_witness_without_a_permanent_fence(self):
        with fixture() as (s, root):
            identity={'pid':123,'created':1,'exe':'fixture','argv':['fixture']}
            s.process=Mock();s.process.poll.return_value=0
            s.marker_bytes=json.dumps({'state':'admitted','process':identity}).encode()
            s.marker.write_bytes(s.marker_bytes)
            report={'status':'stopped','reason':'physical RAM admission/early-stop limit','retired':True,
                    'ownership':identity,'telemetry_worker_retired':True,'action_worker_retired':True}
            with patch.object(guard,'run_guard',return_value=report):s.work()
            self.assertFalse(s.marker.exists())
            self.assertEqual((root/'admission-retired.json').read_bytes(),s.marker_bytes)
            self.assertTrue(json.loads((root/'result.json').read_text())['managed_admission_retired'])

    def test_only_known_verified_resource_retirement_can_release_fence(self):
        with fixture() as (s, root):
            identity={'pid':123,'created':1,'exe':'fixture','argv':['fixture']}
            s.process=Mock();s.process.poll.return_value=0
            s.marker_bytes=json.dumps({'state':'admitted','process':identity}).encode()
            s.marker.write_bytes(s.marker_bytes)
            s.report={'status':'stopped','reason':'physical RAM admission/early-stop limit','retired':True,
                      'ownership':identity,'telemetry_worker_retired':True,'action_worker_retired':True}
            self.assertTrue(s.verified_resource_retirement())
            s.report['reason']='sustained hard-fault/write pressure'
            self.assertTrue(s.verified_resource_retirement())
            for change in ({'reason':'new WHEA/display/System error'},{'retired':False},
                           {'telemetry_worker_retired':False},{'ownership':{}},{'retirement_error':'unknown'}):
                before=s.report.copy();s.report.update(change)
                self.assertFalse(s.verified_resource_retirement());s.report=before

    def test_unique_bindings_and_protected_settings(self):
        p=managed.runtime_plan(CONFIG,CONFIG['model_name'],19082)
        for flag in ('--host','--port','--alias','--ctx-size'):self.assertEqual(p['argv'].count(flag),1)
        self.assertEqual(p['argv'][p['argv'].index('--ctx-size')+1],'131072')
        for flag in ('--cache-type-k','--cache-type-v'):self.assertEqual(p['argv'][p['argv'].index(flag)+1],'q8_0')

    def test_pending_admission_never_replayed(self):
        with fixture() as (s,root),patch.object(guard,'preflight') as preflight:
            s.marker.write_text('{"state":"admitted","owner":"synthetic"}')
            with self.assertRaisesRegex(guard.GuardError,'No replacement model was started'):s.start()
            self.assertEqual(s.snapshot()['state'],'stopped')
            self.assertNotIn('operator review',s.rejection_message())
            self.assertNotIn('Memory guards',s.rejection_message())
            preflight.assert_not_called();self.assertIsNone(s.process)

    def recovery_fixture(self, session, root, *, reason='new WHEA/display/System error', events=None):
        identity={'pid':123,'created':1,'exe':'fixture','argv':['fixture']}
        events=([dict(provider='Service Control Manager',id=7023,level=2,record=193690)]
                if events is None else events)
        report=dict(status='stopped',reason=reason,retired=True,action_worker_retired=True,
                    telemetry_worker_retired=True,ownership=identity,telemetry_errors=[],
                    samples=[dict(events_ok=True,new_errors=events)],
                    abort_sample=dict(new_errors=events),allocations=dict(native_errors=None))
        marker=dict(state='stopped_requires_review',model=session.plan['argv'][-1],process=identity,
                    output=str(root),report=str(root/'result.json'),reason=reason,retired=True)
        session.output_root=root.parent
        session.marker.write_text(json.dumps(marker));(root/'result.json').write_text(json.dumps(report))
        return session.marker.read_bytes(),(root/'result.json').read_bytes()

    def test_load_recovers_retired_background_failure_without_rewriting_witness_or_spawning(self):
        with fixture(cybertiel_model.profile()) as (s,root):
            before=self.recovery_fixture(s,root)
            observed=dict(provider='Service Control Manager',id=7023,level=2,record=193690,
                          service='vgc',service_error='%%1')
            reader=Mock();reader.query.return_value=[observed]
            process=Mock();process.create_time.return_value=2  # A reused PID is not the original process.
            with patch.object(guard,'WindowsEvents',return_value=reader),\
                 patch.object(guard.psutil,'Process',return_value=process),\
                 patch.object(guard,'preflight_host') as preflight,patch.object(guard,'run_guard') as run:
                s.recover_previous_admission()
            preflight.assert_called_once_with(controller_pid=os.getpid());run.assert_not_called()
            self.assertFalse(s.marker.exists())
            self.assertEqual((root/'admission-retired-on-retry.json').read_bytes(),before[0])
            self.assertEqual((root/'result.json').read_bytes(),before[1])
            self.assertIn('Service Control Manager event 7023 (vgc)',s.previous_stop and managed.stop_description(s.previous_stop))
            self.assertEqual(json.loads((root/'admission-retry-review.json').read_text())['observed_events'],[observed])

    def test_load_recovers_known_retired_resource_failure_without_manual_reset(self):
        with fixture(cybertiel_model.profile()) as (s,root):
            before=self.recovery_fixture(s,root,reason='commit headroom admission/early-stop limit',events=[])
            with patch.object(guard.psutil,'Process',side_effect=guard.psutil.NoSuchProcess(123)),\
                 patch.object(guard,'preflight_host'):
                s.recover_previous_admission()
            self.assertFalse(s.marker.exists());self.assertEqual((root/'result.json').read_bytes(),before[1])

    def test_unknown_hardware_mismatch_and_live_process_cannot_recover(self):
        for case in ('unknown-service','hardware','event-mismatch','live-process','retirement','benchmark'):
            with self.subTest(case=case),fixture(cybertiel_model.profile()) as (s,root):
                events=[dict(provider='Microsoft-Windows-WHEA-Logger',id=18,level=2,record=193690)] if case=='hardware' else None
                self.recovery_fixture(s,root,events=events)
                if case=='retirement':
                    report=json.loads((root/'result.json').read_bytes());report['retired']=False
                    (root/'result.json').write_text(json.dumps(report))
                if case=='benchmark':s.plan['benchmark_guard']={'mode':'fixture'}
                before=s.marker.read_bytes(),(root/'result.json').read_bytes()
                observed=dict(provider='Service Control Manager',id=7023,level=2,
                              record=193691 if case=='event-mismatch' else 193690)
                if case!='unknown-service':observed.update(service='vgc',service_error='%%1')
                reader=Mock();reader.query.return_value=[observed]
                process=Mock();process.create_time.return_value=1 if case=='live-process' else 2
                with patch.object(guard,'WindowsEvents',return_value=reader),\
                     patch.object(guard.psutil,'Process',return_value=process),\
                     patch.object(guard,'preflight_host'),self.assertRaises(guard.GuardError):
                    s.recover_previous_admission()
                self.assertEqual(s.marker.read_bytes(),before[0]);self.assertEqual((root/'result.json').read_bytes(),before[1])
                self.assertFalse((root/'admission-retired-on-retry.json').exists())

    def test_background_warning_exception_never_releases_a_benchmark_stop(self):
        identity={'pid':123}
        event=dict(provider='Service Control Manager',id=7023,level=2,record=193690,service='vgc',service_error='%%1')
        report=dict(status='stopped',reason='new WHEA/display/System error',retired=True,
                    telemetry_worker_retired=True,action_worker_retired=True,ownership=identity,
                    samples=[dict(events_ok=True,new_errors=[event])])
        self.assertTrue(managed.retryable_retired_stop(report,identity,interactive=True))
        self.assertFalse(managed.retryable_retired_stop(report,identity))

    def test_unexpected_process_exit_is_failure(self):
        with fixture() as (s,root):
            s.process=Mock();s.process.poll.return_value=1
            with self.assertRaisesRegex(guard.GuardError,'outside an unload'):s.live_action()

    def finish(self,status):
        with fixture() as (s,root):
            s.marker_bytes=b'{"state":"admitted"}';s.marker.write_bytes(s.marker_bytes)
            report={'status':status,'retired':True,'reason':None if status=='bounded_inference_completed' else 'synthetic telemetry failure'}
            with patch.object(guard,'run_guard',return_value=report):s.work()
            self.assertTrue(s.done.is_set())
            if status=='bounded_inference_completed':
                self.assertFalse(s.marker.exists());self.assertTrue(s.report['managed_admission_retired'])
                self.assertIsNone(s.snapshot()['reason']);self.assertEqual(s.snapshot()['state'],'unloaded')
            else:self.assertEqual(json.loads(s.marker.read_text())['state'],'stopped_requires_review')

    def test_verified_unload_retires_marker(self):self.finish('bounded_inference_completed')
    def test_guard_stop_keeps_review_marker(self):self.finish('stopped')

    @unittest.skipUnless(os.name=='nt','Windows nested Job check')
    def test_nested_jobs_retire_benign_suspended_child(self):
        with fixture() as (s,root):
            try:parent=WindowsOwnership()
            except Busy:self.skipTest('Existing controller owns endpoint; preserve it rather than interrupting active runtime')
            owner=None;p=None
            s.parent_owner=parent
            try:
                owner=s.owner_factory()
                argv=['-B','-c','import time; time.sleep(30)']
                p=subprocess.Popen([sys.executable,*argv],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL,creationflags=4|0x08000000)
                owner.attach(p);self.assertTrue(owner.contains(p))
                record=guard.identity(p,sys.executable,argv);guard.verify_identity(record,p,sys.executable,argv)
                guard.psutil.Process(p.pid).resume();owner.retire(p)
                self.assertIsNotNone(p.poll());self.assertEqual(owner.active(),0)
            finally:
                if owner and p and p.poll() is None:owner.retire(p)
                if owner:owner.close()
                parent.close_handle(parent.job);parent.close_handle(parent.mutex)


class CyberTielBenchmarkTests(unittest.TestCase):
    def test_qualified_managed_profiles_preserve_transport_artifacts_environment_and_memory_guards(self):
        for identity,cpu,mtp,cpuvision in ((cybertiel_model.MANAGED_FAST,16,2,True),
                (cybertiel_model.MANAGED_FALLBACK,26,3,False)):
            cfg=cybertiel_model.managed_profile(identity);before=copy.deepcopy(cfg)
            with patch.dict(os.environ,{cybertiel_model.DISABLE_HOST_VISIBLE:'1'},clear=False):
                s=managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key')
            p=s.plan
            self.assertEqual(cfg,before)
            self.assertEqual(p['managed_profile_id'],identity)
            self.assertEqual(p['benchmark_cpu_gate_up_layers'],cpu)
            self.assertEqual(p['argv'][p['argv'].index('--spec-draft-n-max')+1],str(mtp))
            self.assertEqual('--no-mmproj-offload' in p['argv'],cpuvision)
            self.assertEqual((p['context_capacity'],p['target_kv'],p['draft_kv']),(131072,'q8_0','q8_0'))
            self.assertEqual(p['model']['sha256'],cybertiel_model.SHA256)
            self.assertNotIn(cybertiel_model.DISABLE_HOST_VISIBLE,s.environment)
            self.assertEqual(s.environment[cybertiel_model.EXPERT_STREAM_ENV],'1')
            self.assertEqual(s.guard_options,{'action_timeout':None,'extra_startup_reserve':True,
                'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True,
                'interactive_policy':settings.resolve(settings.defaults())})
            self.assertEqual(s.snapshot()['dedicated_vram_reserve_bytes'],guard.GIB)
            self.assertEqual(s.snapshot()['hard_ram_floor_bytes'],200_000_000)
            self.assertEqual(s.snapshot()['startup_admission_bytes'],200_000_000)
            self.assertEqual(s.snapshot()['startup_commit_admission_bytes'],200_000_000)
            with patch.object(cybertiel_model,'verify_rebar_memory_capability',return_value={}):
                cybertiel_model.verify_artifact(p)
                bad=copy.deepcopy(p);bad['argv'][bad['argv'].index('--port')+1]='19083'
                with self.assertRaises(guard.GuardError):cybertiel_model.verify_artifact(bad)
            for flag,value in (('--ctx-size','65536'),('--cache-type-k','q4_0'),('--ubatch-size','128')):
                bad=copy.deepcopy(cfg);bad['args'][bad['args'].index(flag)+1]=value
                with self.assertRaises(guard.GuardError):managed.runtime_plan(bad,cybertiel_model.NATIVE,19082)
        cfg=cybertiel_model.managed_profile()
        with patch.dict(os.environ,{'GGML_VK_FORCE_DEVICE':'0'},clear=False):
            with self.assertRaises(guard.GuardError):managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key')

    def test_cpu24_min1024_controller_plan_matches_qualified_candidate(self):
        cfg=json.loads(Path(r'D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json').read_text('utf-8-sig'))
        before=copy.deepcopy(cfg)
        candidate=cybertiel_model.gate_up24_noop_benchmark_plan(cfg)['argv']
        expected=list(candidate)
        expected[expected.index('--port')+1]='19082'
        host_index=expected.index('--host')
        expected[host_index:host_index]=['--image-min-tokens','1024']
        session=managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key',
            benchmark_seconds=900,benchmark_cpu24_v2_vision_min1024=True)
        self.assertEqual(session.plan['argv'],expected)
        self.assertEqual(cfg,before)
        self.assertEqual(session.plan['benchmark_cpu_gate_up_layers'],24)
        self.assertFalse(session.plan['benchmark_op_offload'])
        self.assertEqual(session.plan['benchmark_guard']['image_min_tokens'],1024)
        self.assertEqual(session.plan['benchmark_guard']['startup_admission_bytes'],8*guard.GIB)
        self.assertEqual(session.plan['benchmark_guard']['dedicated_vram_reserve_bytes'],guard.GIB)
        self.assertEqual(session.guard_options,{'action_timeout':900,'extra_startup_reserve':True,
            'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True})

    def test_cpu24_min1024_requires_standalone_bounded_vision_mode(self):
        cfg=json.loads(Path(r'D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json').read_text('utf-8-sig'))
        for kwargs in ({'benchmark_cpu24_v2_vision_min1024':True},
                       {'benchmark_seconds':900,'benchmark_no_op_offload':True,
                        'benchmark_cpu24_v2_vision_min1024':True},
                       {'benchmark_seconds':900,'benchmark_cpu_gate_up23':True,
                        'benchmark_cpu24_v2_vision_min1024':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(guard.GuardError):
                managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key',**kwargs)
        text_only=cybertiel_model.profile()
        with self.assertRaisesRegex(guard.GuardError,'vision model'):
            managed.GuardedQwen(text_only,cybertiel_model.NATIVE,19082,Mock(),'fixture-key',
                benchmark_seconds=900,benchmark_cpu24_v2_vision_min1024=True)

    def test_cpu24_min1024_rebar_is_bounded_scoped_and_keeps_every_guard(self):
        from cybertiel_model import DISABLE_HOST_VISIBLE, cpu24_min1024_rebar_benchmark_plan
        cfg=json.loads(Path(r'D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json').read_text('utf-8-sig'))
        with patch.dict(os.environ,{DISABLE_HOST_VISIBLE:'1'},clear=False):
            session=managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key',
                benchmark_seconds=900,benchmark_cpu24_min1024_rebar=True)
        candidate=cpu24_min1024_rebar_benchmark_plan(cfg)
        candidate['argv'][candidate['argv'].index('--port')+1]='19082'
        self.assertEqual(session.plan['argv'],candidate['argv'])
        self.assertEqual(session.plan['environment_overrides'],{})
        self.assertEqual(session.plan['environment_remove'],[DISABLE_HOST_VISIBLE])
        self.assertNotIn(DISABLE_HOST_VISIBLE,session.environment)
        self.assertTrue(session.plan['requires_rebar_visible_memory'])
        self.assertEqual(session.guard_options,{'action_timeout':900,'extra_startup_reserve':True,
            'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True})
        self.assertEqual(session.plan['benchmark_guard']['startup_admission_bytes'],8*guard.GIB)
        self.assertEqual(session.plan['benchmark_guard']['dedicated_vram_reserve_bytes'],guard.GIB)
        self.assertEqual(session.plan['benchmark_guard']['image_min_tokens'],1024)
        self.assertTrue(session.plan['benchmark_guard']['rebar_visible_memory'])

    def test_cpu24_min1024_rebar_rejects_unbounded_combined_or_unknown_environment_modes(self):
        from cybertiel_model import DISABLE_HOST_VISIBLE
        cfg=json.loads(Path(r'D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json').read_text('utf-8-sig'))
        for kwargs in ({'benchmark_cpu24_min1024_rebar':True},
                       {'benchmark_seconds':900,'benchmark_no_op_offload':True,'benchmark_cpu24_min1024_rebar':True},
                       {'benchmark_seconds':900,'benchmark_cpu_gate_up23':True,'benchmark_cpu24_min1024_rebar':True},
                       {'benchmark_seconds':900,'benchmark_cpu24_v2_vision_min1024':True,'benchmark_cpu24_min1024_rebar':True}):
            with self.subTest(kwargs=kwargs),self.assertRaises(guard.GuardError):
                managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key',**kwargs)
        with patch.dict(os.environ,{'GGML_VK_FORCE_DEVICE':'0'},clear=False):
            with self.assertRaisesRegex(guard.GuardError,'environment'):
                managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key',
                    benchmark_seconds=900,benchmark_cpu24_min1024_rebar=True)

    def test_explicit_mode_preserves_model_args_marker_and_interactive_policy(self):
        cfg=cybertiel_model.profile();before=copy.deepcopy(cfg)
        interactive=managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key')
        benchmark=managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,Mock(),'fixture-key',benchmark_seconds=900)
        self.assertEqual(cfg,before)
        self.assertEqual(interactive.plan['argv'],benchmark.plan['argv'])
        self.assertEqual(interactive.marker,benchmark.marker)  # Never bypass a stopped admission.
        self.assertEqual(interactive.guard_options,{'action_timeout':None,'extra_startup_reserve':False,
            'require_dedicated_vram_reserve':False,'limit_shared_gpu_growth':False,
            'interactive_policy':settings.resolve(settings.defaults(),False,False)})
        self.assertNotIn('benchmark_guard',interactive.plan)
        self.assertNotIn('benchmark_guard',interactive.snapshot())
        self.assertEqual(benchmark.guard_options,{'action_timeout':900,'extra_startup_reserve':True,
            'require_dedicated_vram_reserve':True,'limit_shared_gpu_growth':True})
        status=benchmark.snapshot()
        self.assertEqual(status['benchmark_guard']['startup_admission_bytes'],8*guard.GIB)
        self.assertEqual(status['benchmark_guard']['dedicated_vram_reserve_bytes'],guard.GIB)
        self.assertEqual(status['hard_ram_floor_bytes'],4*guard.GIB)
        self.assertEqual(status['hard_commit_floor_bytes'],4*guard.GIB)
        self.assertEqual(status['early_stop_bytes'],5*guard.GIB)
        self.assertEqual(status['commit_early_stop_bytes'],5*guard.GIB)
        self.assertEqual(status['startup_commit_admission_bytes'],8*guard.GIB)

    def test_invalid_or_foreign_benchmark_modes_fail_before_work(self):
        for seconds in (False,True,0,59,3601,900.0,'900'):
            with self.subTest(seconds=seconds),self.assertRaises(guard.GuardError):
                managed.GuardedQwen(CONFIG,CONFIG['model_name'],19082,Mock(),'fixture-key',benchmark_seconds=seconds)
        with self.assertRaisesRegex(guard.GuardError,'restricted to CyberTiel'):
            managed.GuardedQwen(CONFIG,CONFIG['model_name'],19082,Mock(),'fixture-key',benchmark_seconds=900)

    def test_benchmark_work_enforces_admission_gpu_and_live_stops(self):
        # Exercise the real managed work -> run_guard -> Policy boundary. Only
        # telemetry, native process/Job and HTTP are synthetic; no GPU/model.
        from test_qwen36_allocation_guard import sample
        real_run=guard.run_guard
        cases=(('admission', 'RAM', False),('vram','GPU',False),
               ('shared','shared',True),('ram','RAM',True),
               ('commit','commit',True),('events','error',True),
               ('paging','pressure',True),('telemetry','telemetry',True))
        for case,reason,spawned in cases:
            with self.subTest(case=case),fixture(cybertiel_model.profile(),benchmark_seconds=900) as (s,root):
                process=Mock(pid=12345);process.poll.return_value=None
                owner=Mock();owner.contains.return_value=True
                owner.attach.side_effect=lambda p:setattr(s,'process',p)
                owner.retire.side_effect=lambda p:setattr(p.poll,'return_value',0)
                native=Mock();native.memory_info.return_value._asdict.return_value={'rss':123}
                http=Mock();http.getresponse.return_value.status=200
                http.getresponse.return_value.read.return_value=b'{"status":"ok"}'
                class Telemetry:
                    def sample(self):
                        changes={}
                        if case=='admission':changes['available_ram']=7.9*guard.GIB
                        if case=='vram':changes['gpu_dedicated']=19.5*guard.GIB
                        if s.ready.is_set():
                            if case=='shared':changes['gpu_shared']=400*2**20
                            if case=='ram':changes['available_ram']=4.9*guard.GIB
                            if case=='commit':changes['committed']=43.1*guard.GIB
                            if case=='events':changes['new_errors']=[{'provider':'Display','id':4101}]
                            if case=='paging':changes.update(pages_input=3000,pages_output=300)
                            if case=='telemetry':raise guard.GuardError('synthetic telemetry unavailable')
                        return sample(time.monotonic(),**changes)
                    def close(self):pass
                spawn=Mock(return_value=process)
                def guarded(plan,output,**kwargs):
                    self.assertEqual(kwargs['action_timeout'],900)
                    self.assertTrue(kwargs['extra_startup_reserve'])
                    self.assertTrue(kwargs['require_dedicated_vram_reserve'])
                    self.assertTrue(kwargs['limit_shared_gpu_growth'])
                    kwargs['owner_factory']=lambda:owner
                    return real_run(plan,output,telemetry_factory=Telemetry,popen=spawn,**kwargs)
                with patch.object(guard,'run_guard',side_effect=guarded),\
                     patch.object(guard,'identity',return_value={'pid':12345}),\
                     patch.object(guard,'verify_identity'),patch.object(guard.psutil,'Process',return_value=native),\
                     patch.object(guard.http.client,'HTTPConnection',return_value=http),patch.object(guard,'INTERVAL',.01):
                    s.work()
                self.assertTrue(s.done.is_set())
                self.assertEqual(s.report['status'],'stopped')
                self.assertIn(reason,s.report['reason'])
                self.assertEqual(s.report['spawn_attempted'],spawned)
                self.assertEqual(spawn.called,spawned)
                self.assertTrue(s.report['telemetry_worker_retired'])
                if spawned:
                    self.assertTrue(s.report['retired'])
                    self.assertTrue(s.report['action_worker_retired'])
                    self.assertIsNotNone(process.poll())
                else:
                    native.resume.assert_not_called()


class BonsaiGuardTests(unittest.TestCase):
    def config(self):
        plan=bonsai_model.build_plan();args=list(plan['argv'])
        for flag in ('--host','--port','--alias'):
            i=args.index(flag);del args[i:i+2]
        return {'qwen_guard':'bonsai-conservative-v1','exe':guard.EXE,
            'exe_sha256':'da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036',
            'args':args,'bonsai_placement':{'cache':'q8_0','threads':12,'ubatch':128}}

    def test_bonsai_non_mtp_profile_and_distinct_latch(self):
        s=managed.GuardedQwen(self.config(),bonsai_model.NATIVE,19082,Mock(),'fixture-key')
        self.assertEqual(s.family,'bonsai2');self.assertEqual(s.marker.name,'bonsai2-managed-admission.json')
        self.assertEqual(s.snapshot()['kind'],'bonsai2-conservative-v1')
        self.assertIsNone(s.plan['verified_head'])
        self.assertFalse(any(x.startswith('--spec-') for x in s.plan['argv']))
        self.assertIsNone(s.process)

    def test_bonsai_runtime_rejects_context_head_and_binding_changes(self):
        for extra in (['--spec-type','draft-mtp'],['--host','0.0.0.0']):
            cfg=copy.deepcopy(self.config());cfg['args']+=extra
            with self.assertRaises(guard.GuardError):managed.runtime_plan(cfg,bonsai_model.NATIVE,19082)
        cfg=self.config();cfg['args'][cfg['args'].index('--ctx-size')+1]='65536'
        with self.assertRaises(guard.GuardError):managed.runtime_plan(cfg,bonsai_model.NATIVE,19082)
        with self.assertRaises(guard.GuardError):managed.runtime_plan(self.config(),bonsai_model.NATIVE,8082)

    def test_non_mtp_exception_cannot_select_foreign_weights(self):
        plan=bonsai_model.build_plan();plan['model']['path']=guard.MODEL
        with self.assertRaisesRegex(guard.GuardError,'artifact/head'):guard.verify_artifact(plan)

    def test_thinking_cap_leaves_other_models_untouched(self):
        payload={'chat_template_kwargs':{'enable_thinking':False,'reasoning_effort':'xhigh'}}
        for name in ('qwen3.8-9b-distill-q8_0','qwen3.8-flash-next-coder-iq1_m-huihui-uncensored','anthropic/remote'):
            self.assertIs(scoped_thinking(name,payload),payload)
        for effort in ('low','medium','xhigh'):
            result=scoped_thinking(bonsai_model.NATIVE,{'chat_template_kwargs':{'reasoning_effort':effort}})
            self.assertEqual(result['chat_template_kwargs'],{'reasoning_effort':'medium','enable_thinking':True})

    def test_qwopus_quant_families_keep_their_existing_latch_and_kind(self):
        from qwopus_model import build_plan,LIVE_QUANTS
        with self.assertRaisesRegex(guard.GuardError,'weight floor'):build_plan(quant='q3kl')
        for quant in LIVE_QUANTS:
            plan=build_plan(quant=quant);args=list(plan['argv'])
            for flag in ('--host','--port','--alias'):
                i=args.index(flag);del args[i:i+2]
            cfg={'qwen_guard':'conservative-v1','exe':guard.EXE,
                'exe_sha256':'da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036',
                'args':args,'qwopus_placement':{'cache':'q8_0','quant':quant}}
            s=managed.GuardedQwen(cfg,plan['model_id'],19082,Mock(),'fixture-key')
            self.assertEqual(s.marker.name,'qwopus-managed-admission.json')
            self.assertEqual(s.snapshot()['kind'],'qwopus-conservative-v1')
            self.assertIsNone(s.process)

    def test_qwopus_mixed_cache_and_cpu_placement_are_exact_and_bounded(self):
        from qwopus_model import build_plan
        plan=build_plan(quant='iq4xs',gpu_layers=65,cpu_ffn=10,ffn_mode='gate-up',
            threads=6,batch_threads=12,cpu_affinity='ccd0',cache='q5_1',cache_v='q5_0')
        args=list(plan['argv'])
        for flag in ('--host','--port','--alias'):
            i=args.index(flag);del args[i:i+2]
        cfg={'qwen_guard':'conservative-v1','exe':guard.EXE,
            'exe_sha256':'da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036',
            'args':args,'qwopus_placement':{'quant':'iq4xs','gpu_layers':65,'cpu_ffn':10,
                'ffn_mode':'gate-up','threads':6,'batch_threads':12,'cpu_affinity':'ccd0',
                'cache':'q5_1','cache_v':'q5_0'}}
        selected=managed.runtime_plan(cfg,plan['model_id'],19082)
        self.assertEqual(selected['target_kv'],'q5_1');self.assertEqual(selected['target_kv_v'],'q5_0')
        self.assertEqual(selected['argv'].count('--host'),1)
        self.assertEqual(selected['argv'][selected['argv'].index('--cpu-mask-batch')+1],'0x555555')
        wrong=copy.deepcopy(cfg);wrong['args'][wrong['args'].index('--spec-draft-type-v')+1]='q5_1'
        with self.assertRaises(guard.GuardError):managed.runtime_plan(wrong,plan['model_id'],19082)
        for value in ('q4_0','q3_k','iq4_nl'):
            with self.assertRaises(guard.GuardError):build_plan(quant='iq4xs',cache_v=value)


if __name__=='__main__':
    result=unittest.main(verbosity=2,exit=False).result
    receipt={'tests':result.testsRun,'passed':result.wasSuccessful(),'no_model_load':True,
             'native_child':'benign suspended Python sleep only','removed':CLEANUP,
             'removed_bytes':sum(x['removed_bytes'] for x in CLEANUP)}
    (guard.ROOT/'managed-guard-no-load-qualification.json').write_text(json.dumps(receipt,indent=2)+'\n')
    raise SystemExit(not result.wasSuccessful())
