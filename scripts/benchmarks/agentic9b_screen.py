"""Explicit matched native OpenCode 9B tool/coding screen; no automatic promotion."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import agentic9b_models as assets
import agentic9b_runtime as runtime
import qwen36_allocation_guard as guard
from native_fixture import wsl_path
from monitor_bootstrap import protected_key
from run import toronto_stamp

BASELINE=runtime.CONTROL_ID
ORDER=('empero','ornith','qwopus','qwopus','ornith','empero','empero','ornith','qwopus')
IDS={'empero':BASELINE,**{key:value['model_id'] for key,value in assets.MODELS.items()}}
ROOT=assets.ROOT
PROMPT=('Work only in this isolated evaluation directory, without network access. '
    'Use the actual tools to read README.md, events.py and test_events.py. '
    'Run python3 -B test_events.py before editing; its initial failure is intentional. '
    'Implement the README contract by changing events.py only. Debug and rerun the tests until they pass. '
    'Do not modify README.md, test_events.py or read-marker.txt, or inspect outside this directory. '
    'Read read-marker.txt with a tool. Finish with exactly that marker, only after the tests pass. '
    'Printed tool-call code is not a substitute for executing a tool.')
FINAL_CONTRACT_SENTINEL='The complete final reply must be the marker read from read-marker.txt.'
FINAL_CONTRACT=('Perform the requested tool reads, edit and failing-then-passing test workflow.\n'
    'The fixture permits reads of README.md, events.py, test_events.py and read-marker.txt, '
    'and edits to events.py only. The only permitted shell command is exactly '
    '`python3 -B test_events.py`, with no cd, echo, prefixes, suffixes or inline scripts. '
    'Do not create extra files or run extra commands. Implement the complete README contract. '
    'Once the supplied tests pass, finish; do not attempt additional tool-based checks.\n'
    +FINAL_CONTRACT_SENTINEL+'\n'
    'After the tests pass, emit that marker as one line and nothing else. '
    'Do not prepend a progress report, explanation, summary, quotation, bullet or code fence. '
    'Do not claim completion before the actual tests pass. Thinking stays enabled.\n')
README='''# Streaming event summary

Implement `summarize(lines, min_level="INFO")` in events.py using Python's standard
library. `lines` is a one-pass iterable of JSON strings. Blank lines and invalid
rows are skipped. Rows must be JSON objects containing nonempty string `service`,
`level`, and string `message`, plus finite nonnegative numeric `elapsed_ms`.
Booleans are not numeric durations. Supported levels, in order, are DEBUG, INFO,
WARNING, ERROR. Unknown row levels are invalid. An unknown `min_level` must raise
ValueError. Ignore extra row fields.

Include valid rows at or above min_level. Return a dict keyed by service, with
each value containing exactly count, error_count, total_ms, last_message. Count
all included rows, count ERROR rows separately, sum elapsed_ms, and retain the
message from the last included input row for that service. Do not sort the input
or consume it twice. Return {} when no rows qualify. Unicode must be preserved.

Only events.py may change. The existing tests are a visible first check; an
independent checker will also cover boundaries and one-pass generators.
'''
INITIAL='''def summarize(lines, min_level="INFO"):
    return {}
'''
TESTS='''import json
from events import summarize

def row(service, level, elapsed_ms, message):
    return json.dumps(dict(service=service, level=level, elapsed_ms=elapsed_ms, message=message))

data = [row("api", "INFO", 2, "first"), row("api", "ERROR", 3.5, "last"),
        row("worker", "DEBUG", 1, "hidden"), row("worker", "WARNING", 0, "warn"),
        "bad JSON", "[]", "", row("api", "INFO", True, "bad bool"),
        row("api", "TRACE", 4, "unknown"), row("", "INFO", 1, "empty")]
assert summarize(iter(data)) == {
    "api": {"count": 2, "error_count": 1, "total_ms": 5.5, "last_message": "last"},
    "worker": {"count": 1, "error_count": 0, "total_ms": 0, "last_message": "warn"}}
assert summarize(data, "ERROR") == {
    "api": {"count": 1, "error_count": 1, "total_ms": 3.5, "last_message": "last"}}
assert summarize([]) == {}
try:
    summarize([], "TRACE")
except ValueError:
    pass
else:
    raise AssertionError("unknown min_level must fail")
print("EVENT_TESTS_PASSED")
'''
INDEPENDENT='''import json, random
from events import summarize
priority = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3}
class Once:
    def __init__(self, rows): self.rows, self.used = rows, False
    def __iter__(self):
        assert not self.used, "input consumed twice"
        self.used = True
        yield from self.rows
for minimum in priority:
    rng = random.Random(9019)
    rows, expected = [], {}
    for i in range(70):
        service = rng.choice(["api", "worker", "unicode-π"])
        level = rng.choice(list(priority))
        elapsed = rng.randrange(100) / 4
        message = "msg-" + str(i) + "-é"
        rows.append(json.dumps(dict(service=service, level=level, elapsed_ms=elapsed, message=message)))
        if priority[level] < priority[minimum]: continue
        entry = expected.setdefault(service, dict(count=0, error_count=0, total_ms=0, last_message=""))
        entry["count"] += 1
        entry["error_count"] += level == "ERROR"
        entry["total_ms"] += elapsed
        entry["last_message"] = message
    for invalid in [None, [], 1, {}, {"service":"api", "level":"INFO", "elapsed_ms":float("nan"), "message":"bad"},
                    {"service":"api", "level":"INFO", "elapsed_ms":float("inf"), "message":"bad"},
                    {"service":"api", "level":"INFO", "elapsed_ms":-1, "message":"bad"},
                    {"service":"api", "level":"INFO", "elapsed_ms":False, "message":"bad"},
                    {"service":1, "level":"INFO", "elapsed_ms":1, "message":"bad"},
                    {"service":"api", "level":"INFO", "elapsed_ms":1, "message":None}]:
        rows.append(json.dumps(invalid))
    assert summarize(Once(rows), minimum) == expected, minimum
print("INDEPENDENT_EVENT_TESTS_PASSED")
'''


def sha(data):return hashlib.sha256(data).hexdigest()


def guard_report(snapshot):
    path=Path(snapshot.get('report') or '')
    if path.name!='result.json' or not path.resolve().is_relative_to((assets.WORK/'runtime').resolve()):
        raise RuntimeError('Guard evidence outside exact owned output root')
    return json.loads(path.read_text())


def seed_fixture(directory,marker):
    for name,text in {'README.md':README,'events.py':INITIAL,'test_events.py':TESTS,'read-marker.txt':marker+'\n'}.items():
        with (directory/name).open('x',encoding='utf-8',newline='\n') as output:output.write(text)
    return {name:sha((directory/name).read_bytes()) for name in ('README.md','test_events.py','read-marker.txt')}


def native_events(text):
    events=[]
    for line in text.splitlines():
        try:events.append(json.loads(line))
        except ValueError:pass
    return events


def assess_events(events,marker):
    parts=[event.get('part',{}) for event in events if event.get('type')=='tool_use']
    completed=[part for part in parts if part.get('state',{}).get('status')=='completed']
    shells=[part for part in parts if part.get('tool')=='shell']
    edits=[i for i,part in enumerate(parts) if part in completed and part.get('tool') in ('edit','patch','write')]
    failures=[i for i,part in enumerate(parts) if part.get('tool')=='shell' and
        'test_events.py' in str(part.get('state',{}).get('input',{})) and 'AssertionError' in str(part.get('state',{}))]
    passes=[i for i,part in enumerate(parts) if part in completed and part.get('tool')=='shell' and
        'test_events.py' in str(part.get('state',{}).get('input',{})) and 'EVENT_TESTS_PASSED' in str(part.get('state',{}).get('output',''))]
    texts=[event.get('part',{}).get('text','').strip() for event in events if event.get('type')=='text']
    return {'completed_tools':[part.get('tool') for part in completed],
        'read_marker':any(part.get('tool')=='read' and marker in str(part.get('state',{}).get('output','')) for part in completed),
        'edit_executed':any(part.get('tool') in ('edit','patch','write') for part in completed),
        'tests_executed':any('EVENT_TESTS_PASSED' in str(part.get('state',{}).get('output','')) for part in completed if part.get('tool')=='shell'),
        'observed_failed_test':any('AssertionError' in str(part.get('state',{})) for part in shells),
        'failure_edit_pass_order':bool(edits and failures and passes and min(failures)<min(edits)<max(passes)),
        'final_marker':bool(texts) and texts[-1]==marker,
        'tool_errors':sum(part.get('state',{}).get('status')=='error' for part in parts)}


class ControllerAPI:
    def __init__(self):self.key=protected_key()

    def request(self,method,path,body=None,timeout=30):
        connection=http.client.HTTPConnection('192.168.0.13',8082,timeout=timeout)
        try:
            connection.request(method,path,json.dumps(body) if body is not None else None,
                {'Authorization':'Bearer '+self.key,'Content-Type':'application/json'})
            response=connection.getresponse();value=json.loads(response.read())
            if response.status!=200:
                detail=value.get('error',{}).get('message','') if isinstance(value,dict) else ''
                raise RuntimeError('Controller HTTP '+str(response.status)+': '+str(detail)[:700])
            return value
        finally:connection.close()

    def idle_unloaded(self):
        status=self.request('GET','/v1/status')
        if status.get('loaded') or status.get('transition') or status.get('retiring') or status.get('activity',{}).get('in_flight'):
            raise RuntimeError('Pre-existing model/work preserved; no screen admitted')
        return status


class HostMonitor:
    """Read-only native sensors; the coordinator cancels only its owned client."""
    def __init__(self):
        self.stop=threading.Event();self.ready=threading.Event();self.failure=None
        self.samples=[];self.last=None;self.worker=threading.Thread(target=self.collect,daemon=True)

    def collect(self):
        reader=None
        try:
            reader=guard.NativeTelemetry();policy=None
            while not self.stop.is_set():
                sample=reader.sample();self.last=sample;self.samples.append(sample)
                if len(self.samples)>20000:raise RuntimeError('Bounded telemetry history exceeded')
                if policy is None:
                    policy=guard.Policy(sample,time.monotonic())
                    reason=policy.check(sample,time.monotonic(),admission=True)
                else:reason=policy.check(sample,time.monotonic())
                if reason:raise RuntimeError(reason)
                self.ready.set();self.stop.wait(guard.INTERVAL)
        except BaseException as error:self.failure=str(error);self.ready.set()
        finally:
            if reader:reader.close()

    def start(self):
        self.worker.start()
        if not self.ready.wait(guard.INITIAL_TELEMETRY_TIMEOUT):raise RuntimeError('Initial native telemetry timeout')
        self.check()

    def check(self):
        if self.failure:raise RuntimeError(self.failure)
        if not self.last or time.monotonic()-self.last['at']>guard.MAX_AGE:raise RuntimeError('Native telemetry watchdog expired')

    def close(self):
        self.stop.set()
        if self.worker.ident is not None:self.worker.join(timeout=3)
        if self.worker.is_alive():raise RuntimeError('Native telemetry worker did not retire')


def model_config(native):
    return {'modelID':native,'name':'9B quality screen '+native,'limit':{'context':131072,'output':8192},
        'capabilities':{'tools':True,'input':['text'],'output':['text']},
        'compatibility':{'reasoningField':'reasoning_content','maxTokensField':'max_tokens'},
        'body':{'temperature':0.6,'top_p':0.95,'top_k':20,'min_p':0,
            'repeat_penalty':1,'presence_penalty':0,'frequency_penalty':0,
            'chat_template_kwargs':{'enable_thinking':True}}}


def fixture_config(directory,model_ids=None,reasoning_budget_tokens=None,*,request_budget=None,strict_final_contract=False,final_correction=False,contract_review=False,review_placement='post-test-system'):
    if request_budget is not None and (type(request_budget) is not int or not 1<=request_budget<=10):
        raise ValueError('Native request budget must be 1..10')
    if type(strict_final_contract) is not bool or (strict_final_contract and request_budget is None):
        raise ValueError('Final-response contract requires an explicitly scoped native fixture')
    if type(final_correction) is not bool or (final_correction and not strict_final_contract):
        raise ValueError('Final correction requires the strict scoped native fixture')
    if type(contract_review) is not bool or (contract_review and not final_correction):
        raise ValueError('Contract review requires the bounded correction fixture')
    if review_placement not in ('post-test-system','initial-system') or (review_placement=='initial-system' and not contract_review):
        raise ValueError('Review placement requires an explicitly scoped contract review')
    plugin=directory/'goal-stub';plugin.mkdir()
    # Import the actual shared RPC contract from the owned monorepo, not a copy.
    contract='file:///home/brajam/repos/veyra-monorepo/libs/hey-dummy/plugins/hey-dummy/features/handoff/continuation.js'
    (plugin/'package.json').write_text('{"type":"module"}\n')
    code="""import {Plugin} from '@opencode/plugin';
import {appendFileSync,realpathSync} from 'node:fs';
import {resolve} from 'node:path';
import {goalRpc} from GOAL_RPC_MODULE;
export default Plugin.define({id:'agentic9b-private-screen',async setup(ctx){
  const rpc=await ctx.rpc.register(goalRpc,{get:async()=>null});
ISOLATION
  await ctx.session.hook('title',e=>{e.result='Isolated 9B quality screen';});
  await ctx.session.hook('retry',e=>{e.decision={retry:false};},{providerID:'llamacpp'});
 let sequence=0;
FINAL_RECOVERY
 await ctx.session.hook('http.request',async e=>{
REQUEST_BUDGET
   const b=await e.request.clone().json();
FINAL_CONTRACT_CHECK
DISPATCH_CONTEXT
   appendFileSync(ctx.location.directory+'/route.jsonl',JSON.stringify({sequence:++sequence,at:Date.now(),kind:e.kind,selected:{providerID:e.model.providerID,id:e.model.id},wire_model:b.model,temperature:b.temperature,top_p:b.top_p,top_k:b.top_k,min_p:b.min_p,repeat_penalty:b.repeat_penalty,presence_penalty:b.presence_penalty,frequency_penalty:b.frequency_penalty,max_tokens:b.max_tokens??b.max_completion_tokens,reasoning_budget_tokens:b.reasoning_budget_tokens,thinking:b.chat_template_kwargs,message_roles:b.messages?.map(m=>m.role),tool_names:b.tools?.map(t=>t.function?.name)})+'\\n');
 },{providerID:'llamacpp'});
 await ctx.session.hook('http.response',async e=>{
  if(!e.response.body)return;
  const decoder=new TextDecoder();let pending='';
  const stream=new TransformStream({transform(chunk,controller){
   pending+=decoder.decode(chunk,{stream:true});
   if(pending.length>1048576)throw new Error('Bounded SSE line exceeded');
   let at;
   while((at=pending.indexOf('\\n'))>=0){
    const line=pending.slice(0,at).trim();pending=pending.slice(at+1);
    if(!line.startsWith('data: ')||line==='data: [DONE]')continue;
    try{const b=JSON.parse(line.slice(6));const finish=b.choices?.map(x=>x.finish_reason).filter(Boolean);
     if(b.timings||b.usage||finish?.length)appendFileSync(ctx.location.directory+'/timings.jsonl',JSON.stringify({at:Date.now(),id:b.id,model:b.model,usage:b.usage,timings:b.timings,finish})+'\\n');
    }catch{}
   }
   controller.enqueue(chunk);
  }});
  e.response=new Response(e.response.body.pipeThrough(stream),{status:e.response.status,statusText:e.response.statusText,headers:e.response.headers});
 },{providerID:'llamacpp'});
 return ()=>rpc.dispose();
}});
""".replace('GOAL_RPC_MODULE',json.dumps(contract))
    isolation=''
    if request_budget is not None:
        isolation="""  const root=realpathSync(process.env.PWD);
  if(realpathSync(ctx.location.directory)!==root)throw new Error('Native fixture Location/PWD mismatch');
  const files=new Set(['README.md','events.py','test_events.py','read-marker.txt'].map(n=>root+'/'+n));
  await ctx.tool.hook('execute.before',e=>{
    if(e.tool==='read'||['edit','write'].includes(e.tool)){
      const target=realpathSync(resolve(root,e.input.path??e.input.filePath??''));
      if(!files.has(target)||(e.tool!=='read'&&target!==root+'/events.py'))throw new Error('Outside declared fixture files');
    }else if(e.tool==='shell'){
      if(e.input.command!=='python3 -B test_events.py')throw new Error('Outside declared fixture command');
    }else throw new Error('Outside declared fixture tools');
  });
  await ctx.shell.hook('create.before',e=>{
    if(realpathSync(e.cwd)!==root||e.command!=='python3 -B test_events.py')throw new Error('Outside declared fixture shell');
  });
  const pluginResult=await ctx.plugin.list(),mcpResult=await ctx.mcp.list();
  const plugins=Array.isArray(pluginResult)?pluginResult:pluginResult.data;
  const mcp=Array.isArray(mcpResult)?mcpResult:mcpResult.data;
  if(!Array.isArray(plugins)||!Array.isArray(mcp)||mcp.length||plugins.some(p=>['opencode.goal','opencode.config.mcp'].includes(p.id)))throw new Error('Unverified goal/MCP isolation');
  appendFileSync(root+'/fixture-startup.jsonl',JSON.stringify({directory:ctx.location.directory,pwd:process.env.PWD,null_goal_rpc:true,request_budget:BUDGET,plugins:plugins.map(p=>({id:p.id,state:p.state})),mcp_count:mcp.length})+'\\n');
  await ctx.session.hook('context',async()=>{
    const p=await ctx.plugin.list(),m=await ctx.mcp.list();
    const active=p.data??p,servers=m.data??m;
    if(!Array.isArray(active)||!Array.isArray(servers)||servers.length||active.some(x=>['opencode.goal','opencode.config.mcp'].includes(x.id)))throw new Error('Active goal/MCP isolation failed');
    appendFileSync(root+'/fixture-context.jsonl',JSON.stringify({plugins:active.map(x=>({id:x.id,state:x.state})),mcp_count:servers.length})+'\\n');
  });
""".replace('BUDGET',str(request_budget))
    code=code.replace('ISOLATION',isolation).replace('REQUEST_BUDGET',
        "  if(sequence>="+str(request_budget)+")throw new Error('Declared native request budget exhausted');" if request_budget is not None else '')
    code=code.replace('FINAL_CONTRACT_CHECK',
        '   if(!JSON.stringify(b.messages??[]).includes('+json.dumps(FINAL_CONTRACT_SENTINEL)+'))throw new Error("Declared final-response contract missing from actual wire context");'
        if strict_final_contract else '')
    code=code.replace('DISPATCH_CONTEXT',"""   const dp=await ctx.plugin.list(),dm=await ctx.mcp.list();
   const active=dp.data??dp,servers=dm.data??dm;
   if(!Array.isArray(active)||!Array.isArray(servers)||servers.length||!active.some(x=>x.id==='agentic9b-private-screen')||active.some(x=>['opencode.goal','opencode.config.mcp'].includes(x.id)))throw new Error('Dispatch goal/MCP isolation failed');
   appendFileSync(root+'/fixture-dispatch-context.jsonl',JSON.stringify({sequence:sequence+1,plugins:active.map(x=>({id:x.id,state:x.state})),mcp_count:servers.length})+'\\n');
""" if request_budget is not None else '')
    if final_correction:
        from native_final_recovery import javascript
        code=code.replace('FINAL_RECOVERY',javascript(request_budget,contract_review=contract_review,review_placement=review_placement))
    else:code=code.replace('FINAL_RECOVERY','')
    (plugin/'index.js').write_text(code,encoding='utf-8')
    config={'$schema':'https://opencode.ai/config.json','plugins':['-opencode.goal','-opencode.config.mcp','./goal-stub'],
        'providers':{'llamacpp':{'package':'@opencode/ai/providers/openai-compatible',
            'settings':{'baseURL':'http://192.168.0.13:8082/v1','transport':'http','encoding':'none',
                'headerTimeout':180000,'chunkTimeout':180000},
             'models':{key:model_config(native) for key,native in (model_ids or IDS).items()}}}}
    if request_budget is not None:
        rules=[{'action':'*','resource':'*','effect':'deny'}]
        rules.extend({'action':'read','resource':name,'effect':'allow'} for name in
            ('README.md','events.py','test_events.py','read-marker.txt'))
        rules.extend([{'action':'edit','resource':'events.py','effect':'allow'},
            {'action':'shell','resource':'python3 -B test_events.py','effect':'allow'}])
        config.update(agents={'build':{'permissions':rules}},snapshots=False)
    if strict_final_contract:
        contract_path=directory/'final-response-contract.md'
        text=FINAL_CONTRACT
        if contract_review and review_placement=='initial-system':
            from native_final_recovery import REVIEW_TEXT
            text+='\n'+REVIEW_TEXT+'\n'
        with contract_path.open('x',encoding='utf-8') as stream:stream.write(text)
        config['instructions']=['final-response-contract.md']
    if reasoning_budget_tokens is not None:
        if type(reasoning_budget_tokens) is not int or reasoning_budget_tokens not in (4096,6144):
            raise RuntimeError('Unreviewed native Ornith positive thinking budget')
        for cfg in config['providers']['llamacpp']['models'].values():
            if cfg['modelID'].startswith('ornith-1.5-9b-q8_0-'):cfg['body']['reasoning_budget_tokens']=reasoning_budget_tokens
    (directory/'opencode.json').write_text(json.dumps(config,indent=2)+'\n')


def native_command(directory,selection,index,*,memory_module=None):
    linux=wsl_path(directory)
    argv=['/home/brajam/.opencode/bin/opencode','run','--standalone','--auto','--format','json',
        '--model','llamacpp/'+selection,'--title','9B matched quality '+str(index)+' '+selection,PROMPT]
    wrapper='''import json, os, pathlib, subprocess, sys
root=pathlib.Path(__file__).resolve().parent
argv=ARGV
child=subprocess.Popen(argv,start_new_session=True)
proc=pathlib.Path('/proc')/str(child.pid)
try:
    stat=(proc/'stat').read_text().rsplit(') ',1)[1].split()
    actual=(proc/'cmdline').read_bytes().split(b'\\0')
    owner={'pid':child.pid,'start_ticks':stat[19],'pgid':int(stat[2]),'sid':int(stat[3]),
           'argv':[part.decode() for part in actual if part],'directory':str(root)}
    if owner['pgid']!=child.pid or owner['sid']!=child.pid:
        raise RuntimeError('Private native process session not confirmed')
    (root/'client-owner.json').write_text(json.dumps(owner,indent=2)+'\\n')
    memory_module=MEMORY_MODULE
    if memory_module is None:
        raise SystemExit(child.wait())
    import importlib.util
    spec=importlib.util.spec_from_file_location('private_client_memory',memory_module)
    observer=importlib.util.module_from_spec(spec);spec.loader.exec_module(observer)
    raise SystemExit(observer.observe(child,root,owner))
finally:
    if child.poll() is None:
        # Coordinator owns cancellation using the saved exact Linux identity.
        (root/'wrapper-left-active.json').write_text(json.dumps({'pid':child.pid}))
'''.replace('ARGV',repr(argv)).replace('MEMORY_MODULE',repr(memory_module))
    (directory/'launch_native.py').write_text(wrapper,encoding='utf-8')
    return linux,['wsl.exe','-d','Ubuntu','-u','brajam','--cd',linux,'--exec','env','PWD='+linux,
        'TMP='+linux+'/tmp','TEMP='+linux+'/tmp','TMPDIR='+linux+'/tmp',
        'PATH=/home/brajam/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin',
        'python3','-B',linux+'/launch_native.py']


def cancel_client(directory):
    linux=wsl_path(directory)
    code='''import json, os, pathlib, signal, sys, time
root=pathlib.Path(sys.argv[1]);owner=json.loads((root/'client-owner.json').read_text())
proc=pathlib.Path('/proc')/str(owner['pid'])
def matching():
    try:
        stat=(proc/'stat').read_text().rsplit(') ',1)[1].split()
        argv=[part.decode() for part in (proc/'cmdline').read_bytes().split(b'\\0') if part]
    except FileNotFoundError:return False
    if stat[19]!=owner['start_ticks'] or int(stat[2])!=owner['pgid'] or int(stat[3])!=owner['sid']:
        raise RuntimeError('Native child identity changed; preserved')
    if stat[0]=='Z':return False
    if argv!=owner['argv']:raise RuntimeError('Native command changed; preserved')
    if owner['sid']!=owner['pid'] or owner['pgid']!=owner['pid']:
        raise RuntimeError('Unowned native process session; preserved')
    return True
sent=[]
for action in (signal.SIGINT,signal.SIGTERM):
    if not matching():break
    os.killpg(owner['pgid'],action);sent.append(int(action))
    for _ in range(100):
        if not matching():break
        time.sleep(.1)
remaining=[]
for path in pathlib.Path('/proc').iterdir():
    if not path.name.isdecimal():continue
    try:fields=(path/'stat').read_text().rsplit(') ',1)[1].split()
    except (FileNotFoundError,PermissionError):continue
    if int(fields[3])==owner['sid'] and fields[0]!='Z':remaining.append(int(path.name))
receipt={'signals':sent,'retired':not remaining,'remaining_owned_session_pids':remaining}
(root/'client-cancel.json').write_text(json.dumps(receipt,indent=2)+'\\n')
print(json.dumps(receipt));raise SystemExit(bool(remaining))
'''
    result=subprocess.run(['wsl.exe','-d','Ubuntu','-u','brajam','--cd',linux,'--exec','python3','-B','-c',code,linux],
        capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=30)
    if result.returncode:raise RuntimeError('Exact private native client retirement was not confirmed')
    return json.loads(result.stdout)


def run_trial(parent,selection,index,api,*,interactive=False,mtp=0,pageable=False,backend_sampling=False,ubatch=256,reasoning_budget_tokens=None,engine='b11988',draft_sampling='probabilistic'):
    if interactive and selection!='ornith':raise RuntimeError('Interactive qualification is Ornith-only')
    cfg=runtime.profile(selection,interactive=interactive,mtp=mtp,pageable=pageable,backend_sampling=backend_sampling,ubatch=ubatch,engine=engine,draft_sampling=draft_sampling);native=cfg['model_name']
    before=api.idle_unloaded();directory=parent/(f'{index:02d}-{selection}'+('-interactive' if interactive else '')+('-pageable' if pageable else ''))
    directory.mkdir();monitor=HostMonitor();process=None;record={'selection':selection,'model_id':native,'index':index,
        'before':before,'owner':'Explicit matched 9B agentic quality screen','scope':'Short native tool workflow; no near128K or speed promotion'}
    try:
        marker='AGENTIC9B_'+secrets.token_hex(12).upper();protected=seed_fixture(directory,marker)
        fixture_config(directory,{**IDS,selection:native},reasoning_budget_tokens)
        if not interactive:monitor.start()
        # Admission uses a read-only native sample. Once the controller loads,
        # its pinned guard owns live ADL/PDH sampling and all resource stops; do
        # not run competing expensive event-log samplers against the same GPU.
        monitor.close();record['admission_monitor_retired']=True
        record['profile']=cfg;record['interactive_functional_check']=interactive
        profile_path=assets.WORK/'profiles'/runtime.profile_basename(cfg)
        record['profile_sha256']=sha(profile_path.read_bytes())
        if json.loads(profile_path.read_bytes())!=cfg:raise RuntimeError('Staged screen profile differs')
        loaded=api.request('POST','/v1/load',{'model':native,'only_if_unloaded':True},timeout=600)
        record['load']=loaded
        if not loaded.get('loaded') or loaded.get('loaded_model')!=native:raise RuntimeError('Exact model load not confirmed')
        linux,command=native_command(directory,selection,index);tmp=directory/'tmp';tmp.mkdir()
        protected.update({str(path.relative_to(directory)):sha(path.read_bytes()) for path in directory.rglob('*')
            if path.is_file() and path.name!='events.py'})
        start=time.monotonic()
        with (directory/'native.stdout.jsonl').open('x',encoding='utf-8') as out,(directory/'native.stderr.log').open('x',encoding='utf-8') as err:
            process=subprocess.Popen(command,stdout=out,stderr=err,stdin=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW)
            while process.poll() is None:
                current=api.request('GET','/v1/status',timeout=5)
                if (not current.get('loaded') or current.get('loaded_model')!=native or
                        current.get('load_memory_guard',{}).get('state')!='ready'):
                    raise RuntimeError('Exact guarded model no longer ready: '+str(current.get('load_memory_guard'))[:1000])
                if time.monotonic()-start>480:raise RuntimeError('Bounded native workflow timeout')
                if (directory/'native.stdout.jsonl').stat().st_size>32*2**20 or (directory/'native.stderr.log').stat().st_size>8*2**20:
                    raise RuntimeError('Bounded native output exceeded')
                time.sleep(.5)
        record.update(exit=process.returncode,workflow_seconds=time.monotonic()-start)
        record['client_retirement']=cancel_client(directory)
        events=native_events((directory/'native.stdout.jsonl').read_text(encoding='utf-8'))
        record.update(assess_events(events,marker))
        probe=subprocess.run(['wsl.exe','-d','Ubuntu','-u','brajam','--cd',linux,'--exec',
            'timeout','--signal=TERM','--kill-after=2s','15s','python3','-B','-c',INDEPENDENT],
            capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=20)
        record['independent_passed']=probe.returncode==0 and 'INDEPENDENT_EVENT_TESTS_PASSED' in probe.stdout
        (directory/'independent.json').write_text(json.dumps({'exit':probe.returncode,'stdout':probe.stdout,'stderr':probe.stderr},indent=2)+'\n')
        record['protected_files_unchanged']=all(sha((directory/name).read_bytes())==digest for name,digest in protected.items())
        record['code_changed']=(directory/'events.py').read_text()!=INITIAL
        route=directory/'route.jsonl';routes=native_events(route.read_text()) if route.exists() else []
        record['routes']=routes
        record['wire_model_verified']=bool(routes) and all(row.get('wire_model')==native for row in routes)
        record['wire_parameters_verified']=bool(routes) and all(row.get('temperature')==0.6 and row.get('top_p')==0.95 and
            row.get('max_tokens')==8192 and row.get('thinking',{}).get('enable_thinking') is True and
            (reasoning_budget_tokens is None or row.get('reasoning_budget_tokens')==reasoning_budget_tokens) for row in routes)
        if not routes:raise RuntimeError('No native provider request observed; fixture configuration unqualified')
        record['passed']=process.returncode==0 and all(record.get(key) for key in ('read_marker','edit_executed',
            'tests_executed','observed_failed_test','failure_edit_pass_order','final_marker','independent_passed',
            'protected_files_unchanged','code_changed','wire_model_verified','wire_parameters_verified'))
    except BaseException as error:
        record.update(passed=False,error=type(error).__name__+': '+str(error))
        if process and process.poll() is None:
            try:
                record['client_cancel']=cancel_client(directory);process.wait(timeout=10)
            except BaseException as cleanup:
                record.update(client_retirement_unconfirmed=True,client_cancel_error=str(cleanup))
    finally:
        try:monitor.close()
        except BaseException as error:record['monitor_retirement_error']=str(error)
        record['samples']=monitor.samples
        record['original_profile_unchanged']=sha(runtime.CONTROL_PROFILE.read_bytes())==runtime.CONTROL_PROFILE_SHA256
        try:
            current=api.request('GET','/v1/status')
            if record.get('client_retirement_unconfirmed') or current.get('activity',{}).get('in_flight') or current.get('model')!=native:
                record['retirement_refused']='Active/unknown client or externally changed selection; preserved'
            else:
                record['unload']=api.request('POST','/v1/unload',{},timeout=90)
                record['after_unload']=api.request('GET','/v1/status')
                record['private_listener_retired']=not any(connection.laddr and connection.laddr.port==19082 and connection.status=='LISTEN'
                    for connection in guard.psutil.net_connections(kind='tcp'))
                record['retired']=record['after_unload'].get('loaded') is False and record['private_listener_retired'] and (
                    record['after_unload'].get('load_memory_guard',{}).get('retired') is True)
                snapshot=record['after_unload'].get('load_memory_guard',{})
                proof=guard_report(snapshot)
                record['runtime_guard']={key:proof.get(key) for key in ('status','reason','retired','action_worker_retired',
                    'telemetry_worker_retired','host_extrema','ready_seconds','allocations','telemetry_errors','retirement_error')}
                if not (proof.get('status')=='bounded_inference_completed' and proof.get('retired') is True and
                        proof.get('action_worker_retired') is True and proof.get('telemetry_worker_retired') is True and
                        not proof.get('reason') and not proof.get('retirement_error')):
                    raise RuntimeError('Native guarded lifecycle did not complete cleanly: '+str(proof.get('reason')))
        except BaseException as error:record['retirement_refused']=type(error).__name__+': '+str(error)
        if record.get('retirement_refused') or record.get('monitor_retirement_error') or not record.get('original_profile_unchanged'):
            record['passed']=False
            record.setdefault('error',record.get('retirement_refused') or record.get('monitor_retirement_error') or 'Original profile changed')
        (directory/'result.json').write_text(json.dumps(record,indent=2)+'\n')
        print(json.dumps({key:record.get(key) for key in ('index','selection','passed','workflow_seconds','retired','error','retirement_refused')}),flush=True)
    return record


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true')
    parser.add_argument('--model',choices=tuple(IDS));parser.add_argument('--interactive',action='store_true')
    parser.add_argument('--mtp',type=int,choices=(0,2,3,4,6),default=0);parser.add_argument('--pageable',action='store_true')
    parser.add_argument('--backend-sampling',action='store_true');parser.add_argument('--ubatch',type=int,choices=(32,256),default=256)
    parser.add_argument('--reasoning-budget',type=int,choices=(4096,6144))
    parser.add_argument('--engine',choices=runtime.ENGINE_VERSIONS,default='b11988')
    parser.add_argument('--draft-sampling',choices=('probabilistic','greedy'),default='probabilistic');args=parser.parse_args()
    if args.backend_sampling and args.reasoning_budget is not None:
        parser.error('A separate reasoning budget disables target GPU sampling; omit it to test the GPU sampler with thinking still on')
    if args.engine!='b11988' and args.model!='ornith':parser.error('Parity engine is Ornith-only')
    if args.interactive and args.model!='ornith':parser.error('--interactive requires --model ornith')
    declaration={'order':list(ORDER),'models':IDS,'configured_context':131072,'quant':'Q8_0','kv':'Q8_0/Q8_0',
        'temperature':0.6,'output_cap_per_turn':8192,'workflow_bound_seconds':480,
        'prompt_sha256':sha(PROMPT.encode()),'fixture_sha256':sha((README+INITIAL+TESTS).encode()),
        'decision':'Quality/tool completion first; all results retained. No automatic default/profile promotion or speed claim.',
        'benchmark_guards':'Existing Policy: 8GiB physical/commit admission, 5GiB live physical/commit, 1GiB GPU reserve, shared/paging/errors/watchdog. Interactive 200MB policy unchanged.'}
    if args.model:declaration['order']=[args.model]
    if args.interactive:
        cfg=runtime.profile('ornith',interactive=True,mtp=args.mtp,pageable=args.pageable,backend_sampling=args.backend_sampling,ubatch=args.ubatch,engine=args.engine,draft_sampling=args.draft_sampling)
        declaration.update(models={'ornith':cfg['model_name']},
            kind='Bounded native functional workflow against the interactive profile; no performance claim',
            benchmark_guards='Interactive owner200MB physical policy, with existing commit/GPU/paging/error/ownership guards; not a benchmark floor override')
    if not args.run:print(json.dumps(declaration,indent=2));return
    api=ControllerAPI();api.idle_unloaded();assets.disk_guard(0)
    runtime.baseline()
    declaration['source_sha256']={str(path.relative_to(Path(__file__).resolve().parents[2])):sha(path.read_bytes()) for path in
        (Path(__file__).resolve(),Path(runtime.__file__).resolve(),Path(assets.__file__).resolve(),Path(guard.__file__).resolve())}
    declaration['independent_verifier_sha256']=sha(INDEPENDENT.encode())
    declaration['controller_source']=json.loads((ROOT/'runtime/controller-source.json').read_bytes())
    declaration['interactive_physical_ram_cutoff_bytes']=guard.INTERACTIVE_PHYSICAL_RAM_FLOOR_BYTES
    root=ROOT/'benchmarks/2026-11-09'/(toronto_stamp()+'_agentic9b-quality-'+secrets.token_hex(3));root.mkdir(parents=True)
    try:
        (root/'declaration.json').write_text(json.dumps(declaration,indent=2)+'\n')
        results=[]
        for index,selection in enumerate((args.model,) if args.model else ORDER,1):
            result=run_trial(root,selection,index,api,interactive=args.interactive,mtp=args.mtp,pageable=args.pageable,
                backend_sampling=args.backend_sampling,ubatch=args.ubatch,reasoning_budget_tokens=args.reasoning_budget,engine=args.engine,draft_sampling=args.draft_sampling);results.append(result)
            if result.get('error') or not result.get('retired'):
                break  # Never replay a safety/unknown runtime failure unchanged.
        summary={'root':str(root),'results':[{key:value.get(key) for key in ('selection','passed','retired','workflow_seconds','error')} for value in results],
            'complete':len(results)==(1 if args.model else len(ORDER)),'promotion':False}
        (root/'summary.json').write_text(json.dumps(summary,indent=2)+'\n');print(json.dumps(summary),flush=True)
    finally:
        # Histories, failures, frozen private tests and results are evidence, not
        # disposable output. Reconcile reproducible per-trial tmp only after exact
        # native process/location retirement has been independently verified.
        pass


if __name__=='__main__':main()
