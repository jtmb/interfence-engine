"""One finite native OpenCode read/edit/test screen with a strict final contract.

Uses the installed controller and the frozen agentic fixture, never an independent
model server or real goal. No speed promotion follows from this functional test.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

HERE=Path(__file__).resolve()
sys.path.insert(0,str(HERE.parents[1]/'runtime'))
from artifact_root import ensure_owned_root, owned_root, system_root
from current_condition_coding import native_module_hashes,observed_openmp_modules,openmp_wait_observation,plan_executable,registered_entry,sha,write


def validate_routes(routes,model):
    if not 1<=len(routes)<=10:raise RuntimeError('Declared native request count failed')
    for index,row in enumerate(routes,1):
        if (row.get('sequence')!=index or row.get('wire_model')!=model or
                row.get('selected')!={'providerID':'llamacpp','id':'selected'} or
                row.get('temperature')!=0.6 or row.get('top_p')!=0.95 or row.get('top_k')!=20 or
                row.get('min_p')!=0 or row.get('repeat_penalty')!=1 or
                row.get('presence_penalty')!=0 or row.get('frequency_penalty')!=0 or
                row.get('max_tokens')!=8192 or row.get('thinking')!={'enable_thinking':True} or
                row.get('reasoning_budget_tokens') is not None):
            raise RuntimeError('Native route, sampling or request budget differs')


def validate_contexts(contexts,routes):
    if len(contexts)!=len(routes):raise RuntimeError('Every request needs its actual context-isolation receipt')
    for index,context in enumerate(contexts,1):
        plugins=context.get('plugins',[]);ids={p['id'] for p in plugins}
        if (context.get('sequence')!=index or context.get('mcp_count')!=0 or 'agentic9b-private-screen' not in ids or
                ids&{'opencode.goal','opencode.config.mcp'}):
            raise RuntimeError('Actual goal/MCP/plugin isolation failed')


def final_timings(rows,request_count,model,*,corrected_stop=None):
    if corrected_stop is not None and (type(corrected_stop) is not int or not 1<=corrected_stop<request_count):
        raise RuntimeError('Correction must follow one observed earlier complete stop')
    final={}
    for row in rows:
        identity=row.get('id')
        if not identity or row.get('model')!=model:raise RuntimeError('Native stream identity/model missing or changed')
        entry=final.setdefault(identity,{'id':identity,'model':model})
        for key in ('timings','usage','finish'):
            if row.get(key):entry[key]=row[key]
    if len(final)!=request_count:raise RuntimeError('Every native request needs distinct final timing/usage evidence')
    for index,row in enumerate(final.values(),1):
        timing=row.get('timings',{});usage=row.get('usage',{})
        cached=timing.get('cache_n',0)
        if (row.get('finish')!=['stop' if index in (request_count,corrected_stop) else 'tool_calls'] or
                not 0<usage.get('completion_tokens',0)<=8192 or not 0<usage.get('prompt_tokens',0)<=131072 or
                type(cached) is not int or cached<0 or
                usage.get('completion_tokens')!=timing.get('predicted_n') or
                usage.get('prompt_tokens')!=timing.get('prompt_n',0)+cached or
                usage.get('prompt_tokens_details',{}).get('cached_tokens',0)!=cached or
                not timing.get('draft_n') or not timing.get('draft_n_accepted')):
            raise RuntimeError('Truncated, count-mismatched or non-MTP native completion')
    return list(final.values())


def correction_stop(receipts,events,request_count):
    admissions=[r for r in receipts if r.get('action')=='admit']
    if len(admissions)>1 or any(r.get('action')=='halt' for r in receipts):
        raise RuntimeError('Final correction exhausted or exceeded its single-correction limit')
    if not admissions:return None
    admitted=admissions[0];sequence=admitted.get('sequence')
    if type(sequence) is not int or not 1<=sequence<request_count or admitted.get('correction')!=1:
        raise RuntimeError('Correction admission is not followed by an actual model request')
    check=[r for r in receipts if r.get('action')=='check' and r.get('messageID')==admitted.get('messageID')]
    stops=[e for e in events if e.get('type')=='step_finish']
    if (len(check)!=1 or check[0].get('format') is not False or check[0].get('tests_passed') is not True or
            len(stops)!=request_count or stops[sequence-1].get('part',{}).get('messageID')!=admitted.get('messageID') or
            stops[sequence-1].get('part',{}).get('reason')!='stop' or
            stops[sequence-1].get('sessionID')!=admitted.get('sessionID')):
        raise RuntimeError('Correction lacks the exact original native stop/test evidence')
    return sequence


def runtime_temp_command(command,linux_temp):
    return [next((key+'='+linux_temp for key in ('TMP','TEMP','TMPDIR') if value.startswith(key+'=')),value)
        for value in command]


def validate_terminal_engine(state,model,report,client_exit):
    guard=state.get('load_memory_guard') or {}
    if state.get('model')!=model or guard.get('report')!=report:
        raise RuntimeError('Native terminal engine ownership changed')
    if not state.get('loaded'):
        raise RuntimeError('Native engine stopped: '+str(guard.get('reason') or 'readiness lost'))
    if client_exit:
        raise RuntimeError('Native client exited unsuccessfully: '+str(client_exit))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model',required=True);parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--private-model',action='store_true',help='Use only an explicitly registered private experiment route')
    parser.add_argument('--reuse-runtime-temp',type=Path,help='Reuse compatible extracted CLI support files in an existing owned artifacts tmp; no dependency copy')
    parser.add_argument('--final-correction',action='store_true',help='One fixture-only pre-idle self-correction within the unchanged 10-request budget')
    parser.add_argument('--contract-review',action='store_true',help='One generic README-contract reminder after visible tests pass; never exposes independent tests')
    parser.add_argument('--review-placement',choices=('post-test-system','initial-system'),default='post-test-system')
    parser.add_argument('--observe-memory',action='store_true',help='Bounded host/kernel/owned-GPU and private Linux client metadata; instrumented, not speed evidence')
    parser.add_argument('--gpu-budget-luid',type=int,nargs=2,metavar=('HIGH','LOW'),help='Explicit native device adapter binding for memory diagnosis')
    parser.add_argument('--reference-fixture',type=Path,help='Reuse the exact marker and verify frozen task/checker hashes for a declared matched comparison')
    parser.add_argument('--run',action='store_true');args=parser.parse_args()
    declaration={'model':args.model,'maximum_completion_requests':10,'workflow_deadline_seconds':600,
        'maximum_output_tokens_each':8192,'additional_output_allowance_bytes':(8 if args.reuse_runtime_temp else 64)*2**20,
        'strict_final_contract':True,'scope':'One native functional formatting treatment; frozen task/tests/oracle, unchanged thinking/sampling/model recipe/guards; no matched speed claim.'}
    declaration['maximum_final_self_corrections']=int(args.final_correction)
    declaration['private_registration']=args.private_model
    declaration['maximum_contract_review_reminders']=int(args.contract_review)
    declaration['review_placement']=args.review_placement if args.contract_review else None
    if args.observe_memory!=(args.gpu_budget_luid is not None):raise SystemExit('Memory observer requires one explicit GPU adapter binding')
    if args.observe_memory:
        declaration.update(instrumented_not_speed_qualification=True,gpu_budget_luid_high_low=args.gpu_budget_luid,
            memory_observation_samples_maximum=640,additional_output_allowance_bytes=declaration['additional_output_allowance_bytes']+8*2**20)
    if args.contract_review and not args.final_correction:raise SystemExit('Contract review requires the bounded correction fixture')
    if args.review_placement=='initial-system' and not args.contract_review:raise SystemExit('Initial review requires the contract-review fixture')
    if not args.run:print(json.dumps(declaration,indent=2));return
    if os.name!='nt':raise SystemExit('Use the owned Windows executor')
    import psutil
    import agentic9b_screen as screen
    from native_fixture import wsl_path
    output=args.output;runtime=Path(r'D:\Codex\strata')
    if not output.is_absolute() or not output.resolve().is_relative_to(owned_root()):
        raise SystemExit('Fixture must stay inside the repository artifacts root')
    if output.exists():raise SystemExit('Previous native attempt preserved; no dispatch')
    output.mkdir(parents=True);api=None;process=None;load_report=None;engine=None;requests_before=None;guards=None;saved={}
    result={'status':'failed','declaration':declaration};protected={};started=time.monotonic();pressure=None
    try:
        if shutil.disk_usage(system_root()).free<15*2**30 or shutil.disk_usage(ensure_owned_root()).free<15*2**30+64*2**20:
            raise RuntimeError('Unchanged storage reserve failed before model load')
        api=screen.ControllerAPI();result['before']=api.idle_unloaded()
        catalog=json.loads((runtime/'models.json').read_text());entry=registered_entry(catalog,args.model,args.private_model)
        profile=Path(entry['profile'])
        if sha(profile)!=entry['profile_sha256']:raise RuntimeError('Profile pin differs')
        saved={str(p):sha(p) for p in (runtime/'models.json',runtime/'runtime/controller-source.json',profile)}
        guards=api.request('GET','/v1/guard-settings');declaration.update(protected_runtime=saved,guard_settings_before=guards)
        marker='NATIVE_CONTRACT_'+secrets.token_hex(12).upper()
        if args.reference_fixture:
            reference=json.loads(args.reference_fixture.read_text(encoding='utf-8'))
            marker=reference['marker']
            if (reference['fixture_prompt_sha256']!=screen.sha(screen.PROMPT.encode()) or
                    reference['independent_verifier_sha256']!=screen.sha(screen.INDEPENDENT.encode()) or
                    reference['protected_fixture']['README.md']!=screen.sha(screen.README.encode()) or
                    reference['protected_fixture']['test_events.py']!=screen.sha(screen.TESTS.encode()) or
                    not isinstance(marker,str) or len(marker)!=40 or not marker.startswith('NATIVE_CONTRACT_') or
                    any(c not in '0123456789ABCDEF' for c in marker[len('NATIVE_CONTRACT_'):])):
                raise RuntimeError('Matched fixture prompt/checker/marker differs')
            declaration['reference_fixture_sha256']=sha(args.reference_fixture)
        screen.seed_fixture(output,marker)
        screen.fixture_config(output,{'selected':args.model},request_budget=10,strict_final_contract=True,
            final_correction=args.final_correction,contract_review=args.contract_review,review_placement=args.review_placement)
        (output/'prompt.txt').write_text(screen.PROMPT,encoding='utf-8');(output/'tmp').mkdir()
        memory_module=None
        if args.observe_memory:
            # Windows executes this source through the existing Ubuntu UNC checkout.
            source=str(HERE.with_name('native_client_memory.py'))
            prefix='\\\\wsl.localhost\\Ubuntu\\'
            if not source.startswith(prefix):raise RuntimeError('Client observer requires the verified Ubuntu source checkout')
            memory_module='/'+source[len(prefix):].replace('\\','/')
            declaration['memory_observer_sources_sha256']={str(p):sha(p) for p in
                (HERE.with_name('native_client_memory.py'),HERE.with_name('host_pressure_probe.py'),HERE.with_name('owned_gpu_budget.py'))}
            from host_pressure_probe import HostPressureProbe
            pressure=HostPressureProbe();pressure.sample('before_load',model_live=False)
        linux,command=screen.native_command(output,'selected',1,memory_module=memory_module)
        if args.reuse_runtime_temp:
            temp=args.reuse_runtime_temp.resolve(strict=True)
            if not temp.is_dir() or temp.name!='tmp' or not temp.is_relative_to(owned_root()):
                raise RuntimeError('Compatible CLI temp must be an existing owned artifacts tmp')
            cached=[p for p in temp.rglob('*') if p.is_file()]
            if sum(p.stat().st_size for p in cached)>32*2**20:raise RuntimeError('Reusable CLI temp exceeds its bound')
            declaration['reused_cli_temp']={str(p):sha(p) for p in cached}
            command=runtime_temp_command(command,wsl_path(temp))
        command[command.index('python3'):command.index('python3')]=['NODE_COMPILE_CACHE='+linux+'/tmp/node-compile-cache','PYTHONDONTWRITEBYTECODE=1']
        protected={str(p.relative_to(output)):sha(p) for p in output.rglob('*') if p.is_file() and p.name!='events.py'}
        declaration.update(protected_fixture=protected,fixture_prompt_sha256=screen.sha(screen.PROMPT.encode()),
            independent_verifier_sha256=screen.sha(screen.INDEPENDENT.encode()),marker=marker,
            sources_sha256={str(p):sha(p) for p in (HERE,HERE.with_name('agentic9b_screen.py'),HERE.with_name('native_fixture.py'))})
        if args.final_correction:
            helper=HERE.with_name('native_final_recovery.py');declaration['sources_sha256'][str(helper)]=sha(helper)
        result['chatgpt_processes_before']=sum((p.info['name'] or '').lower()=='chatgpt.exe' for p in psutil.process_iter(['name']))
        write(output/'declaration.json',declaration)
        load_at=time.time();load_start=time.monotonic()
        result['load']=api.request('POST','/v1/load',{'model':args.model,'only_if_unloaded':True},timeout=600)
        result['load_wall_seconds']=time.monotonic()-load_start
        state=api.request('GET','/v1/status');load_report=state['load_memory_guard']['report']
        if not state['loaded'] or state['model']!=args.model:raise RuntimeError('Exact native load not confirmed')
        plan_path=Path(load_report).with_name('plan.json')
        if not plan_path.resolve().is_relative_to((runtime/'benchmarks').resolve()):raise RuntimeError('Plan outside owned runtime evidence')
        executable=plan_executable(json.loads(plan_path.read_text()),args.model)
        matches=[p for p in psutil.process_iter(['exe','create_time']) if p.info['exe'] and
            p.info['exe'].lower()==executable.lower() and p.info['create_time']>=load_at-2]
        if len(matches)!=1:raise RuntimeError('One newly owned native engine required')
        engine={'pid':matches[0].pid,'created':matches[0].create_time(),'exe':matches[0].exe()};result['engine_owner']=engine
        if pressure:
            pressure.attach_engine({**engine,'argv':matches[0].cmdline()},tuple(args.gpu_budget_luid))
            pressure.sample('before_native_client')
        descriptor=json.loads(profile.read_text()).get('native_allocation',{})
        if 'sampler_backup_elision' in descriptor:
            expected='1' if descriptor['sampler_backup_elision'] else None
            observed=matches[0].environ().get('VEYRA_SKIP_UNUSED_SAMPLER_BACKUP')
            if observed!=expected:raise RuntimeError('Actual native engine sampler-backup environment differs')
            result['sampler_backup_environment']={'expected':expected,'observed':observed}
        requests_before=state['activity']['requests'];workflow=time.monotonic()
        with (output/'native.stdout.jsonl').open('x',encoding='utf-8') as stdout,(output/'native.stderr.log').open('x',encoding='utf-8') as stderr:
            process=subprocess.Popen(command,stdout=stdout,stderr=stderr,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
            while process.poll() is None:
                state=api.request('GET','/v1/status',timeout=5)
                if pressure and time.monotonic()-pressure.samples[-1]['host']['at']>=1:
                    pressure.sample('native_work',model_live=state['loaded'])
                if not state['loaded'] or state['model']!=args.model or state['load_memory_guard']['report']!=load_report:
                    raise RuntimeError('Native engine ownership/readiness changed')
                if time.monotonic()-workflow>600:raise TimeoutError('Declared native workflow deadline')
                fixture_bytes=sum((Path(d)/name).stat().st_size for d,_,files in os.walk(output) for name in files)
                if fixture_bytes>declaration['additional_output_allowance_bytes']-2**20:
                    raise RuntimeError('Native fixture reached its declared output stop margin')
                if (output/'native.stdout.jsonl').stat().st_size>16*2**20 or (output/'native.stderr.log').stat().st_size>8*2**20:
                    raise RuntimeError('Declared native output bound exceeded')
                time.sleep(.5)
        result.update(client_exit=process.returncode,workflow_seconds=time.monotonic()-workflow,
            client_retirement=screen.cancel_client(output))
        terminal=api.request('GET','/v1/status',timeout=5)
        result['terminal_engine_status']={'loaded':terminal.get('loaded'),'model':terminal.get('model'),
            'load_memory_guard':{k:(terminal.get('load_memory_guard') or {}).get(k) for k in ('report','reason')}}
        validate_terminal_engine(terminal,args.model,load_report,process.returncode)
        if pressure:
            pressure.sample('after_native_client')
            client=json.loads((output/'client-memory-summary.json').read_text())
            if client['status']!='observed_client_exit' or client['samples']<2 or pressure.error:
                raise RuntimeError('Native memory observation incomplete; no acceptance')
            result['client_memory_observation']=client
        events=screen.native_events((output/'native.stdout.jsonl').read_text());result['assessment']=screen.assess_events(events,marker)
        probe=subprocess.run(['wsl.exe','-d','Ubuntu','-u','brajam','--cd',linux,'--exec',
            'timeout','--signal=TERM','--kill-after=2s','15s','python3','-B','-c',screen.INDEPENDENT],
            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=20)
        independent={'exit':probe.returncode,'stdout':probe.stdout,'stderr':probe.stderr};write(output/'independent.json',independent)
        result['independent_passed']=probe.returncode==0 and 'INDEPENDENT_EVENT_TESTS_PASSED' in probe.stdout
        result['fixture_protected_unchanged']=all(sha(output/p)==h for p,h in protected.items())
        result['reused_cli_temp_preserved']=all(sha(Path(p))==h for p,h in declaration.get('reused_cli_temp',{}).items())
        result['code_changed']=(output/'events.py').read_text()!=screen.INITIAL
        result['native_errors']=[e.get('error') for e in events if e.get('type')=='error']
        routes=screen.native_events((output/'route.jsonl').read_text()) if (output/'route.jsonl').exists() else []
        contexts=screen.native_events((output/'fixture-dispatch-context.jsonl').read_text()) if (output/'fixture-dispatch-context.jsonl').exists() else []
        result.update(requests=len(routes),context_receipts=len(contexts))
        if result['native_errors']:raise RuntimeError('Native client reported failure; no retry')
        validate_routes(routes,args.model);validate_contexts(contexts,routes)
        correction_path=output/'final-correction.jsonl'
        corrections=screen.native_events(correction_path.read_text()) if correction_path.exists() else []
        if args.final_correction and not corrections:raise RuntimeError('Declared pre-idle correction hook was not observed')
        if not args.final_correction and corrections:raise RuntimeError('Undeclared final correction observed')
        result['final_correction_receipts']=corrections
        reviews=[r for r in corrections if r.get('action')=='review']
        if args.contract_review and (len(reviews)!=1 or reviews[0].get('on_wire') is not True or
                reviews[0].get('placement')!=args.review_placement or
                type(reviews[0].get('sequence')) is not int or not 1<=reviews[0]['sequence']<=len(routes)):
            raise RuntimeError('One actual on-wire contract review reminder required')
        corrected=correction_stop(corrections,events,len(routes))
        result['final_native_timings']=final_timings(screen.native_events((output/'timings.jsonl').read_text()),len(routes),args.model,corrected_stop=corrected)
        result.update(wire_parameters_verified=True,context_isolation_verified=True)
        gates=('read_marker','edit_executed','tests_executed','observed_failed_test','failure_edit_pass_order','final_marker')
        if (process.returncode or not all(result['assessment'][k] for k in gates) or result['assessment']['tool_errors'] or
                not result['independent_passed'] or not result['fixture_protected_unchanged'] or not result['code_changed'] or
                not result['reused_cli_temp_preserved']):
            raise RuntimeError('Native functional/final-format gates failed; no retry')
        if 'sampler_backup_elision' in descriptor:
            mappings=[row.path for row in matches[0].memory_maps() if Path(row.path).suffix.lower()=='.dll']
            result['native_mapping_snapshot']=mappings
            result['observed_native_modules_sha256']=native_module_hashes(executable,mappings)
            if descriptor.get('openmp_wait'):
                log=Path(load_report).with_name('stderr.log')
                with log.open('r',encoding='utf-8') as stream:text=stream.read(8*2**20+1)
                if len(text.encode('utf-8'))>8*2**20:raise RuntimeError('Native OpenMP readback log exceeds bound')
                result['openmp_wait_observation']=openmp_wait_observation(descriptor,matches[0].environ(),text)
                result['observed_native_modules_sha256'].update(observed_openmp_modules(executable,mappings))
            if 'kv_memory_priority' in descriptor:
                from current_condition_coding import kv_priority_observation
                result['kv_memory_priority_observation']=kv_priority_observation(descriptor,matches[0].environ(),text)
                result['observed_native_modules_sha256'].update(native_module_hashes(executable,mappings,members=('llama.dll',)))
            if 'vulkan_suballocation_bytes' in descriptor:
                from current_condition_coding import buffer_packing_observation
                result['buffer_packing_observation']=buffer_packing_observation(descriptor,matches[0].environ(),text)
                if 'vulkan_memory_policy' in descriptor:
                    result['observed_native_modules_sha256'].update(native_module_hashes(executable,mappings,members=('llama.dll',)))
            if 'cpu_projector_mapping' in descriptor:
                from current_condition_coding import cpu_projector_mapping_observation
                result['cpu_projector_mapping_observation']=cpu_projector_mapping_observation(descriptor,matches[0].environ(),text)
                result['observed_native_modules_sha256'].update(native_module_hashes(executable,mappings,members=('mtmd.dll',)))
            if 'host_ram_admission' in descriptor:
                from current_condition_coding import host_ram_admission_observation
                result['host_ram_admission_observation']=host_ram_admission_observation(descriptor,matches[0].environ(),guards['values'],text)
        result['status']='passed'
    except BaseException as error:
        result['error']=type(error).__name__+': '+str(error)[:800]
    finally:
        if process is not None:
            try:
                if 'client_retirement' not in result:result['client_retirement']=screen.cancel_client(output)
                process.wait(timeout=15)
            except BaseException as error:result.update(status='failed',client_retirement_error=str(error))
        if api is not None:
            try:
                state=api.request('GET','/v1/status');result['before_retirement']=state
                if load_report:
                    if (result.get('client_retirement_error') or state['model']!=args.model or
                            state['load_memory_guard']['report']!=load_report or state['activity']['in_flight']):
                        raise RuntimeError('Unknown/active ownership; model retirement refused')
                    observed=screen.native_events((output/'route.jsonl').read_text()) if (output/'route.jsonl').exists() else []
                    if requests_before is not None and state['activity']['requests']!=requests_before+len(observed):
                        raise RuntimeError('Unexpected shared activity; model preserved')
                    if pressure:
                        pressure.sample('before_retirement',model_live=state['loaded']);pressure.close()
                    if state['loaded']:result['unload']=api.request('POST','/v1/unload',{},timeout=90)
                    result['after']=api.request('GET','/v1/status');report_path=Path(load_report)
                    if not report_path.resolve().is_relative_to((runtime/'benchmarks').resolve()):raise RuntimeError('Unowned guard evidence')
                    report=json.loads(report_path.read_text());result['guard_report_sha256']=sha(report_path)
                    result['guard_outcome']={k:report.get(k) for k in ('status','reason','retired','action_worker_retired','telemetry_worker_retired','retirement_error','host_extrema','physical_residency','residency')}
                    result['engine_retired']=engine is None or not psutil.pid_exists(engine['pid']) or psutil.Process(engine['pid']).create_time()!=engine['created']
                    result['retired']=(not result['after']['loaded'] and result['engine_retired'] and report.get('retired') is True and
                        report.get('action_worker_retired') is True and report.get('telemetry_worker_retired') is True and
                        not report.get('reason') and not report.get('retirement_error'))
                    if not result['retired']:raise RuntimeError('Exact native retirement not proven')
                result['guard_settings_unchanged']=guards is None or api.request('GET','/v1/guard-settings')['values']==guards['values']
                result['protected_runtime_unchanged']=all(sha(Path(p))==h for p,h in saved.items())
                if not result['guard_settings_unchanged'] or not result['protected_runtime_unchanged']:raise RuntimeError('Protected runtime drift')
            except BaseException as error:result.update(status='failed',retirement_error=str(error))
            api.key=None
        if pressure:
            try:pressure.close()
            except BaseException as error:result.update(status='failed',memory_observer_retirement_error=str(error))
            write(output/'host-memory-observation.json',pressure.result())
        result['wall_seconds']=time.monotonic()-started
        result['chatgpt_processes_after']=sum((p.info['name'] or '').lower()=='chatgpt.exe' for p in psutil.process_iter(['name']))
        write(output/'result.json',result)
        print(json.dumps({k:v for k,v in result.items() if k in ('status','error','retirement_error','retired','workflow_seconds','requests','assessment','load_wall_seconds')},indent=2),flush=True)
    raise SystemExit(0 if result['status']=='passed' else 1)


if __name__=='__main__':main()
