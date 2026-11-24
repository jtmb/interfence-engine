"""Explicit CPU-only native launch/tool/SSE/cancellation qualification; no real model."""
import ast
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import time

sys.path.insert(0,str(Path(__file__).resolve().parent))
import test_agentic9b as checks
screen=checks.screen

LINUX_PROVIDER='''import json, os, pathlib, subprocess, sys, threading, time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
root=pathlib.Path(sys.argv[1]);mode=sys.argv[2]
native=NATIVE
reference=REFERENCE
marker=(root/'read-marker.txt').read_text().strip()
actions=[('read',{'path':str(root/'README.md')}),('read',{'path':str(root/'events.py')}),
 ('read',{'path':str(root/'test_events.py')}),('shell',{'command':'python3 -B test_events.py'}),
 ('write',{'path':str(root/'events.py'),'content':reference}),
 ('shell',{'command':'python3 -B test_events.py'}),('read',{'path':str(root/'read-marker.txt')}),None]
class Provider(BaseHTTPRequestHandler):
 def log_message(self,*args):pass
 def reply(self,value):
  data=json.dumps(value).encode();self.send_response(200)
  self.send_header('Content-Type','application/json');self.send_header('Content-Length',str(len(data)))
  self.end_headers();self.wfile.write(data)
 def do_GET(self):
  if self.path=='/v1/status':
   return self.reply({'controller':1,'loaded':True,'model':native,'loaded_model':native,'idle_timeout_seconds':300,
    'activity':{'in_flight':0,'requests':self.server.step,'last_request_at':time.time()}})
  self.reply({'live':{'state':'idle'},'data':[{'id':native,'object':'model'}]})
 def do_POST(self):
  body=json.loads(self.rfile.read(int(self.headers.get('Content-Length',0))))
  if self.path!='/v1/chat/completions':
   self.server.errors.append('Unexpected mutation route: '+self.path);return self.send_error(400)
  at=self.server.step;self.server.step+=1
  names={t['function']['name'] for t in body.get('tools',[])}
  self.server.routes.append({'model':body.get('model'),'max_tokens':body.get('max_tokens'),
   'temperature':body.get('temperature'),'thinking':body.get('chat_template_kwargs'),
   'roles':[m['role'] for m in body.get('messages',[])],'tool_names':sorted(names)})
  (root/'cpu-request-ready.json').write_text(json.dumps({'step':at}))
  if mode=='cancel':
   self.server.release.wait(90)
   return
  action=actions[min(at,len(actions)-1)]
  if action:
   name,args=action
   if name not in names:self.server.errors.append('Missing advertised native tool: '+name)
   delta={'role':'assistant','tool_calls':[{'index':0,'id':'cpu_call_'+str(at),'type':'function',
    'function':{'name':name,'arguments':json.dumps(args)}}]};finish='tool_calls'
  else:delta={'role':'assistant','content':marker};finish='stop'
  self.send_response(200);self.send_header('Content-Type','text/event-stream')
  self.send_header('Connection','close');self.end_headers()
  for event in [{'choices':[{'index':0,'delta':delta,'finish_reason':None}]},
   {'choices':[{'index':0,'delta':{},'finish_reason':finish}],
    'usage':{'prompt_tokens':1,'completion_tokens':1,'total_tokens':2},
    'timings':{'predicted_n':1,'predicted_ms':1}}]:
   self.wfile.write(('data: '+json.dumps({'id':'agentic_cpu_'+str(at),'object':'chat.completion.chunk',
    'model':native,**event})+'\\n\\n').encode())
  self.wfile.write(b'data: [DONE]\\n\\n');self.wfile.flush();self.close_connection=True
server=ThreadingHTTPServer(('127.0.0.1',0),Provider)
server.step=0;server.errors=[];server.routes=[];server.release=threading.Event()
worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
try:
 base='http://127.0.0.1:'+str(server.server_port)+'/v1'
 config=json.loads((root/'opencode.json').read_text())
 adapter=root/'cpu-adapter';adapter.mkdir()
 (adapter/'package.json').write_text('{"type":"module"}')
 shared='file:///home/brajam/repos/veyra-monorepo/libs/hey-dummy/plugins/shared/provider-plugin.js'
 (adapter/'index.js').write_text("import {Plugin} from '@opencode/plugin';\\nimport {setupProvider} from "+json.dumps(shared)+";\\nexport default Plugin.define({id:'agentic9b-cpu-adapter',setup:ctx=>setupProvider(ctx,{id:'llamacpp'})});\\n")
 config['plugins']+=['-llamacpp-provider',{'package':'./cpu-adapter','options':{'baseURL':base}}]
 config['providers']['llamacpp']['settings'].update(baseURL=base,apiKey='public-agentic9b-cpu-only')
 (root/'opencode.json').write_text(json.dumps(config,indent=2))
 env={**os.environ,'PWD':str(root),'TMP':str(root/'tmp'),'TEMP':str(root/'tmp'),'TMPDIR':str(root/'tmp')}
 with (root/'native.stdout.jsonl').open('x') as out,(root/'native.stderr.log').open('x') as err:
  child=subprocess.Popen(['python3','-B',str(root/'launch_native.py')],cwd=root,env=env,stdout=out,stderr=err)
  try:code=child.wait(timeout=100)
  except subprocess.TimeoutExpired:
   (root/'cpu-wrapper-timeout.json').write_text(json.dumps({'pid':child.pid}));raise
 (root/'cpu-provider.json').write_text(json.dumps({'exit':code,'steps':server.step,'errors':server.errors,'routes':server.routes},indent=2))
 raise SystemExit(code)
finally:
 server.release.set();server.shutdown();server.server_close();worker.join(timeout=3)
'''


def main():
    if os.name!='nt':raise RuntimeError('Use the installed Windows Python; the owned client runs in Ubuntu')
    screen.assets.disk_guard(0)
    root=screen.assets.WORK/('cpu-native-'+secrets.token_hex(4));root.mkdir()
    report={'owner':'Explicit CPU scripted 9B harness qualification','root':str(root),'real_inference':False,
        'source':str(Path(__file__).resolve()),'peak_generated_estimate_bytes':64*2**20,'results':[]}
    try:
        for mode in ('normal','cancel'):
            directory=root/mode;directory.mkdir()
            marker='CPU_NATIVE_'+secrets.token_hex(8).upper();screen.seed_fixture(directory,marker)
            screen.fixture_config(directory);linux,_=screen.native_command(directory,'empero',0);(directory/'tmp').mkdir()
            ast.parse((directory/'launch_native.py').read_text())
            provider=LINUX_PROVIDER.replace('NATIVE',repr(screen.IDS['empero'])).replace('REFERENCE',repr(checks.REFERENCE))
            ast.parse(provider);(root/('provider-'+mode+'.py')).write_text(provider,encoding='utf-8')
            command=['wsl.exe','-d','Ubuntu','-u','brajam','--cd',linux,'--exec','python3','-B',
                '/mnt/d'+(root/('provider-'+mode+'.py')).as_posix()[2:],linux,mode]
            with (directory/'cpu.stdout.log').open('x') as out,(directory/'cpu.stderr.log').open('x') as err:
                process=subprocess.Popen(command,stdout=out,stderr=err,stdin=subprocess.DEVNULL,creationflags=subprocess.CREATE_NO_WINDOW)
                if mode=='cancel':
                    start=time.monotonic()
                    while not (directory/'cpu-request-ready.json').exists() and process.poll() is None:
                        if time.monotonic()-start>45:raise RuntimeError('Scripted native request did not start')
                        time.sleep(.1)
                    report['cancellation']=screen.cancel_client(directory)
                process.wait(timeout=110)
            record={'mode':mode,'exit':process.returncode}
            if mode=='normal':
                record.update(screen.assess_events(screen.native_events((directory/'native.stdout.jsonl').read_text()),marker))
                record['routes']=screen.native_events((directory/'route.jsonl').read_text())
                record['timings']=screen.native_events((directory/'timings.jsonl').read_text())
                record['provider']=json.loads((directory/'cpu-provider.json').read_text())
                record['passed']=process.returncode==0 and all(record.get(key) for key in ('read_marker','edit_executed',
                    'tests_executed','observed_failed_test','failure_edit_pass_order','final_marker','routes','timings')) and not record['provider']['errors']
            else:record['passed']=report['cancellation']['retired']
            report['results'].append(record)
            if not record['passed']:raise RuntimeError('CPU native '+mode+' qualification failed; preserve evidence')
        report['passed']=True
    finally:
        (root/'qualification.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({'root':str(root),'passed':report.get('passed',False),'results':[
            {k:r.get(k) for k in ('mode','passed','exit')} for r in report['results']],'real_inference':False}),flush=True)


if __name__=='__main__':main()
