"""CPU-only persistence, policy capture and authenticated HTTP checks; no model or GPU."""
import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import interactive_guard_settings as settings
import qwen36_allocation_guard as guard
import guarded_qwen_backend as managed
import cybertiel_model
from test_model_controller import fixture, handler
from test_qwen36_allocation_guard import sample


class SettingsTests(unittest.TestCase):
    def setUp(self):
        self.temporary=tempfile.TemporaryDirectory(prefix='guard-settings-fixture-',dir=guard.ROOT)
        self.path=Path(self.temporary.name)/'settings.json'
        self.override=patch.object(settings,'PATH',self.path);self.override.start()
    def tearDown(self):
        self.override.stop();self.temporary.cleanup()

    def test_roundtrip_revision_and_corrupt_file_repair(self):
        initial=settings.load();self.assertEqual(initial['revision'],'defaults')
        changed={**initial['values'],'commit_admission_bytes':900_000_000}
        saved=settings.save(changed,initial['revision'])
        self.assertEqual(settings.load()['values'],changed)
        with self.assertRaises(settings.SettingsConflict):settings.save(initial['values'],'defaults')
        self.assertEqual(settings.load()['revision'],saved['revision'])
        self.path.write_text('{broken')
        with self.assertRaisesRegex(ValueError,'repair settings'):settings.load()
        broken=settings.document();self.assertIsNotNone(broken['validation_error'])
        settings.save(settings.defaults(),broken['revision'])
        self.assertIsNone(settings.load()['validation_error'])
        self.assertEqual([p.name for p in self.path.parent.iterdir()],['settings.json'])

    def test_legacy_saved_numeric_limits_gain_residency_controls_without_rewriting_bytes(self):
        old={key:value for key,value in settings.defaults().items() if key not in settings.RESIDENCY_FIELDS}
        raw=(json.dumps({'version':1,'values':old})+'\n').encode();self.path.write_bytes(raw)
        document=settings.load()
        self.assertTrue(document['values']['adaptive_residency_enabled'])
        self.assertEqual({key:document['values'][key] for key in old},old)
        self.assertEqual(self.path.read_bytes(),raw)

    def test_prior_residency_schema_adds_live_gpu_feedback_minimum_without_rewriting(self):
        old={key:value for key,value in settings.defaults().items()
             if key not in settings.PHYSICAL_FIELDS | {'pressure_gpu_minimum_headroom_bytes'}}
        raw=(json.dumps({'version':1,'values':old})+'\n').encode();self.path.write_bytes(raw)
        self.assertEqual(settings.load()['values']['pressure_gpu_minimum_headroom_bytes'],64*2**20)
        self.assertEqual(self.path.read_bytes(),raw)

    def test_prior_gpu_feedback_schema_adds_physical_controls_without_rewriting(self):
        old={key:value for key,value in settings.defaults().items() if key not in settings.PHYSICAL_FIELDS}
        raw=(json.dumps({'version':1,'values':old})+'\n').encode();self.path.write_bytes(raw)
        self.assertEqual(settings.load()['values']['physical_residency_headroom_bytes'],2*2**30)
        self.assertEqual(settings.load()['values']['physical_residency_minimum_working_set_bytes'],2**30)
        self.assertEqual(self.path.read_bytes(),raw)

    def test_unknown_invalid_or_inconsistent_values_never_write(self):
        for change in ({'ram_stop_bytes':True},{'commit_stop_bytes':-1},{'ram_stop_bytes':200_000_000.0},
                       {'ram_stop_bytes':None},{'commit_stop_bytes':201_000_000},
                       {'shared_gpu_hard_growth_bytes':1},{'paging_guard_enabled':1},
                       {'shared_gpu_sustained_seconds':float('nan')},{'secret':'not allowed'}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                settings.save({**settings.defaults(),**change},'defaults')
        self.assertFalse(self.path.exists())

    def test_snapshot_is_captured_without_mutating_profiles_or_benchmarks(self):
        cfg=cybertiel_model.managed_profile();before=json.dumps(cfg,sort_keys=True)
        doc={'revision':'custom','values':{**settings.defaults(),'ram_admission_bytes':900_000_000,
             'commit_admission_bytes':700_000_000,'commit_stop_bytes':300_000_000,
             'dedicated_vram_reserve_bytes':0,'shared_gpu_growth_enabled':False,'paging_guard_enabled':False}}
        session=managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,None,'fixture',interactive_settings=doc)
        status=session.snapshot();self.assertEqual(status['startup_commit_admission_bytes'],700_000_000)
        self.assertEqual(status['commit_early_stop_bytes'],300_000_000)
        self.assertEqual(status['dedicated_vram_reserve_bytes'],0)
        self.assertFalse(status['shared_gpu_growth_guard'])
        doc['values']['commit_stop_bytes']=1
        self.assertEqual(session.snapshot()['commit_early_stop_bytes'],300_000_000)
        self.assertEqual(json.dumps(cfg,sort_keys=True),before)
        self.assertIsNone(session.process)
        session.report={'reason':'commit headroom admission/early-stop limit','violation':dict(
            setting='commit_stop_bytes',observed_bytes=299_999_999,limit_bytes=300_000_000)}
        self.assertIn('configured 300.00 MB',session.rejection_message())
        with self.assertRaisesRegex(guard.GuardError,'cannot override a benchmark'):
            managed.GuardedQwen(cfg,cybertiel_model.NATIVE,19082,None,'fixture',benchmark_seconds=900,interactive_settings=doc)

    def test_emergency_stop_cannot_keep_claiming_the_model_is_resident(self):
        session=managed.GuardedQwen(cybertiel_model.managed_profile(),cybertiel_model.NATIVE,19082,None,'fixture')
        session.set_residency({'state':'waiting_for_headroom','accepting_requests':False,
                               'message':'Model stays loaded; new requests wait.'})
        session.report={'status':'stopped','reason':'commit headroom admission/early-stop limit','retired':True}
        session.done.set()
        value=session.snapshot()['residency']
        self.assertEqual(value['state'],'emergency_stopped')
        self.assertIn('not resident',value['message']);self.assertFalse(value['accepting_requests'])

    def test_explicit_zero_reserves_and_gpu_paging_controls_preserve_telemetry_errors(self):
        values={**settings.defaults(),'ram_admission_bytes':0,'ram_stop_bytes':0,
                'commit_admission_bytes':0,'commit_stop_bytes':0,'dedicated_vram_reserve_bytes':0,
                'shared_gpu_growth_enabled':False,'paging_guard_enabled':False}
        policy=guard.Policy(sample(),100.,interactive_policy=values)
        for t in (100.,103.):
            self.assertIsNone(policy.check(sample(t,available_ram=1,committed=48*guard.GIB,
                gpu_dedicated=20*guard.GIB,gpu_shared=900*2**20,pages_input=9999,pages_output=9999),t))
        self.assertIn('error',policy.check(sample(new_errors=[{'provider':'Display'}]),100.))
        with self.assertRaises(guard.GuardError):policy.check(sample(events_ok=False),100.)

    def test_http_is_authenticated_same_origin_serialized_and_never_loads(self):
        controller,backend=fixture()
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(controller))
        worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
        client=http.client.HTTPConnection(*server.server_address,timeout=5)
        def request(method,body=None,headers=None):
            client.request(method,'/v1/guard-settings',None if body is None else json.dumps(body),
                {'Authorization':'Bearer fixture-key',**(headers or {})})
            reply=client.getresponse();return reply.status,json.loads(reply.read())
        try:
            self.assertEqual(request('GET',headers={'Authorization':''})[0],401)
            self.assertEqual(request('GET',headers={'Origin':'http://not-this-host'})[0],403)
            code,initial=request('GET');self.assertEqual(code,200)
            payload={'values':{**initial['values'],'commit_admission_bytes':300_000_000},'revision':initial['revision']}
            with controller.gate.enter():self.assertEqual(request('POST',payload)[0],503)
            self.assertFalse(self.path.exists())
            self.assertEqual(request('POST',{'values':initial['values']})[0],400)
            backend.loaded=True  # Saving is next-load only; even an idle resident model is not stopped.
            code,saved=request('POST',payload);self.assertEqual(code,200)
            self.assertEqual(request('POST',payload)[0],409)
            self.assertEqual(settings.load()['revision'],saved['revision'])
            self.assertTrue(backend.loaded);self.assertEqual(backend.events,[])
        finally:
            client.close();server.shutdown();server.server_close();worker.join()


if __name__=='__main__':unittest.main()
