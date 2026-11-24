"""Short Strata control/candidates under the existing private Job and host guard."""
import argparse
import datetime
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as guard

ROOT = guard.ROOT
RUNTIME = Path(r'D:\Codex\strata')
CONTROL = RUNTIME/'candidate-0.1.52/control'
PROFILE = RUNTIME/'strata-coder-uncensored-latest.json'
PROFILE_SHA = 'fc6e84e8e6f8ac335a669d0ed88df61a202b3725a8f86564e4f79ca1e7206c24'
ENGINE_SHA = '66a4cb9324bac4b7e332bf9d03d7cf31774f3cb1979ef0593c0ddec8f8557cc2'
PYTHON_SHA = '5d4228a6447fbd60653132ca692fbcf1da95c8229b05ad50176f5046b2401e90'


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def save(path, value):
    path.write_text(json.dumps(value, indent=2), encoding='utf-8')


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--variant', choices=('control','mmap','mmap-spec3','mmap-spec6'), default='control')
    p.add_argument('--repeats', type=int, choices=(1,2,3), default=3)
    p.add_argument('--pcie-frac', type=float, choices=(.35,.55), help='Explicit supported share; avoids startup probe, guards unchanged')
    p.add_argument('--embed-vram', action='store_true', help='Place the identical embedding bytes in VRAM instead of mapped host RAM')
    p.add_argument('--cache', type=int, choices=(2000,3000,3200,3500,3700,3900,4100,4300,4400), default=4100,
        help='GPU expert budget in uniform-largest-blob units; CPU uses the same remaining weights')
    p.add_argument('--prefill', choices=('auto','64','128','256','512','1024','2048'), default='auto', help='Workspace chunk only; context capacity stays131072')
    p.add_argument('--plain-hipblas', action='store_true', help='Use the supported plain hipBLAS path; no bundled hipBLASLt tuning state')
    p.add_argument('--stager-ring', type=int, choices=(2,4,8,16,32), help='Bound pinned SSD upload queue; unchanged precision and resource guards')
    p.add_argument('--no-library-warm', action='store_true', help='Skip optional dummy startup GEMMs; real request arithmetic is unchanged')
    p.add_argument('--trace-startup', action='store_true', help='Supported allocation marks without extra device synchronization')
    p.add_argument('--stager-threads', type=int, choices=(1,2,4,8,12), help='Bound SSD-copy worker GPU contexts; does not change CPU expert arithmetic')
    p.add_argument('--hip-allocation-trace', action='store_true', help='Bounded supported HIP memory logging; diagnostic, never throughput acceptance')
    p.add_argument('--load-only', action='store_true', help='Load/status/unload diagnostic without a generation request')
    p.add_argument('--runtime-staging', action='store_true', help='Use supported PAL staged uploads below1GiB instead of on-the-fly pinning of mapped files; guards unchanged')
    p.add_argument('--pageable-staging-diagnostic', action='store_true', help='Exercise upstream pageable fallback without host exhaustion; diagnosis only, not a promotable profile')
    p.add_argument('--adapt-swaps', type=int, choices=(1,2,4,8,16,32,48), help='Bound the adaptive pinned exchange queue; async remains on')
    p.add_argument('--adapt-every',type=int,choices=(1,2,4),
        help='Adapt more frequently with the same bounded exchange buffers; no larger pinned pool')
    p.add_argument('--ple-compact', action='store_true', help='Upload original quantized PLE rows compactly, then dequantize on GPU; no weight requantization')
    p.add_argument('--conversation-cache-mib', type=int, choices=(0,128,256), help='Bound parked host contexts;0 disables parking, not context capacity or weights')
    p.add_argument('--no-pal-suballocation', action='store_true', help='Use individual PAL allocations instead of64MiB small-buffer pools; process-scoped only')
    p.add_argument('--resident-gib', type=float, choices=(1.,2.,3.5,4.), default=3.5,
        help='Pageable copied expert budget, no more than4GiB; all original weights remain available from the file tier')
    p.add_argument('--unbuffered-file-tier', action='store_true',
        help='Read nonresident expert bytes directly instead of growing the Windows file cache; unchanged weights and precision')
    p.add_argument('--file-release', action='store_true',
        help='Use the supported per-expert mapped-page release after copies; no system cache clearing')
    p.add_argument('--pool-workers', type=int, choices=(5,7,9,11),
        help='CPU expert worker count, with the original host thread still participating')
    p.add_argument('--ram-adapt', type=int, choices=(0,1),
        help='Let the bounded RAM expert copy follow routed experts; supported opt-in, unchanged weights')
    p.add_argument('--input-tokens', type=int, choices=(0,4096,32768), default=0,
        help='0 uses the frozen short prompt; other sizes reuse the frozen synthetic registry recipe')
    p.add_argument('--task',choices=('frozen','half-open-explicit'),default='frozen',
        help='Keep the frozen fixture or separately label an explicit interval contract; never alter the oracle')
    p.add_argument('--reasoning-effort',choices=('none','low','medium'),default='none',
        help='Separate thinking-on quality screen; reasoning-inclusive speed is not correct-code TPS')
    a=p.parse_args()
    if a.pageable_staging_diagnostic and not a.load_only:
        raise guard.GuardError('Pageable fallback diagnostic requires --load-only')
    guard.preflight_host()
    native=subprocess.run(['wsl.exe','-d','kali-linux','-u','root','--',
        '/root/.opencode/bin/opencode','api','GET','/api/session/active'],
        capture_output=True, text=True, timeout=20, check=True)
    if json.loads(native.stdout)['data']: raise guard.GuardError('Active OpenCode work preserved')
    if digest(PROFILE)!=PROFILE_SHA: raise guard.GuardError('Qualified Strata profile changed')
    cfg=json.loads(PROFILE.read_text(encoding='utf-8-sig'))
    python=CONTROL/'python/python.exe'
    if digest(cfg['exe'])!=ENGINE_SHA or digest(python)!=PYTHON_SHA:
        raise guard.GuardError('Pinned Strata engine/control Python identity differs')
    for flag in ('--pack','--native','--ple-gguf','--expert-profile','--mtp'):
        if not Path(cfg['args'][cfg['args'].index(flag)+1]).exists():
            raise guard.GuardError('Required original model asset missing: '+flag)
    if any(p.info['name'] and p.info['name'].lower()=='league of legends.exe'
           for p in guard.psutil.process_iter(['name'])):
        raise guard.GuardError('Active game preserved')
    if shutil.disk_usage('C:\\').free<15*guard.GIB or shutil.disk_usage(ROOT).free<15*guard.GIB+256*2**20:
        raise guard.GuardError('Storage admission failed')
    hold=RUNTIME/'gpu-hold.json'
    if hold.exists() and json.loads(hold.read_text(encoding='utf-8-sig')).get('active', True):
        raise guard.GuardError('Benchmark hold active')
    stamp=subprocess.check_output(['powershell.exe','-NoProfile','-Command',
        "[TimeZoneInfo]::ConvertTimeBySystemTimeZoneId([DateTime]::UtcNow,'Eastern Standard Time').ToString('yyyy-MM-dd_HHmmss')"],text=True).strip()
    signature=hashlib.sha256(json.dumps(vars(a),sort_keys=True).encode()).hexdigest()[:8]
    output=ROOT/(stamp+'_strata-coder-i'+(str(a.input_tokens) if a.input_tokens else 'short')+'-'+a.variant+'-'+signature)
    if len(str(output/'scratch/localappdata'))>=230:
        raise guard.GuardError('Owned run path leaves insufficient Windows path headroom')
    output.mkdir(exist_ok=False)
    started=time.time()
    os.environ['STRATA_BENCHMARK_DIR']=str(output)
    import experiment
    from run import cleanup
    from qwen36_performance_screen import validate_code
    experiment.BASE='http://127.0.0.1:19083'
    key=secrets.token_urlsafe(32)
    experiment.AUTH_HEADERS={'Content-Type':'application/json','Authorization':'Bearer '+key}
    env=experiment.environment()
    for name in list(env):
        if name.startswith('STRATA_'): del env[name]
    env.update(STRATA_API_KEY=key,PYTHONPATH=str(CONTROL))
    cfg.update(cwd=str(RUNTIME), host='127.0.0.1',port=19083,
        open_browser=False,lazy_load=True,log=str(output/'engine.log'))
    if a.embed_vram: cfg['env']['STRATA_EMBED_VRAM']='1'
    if a.plain_hipblas:
        cfg['env'].pop('STRATA_HIPBLASLT_TUNING',None)
        cfg['env']['STRATA_HIPBLASLT_TABLE']='0'
    if a.stager_ring: cfg['env']['STRATA_STAGER_RING']=str(a.stager_ring)
    if a.no_library_warm: cfg['env']['STRATA_PREFILL_WARM']='0'
    if a.trace_startup: cfg['env'].update(STRATA_TRACE='1',STRATA_COLD_TRACE='1')
    if a.stager_threads: cfg['env']['STRATA_STAGER_THREADS']=str(a.stager_threads)
    # ROCclr Flag::setValue uses atoi for uint: a hexadecimal spelling becomes0.
    # Log memory/resource allocation and locations using a decimal mask.
    if a.hip_allocation_trace: cfg['env'].update(AMD_LOG_LEVEL='4',AMD_LOG_MASK=str(0x20000|0x400|0x10000))
    if a.runtime_staging: cfg['env']['GPU_PINNED_MIN_XFER_SIZE']='1024'
    if a.pageable_staging_diagnostic:
        cfg['env']['STRATA_TEST_PAGEABLE']='1'
    if a.ple_compact: cfg['env']['STRATA_PLE_COMPACT']='1'
    if a.no_pal_suballocation: cfg['env']['GPU_MAX_SUBALLOC_SIZE']='0'
    if a.unbuffered_file_tier: cfg['env']['STRATA_UNBUFFERED_LOAD']='1'
    if a.file_release: cfg['env']['STRATA_FILE_RELEASE']='1'
    if a.ram_adapt is not None: cfg['env']['STRATA_RAM_ADAPT']=str(a.ram_adapt)
    cfg['args'][cfg['args'].index('--expert-cache')+1]=str(a.cache)
    cfg['args'][cfg['args'].index('--prefill')+1]=a.prefill
    cfg['args'][cfg['args'].index('--resident-budget-gib')+1]=str(a.resident_gib)
    if a.variant!='control': cfg['args'].append('--mmap-experts')
    if a.pcie_frac is not None: cfg['args']+=['--pcie-frac',str(a.pcie_frac)]
    if a.variant in ('mmap-spec3','mmap-spec6'):
        cfg['args'][cfg['args'].index('--spec')+1]='3' if a.variant=='mmap-spec3' else '6'
    if a.adapt_swaps is not None: cfg['args']+=['--adapt-swaps',str(a.adapt_swaps)]
    if a.adapt_every is not None:
        if '--adapt-every' in cfg['args']:
            cfg['args'][cfg['args'].index('--adapt-every')+1]=str(a.adapt_every)
        else:cfg['args']+=['--adapt-every',str(a.adapt_every)]
    if a.conversation_cache_mib is not None: cfg['args']+=['--conversation-cache-mib',str(a.conversation_cache_mib)]
    if a.pool_workers is not None: cfg['args']+=['--pool-workers',str(a.pool_workers)]
    save(output/'config.json',cfg)
    script=Path(__file__).resolve().parents[1]/'runtime/native_backend.py'
    plan={'exe':str(python),'argv':['-B','-u',str(script),'--engine','strata',
        '--config',str(output/'config.json'),'--host','127.0.0.1','--port','19083'],
        'port':19083,'guard_log_paths':[str(output/'engine.log')],
        'backend':'Windows-native Strata HIP','variant':a.variant,
        'pcie_frac':a.pcie_frac,
        'embedding_vram_requested':a.embed_vram,
        'uniform_expert_budget':a.cache,
        'prefill_chunk':a.prefill,
        'plain_hipblas':a.plain_hipblas,
        'stager_ring':a.stager_ring,
        'startup_library_warm':not a.no_library_warm,'startup_allocation_trace':a.trace_startup,
        'stager_threads':a.stager_threads,
        'hip_allocation_trace':a.hip_allocation_trace,'load_only':a.load_only,
        'runtime_upload_staging_below_mib':1024 if a.runtime_staging else None,
        'pageable_fallback_diagnostic':a.pageable_staging_diagnostic,
        'adaptive_exchange_slots_per_half':a.adapt_swaps,
        'adaptive_interval_windows':a.adapt_every,
        'ple_compact':a.ple_compact,
        'conversation_cache_mib':a.conversation_cache_mib,
        'pal_suballocation':not a.no_pal_suballocation,
        'copied_expert_budget_gib':a.resident_gib,
        'unbuffered_file_tier':a.unbuffered_file_tier,
        'mapped_expert_page_release':a.file_release,
        'pool_workers':a.pool_workers,
        'ram_adapt':a.ram_adapt,
        'input_token_target':a.input_tokens or None,
        'task_contract':a.task,'reasoning_effort':a.reasoning_effort,
        'allocation_hypothesis':('Skip only the optional dummy BF16/FP16 library warm-up products. '
            'Real model arithmetic, MTP, context and KV precision stay unchanged; first-request latency may increase. '
            'All memory/error/ownership guards remain unchanged.' if a.no_library_warm else None),
        'context_capacity':131072,'kv':'int8','profile_sha256':PROFILE_SHA,
        'engine_sha256':ENGINE_SHA,'repeat':a.repeats,
        'scope':('Allocation diagnostic only; no throughput acceptance' if a.load_only or a.hip_allocation_trace
            else 'Short-input screen; not occupied-128K or promotion acceptance'),
        'owner':'Hey Dummy original local-model optimization task',
        'physical_volume':'D: NTFS BC35429A',
        'regeneration':subprocess.list2cmdline([str(python),'-B',str(Path(__file__).resolve()),*sys.argv[1:]]),
        'source_sha256':{str(path):digest(path) for path in (Path(__file__).resolve(),
            Path(guard.__file__),script,Path(experiment.__file__),
            Path(__file__).resolve().parent/'verifiers/verify_intervals.py')}}
    save(output/'manifest.json',plan)
    rows=[]
    action={}
    def perform():
        start=time.perf_counter()
        action['load']=experiment.api('/load',{},timeout=guard.STARTUP_TIMEOUT)
        action['load_seconds']=time.perf_counter()-start
        action['loaded_health']=experiment.api('/health',timeout=3)
        if action['loaded_health'].get('loaded') is not True:
            raise guard.GuardError('Engine load not confirmed')
        action['loaded_metrics']=experiment.api('/metrics',timeout=5)
        prompt=experiment.SHORT_PROMPT
        if a.task=='half-open-explicit':
            from qwen36_performance_screen import EXPLICIT_CONTRACT
            prompt+=EXPLICIT_CONTRACT+'\nAll intervals in BOTH functions use [start,end), excluding end. Adjacent means equal endpoints, not endpoints one integer apart. Empty intervals contribute no points.'
        task_prompt=prompt
        expected_keys=None
        if a.input_tokens:
            from compare_models import registry_prompt
            fixture_path=RUNTIME/'benchmarks/fixtures/intervals-v1.json'
            fixture=json.loads(fixture_path.read_text(encoding='utf-8'))
            expected_keys=tuple(fixture['expected_keys'])
            low,high=8,2000
            prompt=None
            while low<=high:
                mid=(low+high)//2
                candidate=registry_prompt(mid,expected_keys,task_prompt)
                count=experiment.api('/v1/messages/count_tokens',{'model':cfg['model_name'],
                    'messages':[{'role':'user','content':candidate}],
                    'thinking':{'type':'disabled'}},timeout=10)['input_tokens']
                if count<=a.input_tokens: prompt=candidate;low=mid+1
                else: high=mid-1
            if prompt is None: raise guard.GuardError('Matched registry prompt unavailable')
            count=experiment.api('/v1/messages/count_tokens',{'model':cfg['model_name'],
                'messages':[{'role':'user','content':prompt}],
                'thinking':{'type':'disabled'}},timeout=10)['input_tokens']
            if not a.input_tokens-100<=count<=a.input_tokens:
                raise guard.GuardError('Actual registry occupancy differs from matched target')
            action['fixture_sha256']=digest(fixture_path)
            action['input_tokens_counted']=count
            action['prompt_sha256']=hashlib.sha256(prompt.encode()).hexdigest()
        if a.load_only:
            # Observe beyond the0.5s sustained-shared-growth window, under the
            # still-active guard; immediate unload is not a residency check.
            time.sleep(1.0)
            action['loaded_observation_seconds']=1.0
        save(output/'action.json',action)
        print(json.dumps({'event':'loaded','output':str(output),'seconds':action['load_seconds']}),flush=True)
        for i in range(0 if a.load_only else a.repeats):
            item={'i':i,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest()}
            rows.append(item)
            before={m['id'] for m in experiment.api('/metrics',timeout=5).get('requests',[])}
            experiment.streaming(dict(model=cfg['model_name'],messages=[dict(role='user',content=prompt)],
                max_tokens=2400 if a.reasoning_effort=='none' else 8192,
                reasoning_effort=a.reasoning_effort,temperature=0,top_k=1,top_p=1,seed=42),item)
            try:
                code=validate_code(item['text'],experiment)
                path=output/f'output-{i}.py';path.write_text(code,encoding='utf-8')
                verifier=Path(__file__).resolve().parent/'verifiers/verify_intervals.py'
                check=subprocess.run([str(python),'-B',str(verifier),str(path)],env=env,cwd=RUNTIME,
                    capture_output=True,text=True,timeout=15)
                item['verification']={'exit':check.returncode,'stdout':check.stdout,'stderr':check.stderr}
                if expected_keys is not None:
                    from verifiers.check_context_keys import extract_keys
                    item['ordered_retrieval_correct']=extract_keys(code)==expected_keys
            except Exception as e: item['verification']={'error':repr(e)}
            new=[m for m in experiment.api('/metrics',timeout=5).get('requests',[]) if m.get('id') not in before]
            if len(new)!=1: raise guard.GuardError('Unique new native request timing unavailable')
            metric=item['engine_request']=new[0]
            usage=item.get('usage') or {}
            if (metric.get('prompt_tokens'),metric.get('output_tokens'))!=(usage.get('prompt_tokens'),usage.get('completion_tokens')):
                raise guard.GuardError('Native/client token counts disagree')
            item['engine_rate_includes_reasoning']=bool(item.get('reasoning_text'))
            item['correct']=(item['verification'].get('exit')==0 and item.get('finish_reasons')==['stop']
                and (a.reasoning_effort!='none' or not item.get('reasoning_text')) and item.get('ordered_retrieval_correct',True)
                and (not a.input_tokens or usage.get('prompt_tokens')==action['input_tokens_counted'])
                and usage.get('total_tokens',131073)<=131072)
            item['decode_tps']=usage['completion_tokens']*1000/metric['decode_ms'] if metric.get('decode_ms',0)>0 else None
            save(output/'measurements.json',rows)
            print(json.dumps({'event':'reply','i':i,'correct':item['correct'],'tps':item['decode_tps'],'ttft_s':item.get('ttft_s')}),flush=True)
        action['unload']=experiment.api('/unload?wait=30',{},timeout=45)
        action['unloaded_health']=experiment.api('/health',timeout=3)
        if action['unloaded_health'].get('loaded') is not False:
            raise guard.GuardError('Explicit model unloading not confirmed')
        save(output/'action.json',action)
        return {'load_seconds':action['load_seconds'],'replies':len(rows),'unloaded':True}
    print(json.dumps({'event':'screen-start','output':str(output),'variant':a.variant}),flush=True)
    report={}
    try:
        report=guard.run_guard(plan,output,ready_action=perform,environment=env,action_timeout=900,sample_limit=4096)
    finally:
        no_spawn=report.get('spawn_attempted') is False
        reconciliation=cleanup(output,{'server_stopped':report.get('retired'),
            'no_spawn_attempted':no_spawn,
            'children_after_unload':[] if report.get('retired') or no_spawn else ['unknown']},started)
        reconciliation['installed_profile_unchanged']=digest(PROFILE)==PROFILE_SHA
        save(output/'cleanup.json',reconciliation)
    print(json.dumps({'output':str(output),'status':report.get('status'),'reason':report.get('reason'),
        'retired':report.get('retired'),'extrema':report.get('host_extrema'),
        'correct':[r.get('correct') for r in rows],'tps':[r.get('decode_tps') for r in rows],
        'cleanup':reconciliation},indent=2),flush=True)
    if report.get('status')!='bounded_inference_completed' or not report.get('retired'):
        raise SystemExit(1)


if __name__=='__main__': main()
