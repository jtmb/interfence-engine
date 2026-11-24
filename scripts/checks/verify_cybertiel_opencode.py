"""Explicit real CyberTiel OpenCode chat/tool/lifecycle acceptance; not a benchmark."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
from run import toronto_stamp
import cybertiel_model as model
import qwen36_allocation_guard as guard
from monitor_bootstrap import protected_key


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--client',choices=('ubuntu','kali'),required=True)
    parser.add_argument('--profile',choices=('fast','gpu-vision'),default='fast')
    args=parser.parse_args()
    key=protected_key()
    def api(method,path,body=None,timeout=30):
        c=http.client.HTTPConnection('192.168.0.13',8082,timeout=timeout)
        try:
            c.request(method,path,json.dumps(body) if body is not None else None,
                {'Authorization':'Bearer '+key,'Content-Type':'application/json'})
            r=c.getresponse();value=json.loads(r.read())
            if r.status!=200:raise RuntimeError('Controller HTTP '+str(r.status))
            return value
        finally:c.close()
    before=api('GET','/v1/status')
    if before.get('loaded') or before.get('queued') or before.get('activity',{}).get('in_flight'):
        raise RuntimeError('Pre-existing model/work preserved; no fixture admitted')
    stamp=toronto_stamp()+'_'+secrets.token_hex(3)
    fixture=Path(r'D:\Codex\strata\benchmarks\2026-11-08')/(stamp+'_cybertiel-opencode-'+args.client+'-'+args.profile)
    fixture.mkdir()
    record={'client':args.client,'profile':args.profile,'before':before,'scope':'Actual chat/read/edit/shell and exact retirement; no new TPS claim',
        'owner':'CyberTiel managed OpenCode integration','regeneration':str(Path(__file__).resolve())}
    result=None
    try:
        token='CYBERTIEL_NATIVE_'+secrets.token_hex(12).upper()
        (fixture/'read-marker.txt').write_text(token+'\n')
        (fixture/'calc.py').write_text('def add(a, b):\n    return a - b\n')
        tests="from calc import add\nassert add(2, 3) == 5\nassert add(-3, 1) == -2\nassert add(0, 7) == 7\nprint('CALC_TESTS_PASSED')\n"
        (fixture/'test_calc.py').write_text(tests)
        (fixture/'tmp').mkdir()
        plugin=fixture/'goal-stub';plugin.mkdir()
        contract='file:///mnt/c/Users/james/OneDrive/Documents/ChatGPT/strata/plugins/hey-dummy/features/handoff/continuation.js'
        (plugin/'package.json').write_text('{"type":"module"}\n')
        (plugin/'index.js').write_text("import {Plugin} from '@opencode/plugin';\nimport {appendFileSync} from 'node:fs';\nimport {goalRpc} from "+json.dumps(contract)+";\nexport default Plugin.define({id:'cybertiel-private-acceptance',async setup(ctx){const r=await ctx.rpc.register(goalRpc,{get:async()=>null});await ctx.session.hook('http.request',async e=>{const b=await e.request.clone().json();appendFileSync(ctx.location.directory+'/route.jsonl',JSON.stringify({selected:e.model,wire_model:b.model,temperature:b.temperature,max_tokens:b.max_tokens??b.max_completion_tokens})+'\\n');},{providerID:'llamacpp'});return ()=>r.dispose();}});\n")
        (fixture/'opencode.json').write_text(json.dumps({'plugins':['-opencode.goal','-opencode.config.mcp','./goal-stub']}))
        (fixture/'owner.json').write_text(json.dumps(record))
        linux='/mnt/d'+fixture.as_posix()[2:]
        distro,user,node,binary=('Ubuntu','brajam','/home/brajam/.local/bin','/home/brajam/.opencode/bin/opencode') if args.client=='ubuntu' else ('kali-linux','root','/root/.nvm/versions/node/v20.20.2/bin','/root/.opencode/bin/opencode')
        prompt=('Use your actual tools to read read-marker.txt, calc.py and test_calc.py in this working directory. '
            'Fix only calc.py so add(a,b) returns the sum. Run python3 -B test_calc.py with the shell tool and require it to pass. '
            'Do not change the test or marker or access anything outside this fixture. '
            'Finish with the exact contents of read-marker.txt. Do not infer its contents.')
        command=['wsl.exe','-d',distro,'-u',user,'--cd',linux,'--exec','env','PWD='+linux,
            'TMP='+linux+'/tmp','TEMP='+linux+'/tmp','TMPDIR='+linux+'/tmp',
            'PATH='+node+':/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
            binary,'run','--standalone','--auto','--format','json','--model','llamacpp/'+model.ALIAS,
            '--title','CyberTiel '+args.profile+' '+args.client+' acceptance',prompt]
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=480)
        record['exit']=result.returncode
        (fixture/'native.stdout.jsonl').write_text(result.stdout,encoding='utf-8')
        (fixture/'native.stderr.log').write_text(result.stderr,encoding='utf-8')
        events=[]
        for line in result.stdout.splitlines():
            try:events.append(json.loads(line))
            except ValueError:pass
        parts=[e.get('part',{}) for e in events if e.get('type')=='tool_use']
        completed=[p for p in parts if p.get('state',{}).get('status')=='completed']
        record.update(exit=result.returncode,completed_tools=[p.get('tool') for p in completed],
            completed_read=any(token in str(p.get('state',{}).get('output','')) for p in completed),
            completed_shell=any(p.get('tool')=='shell' and 'CALC_TESTS_PASSED' in str(p.get('state',{}).get('output','')) for p in completed),
            reply_contains_marker=any(e.get('type')=='text' and token in e.get('part',{}).get('text','') for e in events),
            test_unchanged=(fixture/'test_calc.py').read_text()==tests,
            code_changed=(fixture/'calc.py').read_text()!='def add(a, b):\n    return a - b\n')
        probe=subprocess.run(['wsl.exe','-d',distro,'-u',user,'--cd',linux,'--exec','python3','-B','test_calc.py'],capture_output=True,text=True,timeout=15)
        record['independent_test_passed']=probe.returncode==0 and 'CALC_TESTS_PASSED' in probe.stdout
        record['routes']=[json.loads(line) for line in (fixture/'route.jsonl').read_text().splitlines()] if (fixture/'route.jsonl').exists() else []
        record['after_request']=api('GET','/v1/status')
        expected=model.MANAGED_FAST if args.profile=='fast' else model.MANAGED_FALLBACK
        record['guard_profile_verified']=record['after_request'].get('load_memory_guard',{}).get('managed_profile_id')==expected
        record['native_passed']=result.returncode==0 and all(record.get(k) for k in
            ('completed_read','completed_shell','reply_contains_marker','test_unchanged','code_changed','independent_test_passed','guard_profile_verified'))
        if not record['native_passed']:raise RuntimeError('Native integration gate failed; retain exact fixture/events')
    except BaseException as error:
        record['error']=str(error)
    finally:
        try:
            current=api('GET','/v1/status')
            if result is None or current.get('queued') or current.get('activity',{}).get('in_flight'):
                record['cleanup_refusal']='Native completion or controller activity unknown; preserved'
            elif current.get('model')!=model.NATIVE:
                record['cleanup_refusal']='Selected model changed externally; preserved'
            else:
                record['unload']=api('POST','/v1/unload',{},timeout=60)
                record['after_unload']=api('GET','/v1/status')
                record['model_retired']=record['after_unload'].get('load_memory_guard',{}).get('retired') is True
                record['marker_retired']=not(guard.ROOT/'cybertiel-managed-admission.json').exists()
                record['private_listener_retired']=not any(c.laddr and c.laddr.port==19082 and c.status=='LISTEN' for c in guard.psutil.net_connections(kind='tcp'))
        except BaseException as error:record['cleanup_refusal']=str(error)
        (fixture/'acceptance.json').write_text(json.dumps(record,indent=2)+'\n')
        print(json.dumps({k:record.get(k) for k in ('client','exit','native_passed','completed_tools','model_retired','marker_retired','private_listener_retired','error','cleanup_refusal')}|{'receipt':str(fixture/'acceptance.json')},indent=2),flush=True)
    if record.get('error') or record.get('cleanup_refusal') or not all(record.get(k) for k in ('native_passed','model_retired','marker_retired','private_listener_retired')):
        raise SystemExit(1)


if __name__=='__main__':main()
