"""Real Qwopus native read/relay check; existing controller only, no Strata/9B load."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as guard
import qwopus_model as model
from monitor_bootstrap import DEFAULT_PROFILE,origin_of,protected_key


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--hold-seconds',type=int,choices=(0,60,120),default=0)
    p.add_argument('--quant',choices=('q4km','iq4xs'),default='q4km')
    a=p.parse_args()
    alias=model.ALIAS+('-iq4xs' if a.quant=='iq4xs' else '')
    native=model.NATIVE.replace('q4km',a.quant)
    fixture=guard.ROOT/('qwopus-iq4xs-opencode-smoke' if a.quant=='iq4xs' else 'qwopus-opencode-smoke')
    receipt=guard.ROOT/('2026-11-02_qwopus-iq4xs-native-opencode.json' if a.quant=='iq4xs' else '2026-11-01_qwopus-native-opencode.json')
    if fixture.exists():raise RuntimeError('Existing native fixture is protected; no replay')
    if receipt.exists():raise RuntimeError('Native result exists; preserve it')
    key=protected_key();endpoint=urlsplit(origin_of(json.loads(DEFAULT_PROFILE.read_text('utf-8-sig'))))
    def api(method,path,payload=None,timeout=30):
        c=http.client.HTTPConnection(endpoint.hostname,endpoint.port,timeout=timeout)
        try:
            c.request(method,path,json.dumps(payload) if payload is not None else None,
                {'Authorization':'Bearer '+key,'Content-Type':'application/json'})
            r=c.getresponse();value=json.loads(r.read())
            if r.status!=200:raise RuntimeError('Controller HTTP '+str(r.status))
            return value
        finally:c.close()
    before=api('GET','/v1/status')
    if before.get('loaded') or before.get('activity',{}).get('in_flight') or before.get('queued'):
        raise RuntimeError('Existing work/model preserved')
    fixture.mkdir()
    (fixture/'tmp').mkdir()
    (fixture/'owner.json').write_text(json.dumps({'owner':'Qwopus native provider check',
        'regenerate':'verify_qwopus_opencode.py','root':str(guard.ROOT)}))
    plugin=fixture/'goal-stub';plugin.mkdir()
    contract=Path(__file__).resolve().parents[3]/'strata/plugins/hey-dummy/features/handoff/continuation.js'
    uri='file:///mnt/'+contract.drive[0].lower()+contract.as_posix()[2:]
    (plugin/'index.js').write_text("import {Plugin} from '@opencode/plugin';\nimport {appendFileSync} from 'node:fs';\nimport {goalRpc} from "+json.dumps(uri)+";\nexport default Plugin.define({id:'qwopus-null-goal',async setup(ctx){const r=await ctx.rpc.register(goalRpc,{get:async()=>null});await ctx.session.hook('http.request',async e=>{const b=await e.request.clone().json();appendFileSync(ctx.location.directory+'/route.jsonl',JSON.stringify({kind:e.kind,selected:e.model,wire_model:b.model,max_tokens:b.max_tokens??b.max_completion_tokens,temperature:b.temperature,kwargs:b.chat_template_kwargs})+'\\n');},{providerID:'llamacpp'});return ()=>r.dispose();}});\n")
    # Completely owned synthetic config; global config and credentials are untouched.
    (fixture/'opencode.json').write_text(json.dumps({'plugins':['-opencode.goal','-opencode.config.mcp','./goal-stub']}))
    token='QWOPUS_'+secrets.token_hex(10).upper()
    marker=fixture/'read-marker.txt';marker.write_text(token+'\n')
    linux='/mnt/'+fixture.drive[0].lower()+fixture.as_posix()[2:]
    command=['wsl.exe','-d','kali-linux','-u','root','--cd',linux,'--','env','PWD='+linux,
        'TEMP='+linux+'/tmp','TMP='+linux+'/tmp','TMPDIR='+linux+'/tmp',
        'PATH=/root/.nvm/versions/node/v20.20.2/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
        '/root/.opencode/bin/opencode','run','--standalone','--auto','--format','json',
        '--title','Qwopus native read verification','--model','llamacpp/'+alias+'#medium',
        'Read read-marker.txt with your actual read tool, then return its contents verbatim as your final answer. Do not edit files or run shell commands.']
    result=None;record={'model':'llamacpp/'+alias+'#medium','before':before,
        'real_native_goal_disabled':True,'private_null_goal_rpc':True,'MCP_disabled':True,
        'marker_sha256':hashlib.sha256(marker.read_bytes()).hexdigest()}
    try:
        result=subprocess.run(command,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=600)
        events=[]
        for line in result.stdout.splitlines():
            try:events.append(json.loads(line))
            except ValueError:pass
        record.update(exit=result.returncode,events=events,stderr=result.stderr[-4000:])
        record['requests']=[json.loads(x) for x in (fixture/'route.jsonl').read_text().splitlines()]
        parts=[e.get('part',{}) for e in events if e.get('type')=='tool_use']
        record['completed_read']=any(x.get('state',{}).get('status')=='completed' and
            token in str(x.get('state',{}).get('output','')) for x in parts)
        replies=[e.get('part',{}).get('text','') for e in events if e.get('type')=='text']
        record['reply_contains_value']=any(token in x for x in replies)
        record['reply_exact']=any(x.strip()==token for x in replies)
        record['after_request']=api('GET','/v1/status')
        if result.returncode or not record['completed_read'] or not record['reply_contains_value']:
            raise RuntimeError('Native read/relay failed; exact events retained')
        if record['after_request'].get('model')!=native or not record['after_request'].get('loaded'):
            raise RuntimeError('Actual selected model not confirmed')
        if a.hold_seconds:
            import time
            print(json.dumps({'state':'native_read_finished_holding_for_observation','seconds':a.hold_seconds}),flush=True)
            time.sleep(a.hold_seconds)
    except BaseException as error:record['error']=str(error)
    finally:
        try:
            current=api('GET','/v1/status')
            if result is None or current.get('activity',{}).get('in_flight') or current.get('queued'):
                record['cleanup_refusal']='Native completion/activity unknown; no unload replay'
            elif current.get('model')!=native:
                record['cleanup_refusal']='Selected model changed externally; preserved'
            else:
                record['unload']=api('POST','/v1/unload',{},timeout=60)
                record['after_unload']=api('GET','/v1/status')
                record['owned_model_retired']=record['after_unload'].get('load_memory_guard',{}).get('retired') is True
                record['guard_marker_retired']=not(guard.ROOT/'qwopus-managed-admission.json').exists()
                record['private_listener_retired']=not any(x.laddr and x.laddr.port==19082 and x.status=='LISTEN' for x in guard.psutil.net_connections(kind='tcp'))
        except BaseException as error:record['cleanup_refusal']=str(error)
        receipt.write_text(json.dumps(record,indent=2)+'\n')
        print(json.dumps({k:v for k,v in record.items() if k in ('exit','model','completed_read','reply_contains_value','reply_exact','owned_model_retired','guard_marker_retired','private_listener_retired','error','cleanup_refusal')},indent=2),flush=True)
    if record.get('error') or record.get('cleanup_refusal') or not all(record.get(k) for k in ('completed_read','reply_contains_value','owned_model_retired','guard_marker_retired','private_listener_retired')):
        raise SystemExit(1)


if __name__=='__main__':main()
