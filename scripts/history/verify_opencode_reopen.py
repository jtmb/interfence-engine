"""Reopen real native OpenCode history after process restart; no model prompt or replay."""
import base64,hashlib,json,os,pathlib,re,sqlite3,subprocess,sys,time,urllib.parse,urllib.request
import experiment as e
import qualify_runtime as q
exe=r'C:\Users\james\AppData\Local\Programs\Veyra\0.3.0-preview.1\opencode.exe'
root=e.ROOT;env=e.environment()
for k,rel in {'XDG_CONFIG_HOME':'config','XDG_DATA_HOME':'data','XDG_STATE_HOME':'state','XDG_CACHE_HOME':'cache','BUN_INSTALL_CACHE_DIR':'cache/bun','NPM_CONFIG_CACHE':'cache/npm','NPM_CONFIG_LOGS_DIR':'cache/npm/logs'}.items():
    p=root/'opencode'/rel;p.mkdir(parents=True,exist_ok=True);env[k]=str(p)
cfg=json.loads(pathlib.Path(r'F:\Lean-AMD\opencode\lean-provider.json').read_text());provider=cfg['providers'].pop('lean-amd');provider['settings'].update(baseURL='http://192.168.0.13:8082/v1',apiKey=q.key());model=provider['models'].pop('qwen3.8-flash-next-exl3-huihui-amd');model['modelID']='qwen3.8-flash-next-coder-iq1_m-huihui-uncensored';provider['models']['qwen-iq1m']=model;cfg['providers']={'strata-native':provider};cfg['model']={'providerID':'strata-native','model':'qwen-iq1m','variant':'fast'};env['OPENCODE_CONFIG_CONTENT']=json.dumps(cfg)
label=sys.argv[1] if len(sys.argv)>1 else 'installed-auth'
if not re.fullmatch('[a-z0-9-]+',label):raise ValueError('Bad label')
project=root/'opencode'/label;codehash=hashlib.sha256((project/'cache.py').read_bytes()).hexdigest()
expected={json.loads(line)['sessionID'] for line in (e.EVIDENCE/f'strata-opencode-{label}-run.jsonl').read_text(encoding='utf-8').splitlines() if line.startswith('{') and json.loads(line).get('sessionID')}
result={'expectedSessionIDs':sorted(expected),'operation':'Native process restart and read-only session recovery; no prompt sent','passed':False};log=e.EVIDENCE/f'strata-opencode-{label}-reopen-server.log'
receipt=e.EVIDENCE/f'strata-opencode-{label}-reopen.json'
if receipt.exists() or log.exists():raise ValueError('Refuse overwriting unique reopen evidence')
with log.open('w') as out:
    proc=subprocess.Popen([exe,'serve','--hostname','127.0.0.1','--port','18084'],cwd=project,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        deadline=time.monotonic()+45
        while True:
            if proc.poll() is not None:raise RuntimeError('Reopen server exited')
            password=next((x[len('server password '):] for x in log.read_text().splitlines() if x.startswith('server password ')),None)
            if password:break
            if time.monotonic()>deadline:raise RuntimeError('Reopen registration missing')
            time.sleep(.5)
        query=urllib.parse.urlencode({'location[directory]':str(project)})
        auth='Basic '+base64.b64encode(('opencode:'+password).encode()).decode()
        req=urllib.request.Request('http://127.0.0.1:18084/api/session?'+query,headers={'Authorization':auth})
        with urllib.request.urlopen(req,timeout=15) as response:data=json.load(response)
        result['responseShape']=type(data).__name__
        encoded=json.dumps(data)
        result['recoveredSessionIDs']=[x for x in expected if x in encoded]
        result['projectCodeUnchanged']=hashlib.sha256((project/'cache.py').read_bytes()).hexdigest()==codehash
        result['passed']=set(result['recoveredSessionIDs'])==expected and bool(expected) and result['projectCodeUnchanged']
    except Exception as ex:result['error']=repr(ex);raise
    finally:
        proc.terminate();proc.wait(timeout=15);result['reopenServerExited']=proc.poll() is not None
        db=root/'opencode/data/opencode/opencode.db'
        with sqlite3.connect(db.as_uri()+'?mode=ro',uri=True) as connection:result['databaseIntegrity']=connection.execute('PRAGMA integrity_check').fetchone()[0]
        receipt.write_text(json.dumps(result,indent=2))
print(json.dumps(result))
if not result['passed'] or result['databaseIntegrity']!='ok':raise SystemExit(1)
