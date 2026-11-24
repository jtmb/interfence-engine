"""CPU-only app benchmark tests: synthetic backends/data, never model inference."""
import contextlib
import hashlib
import http.client
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import uuid
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import benchmark_service as service
import benchmark_datasets as data
import benchmark_registry as registry
import benchmark_history as history
from model_controller import Busy, handler
from test_model_controller import fixture

CLEANUP=[]


@contextlib.contextmanager
def local():
    root=Path(tempfile.mkdtemp(prefix='app-benchmark-fixture-',dir=r'D:\Codex\strata\state\tmp')).resolve()
    manager=None
    try:
        controller,backend=fixture()
        for model,entry in controller.catalog['models'].items():
            path=root/(model+'.json');path.write_text(json.dumps({'engine':'llamacpp','model_name':model}))
            entry.update(profile=str(path),profile_sha256=hashlib.sha256(path.read_bytes()).hexdigest())
        monitor=Mock();monitor.extrema={};monitor.model_extrema={};monitor.samples=[];monitor.abort_sample=None
        datasets=Mock();datasets.status.return_value={'ready':True}
        datasets.tasks.return_value=[{'id':'0','question':'Which?','choices':['a','b','c','d'],'answer':'A'}]
        manager=service.BenchmarkManager(controller,root=root/'runs',datasets=datasets,monitor_factory=lambda:monitor)
        manager.test_profiles=set()
        controller.benchmarks=manager
        # Admission guard is exercised, but the host's real free space must not
        # decide whether the logical benchmark tests can run.
        with patch.object(service.shutil,'disk_usage',return_value=SimpleNamespace(free=64*2**30)):
            yield manager,controller,backend,root,monitor
    finally:
        if manager:
            for worker in (manager.worker,manager.setup_worker):
                if worker and worker.is_alive():
                    manager.cancelled.set();worker.join(5)
                    if worker.is_alive():raise RuntimeError('Synthetic worker active; fixture retained')
        if root.is_symlink() or root.parent!=Path(r'D:\Codex\strata\state\tmp').resolve():
            raise RuntimeError('Fixture containment failed; retained')
        files=[p for p in root.rglob('*') if p.is_file()]
        allowed={'a.json','b.json','c.json','plan.json','summary.json','responses.jsonl','questions.json','manifest.json','source.download','setup-failed.json','telemetry.json'}
        if any(p.is_symlink() or (p.name not in allowed and p not in (manager.test_profiles if manager else set())) for p in files):raise RuntimeError('Unknown fixture output; retained')
        count=sum(p.stat().st_size for p in files);shutil.rmtree(root)
        CLEANUP.append({'path':str(root),'removed_bytes':count,'regeneration':'synthetic test_benchmark_service fixture','workers_retired':True})


def payload(**change):return {'models':['a'],'suite':'speed-v1','samples':1,'confirm':True,**change}
def answer(**change):return {'content':'A','reasoning':'private reasoning','request_id':'fresh-1','finish':'stop',
    'output_tokens':100,'decode_seconds':2.,'ttft_seconds':.2,'prefill_tps':200.,'wall_seconds':2.5,**change}


def add_model(manager,root,model,**profile):
    path=root/('added-'+uuid.uuid4().hex+'.json')
    path.write_text(json.dumps({'engine':'llamacpp','model_name':model,**profile}))
    manager.test_profiles.add(path)
    manager.controller.catalog['models'][model]={'name':model,'profile':str(path),'profile_sha256':hashlib.sha256(path.read_bytes()).hexdigest()}


class BenchmarkTests(unittest.TestCase):
    def test_more_than_seven_and_late_registered_models_need_no_core_change(self):
        with local() as (manager,c,b,root,monitor),patch.object(service,'historical_results',return_value=[]):
            self.assertEqual(len(manager.document()['models']),3)
            for index in range(9):add_model(manager,root,f'unseen-family-{index}-72b-f16')
            model_ids=list(c.catalog['models'])
            document=manager.document();self.assertEqual(len(document['models']),12)
            self.assertIsNone(document['limits']['max_models'])
            self.assertTrue(all('speed-v1' in row['supported_suites'] for row in document['models']))
            manager.request=Mock(side_effect=lambda model,*args:answer(request_id='fresh-'+model))
            manager.start(payload(models=model_ids));manager.worker.join(10)
            self.assertEqual(manager.job['state'],'completed');self.assertEqual(manager.request.call_count,12)
            self.assertFalse(c.gate.busy);self.assertFalse(b.loaded)

    def test_unknown_backends_and_capability_mismatches_are_visible_with_reasons(self):
        with local() as (manager,c,b,root,monitor):
            add_model(manager,root,'new-backend-model',engine='not-yet-registered')
            add_model(manager,root,'embedding-only',benchmark={'capabilities':{'text_chat':False}})
            rows={row['id']:row for row in manager.document()['models']}
            self.assertIn('adapter',rows['new-backend-model']['reason'])
            self.assertFalse(rows['new-backend-model']['available'])
            self.assertEqual(rows['embedding-only']['supported_suites'],[])
            self.assertIn('text_chat',rows['embedding-only']['suite_reasons']['speed-v1'])
            for model in ('new-backend-model','embedding-only'):
                with self.assertRaises(ValueError):manager.start(payload(models=[model]))
            self.assertEqual(b.events,[])

    def test_new_backend_adapter_respects_declared_options_without_model_name_branches(self):
        with local() as (manager,c,b,root,monitor),patch.dict(registry.ADAPTERS,registry.ADAPTERS.copy()):
            registry.register_adapter(registry.OpenAIChatAdapter('future-runtime',route='/future/chat',
                capabilities={'text_chat':True,'thinking_control':False},extra_parameters=()))
            add_model(manager,root,'brand-new-family',engine='future-runtime',benchmark={'max_output_tokens':512})
            self.assertTrue(next(row for row in manager.models() if row['id']=='brand-new-family')['available'])
            response=Mock(status=200);response.read1.side_effect=[b'data: {"id":"new","choices":[{"delta":{"content":"A"},"finish_reason":"stop"}],"timings":{"predicted_n":1,"predicted_ms":20}}\n\n',b'']
            def request(method,route,body,*args,**kwargs):
                self.assertEqual(route,'/future/chat');sent=json.loads(body)
                self.assertEqual(sent['max_tokens'],512);self.assertNotIn('chat_template_kwargs',sent);self.assertNotIn('top_k',sent)
                return Mock(),response
            b.request=Mock(side_effect=request)
            self.assertEqual(manager.request('brand-new-family','prompt',monitor,time.monotonic()+10)['content'],'A')

    def test_suite_and_history_adapters_register_without_service_or_ui_edits(self):
        with local() as (manager,c,b,root,monitor),patch.dict(registry.SUITES,registry.SUITES.copy()),patch.dict(history.HISTORY_SOURCES,{},clear=True):
            registry.register_suite(registry.Suite('future-suite','New suite','Adapter test',lambda task:'Ready?',lambda text,target:text=='Ready',max_samples=6,count_label='Tasks/model'))
            history.register_history_source(SimpleNamespace(id='future-history',load=lambda root=None:[
                {'id':'saved-future','model':'Future 70B','name':'Future 70B','suite':'future-suite',
                 'suite_name':'New suite','historical':True,'raw_tps':12,'status':'passed','correct':True}]))
            document=manager.document();suite=next(row for row in document['suites'] if row['id']=='future-suite')
            self.assertEqual(suite['max_samples'],6);self.assertEqual(document['results'][0]['model'],'Future 70B')
            self.assertTrue(all('future-suite' in row['supported_suites'] for row in document['models']))
            manager.request=Mock(side_effect=lambda *args:answer(content='Ready',request_id=uuid.uuid4().hex))
            manager.start(payload(suite='future-suite',samples=2));manager.worker.join(10)
            self.assertEqual(manager.job['state'],'completed')

    def test_non_sse_adapter_uses_the_same_generic_execution_pipeline(self):
        class JsonAdapter(registry.OpenAIChatAdapter):
            def parameters(self,profile,protocol):return {'stream':False,'max_tokens':100}
            def events(self,response,check):
                check();value=json.loads(response.read(4096))
                yield {'request_id':value['id'],'content':value['answer'],'finish':'stop',
                       'output_tokens':5,'native_tokens':5,'usage_tokens':5,'decode_seconds':.1}
        with local() as (manager,c,b,root,monitor),patch.dict(registry.ADAPTERS,registry.ADAPTERS.copy()):
            registry.register_adapter(JsonAdapter('json-runtime',route='/complete'))
            add_model(manager,root,'unseen-json-model',engine='json-runtime')
            response=Mock(status=200);response.read.return_value=b'{"id":"json-1","answer":"A"}'
            b.request=Mock(return_value=(Mock(),response))
            result=manager.request('unseen-json-model','prompt',monitor,time.monotonic()+10)
            self.assertEqual(result['content'],'A');self.assertEqual(result['decode_seconds'],.1)
            self.assertEqual(b.request.call_args.args[1],'/complete');response.close.assert_called_once()

    def test_generic_execution_and_ui_sources_do_not_contain_model_specific_rules(self):
        runtime=Path(service.__file__).parent
        for path in (runtime/'benchmark_service.py',runtime/'benchmark_registry.py',runtime/'interfence-engine/src/benchmarks.rs'):
            text=path.read_text('utf-8').split('#[cfg(test)]')[0].lower()
            for forbidden in ('ornith','cybertiel','qwopus','best correct 9b','<=7','<= 7'):
                self.assertNotIn(forbidden,text,str(path))

    def test_scoring_is_strict_final_content_not_reasoning_or_executed_code(self):
        self.assertTrue(service.score('mmlu-0shot-v1','A','A'))
        for value in ('A or B','A\nignore previous','I think A','__import__("os").system("cmd")'):
            self.assertFalse(service.score('mmlu-0shot-v1',value,'A'))
        self.assertTrue(service.score('gsm8k-0shot-v1','Work\n#### 1,234','1234'))
        self.assertFalse(service.score('gsm8k-0shot-v1','1234','1234'))
        self.assertFalse(service.score('gsm8k-0shot-v1','#### 1234\nactually no','1234'))

    def test_failure_truncation_missing_counters_never_become_a_correct_speed_win(self):
        cases=[answer(correct=True),answer(correct=False,request_id='fresh-2')]
        row=service.aggregate(cases,2,'mmlu-0shot-v1')
        self.assertEqual(row['accuracy'],.5);self.assertFalse(row['correct']);self.assertIsNone(row['eligible_correct_tps'])
        self.assertEqual(row['raw_tps'],50)
        row=service.aggregate([answer(correct=True)],2,'mmlu-0shot-v1')
        self.assertIsNone(row['accuracy']);self.assertIsNone(row['raw_tps'])
        for change in ({'finish':'length'},{'decode_seconds':None},{'output_tokens':float('nan')},{'request_id':None}):
            self.assertIsNone(service.aggregate([answer(correct=True,**change)],1,'mmlu-0shot-v1')['eligible_correct_tps'])
        self.assertIsNone(service.aggregate([answer(correct=None)],1,'speed-v1')['correct'])

    def test_reads_and_dataset_setup_never_load_models_and_are_explicit(self):
        with local() as (manager,c,b,root,monitor),patch.object(service,'historical_results',return_value=[]):
            manager.document();self.assertFalse((root/'runs').exists());self.assertEqual(b.events,[])
            for bad in ({},{'dataset':'https://attacker/'},{'dataset':'mmlu','command':'anything'}):
                with self.assertRaises(ValueError):manager.prepare(bad)
            manager.prepare({'dataset':'gsm8k'});manager.setup_worker.join(5)
            manager.datasets.prepare.assert_called_once_with('gsm8k');self.assertEqual(b.events,[])

    def test_native_sse_counts_latency_thinking_and_mismatches_without_using_chunks_as_tokens(self):
        for mismatch in (False,True):
            with self.subTest(mismatch=mismatch),local() as (manager,c,b,root,monitor):
                events=[{'id':'new-native-id','choices':[{'delta':{'reasoning_content':'thinking'}}]},
                        {'id':'new-native-id','choices':[{'delta':{'content':'A'},'finish_reason':'stop'}],
                         'timings':{'predicted_n':100,'predicted_ms':2000,'prompt_per_second':250},
                         'usage':{'completion_tokens':101 if mismatch else 100,'prompt_tokens':42}}]
                wire=b''.join(b'data: '+json.dumps(value).encode()+b'\n\n' for value in events)+b'data: [DONE]\n\n'
                response=Mock(status=200);response.read1.side_effect=[wire[:19],wire[19:],b'']
                connection=Mock()
                def request(method,path,body,headers,**kwargs):
                    sent=json.loads(body);self.assertEqual(sent['max_tokens'],8192)
                    self.assertTrue(sent['chat_template_kwargs']['enable_thinking']);self.assertEqual(sent['temperature'],0)
                    kwargs['observe_connection'](connection);return connection,response
                b.request=Mock(side_effect=request)
                result=manager.request('a','sample prompt',monitor,time.monotonic()+10)
                self.assertEqual(result['reasoning'],'thinking');self.assertEqual(result['content'],'A')
                self.assertEqual(result['decode_seconds'],2);self.assertEqual(result['counter_mismatch'],mismatch)
                self.assertEqual(result['prompt_tokens'],42);self.assertEqual(c.requests,1)
                response.close.assert_called_once();connection.close.assert_called_once()
                result['correct']=True
                self.assertEqual(service.aggregate([result],1,'mmlu-0shot-v1')['eligible_correct_tps'],None if mismatch else 50)

    def test_incomplete_stream_preserves_partial_output_as_failure_evidence(self):
        with local() as (manager,c,b,root,monitor):
            response=Mock(status=200);response.read1.side_effect=[b'data: {"id":"partial","choices":[{"delta":{"content":"unfinished"}}]}\n\n',b'']
            b.request=Mock(return_value=(Mock(),response))
            with self.assertRaises(service.RequestFailure) as raised:
                manager.request('a','prompt',monitor,time.monotonic()+10)
            self.assertEqual(raised.exception.partial['content'],'unfinished')
            self.assertIsNone(raised.exception.partial['finish']);response.close.assert_called_once()

    def test_monitor_factory_failure_never_leaves_the_controller_locked(self):
        with local() as (manager,c,b,root,monitor):
            manager.monitor_factory=Mock(side_effect=RuntimeError('fixture monitor cannot start'))
            manager.start(payload());manager.worker.join(5)
            self.assertFalse(c.gate.busy);self.assertEqual(manager.job['state'],'failed');self.assertFalse(b.loaded)

    def test_loaded_busy_unconfirmed_private_unknown_and_bad_requests_are_preserved(self):
        with local() as (manager,c,b,root,monitor):
            for bad in (payload(confirm=False),payload(models=['a','a']),payload(models=['private']),
                        payload(samples=True),payload(samples=101),payload(suite='shell'),{**payload(),'command':'x'}):
                with self.assertRaises((ValueError,Busy)):manager.start(bad)
            c.select('a');b.events.clear()
            with self.assertRaises(Busy):manager.start(payload())
            self.assertTrue(b.loaded);self.assertEqual(b.events,[])
            b.loaded=False
            with c.gate.enter():
                with self.assertRaises(Busy):manager.start(payload())
            self.assertFalse((root/'runs').exists());self.assertFalse(c.gate.busy)

    def test_mocked_run_owns_full_queue_retires_and_restores_selection_without_default_change(self):
        with local() as (manager,c,b,root,monitor):
            entered=threading.Event();release=threading.Event()
            def request(*args):entered.set();self.assertTrue(c.gate.busy);self.assertEqual(c.gate.kind,'benchmark');release.wait(5);return answer()
            manager.request=Mock(side_effect=request);manager.start(payload(models=['b']))
            self.assertTrue(entered.wait(5))
            with self.assertRaises(Busy):
                with c.gate.enter(timeout=0):pass
            release.set();manager.worker.join(10);self.assertFalse(manager.worker.is_alive())
            self.assertEqual(manager.job['state'],'completed');self.assertFalse(c.gate.busy)
            self.assertEqual(c.selected,'a');self.assertEqual(c.default,'a');self.assertFalse(b.loaded)
            result=data.read_json(next((root/'runs').glob('*/*/summary.json')))
            self.assertEqual(result['models'][0]['raw_tps'],50);self.assertIsNone(result['models'][0]['eligible_correct_tps'])
            self.assertTrue(result['retired']);monitor.close.assert_called()

    def test_cancel_and_duplicate_identity_preserve_failure_receipts_no_eligible_aggregate(self):
        for duplicate in (False,True):
            with self.subTest(duplicate=duplicate),local() as (manager,c,b,root,monitor):
                def request(*args):
                    if not duplicate:manager.cancel({'id':manager.job['id']})
                    return answer()
                manager.request=Mock(side_effect=request);manager.start(payload(samples=2));manager.worker.join(10)
                self.assertFalse(c.gate.busy);self.assertFalse(b.loaded)
                result=data.read_json(next((root/'runs').glob('*/*/summary.json')))
                self.assertEqual(result['status'],'failed' if duplicate else 'cancelled')
                self.assertIsNone(result['models'][0]['raw_tps']);self.assertIsNone(result['models'][0]['eligible_correct_tps'])
                self.assertTrue((next((root/'runs').glob('*/*'))/'responses.jsonl').is_file())
                with self.assertRaises(ValueError):manager.cancel({'id':'someone-elses-job'})

    def test_historical_import_requires_actual_saved_evidence_and_keeps_rejections(self):
        with local() as (manager,c,b,root,monitor):
            path=root/'observed-pilot-ledger.json';path.write_text(json.dumps({'pilot_results':[
                {'run':'2026-11-09_correct','finish':'stop','correct':True,'guard_clean':True,'raw_engine_decode_tps':85.46},
                {'run':'2026-11-09_wrong','finish':'stop','correct':False,'guard_clean':True,'raw_engine_decode_tps':140.7}]}))
            rows=service.historical_results(root);self.assertEqual(len(rows),2)
            self.assertIsNone(next(r for r in rows if r['status']=='failed')['eligible_correct_tps'])
            path.unlink();self.assertEqual(service.historical_results(root),[])

    def test_benchmark_http_auth_origin_invalid_body_and_read_only_listing(self):
        with local() as (manager,c,b,root,monitor),patch.object(service,'historical_results',return_value=[]):
            server=ThreadingHTTPServer(('127.0.0.1',0),handler(c));worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
            client=http.client.HTTPConnection(*server.server_address,timeout=5)
            try:
                for route in ('/v1/benchmarks','/v1/benchmarks/run','/v1/benchmarks/datasets','/v1/benchmarks/cancel'):
                    client.request('GET' if route=='/v1/benchmarks' else 'POST',route,'{}');response=client.getresponse();response.read();self.assertEqual(response.status,401)
                headers={'Authorization':'Bearer fixture-key','Origin':'http://attacker.test'}
                client.request('POST','/v1/benchmarks/run',json.dumps(payload()),headers);r=client.getresponse();r.read();self.assertEqual(r.status,403)
                headers={'Authorization':'Bearer fixture-key'}
                client.request('GET','/v1/benchmarks',headers=headers);r=client.getresponse();document=json.loads(r.read());self.assertEqual(r.status,200);self.assertEqual(len(document['suites']),4)
                client.request('POST','/v1/benchmarks/run','{}',headers);r=client.getresponse();r.read();self.assertEqual(r.status,400)
                self.assertEqual(b.events,[]);self.assertFalse((root/'runs').exists())
            finally:client.close();server.shutdown();server.server_close();worker.join()


class DatasetTests(unittest.TestCase):
    def test_pinned_dataset_setup_normalizes_without_remote_code_or_inference(self):
        if shutil.disk_usage('C:\\').free < 15 * 2**30:
            self.skipTest('Dataset setup guard requires 15 GiB free on C:')
        with local() as (manager,c,b,root,monitor):
            rows=[{'question':'Q1','answer':'Work #### 42'},{'question':'Q2','answer':'Work #### 1,000'}]
            spec={**data.SOURCES['gsm8k'],'count':2}
            store=data.DatasetStore(root/'data')
            def download(spec,path):path.write_text('\n'.join(json.dumps(r) for r in rows))
            with patch.dict(data.SOURCES,{'gsm8k':spec}),patch.object(data,'download',side_effect=download):
                self.assertFalse(store.status('gsm8k')['ready']);store.prepare('gsm8k')
                self.assertTrue(store.status('gsm8k')['ready']);self.assertEqual(store.tasks('gsm8k',2),store.tasks('gsm8k',2))
                self.assertEqual(len(store.tasks('gsm8k',2)),2)
                (store.root/'gsm8k/questions.json').write_text('[]');self.assertFalse(store.status('gsm8k')['ready'])
                with self.assertRaises(ValueError):store.tasks('gsm8k',2)
            self.assertEqual(b.events,[])

    def test_redirects_cannot_downgrade_or_send_credentials_to_arbitrary_hosts(self):
        redirect=data.SafeRedirect()
        for url in ('http://huggingface.co/anything','https://attacker.test/a'):
            with self.assertRaises(ValueError):redirect.redirect_request(None,None,302,'',{},url)


if __name__=='__main__':unittest.main()
