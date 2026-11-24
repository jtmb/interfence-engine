"""Owned native Strata experiment, isolated state, streaming metrics and guaranteed unload."""
import argparse, datetime, hashlib, json, os, pathlib, re, subprocess, sys, threading, time, urllib.request
import psutil, socket

ROOT = pathlib.Path(r'D:\Codex\strata')
SOURCE = pathlib.Path(__file__).resolve().parent
FIXTURES = ROOT / 'benchmarks/fixtures'
EVIDENCE = pathlib.Path(os.environ['STRATA_BENCHMARK_DIR'])
STATE = EVIDENCE / 'scratch'
CONTROL = ROOT / 'candidate-0.1.52/control'
PORT = 18082
BASE = f'http://127.0.0.1:{PORT}'
AUTH_HEADERS={'Content-Type':'application/json'}
ABORT=threading.Event()
ABORT_DETAILS={}
ACTIVE=[]

def api(path, body=None, timeout=1800):
    req = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body is not None else None,
                                 headers=AUTH_HEADERS)
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.load(r)

def environment():
    env = os.environ.copy()
    for key, rel in {'TEMP':'tmp','TMP':'tmp','TMPDIR':'tmp','APPDATA':'appdata','LOCALAPPDATA':'localappdata',
                     'XDG_CACHE_HOME':'cache','XDG_CONFIG_HOME':'config','XDG_DATA_HOME':'data','XDG_STATE_HOME':'state',
                     'HF_HOME':'hf','HUGGINGFACE_HUB_CACHE':'hf/hub','TORCH_HOME':'torch'}.items():
        p = STATE / rel
        p.mkdir(parents=True, exist_ok=True)
        env[key] = str(p)
    env.update(PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1', PYTHONUTF8='1')
    env.pop('PYTHONPATH', None); env.pop('PYTHONHOME', None)
    return env

def streaming(body, result):
    start = time.perf_counter(); first = last = None; parts=[]; reasoning_parts=[]; reasons=[]; usage=None; chunks=[]
    body = dict(body, stream=True, stream_options={'include_usage': True})
    req = urllib.request.Request(BASE+'/v1/chat/completions', data=json.dumps(body).encode(),headers=AUTH_HEADERS)
    with urllib.request.urlopen(req,timeout=1800) as response:
        ACTIVE.append(response)
        try:
            for line in response:
                if ABORT.is_set():raise RuntimeError(ABORT_DETAILS.get('reason','Owned request cancelled'))
                if not line.startswith(b'data: '): continue
                data = line[6:].strip()
                if data == b'[DONE]': break
                obj=json.loads(data)
                if 'error' in obj: raise RuntimeError(obj['error'])
                if obj.get('usage'): usage=obj['usage']
                for choice in obj.get('choices',[]):
                    delta=choice.get('delta',{})
                    reasoning=delta.get('reasoning_content') or ''
                    if reasoning:
                        now=time.perf_counter()
                        if first is None:first=now
                        last=now;reasoning_parts.append(reasoning);chunks.append([now-start,len(reasoning)])
                    content=delta.get('content') or ''
                    if content:
                        now=time.perf_counter()
                        if first is None: first=now
                        last=now; parts.append(content); chunks.append([now-start,len(content)])
                    if choice.get('finish_reason'): reasons.append(choice['finish_reason'])
        finally:
            ACTIVE.remove(response)
            if ABORT.is_set():result.update(partial_text=''.join(parts),interrupted=ABORT_DETAILS.get('reason','owned request cancelled'),chunks=chunks)
    if ABORT.is_set():raise RuntimeError(ABORT_DETAILS.get('reason','Owned request cancelled; completion excluded'))
    result.update(text=''.join(parts), usage=usage, finish_reasons=reasons, wall_s=time.perf_counter()-start,
                  ttft_s=None if first is None else first-start,
                  content_span_s=None if first is None else last-first, chunks=chunks)
    if reasoning_parts:result['reasoning_text']=''.join(reasoning_parts)
    if usage and first is not None and last>first:
        # SSE chunks may contain multiple tokens: engine timings and actual token IDs remain authoritative.
        result['usage_tokens_per_content_span_upper_bound']=usage['completion_tokens']/(last-first)
    return result

SHORT_PROMPT = '''Write only Python code, no markdown, implementing merge_intervals(intervals).
Input is a list of (start, end) pairs of integers, start <= end. Return a new sorted list of tuples
representing their union; overlapping or touching intervals merge. Empty input returns [].
Do not mutate the input. Include imports only if needed. Also implement subtract_intervals(base, cuts)
for half-open integer intervals: return the sorted disjoint nonempty pieces remaining after all cuts.
It must handle unsorted inputs, nested cuts, negative endpoints, and cuts outside the base union.
Both functions must work without enumerating every integer point. No examples or explanation.'''

def validate(text):
    import ast, random
    code = re.sub(r'^```(?:python)?\s*|\s*```$', '',text.strip())
    tree=ast.parse(code)
    # Generated program runs in isolated child with timeout and independent oracle, never in supervisor.
    forbidden=(ast.Import,ast.ImportFrom,ast.With,ast.AsyncWith,ast.Global,ast.Nonlocal)
    for n in ast.walk(tree):
        if isinstance(n, forbidden): raise ValueError('Generated program exceeds verifier scope')
        if isinstance(n,ast.Name) and n.id.startswith('__'): raise ValueError('Dunder access rejected')
        if isinstance(n,ast.Attribute) and n.attr.startswith('__'): raise ValueError('Dunder access rejected')
    return code

def main():
    p=argparse.ArgumentParser();p.add_argument('--label',required=True);p.add_argument('--engine',choices=['new'],required=True)
    p.add_argument('--kv-resident',type=int,default=0);p.add_argument('--cache',default='4100');p.add_argument('--spec',default='4')
    p.add_argument('--prefill',default='auto');p.add_argument('--workers');p.add_argument('--env',action='append',default=[])
    p.add_argument('--near',action='store_true');p.add_argument('--repeat',type=int,default=2)
    p.add_argument('--fixture-from');p.add_argument('--lifecycle',action='store_true')
    p.add_argument('--opencode',action='store_true')
    p.add_argument('--host-floor-gib',type=float,default=1.0)
    p.add_argument('--base-config',help='Explicit accepted configuration for continued optimization; original replay remains the default')
    p.add_argument('--arg',action='append',default=[],help='Override an existing engine scalar argument as --arg=--flag=value')
    p.add_argument('--task',choices=['intervals','graph','cache'],default='intervals')
    p.add_argument('--repair-from',help='Append a natural correction turn to the last answer in an immutable experiment receipt')
    p.add_argument('--repair-feedback',choices=['general','public-source-zero','frozen-cache-clock'],default='general')
    p.add_argument('--repair-request-index',type=int,default=-1)
    p.add_argument('--reasoning-effort',choices=['none','low'],default='none')
    p.add_argument('--no-host-worker',action='store_true',help='Reviewed scheduling-only engine option')
    p.add_argument('--resident-gib',type=float,default=4.0)
    p.add_argument('--min-loaded-vram-mib',type=int,default=0,help='Diagnostic admission only; does not change explicit VRAM reserve')
    a=p.parse_args()
    if a.opencode or a.repair_from:raise ValueError('Historical native/repair workflows must be reviewed separately for this layout')
    if not 0<a.resident_gib<=4:raise ValueError('Copied-expert allocation must remain within the authorized4GiB ceiling')
    if not re.fullmatch(r'[a-zA-Z0-9_-]+',a.label): raise ValueError('Unsafe label')
    run=EVIDENCE / f'strata-{a.label}.json'
    if run.exists(): raise ValueError('Refuse evidence overwrite')
    if any(x.name().lower()=='strata.exe' for x in psutil.process_iter()): raise RuntimeError('An existing engine owns GPU')
    with socket.socket() as probe:
        if probe.connect_ex(('127.0.0.1',PORT))==0:raise RuntimeError('Diagnostic port already owned; no request sent')
    config=json.loads(pathlib.Path(a.base_config or r'C:\Users\james\Strata\strata-coder-uncensored.json').read_text())
    engine=pathlib.Path(r'C:\Users\james\Strata\engine') if a.engine=='old' else ROOT / 'candidate-0.1.52/engine'
    source=pathlib.Path(r'C:\Users\james\Strata') if a.engine=='old' else CONTROL
    args=config['args']
    if '--resident-experts' in args:args.remove('--resident-experts')
    if '--resident-budget-gib' not in args:args+=['--resident-budget-gib','4']
    if '--stats' not in args:args+=['--stats']
    for key,val in [('--kv-resident',str(a.kv_resident)),('--expert-cache',a.cache),('--spec',a.spec),('--prefill',a.prefill)]: args[args.index(key)+1]=val
    args[args.index('--resident-budget-gib')+1]=str(a.resident_gib)
    if a.workers: args+=['--pool-workers',a.workers]
    if a.no_host_worker and '--no-host-worker' not in args:args.append('--no-host-worker')
    for setting in a.arg:
        key,value=setting.split('=',1)
        if key not in ('--pcie-frac','--spec-min-p','--adapt-every','--adapt-swaps','--adapt-decay','--lookup-chain-min','--pool-tasks','--host-core','--adapt-async'):
            raise ValueError(f'Unreviewed argument override: {key}')
        if key in args:args[args.index(key)+1]=value
        else:args.extend([key,value])
    config.update(exe=str(engine/'strata.exe'),args=args,cwd=str(ROOT),log=str(EVIDENCE/f'strata-{a.label}-engine.log'),
                  lib_dirs=[str(engine/'rocm/bin')],host='127.0.0.1',port=PORT,open_browser=False,lazy_load=True)
    config['env']['STRATA_HIPBLASLT_TUNING']=str(engine/'tuning/gfx1100-hipblaslt-100500.txt') if a.engine=='new' else r'C:\Users\james\Strata\tools\hip\gfx1100-hipblaslt-100500.txt'
    config['env'].update(STRATA_ROUTE_PRIOR='0',STRATA_ROUTE_TAIL_SKIP='0')
    for setting in a.env:
        k,v=setting.split('=',1);config['env'][k]=v
    cfgpath=EVIDENCE/'config.json';cfgpath.write_text(json.dumps(config,indent=2))
    result=dict(label=a.label,task=a.task,reasoning_effort=a.reasoning_effort,engine=a.engine,config=config,utc=datetime.datetime.now(datetime.timezone.utc).isoformat(),
                engineSHA256=hashlib.sha256((engine/'strata.exe').read_bytes()).hexdigest(),requests=[],samples=[],status='starting')
    run.write_text(json.dumps(result,indent=2));stop=threading.Event();proc=None
    env=environment();env['PYTHONPATH']=str(source)
    def monitor():
        low=0
        while not stop.wait(1):
            sample={'t':time.time(),'available':psutil.virtual_memory().available,'host_cpu_percent':psutil.cpu_percent(interval=None),'processes':[]}
            try:
                for child in [psutil.Process(proc.pid),*psutil.Process(proc.pid).children(recursive=True)]:
                    m=child.memory_info();io=child.io_counters()
                    sample['processes'].append(dict(pid=child.pid,name=child.name(),rss=m.rss,private=m.private,
                                                   read_bytes=io.read_bytes,write_bytes=io.write_bytes,cpu_s=sum(child.cpu_times()[:2])))
            except (psutil.NoSuchProcess,psutil.AccessDenied): pass
            result['samples'].append(sample)
            cancel_path=EVIDENCE/f'strata-{a.label}-cancel.flag'
            if cancel_path.exists() and not ABORT.is_set():
                reason=cancel_path.read_text()[:2048].strip() or 'Operator cancelled owned diagnostic'
                ABORT_DETAILS['reason']=reason;result['cancel_request']={'path':str(cancel_path),'reason':reason};ABORT.set()
                for response in list(ACTIVE):
                    try:response.fp.raw._sock.shutdown(socket.SHUT_RDWR)
                    except (AttributeError,OSError):pass
            low=low+1 if a.host_floor_gib>0 and sample['available']<a.host_floor_gib*1024**3 else 0
            if low>=3 and not ABORT.is_set():
                ABORT_DETAILS['reason']='Host memory floor reached; owned request cancelled'
                ABORT.set();result['memory_guard']={'available':sample['available'],'floor':a.host_floor_gib*1024**3,'persistent_seconds':low}
                for response in list(ACTIVE):
                    try:response.fp.raw._sock.shutdown(socket.SHUT_RDWR)
                    except (AttributeError,OSError):pass
    try:
        with (EVIDENCE/f'strata-{a.label}-server.log').open('w') as log:
            proc=subprocess.Popen([str(CONTROL/'python/python.exe'),'-B','-m','serve.server','--engine','strata','--config',str(cfgpath),'--host','127.0.0.1','--port',str(PORT)],cwd=ROOT,env=env,stdout=log,stderr=subprocess.STDOUT)
            result['serverPID']=proc.pid;thread=threading.Thread(target=monitor,daemon=True);thread.start()
            deadline=time.monotonic()+60
            while True:
                if proc.poll() is not None: raise RuntimeError(f'Server exited {proc.returncode}')
                try: result['health_before']=api('/health',timeout=2);break
                except Exception:
                    if time.monotonic()>deadline:raise
                    time.sleep(1)
            load_start=time.perf_counter()
            result['load']=api('/load',{},timeout=600)
            result['load_wall_s']=time.perf_counter()-load_start
            if ABORT.is_set():raise RuntimeError('Host memory floor reached during load')
            result['loaded_engine_info']=api('/metrics',timeout=5).get('engine',{})
            result['owned_engine_processes']=[{'pid':x.pid,'created':x.create_time()} for x in psutil.Process(proc.pid).children(recursive=True)]
            if a.min_loaded_vram_mib and result['loaded_engine_info'].get('vram_free_mib',-1)<a.min_loaded_vram_mib:
                raise RuntimeError('Loaded diagnostic lacks requested VRAM headroom; no generation sent, explicit reserve unchanged')
            print(json.dumps(dict(label=a.label,event='loaded',load=result['load'])),flush=True)
            if a.task=='intervals':task_prompt=SHORT_PROMPT
            else:
                from workloads import TASKS,safe_code
                task_prompt=TASKS[a.task]
            prompt=task_prompt
            expected_keys=None
            if a.near:
                # Recipe, not user material. Actual API prompt count is checked again against generation usage.
                import secrets
                reference=json.loads((FIXTURES/f'{a.fixture_from}.json').read_text()) if a.fixture_from else None
                expected_keys=reference['expected_keys'] if reference else [secrets.token_hex(8) for _ in range(3)]
                def make_prompt(n):
                    if a.task!='intervals':
                        from workloads import source_registry
                        return source_registry(n,expected_keys,a.task)
                    lines=['Read this synthetic source registry; preserve its three CONTEXT_KEY constants.']
                    for j in range(n):
                        if j in (1,n//2,n-2):
                            k=(1,n//2,n-2).index(j)
                            lines.append(f'CONTEXT_KEY_{k+1} = "{expected_keys[k]}"')
                        lines.append(f'def registry_{j:06d}(x):\n    """Entry {j}: validate input and preserve ordinary request order."""\n    return (x + {j%997}) % {j%43+1}\n')
                    return '\n'.join(lines)+'\n\n'+SHORT_PROMPT+'\nAlso include CONTEXT_KEYS = (CONTEXT_KEY_1_value, CONTEXT_KEY_2_value, CONTEXT_KEY_3_value), replacing the placeholders with the exact strings found in the source registry.'
                fixed=reference and a.task=='intervals'
                lo,hi=(reference['registry_records'],reference['registry_records']) if fixed else (100,9000)
                best=None
                while lo<=hi:
                    mid=(lo+hi)//2;candidate=make_prompt(mid)
                    count=api('/v1/messages/count_tokens',dict(model='strata',messages=[dict(role='user',content=candidate)],reasoning_effort='none'))['input_tokens']
                    if count<=128000:best=(candidate,count,mid);lo=mid+1
                    else:hi=mid-1
                prompt,count,n=best
                if count<127900:raise ValueError(f'Near context too small: {count}')
                result.update(near_prompt_tokens_counted=count,registry_records=n,expected_keys=expected_keys,promptSHA256=hashlib.sha256(prompt.encode()).hexdigest())
                if fixed and result['promptSHA256']!=reference['promptSHA256']:raise ValueError('Frozen prompt bytes changed')
                run.write_text(json.dumps(result,indent=2))
                print(json.dumps(dict(event='near-prompt-counted',count=count,records=n)),flush=True)
            messages=[dict(role='user',content=prompt)]
            output_cap=2400
            if a.repair_from:
                if a.task not in ('graph','cache'):raise ValueError('Only reviewed graph/cache correction workflows are enabled')
                prior=json.loads((EVIDENCE/f'strata-{a.repair_from}.json').read_text())
                if prior['task']!=a.task or prior['promptSHA256']!=result['promptSHA256']:raise ValueError('Correction must retain its original task and prompt bytes')
                selected=prior['requests'][a.repair_request_index]
                if selected.get('verification',{}).get('exit')==0:raise ValueError('Do not replay a successful answer as a repair')
                feedback='The last implementation failed an independent shortest_paths correctness check. Review and correct it. Return the complete corrected code and the same CONTEXT_KEYS, with no explanation.'
                if a.task=='cache':
                    if a.repair_feedback!='frozen-cache-clock':raise ValueError('Cache repair requires the unchanged previously accepted feedback fixture')
                    if "('clock samples', 'put', 2)" not in selected.get('verification',{}).get('stderr',''):raise ValueError('Frozen clock correction does not match the observed failure')
                    import ast
                    fixture=ROOT/'repair_runtime.py'
                    values=[node.value for node in ast.walk(ast.parse(fixture.read_text(encoding='utf-8'))) if isinstance(node,ast.Constant) and isinstance(node.value,str) and node.value.startswith('The independent check failed: AssertionError: clock samples, put, 2.')]
                    if len(values)!=1:raise ValueError('Original accepted repair feedback is ambiguous or missing')
                    feedback=values[0]
                    result['repair_fixture_SHA256']=hashlib.sha256(fixture.read_bytes()).hexdigest()
                if a.repair_feedback=='public-source-zero':
                    feedback="A public contract example fails: shortest_paths({'a': []}, 'a') returned {}, expected {'a': 0}. Correct the implementation and review edge cases. Return the complete corrected code and the same CONTEXT_KEYS, with no explanation."
                def restore_prior_turns(record):
                    if record.get('repair_from'):
                        parent=json.loads((EVIDENCE/f'strata-{record["repair_from"]}.json').read_text())
                        restore_prior_turns(parent)
                        messages.extend([dict(role='assistant',content=parent['requests'][record.get('repair_request_index',-1)]['text']),dict(role='user',content=record['repair_feedback'])])
                restore_prior_turns(prior)
                messages.extend([dict(role='assistant',content=selected['text']),dict(role='user',content=feedback)])
                repair_count=api('/v1/messages/count_tokens',dict(model='strata',messages=messages,reasoning_effort=a.reasoning_effort))['input_tokens']
                output_cap=min(output_cap,131072-repair_count-64)
                if output_cap<(1200 if a.task=='cache' else 1000):raise ValueError('Insufficient room for naturally completed correction')
                result.update(repair_from=a.repair_from,repair_request_index=a.repair_request_index,repair_feedback=feedback,repair_counted_tokens=repair_count)
            for i in range(a.repeat):
                if ABORT.is_set():raise RuntimeError('Host memory floor reached; no further requests')
                item={'i':i,'promptSHA256':hashlib.sha256(prompt.encode()).hexdigest()}
                result['requests'].append(item)
                before_ids={m['id'] for m in api('/metrics',timeout=5).get('requests',[])}
                streaming(dict(model='strata',messages=messages,max_tokens=output_cap,reasoning_effort=a.reasoning_effort,temperature=0,top_k=1,top_p=1,seed=42),item)
                try:
                    code=validate(item['text']) if a.task=='intervals' else safe_code(item['text'])
                    codepath=EVIDENCE/f'output-{i}.py';codepath.write_text(code)
                    verifier={'intervals':'verify_intervals.py','graph':'verify_graph_independent.py','cache':'verify_cache_independent.py'}[a.task]
                    check=subprocess.run([sys.executable,'-B',str(SOURCE/'verifiers'/verifier),str(codepath)],capture_output=True,text=True,timeout=15,env=env,cwd=ROOT)
                    item['verification']={'exit':check.returncode,'stdout':check.stdout,'stderr':check.stderr}
                except Exception as e:item['verification']={'error':repr(e)}
                if expected_keys:
                    item['recall']=[key in item['text'] for key in expected_keys]
                    from verifiers.check_context_keys import extract_keys
                    try:item['ordered_retrieval_correct']=extract_keys(code)==tuple(expected_keys)
                    except (NameError,SyntaxError,ValueError):item['ordered_retrieval_correct']=False
                    item['occupied_context_valid']=127900<=item['usage']['prompt_tokens']<=(130000 if a.repair_from else 128000) and item['usage']['total_tokens']<=131072
                item['engine_metrics']=api('/metrics',timeout=5)
                new_metrics=[m for m in item['engine_metrics'].get('requests',[]) if m.get('id') not in before_ids]
                if len(new_metrics)!=1:raise ValueError('Request metrics are missing or ambiguous; no throughput acceptance')
                item['engine_request']=new_metrics[0]
                if item['engine_request'].get('prompt_tokens')!=item['usage']['prompt_tokens'] or item['engine_request'].get('output_tokens')!=item['usage']['completion_tokens']:raise ValueError('Engine/client token counts differ')
                run.write_text(json.dumps(result,indent=2))
                print(json.dumps(dict(label=a.label,event='request-done',i=i,usage=item.get('usage'),ttft=item.get('ttft_s'),span=item.get('content_span_s'),finish=item.get('finish_reasons'),verification=item['verification'])),flush=True)
            result['metrics']=api('/metrics',timeout=5)
            if a.opencode:
                op=subprocess.run([sys.executable,'-B',str(ROOT/'opencode_native.py'),a.label],env=env,cwd=ROOT,capture_output=True,text=True,timeout=1300)
                result['opencode']={'exit':op.returncode,'stdout':op.stdout,'stderr':op.stderr}
                if op.returncode:raise RuntimeError('Native OpenCode task failed; inspect its retained receipt')
            if a.lifecycle:
                life={};result['lifecycle']=life
                req=urllib.request.Request(BASE+'/v1/chat/completions',data=json.dumps(dict(model='strata',messages=[dict(role='user',content='Write a Python module with 200 distinct pure numeric helper functions, with a docstring and complete implementation for each.')],max_tokens=4096,reasoning_effort='none',temperature=0,stream=True)).encode(),headers={'Content-Type':'application/json'})
                start=time.perf_counter()
                with urllib.request.urlopen(req,timeout=180) as response:
                    seen=0
                    for line in response:
                        if line.startswith(b'data: ') and b'content' in line:
                            seen+=1
                            if seen>=12:break
                life['client_disconnected_after_chunks']=seen;life['cancel_wall_s']=time.perf_counter()-start
                retry={}
                streaming(dict(model='strata',messages=[dict(role='user',content='Return only the integer result of 17*19.')],max_tokens=32,reasoning_effort='none',temperature=0),retry)
                life['retry']=retry;life['retry_correct']=retry['text'].strip()=='323'
                if not life['retry_correct']:raise RuntimeError('Post-cancellation retry returned an incorrect result')
                life['unload']=api('/unload?wait=30',{},timeout=60)
                life['health_unloaded']=api('/health',timeout=5)
                life['engine_children_unloaded']=[dict(pid=x.pid,name=x.name()) for x in psutil.Process(proc.pid).children(recursive=True)]
                if life['health_unloaded'].get('loaded') is not False or life['engine_children_unloaded']:
                    raise RuntimeError('Lifecycle unload did not positively retire owned model children')
                life['reload']=api('/load',{},timeout=600)
                reopened={}
                streaming(dict(model='strata',messages=[dict(role='user',content='Return only the integer result of 17*19.')],max_tokens=32,reasoning_effort='none',temperature=0),reopened)
                life['reopened']=reopened;life['reopen_correct']=reopened['text'].strip()=='323'
                if not life['reopen_correct']:raise RuntimeError('Reload returned an incorrect result')
            result['status']='completed-measurement'
    except Exception as e:
        result.update(status='failed',error=repr(e));raise
    finally:
        if proc is not None and proc.poll() is None:
            try:result['unload']=api('/unload?wait=30',{},timeout=60)
            except Exception as e:result['unload_error']=repr(e)
            remaining=psutil.Process(proc.pid).children(recursive=True)
            result['children_after_unload']=[dict(pid=x.pid,name=x.name()) for x in remaining if x.is_running()]
            # Stopping this owned HTTP supervisor only after its engine has positively exited.
            if not result['children_after_unload']:
                result['retired_processes']=[{'pid':proc.pid,'created':psutil.Process(proc.pid).create_time()}]+result.get('owned_engine_processes',[])
                proc.terminate();proc.wait(timeout=15)
                result['server_stopped']=True
            else: result['server_stopped']=False
        stop.set()
        if 'thread' in locals():thread.join(timeout=3)
        run.write_text(json.dumps(result,indent=2))
        print(json.dumps(dict(label=a.label,status=result['status'],server_stopped=result.get('server_stopped'),children_after_unload=result.get('children_after_unload'))),flush=True)

if __name__=='__main__':main()
