"""Real native OpenCode read/edit/shell qualification using protected existing public fixture."""
import hashlib, json, os, pathlib, subprocess, sys, time, urllib.request
ROOT=pathlib.Path(r'F:\Lean-AMD\strata'); EVIDENCE=pathlib.Path(r'F:\Lean-AMD\evidence')
EXE=pathlib.Path(r'C:\Users\james\AppData\Local\Programs\Veyra\0.3.0-preview.1\opencode.exe')
OLD=pathlib.Path(r'F:\Lean-AMD\opencode\cache-expiry')
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    label=sys.argv[1]
    if not label.replace('-','').isalnum():raise ValueError('unsafe label')
    if (EVIDENCE/f'strata-opencode-{label}.json').exists():raise ValueError('Refuse overwriting unique OpenCode evidence')
    project=ROOT/'opencode'/label
    if project.exists():raise ValueError('Refuse overwriting fixture')
    project.mkdir(parents=True)
    import experiment
    env=experiment.environment()
    for k,rel in {'XDG_CONFIG_HOME':'config','XDG_DATA_HOME':'data','XDG_STATE_HOME':'state','XDG_CACHE_HOME':'cache',
                  'BUN_INSTALL_CACHE_DIR':'cache/bun','NPM_CONFIG_CACHE':'cache/npm','NPM_CONFIG_LOGS_DIR':'cache/npm/logs'}.items():
        path=ROOT/'opencode'/rel;path.mkdir(parents=True,exist_ok=True);env[k]=str(path)
    env['PATH']=str(ROOT/'candidate-0.1.52/control/python')+';'+env['PATH']
    env['PYTHONDONTWRITEBYTECODE']='1'
    original=subprocess.check_output(['git','-C',str(OLD),'show','HEAD:cache.py'])
    (project/'cache.py').write_bytes(original)
    (project/'test_cache.py').write_bytes((OLD/'test_cache.py').read_bytes())
    (project/'README.md').write_bytes((OLD/'README.md').read_bytes())
    def git(*args):return subprocess.check_output(['git','-C',str(project),*args],text=True,stderr=subprocess.PIPE)
    git('init','-q');git('add','cache.py','test_cache.py','README.md')
    git('-c','user.name=Strata Fixture','-c','user.email=strata-fixture@localhost','-c','commit.gpgsign=false','commit','-qm','Frozen original cache fixture')
    hashes={f:digest(project/f) for f in ('cache.py','test_cache.py','README.md')}
    baseconfig=json.loads(pathlib.Path(r'F:\Lean-AMD\opencode\lean-provider.json').read_text())
    provider=baseconfig['providers']['lean-amd'];provider['name']='Strata native Windows candidate'
    provider['settings'].update(baseURL='http://127.0.0.1:18082/v1',apiKey='local')
    if '--installed' in sys.argv:
        import qualify_runtime
        installed=json.loads((ROOT/'strata-coder-uncensored-latest.json').read_text('utf-8-sig'))
        provider['settings'].update(baseURL=f'http://{installed["host"]}:{installed["port"]}/v1',apiKey=qualify_runtime.key())
    model=provider['models'].pop('qwen3.8-flash-next-exl3-huihui-amd')
    model.update(modelID='qwen3.8-flash-next-coder-iq1_m-huihui-uncensored',name='Strata unchanged IQ1_M Huihui')
    model['limit']['output']=4096;provider['models']['qwen-iq1m']=model
    baseconfig['providers']={'strata-native':provider}
    baseconfig['model']={'variant':'fast','providerID':'strata-native','model':'qwen-iq1m'}
    env['OPENCODE_CONFIG_CONTENT']=json.dumps(baseconfig);env.pop('OPENCODE_CONFIG',None)
    result=dict(label=label,project=str(project),source=str(OLD),initialHashes=hashes,
                protectedTestsSHA256=hashes['test_cache.py'],status='prepared',executable=str(EXE),
                scope='Real native read/edit/shell task; short agent context, not near128k throughput evidence',installedAuthenticatedEndpoint='--installed' in sys.argv)
    receipt=EVIDENCE/f'strata-opencode-{label}.json'
    receipt.write_text(json.dumps(result,indent=2));server=None
    try:
        before=subprocess.run([sys.executable,'-B','-m','unittest','-v'],cwd=project,env=env,capture_output=True,text=True,timeout=30)
        result['tests_before']={'exit':before.returncode,'output':before.stdout+before.stderr}
        serverlog=EVIDENCE/f'strata-opencode-{label}-server.log'
        with serverlog.open('w') as out:
            server=subprocess.Popen([str(EXE),'serve','--hostname','127.0.0.1','--port','18084'],cwd=project,env=env,stdin=subprocess.DEVNULL,stdout=out,stderr=subprocess.STDOUT,close_fds=True,creationflags=subprocess.CREATE_NO_WINDOW)
            result['serverPID']=server.pid
            deadline=time.monotonic()+45
            while True:
                if server.poll() is not None:raise RuntimeError('OpenCode server exited')
                lines=serverlog.read_text(errors='replace').splitlines()
                password=next((x[len('server password '):] for x in lines if x.startswith('server password ')),None)
                if password:break
                if time.monotonic()>deadline:raise RuntimeError('No OpenCode private server registration')
                time.sleep(.5)
            env['OPENCODE_PASSWORD']=password
            prompt='Fix expiry handling in ExpiringLRUCache in cache.py. Expiration order can differ from access recency: purge every expired entry before operations, preserve the order of live entries, and sample the injected clock exactly once per operation. Preserve the existing public API and LRUCache behavior. Work only in this project and modify only cache.py. Do not change test_cache.py or README.md. Read the files using your normal tools, fix the implementation, run python -B -m unittest -v, and report the result briefly.'
            started=time.monotonic()
            with (EVIDENCE/f'strata-opencode-{label}-run.jsonl').open('w') as log:
                task=subprocess.run([str(EXE),'run','--server','http://127.0.0.1:18084','--model','strata-native/qwen-iq1m#fast','--auto','--format','json',prompt],cwd=project,env=env,stdout=log,stderr=subprocess.STDOUT,timeout=1200)
            result.update(cliExit=task.returncode,taskWallS=time.monotonic()-started)
            result['diff']=git('diff','--','cache.py'); result['changedFiles']=git('diff','--name-only').splitlines()
            result['testProtected']=digest(project/'test_cache.py')==hashes['test_cache.py']
            result['readmeProtected']=digest(project/'README.md')==hashes['README.md']
            after=subprocess.run([sys.executable,'-B','-m','unittest','-v'],cwd=project,env=env,capture_output=True,text=True,timeout=30)
            result['tests_after']={'exit':after.returncode,'output':after.stdout+after.stderr}
            result['untrackedFiles']=git('ls-files','--others').splitlines()
            if result['cliExit'] or after.returncode or result['changedFiles']!=['cache.py'] or result['untrackedFiles'] or not result['testProtected'] or not result['readmeProtected']:
                raise RuntimeError('Native task did not meet protected-file, scoped-edit and public-test gates')
            result['status']='completed-task'
    except Exception as e:result.update(status='failed',error=repr(e));raise
    finally:
        if server and server.poll() is None:
            # This process is ours; service is isolated. The local inference server is a separate owned supervisor.
            server.terminate();server.wait(timeout=20)
        result['serverStopped']=server is None or server.poll() is not None
        receipt.write_text(json.dumps(result,indent=2))
        print(json.dumps({k:v for k,v in result.items() if k in ('status','cliExit','taskWallS','changedFiles','testProtected','readmeProtected','error')}),flush=True)
if __name__=='__main__':main()
