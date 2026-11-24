"""Repeat the exact frozen interval fixture through the authenticated installed launcher."""
import hashlib,json,pathlib,subprocess,sys,threading,time
import experiment as e
import qualify_runtime as q
from check_context_keys import extract_keys
root=e.ROOT;label=sys.argv[1] if len(sys.argv)>1 else 'tps2-installed-interval';receipt=e.EVIDENCE/f'strata-{label}.json'
if not e.re.fullmatch('tps2-installed-[a-z0-9-]+',label):raise ValueError('Invalid installed test label')
if receipt.exists():raise ValueError('Refuse overwriting installed performance evidence')
cfg=json.loads((root/'strata-coder-uncensored-latest.json').read_text('utf-8-sig'))
e.BASE=f'http://{cfg["host"]}:{cfg["port"]}';e.AUTH_HEADERS['Authorization']='Bearer '+q.key()
health=e.api('/health')
if not health.get('loaded') or not health.get('api_key') or health.get('model')!=cfg['model_name']:raise RuntimeError('Installed profile not ready')
owner=json.loads((root/'runtime/owner.json').read_text('utf-8-sig'))
engines=[p for p in e.psutil.Process(owner['pid']).children() if p.exe().lower()==cfg['exe'].lower()]
if len(engines)!=1:raise RuntimeError('Installed engine ownership is not unique')
engine_started=e.datetime.datetime.fromtimestamp(engines[0].create_time(),e.datetime.timezone.utc).isoformat()
reference=json.loads((e.EVIDENCE/'strata-candidate052-buffered-near.json').read_text())
n=reference['registry_records'];keys=reference['expected_keys']
lines=['Read this synthetic source registry; preserve its three CONTEXT_KEY constants.']
for j in range(n):
    if j in (1,n//2,n-2):
        k=(1,n//2,n-2).index(j);lines.append(f'CONTEXT_KEY_{k+1} = "{keys[k]}"')
    lines.append(f'def registry_{j:06d}(x):\n    """Entry {j}: validate input and preserve ordinary request order."""\n    return (x + {j%997}) % {j%43+1}\n')
prompt='\n'.join(lines)+'\n\n'+e.SHORT_PROMPT+'\nAlso include CONTEXT_KEYS = (CONTEXT_KEY_1_value, CONTEXT_KEY_2_value, CONTEXT_KEY_3_value), replacing the placeholders with the exact strings found in the source registry.'
if hashlib.sha256(prompt.encode()).hexdigest()!=reference['promptSHA256']:raise ValueError('Frozen fixture changed')
env=e.environment();stop=threading.Event()
result=dict(label=label,utc=engine_started,task='intervals',engine='new',engineSHA256=hashlib.sha256(pathlib.Path(cfg['exe']).read_bytes()).hexdigest(),reasoning_effort='none',config=cfg,health_before=health,expected_keys=keys,promptSHA256=reference['promptSHA256'],requests=[],samples=[],status='running',installedAuthenticatedEndpoint=True)
def monitor():
    while not stop.wait(1):
        sample=dict(t=time.time(),available=e.psutil.virtual_memory().available,host_cpu_percent=e.psutil.cpu_percent(interval=None),processes=[])
        for p in e.psutil.process_iter(['name','exe']):
            try:
                if p.info['exe'] and p.info['exe'].lower()==cfg['exe'].lower():
                    m=p.memory_info();io=p.io_counters();sample['processes'].append(dict(pid=p.pid,name=p.name(),rss=m.rss,private=m.private,read_bytes=io.read_bytes))
            except (e.psutil.NoSuchProcess,e.psutil.AccessDenied):pass
        result['samples'].append(sample)
thread=threading.Thread(target=monitor,daemon=True);thread.start()
try:
    for i in range(6):
        item=dict(i=i,promptSHA256=reference['promptSHA256']);result['requests'].append(item)
        e.streaming(dict(model='strata',messages=[dict(role='user',content=prompt)],max_tokens=2400,reasoning_effort='none',temperature=0,top_k=1,top_p=1,seed=42),item)
        code=e.validate(item['text']);path=root/f'{label}-output-{i}.py';path.write_text(code)
        check=subprocess.run([sys.executable,'-B',str(root/'verify_intervals.py'),str(path)],env=env,capture_output=True,text=True,timeout=15)
        item['verification']=dict(exit=check.returncode,stdout=check.stdout,stderr=check.stderr)
        item['recall']=[k in item['text'] for k in keys];item['ordered_retrieval_correct']=extract_keys(code)==tuple(keys)
        item['occupied_context_valid']=127900<=item['usage']['prompt_tokens']<=128000 and item['usage']['total_tokens']<=131072
        item['engine_metrics']=e.api('/metrics')
        receipt.write_text(json.dumps(result,indent=2))
        print(json.dumps(dict(i=i,usage=item['usage'],ttft_s=item['ttft_s'],verification=item['verification'],ordered_retrieval_correct=item['ordered_retrieval_correct'])),flush=True)
    result['metrics']=e.api('/metrics');result['status']='completed-measurement'
finally:
    try:
        result['unload']=e.api('/v1/unload',{},timeout=120)
        result['healthAfterUnload']=e.api('/health');result['model_unloaded']=not result['healthAfterUnload']['loaded']
        result['children_after_unload']=[dict(pid=p.pid,name=p.info['name']) for p in e.psutil.process_iter(['name']) if p.info['name'].lower()=='strata.exe']
    finally:
        stop.set();thread.join(timeout=3);receipt.write_text(json.dumps(result,indent=2))
