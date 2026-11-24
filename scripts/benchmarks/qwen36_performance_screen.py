"""Bounded guarded Q4_K_M/131072 screens; no shared-controller configuration edits."""
import argparse,ast,datetime,hashlib,http.client,json,os,pathlib,re,subprocess,sys,time
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'runtime'))
import qwen36_allocation_guard as guard

EXPLICIT_CONTRACT='\nFor subtract_intervals(base, cuts), BOTH base AND cuts are lists of (start, end) pairs. The base argument is NOT a single interval pair. Return a list of pairs.'
NEAR_EXPLICIT_SHA256='11bda0fcd51238dd2702d12e09892b84e23f79705825e8c9c8b9033128d5cce2'


def validate_code(answer,experiment):
    code=re.sub(r'^```(?:python)?\s*|\s*```$', '',answer.strip())
    tree=ast.parse(code)
    imports=[n for n in tree.body if isinstance(n,(ast.Import,ast.ImportFrom))]
    for n in imports:
        allowed=(isinstance(n,ast.Import) and all(a.name=='typing' for a in n.names) or
                 isinstance(n,ast.ImportFrom) and n.module=='typing' and n.level==0 and all(a.name!='*' for a in n.names))
        if not allowed:raise ValueError('Generated import exceeds verifier scope')
    # Keep original emitted code. Validate all remaining nodes with the existing
    # restrictions; only harmless typing annotations are newly supported.
    tree.body=[n for n in tree.body if n not in imports]
    experiment.validate(ast.unparse(tree))
    return code


def replace(args,key,value):
    assert args.count(key)==1
    args[args.index(key)+1]=str(value)


def build_case(case,depth,repack=False,threads=12,ubatch=256,expert_cache=0,affinity='none',draft_threads=None,pmin=0.,draft_kv='f16',draft_sampling='greedy',cold_state=False,prompt_cache=None,checkpoints=None,draft_output_cpu=False,weights='hauhaucs'):
    plan=guard.load_plan(weights);args=plan['argv']
    args+=['--load-mode','none','--no-host','--log-verbosity','4']
    if repack:args.remove('--no-repack')
    replace(args,'--threads',threads);replace(args,'--threads-batch',threads)
    replace(args,'--ubatch-size',ubatch)
    if expert_cache:args+=['--moe-cache-mib',str(expert_cache)]
    if cold_state:args+=['--cache-ram','0','--ctx-checkpoints','0']
    if cold_state and (prompt_cache is not None or checkpoints is not None):raise RuntimeError('Conflicting cache controls')
    if prompt_cache is not None:args+=['--cache-ram',str(prompt_cache)]
    if checkpoints is not None:args+=['--ctx-checkpoints',str(checkpoints)]
    if affinity!='none':
        if affinity=='balanced8':
            if threads!=8:raise RuntimeError('Balanced mask covers eight observed physical cores')
            mask='0x55055'
        else:
            if threads!=6:raise RuntimeError('Observed CCD mask covers six physical cores only')
            mask='0x555' if affinity=='ccd0' else '0x555000'
        args+=['--cpu-mask',mask,'--cpu-strict','1']
    plan['cpu_repack']=repack;plan['threads']=threads
    plan['ubatch']=ubatch;plan['expert_cache_mib']=expert_cache
    plan['cpu_affinity']=affinity
    plan['load_mode_requested']='none (no mmap, no mlock)'
    plan['allocation_variable']='non-mmap path plus ordinary CPU buffers instead of GPU-pinned host buffers'
    if case!='layer32':
        layers=int(case.removeprefix('cpu-moe'))
        replace(args,'--n-gpu-layers',99)
        args+=['--n-cpu-moe',str(layers)]
        plan['allocation_variable']=f'all attention/dense layers GPU; first {layers} MoE expert layers CPU'
    if depth:
        replace(args,'--spec-type','draft-mtp')
        if weights=='hauhaucs':
            args+=['--spec-draft-model',guard.HEAD]
            plan['mtp_requirement']='External verified official NextN head requested; actual activation/acceptance must be observed'
        args+=['--spec-draft-n-max',str(depth),'--spec-draft-n-min','0','--spec-draft-p-min','0','--spec-draft-ngl','99','--spec-draft-device','Vulkan0']
        if draft_threads:
            args+=['--spec-draft-threads',str(draft_threads),'--spec-draft-threads-batch',str(draft_threads)]
        replace(args,'--spec-draft-p-min',pmin)
        if draft_kv!='f16':args+=['--spec-draft-type-k',draft_kv,'--spec-draft-type-v',draft_kv]
        args+=['--spec-draft-sampling',draft_sampling]
        if draft_output_cpu:args+=['--spec-draft-override-tensor',r'^output\.weight$=CPU']
    elif draft_output_cpu:raise RuntimeError('Draft output placement requires MTP')
    plan['draft_p_min']=pmin;plan['draft_kv']=draft_kv
    plan['draft_sampling']=draft_sampling;plan['server_prompt_cache_disabled']=cold_state
    plan['prompt_cache_mib']=0 if cold_state else prompt_cache
    plan['context_checkpoints']=0 if cold_state else checkpoints
    plan['draft_threads']=draft_threads
    plan['draft_output_cpu']=draft_output_cpu
    plan['draft_max']=depth;plan['target_gpu_layers']=32 if case=='layer32' else 99
    plan['weights']=weights
    plan['model_quantization']='Q4_K_M';plan['context_capacity']=131072
    return plan


def with_ornith_reasoning_budget(body,model,mode,budget):
    if budget is None:return body
    if (budget not in (4096,6144) or type(budget) is not int or not model.startswith('ornith-1.5-9b-q8_0-') or
            mode!='coding-thinking' or body.get('max_tokens')!=8192 or
            body.get('chat_template_kwargs',{}).get('enable_thinking') is not True):
        raise RuntimeError('Reasoning-budget screen is restricted to explicit Ornith coding/thinking at4096/6144 of8192 tokens')
    return {**body,'reasoning_budget_tokens':budget}


def perform(output,model,repeats,occupied,task='json',mode='greedy',host='127.0.0.1',port=None,headers=None,erase_between=False,target_temperature=None,code_verifier=None,prompt_candidate=None,expected_request=None,ornith_reasoning_budget=None):
    port=guard.PORT if port is None else port
    if expected_request is not None and prompt_candidate is None:
        raise RuntimeError('Predeclared request requires the scoped contract prompt candidate')
    if prompt_candidate is not None:
        from cybertiel_contract_candidate import CANDIDATE_ID, candidate_prompt
        from cybertiel_domain_candidate import CANDIDATE_ID as DOMAIN_ID, candidate_prompt as domain_prompt
        from cybertiel_model import NATIVE
        if (prompt_candidate not in (CANDIDATE_ID, DOMAIN_ID) or model!=NATIVE or repeats!=1 or occupied!=8192
                or task!='code-explicit' or mode!='coding-thinking' or host!='127.0.0.1'
                or port!=guard.PORT or erase_between or target_temperature is not None):
            raise RuntimeError('Contract prompt candidate is restricted to its single scoped CyberTiel screen')
        if prompt_candidate == DOMAIN_ID and expected_request is None:
            raise RuntimeError('Domain v2 requires its exact predeclared request')
    request_headers={'Content-Type':'application/json',**(headers or {})}
    if erase_between and (not model.startswith('qwopus3.8-27b-') or host!='127.0.0.1' or port!=guard.PORT):
        raise RuntimeError('Cache-erase diagnostic is restricted to the owned private Qwopus benchmark')
    rows=[]
    coding=task in ('code','code-explicit')
    instruction='Return only a JSON object with key numbers containing the integers 0 through 31 in order, and key check with value "AMBER73". No prose.'
    if coding:
        os.environ['STRATA_BENCHMARK_DIR']=str(output)
        import experiment
        instruction=experiment.SHORT_PROMPT
        if task=='code-explicit':instruction+=EXPLICIT_CONTRACT
    if occupied:
        if coding:
            from compare_models import registry_prompt
            fixture=json.loads((guard.ROOT.parents[1]/'fixtures/intervals-v1.json').read_text())
            n=fixture['registry_records'] if occupied==128000 else occupied//44
        else:
            filler='Reference record: amber cobalt river stone sample 4827.\n'
            n=occupied//12
        for _ in range(4):
            prompt=registry_prompt(n,fixture['expected_keys'],instruction) if coding else filler*n+'\n'+instruction
            if prompt_candidate is not None:
                prompt=candidate_prompt(prompt)  # Hash-gated exact186-record control + frozen suffix.
                if prompt_candidate == DOMAIN_ID:prompt=domain_prompt(prompt)
            c=http.client.HTTPConnection(host,port,timeout=5)
            try:
                c.request('POST','/tokenize',json.dumps({'content':prompt}),request_headers)
                r=c.getresponse();assert r.status==200
                count=len(json.loads(r.read())['tokens'])
            finally:c.close()
            if prompt_candidate is not None:break  # Count new input; never resize away the added contract.
            if occupied==128000 and coding:
                expected=fixture['promptSHA256'] if task=='code' else NEAR_EXPLICIT_SHA256
                if hashlib.sha256(prompt.encode()).hexdigest()!=expected:raise RuntimeError('Frozen near-128K prompt changed')
                break
            if abs(count-occupied)<128:break
            n=max(1,round(n*occupied/count))
        if count+64+2048>131072:raise RuntimeError('Prompt plus output reserve exceeds retained context')
    else:prompt=instruction
    qwopus_thinking=mode in ('qwopus-thinking','qwopus-medium','qwopus-low')
    bonsai_thinking=mode=='bonsai-medium'
    max_tokens=16384 if coding and (qwopus_thinking or bonsai_thinking) else 8192 if coding and mode=='coding-thinking' else 2048 if coding else 256
    if occupied:max_tokens=min(max_tokens,131072-count-64)
    for i in range(repeats):
        erased=None
        if erase_between and i:
            c=http.client.HTTPConnection(host,port,timeout=10)
            try:
                c.request('GET','/v1/models',headers=request_headers)
                r=c.getresponse();identity=json.loads(r.read())
                if r.status!=200 or [x['id'] for x in identity['data']]!=[model]:
                    raise RuntimeError('Owned model identity differs before cache erase')
                start_erase=time.monotonic()
                c.request('POST','/slots/0?action=erase','{}',request_headers)
                r=c.getresponse();erased=json.loads(r.read())
                (output/('cache-erase-'+str(i)+'.json')).write_text(json.dumps({'status':r.status,'response':erased},indent=2)+'\n')
                if r.status!=200 or erased.get('id_slot')!=0 or not isinstance(erased.get('n_erased'),int):
                    raise RuntimeError('Native cache erase was not confirmed: HTTP '+str(r.status)+' '+str(erased)[:400])
                erased['seconds']=time.monotonic()-start_erase
            finally:c.close()
        body={'model':model,'messages':[{'role':'user','content':prompt}],
              'temperature':0,'top_k':1,'top_p':1,'min_p':0,'seed':42,
              'repeat_penalty':1,'presence_penalty':0,'frequency_penalty':0,
              'max_tokens':max_tokens,'stream':True,'stream_options':{'include_usage':True},
              'timings_per_token':True,'chat_template_kwargs':{'enable_thinking':False},
              'response_format':{'type':'json_object'},'cache_prompt':False}
        if coding:body.pop('response_format')
        if mode=='coding-thinking':
            body.update(temperature=.6,top_k=20,top_p=.95)
            body['chat_template_kwargs']['enable_thinking']=True
        if qwopus_thinking:
            body.update(temperature=1.,top_k=20,top_p=.95)
            effort={'qwopus-thinking':'xhigh','qwopus-medium':'medium','qwopus-low':'low'}[mode]
            body['chat_template_kwargs']={'enable_thinking':True,'reasoning_effort':effort}
            if target_temperature is not None:
                if target_temperature not in (0.,.6,1.):raise RuntimeError('Unreviewed Qwopus target temperature')
                body['temperature']=target_temperature
        if bonsai_thinking:
            body.update(temperature=1.,top_k=20,top_p=.95,min_p=.05)
            body['chat_template_kwargs']={'enable_thinking':True,'reasoning_effort':'medium'}
        body=with_ornith_reasoning_budget(body,model,mode,ornith_reasoning_budget)
        if ornith_reasoning_budget is not None:
            (output/('request-'+str(i+1)+'.json')).write_text(json.dumps(body,indent=2)+'\n',encoding='utf-8')
        if prompt_candidate is not None:
            if expected_request is not None and body!=expected_request:
                raise RuntimeError('Outgoing request differs from matched predeclaration; generation refused')
            (output/('request-'+str(i+1)+'.json')).write_text(json.dumps(body,indent=2)+'\n',encoding='utf-8')
        c=http.client.HTTPConnection(host,port,timeout=3600 if qwopus_thinking or bonsai_thinking or model.startswith('qwopus') else max(180,occupied/150+60) if occupied else 60)
        start=time.monotonic();first=None;text=[];reasoning=[];usage={};timings={};finish=None;request_id=None
        try:
            c.request('POST','/v1/chat/completions',json.dumps(body),request_headers)
            r=c.getresponse()
            header_seconds=time.monotonic()-start;last_chunk=time.monotonic();max_silence=0.;pings=0
            if r.status!=200:raise RuntimeError('Generation HTTP'+str(r.status)+': '+r.read(2048).decode())
            for line in r:
                now=time.monotonic();max_silence=max(max_silence,now-last_chunk);last_chunk=now
                if line.startswith(b':'):pings+=1
                if not line.startswith(b'data: ') or line.strip()==b'data: [DONE]':continue
                chunk=json.loads(line[6:]);usage=chunk.get('usage') or usage;timings=chunk.get('timings') or timings
                if chunk.get('id'):
                    if request_id and chunk['id']!=request_id:raise RuntimeError('Stream request identity changed')
                    request_id=chunk['id']
                for choice in chunk.get('choices',[]):
                    delta=choice.get('delta',{});content=delta.get('content') or ''
                    thought=delta.get('reasoning_content') or ''
                    if thought:
                        if first is None:first=time.monotonic()-start
                        reasoning.append(thought)
                    if content:
                        if first is None:first=time.monotonic()-start
                        text.append(content)
                    finish=choice.get('finish_reason') or finish
            answer=''.join(text)
            row={'repeat':i+1,'task':task,'mode':mode,'request_id':request_id,'wall_seconds':time.monotonic()-start,'ttft_seconds':first,
                 'header_seconds':header_seconds,'sse_comments':pings,'max_stream_silence_seconds':max_silence,
                 'max_tokens_requested':max_tokens,
                 'sampling':{k:body[k] for k in ('temperature','top_k','top_p','min_p','repeat_penalty','presence_penalty','frequency_penalty','chat_template_kwargs')},
                 'occupied_prompt_depth_requested':occupied,'usage':usage,'timings':timings,'finish':finish,
                  'text':answer,'prompt_sha256':hashlib.sha256(prompt.encode()).hexdigest()}
            if prompt_candidate is not None:
                row.update(prompt_candidate=prompt_candidate,registry_records=n,tokenized_prompt_tokens=count)
            if erased is not None:row['cache_erase']=erased
            if reasoning:row.update(reasoning_text=''.join(reasoning),engine_rate_includes_reasoning=True)
            if ornith_reasoning_budget is not None:row['sampling']['reasoning_budget_tokens']=ornith_reasoning_budget
            rows.append(row);(output/'measurements.json').write_text(json.dumps(rows,indent=2))
            if finish!='stop':raise RuntimeError('Truncated/non-natural completion; no further repeat')
            if task=='json':
                row['correct']=json.loads(answer)=={'numbers':list(range(32)),'check':'AMBER73'}
            else:
                code=validate_code(answer,experiment);path=output/('answer-'+str(i+1)+'.py');path.write_text(code)
                checked = (code_verifier(path) if code_verifier else
                           subprocess.run([sys.executable,'-B',str(pathlib.Path(__file__).parent/'verifiers/verify_intervals_v2.py'),str(path)],capture_output=True,text=True,timeout=5,creationflags=0x08000000))
                row['oracle']={'exit':checked.returncode,'stdout':checked.stdout,'stderr':checked.stderr}
                row['correct']=checked.returncode==0
                if occupied:
                    sys.path.insert(0,str(pathlib.Path(__file__).parent/'verifiers'))
                    from check_context_keys import extract_keys
                    row['ordered_retrieval_correct']=extract_keys(code)==tuple(fixture['expected_keys'])
                    row['correct']=row['correct'] and row['ordered_retrieval_correct']
            (output/'measurements.json').write_text(json.dumps(rows,indent=2))
            print(json.dumps({k:v for k,v in row.items() if k not in ('text','reasoning_text')}),flush=True)
            if not row['correct']:raise RuntimeError('Independent output assertion failed; no further repeat')
        finally:c.close()
    return rows


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--case',choices=['layer32','cpu-moe8','cpu-moe10','cpu-moe11','cpu-moe12','cpu-moe13','cpu-moe14','cpu-moe16','cpu-moe20','cpu-moe24','cpu-moe28'],default='layer32')
    p.add_argument('--weights',choices=['hauhaucs','unsloth'],default='hauhaucs')
    p.add_argument('--mtp',type=int,choices=[0,1,2,3,4,6],default=0)
    p.add_argument('--repeats',type=int,choices=[1,2,3],default=3)
    p.add_argument('--depth',type=int,choices=[0,8192,32768,120000,128000],default=0)
    p.add_argument('--repack',action='store_true')
    p.add_argument('--threads',type=int,choices=[6,8,12],default=12)
    p.add_argument('--ubatch',type=int,choices=[64,128,256],default=256)
    p.add_argument('--expert-cache',type=int,choices=[0,512,1024,4096],default=0)
    p.add_argument('--task',choices=['json','code','code-explicit'],default='json')
    p.add_argument('--mode',choices=['greedy','coding-thinking'],default='greedy')
    p.add_argument('--affinity',choices=['none','ccd0','ccd1','balanced8'],default='none')
    p.add_argument('--no-op-offload',action='store_true',help='Keep operations on host tensors on CPU; weights/KV precision unchanged')
    p.add_argument('--partial-layer12-down-gpu',action='store_true',help='CPU expert layers0..11 plus gate/up of12; down of12 stays GPU, without dropping experts')
    p.add_argument('--cpu-gate-up-layers',type=int,choices=[19,20,21,22],help='Place only gate/up expert weights of first N layers on CPU; all down projections stay GPU')
    p.add_argument('--cpu-expert-tail-swap',action='store_true',help='Keep twelve CPU expert layers but exchange9..11 for34,38,39, whose Q6 down weights consume more VRAM; no expert/precision reduction')
    p.add_argument('--draft-threads',type=int,choices=[1,6,12])
    p.add_argument('--pmin',type=float,choices=[0.,.5,.75],default=0.)
    p.add_argument('--draft-kv',choices=['f16','q8_0'],default='f16')
    p.add_argument('--draft-sampling',choices=['greedy','probabilistic'],default='greedy')
    p.add_argument('--draft-output-cpu',action='store_true')
    p.add_argument('--draft-ubatch',type=int,choices=[1,32,64,128],help='Draft compute microbatch only; full target/head context and KV precision retained')
    p.add_argument('--cold-state',action='store_true')
    p.add_argument('--prompt-cache',type=int,choices=[0,512,8192])
    p.add_argument('--checkpoints',type=int,choices=[0,4,8,32])
    a=p.parse_args();plan=build_case(a.case,a.mtp,a.repack,a.threads,a.ubatch,a.expert_cache,a.affinity,a.draft_threads,a.pmin,a.draft_kv,a.draft_sampling,a.cold_state,a.prompt_cache,a.checkpoints,a.draft_output_cpu,a.weights)
    if a.no_op_offload:plan['argv'].append('--no-op-offload')
    plan['op_offload']=not a.no_op_offload
    if a.partial_layer12_down_gpu:
        if a.case!='cpu-moe13':raise RuntimeError('Partial placement requires its declared CPU13 control')
        args=plan['argv'];i=args.index('--n-cpu-moe');del args[i:i+2]
        first=r'^blk\.(0|1|2|3|4|5|6|7|8|9|10|11)\.ffn_(gate|up|down)_exps\.weight$=CPU'
        last=r'^blk\.12\.ffn_(gate|up)_exps\.weight$=CPU'
        args+=['--override-tensor',first+','+last]
        plan['allocation_variable']='Expert layers0..11 entirely CPU; layer12 gate/up CPU and down GPU; all experts retained'
    plan['partial_layer12_down_gpu']=a.partial_layer12_down_gpu
    if a.cpu_gate_up_layers:
        if a.case!='cpu-moe13' or a.partial_layer12_down_gpu:raise RuntimeError('Gate/up placement requires its declared CPU13 control without another override')
        args=plan['argv'];i=args.index('--n-cpu-moe');del args[i:i+2]
        ids='|'.join(str(i) for i in range(a.cpu_gate_up_layers))
        args+=['--override-tensor',r'^blk\.('+ids+r')\.ffn_(gate|up)_exps\.weight$=CPU']
        plan['allocation_variable']=f'Gate/up expert weights of layers0..{a.cpu_gate_up_layers-1} CPU; all down projections GPU; all experts retained'
    plan['cpu_gate_up_layers']=a.cpu_gate_up_layers
    if a.cpu_expert_tail_swap:
        if a.case!='cpu-moe12' or a.partial_layer12_down_gpu or a.cpu_gate_up_layers:raise RuntimeError('Tail placement requires the declared CPU12 control only')
        args=plan['argv'];i=args.index('--n-cpu-moe');del args[i:i+2]
        ids='|'.join(str(i) for i in [*range(9),34,38,39])
        args+=['--override-tensor',r'^blk\.('+ids+r')\.ffn_(gate|up|down)_exps\.weight$=CPU']
        plan['allocation_variable']='Twelve CPU expert layers0..8,34,38,39; all remaining expert weights GPU; every expert and original quant retained'
    plan['cpu_expert_tail_swap']=a.cpu_expert_tail_swap
    if a.draft_ubatch:
        if not a.mtp:raise RuntimeError('Draft microbatch requires MTP')
        plan['argv']+=['--spec-draft-n-ubatch',str(a.draft_ubatch)]
    plan['draft_ubatch']=a.draft_ubatch
    plan['screen_request']={'repeats':a.repeats,'task':a.task,'mode':a.mode,'occupied_depth_requested':a.depth,'seed':42}
    plan['runner_invocation']=[sys.executable,*sys.argv]
    plan['source_sha256']={str(p):hashlib.sha256(p.read_bytes()).hexdigest() for p in
        (pathlib.Path(__file__),pathlib.Path(guard.__file__),pathlib.Path(__file__).parent/'verifiers/verify_intervals_v2.py')}
    plan['backend_environment']={k:v for k,v in os.environ.items() if k.startswith(('GGML_VK_','GGML_VULKAN_'))}
    guard.preflight(plan)
    # No fallback outside the already declared task root, no overwritten attempt.
    stamp=datetime.datetime.now().astimezone().strftime('%Y-%m-%d_%H%M%S')
    out=guard.ROOT/(stamp+'_qwen36-m'+a.case.removeprefix('cpu-moe')+'-mtp'+str(a.mtp)+'-d'+str(a.depth)+'-rp'+str(int(a.repack))+'-t'+str(a.threads)+'-ub'+str(a.ubatch)+'-ec'+str(a.expert_cache)+'-'+a.task+'-'+a.mode+'-'+a.affinity+'-td'+str(a.draft_threads or 0)+'-pm'+str(a.pmin)+'-dkv'+a.draft_kv)
    if a.draft_sampling!='greedy':out=out.with_name(out.name+'-prob')
    if a.cold_state:out=out.with_name(out.name+'-cold')
    if a.prompt_cache is not None:out=out.with_name(out.name+'-cr'+str(a.prompt_cache))
    if a.checkpoints is not None:out=out.with_name(out.name+'-cp'+str(a.checkpoints))
    if a.draft_output_cpu:out=out.with_name(out.name+'-doutcpu')
    if a.weights!='hauhaucs':out=out.with_name(out.name+'-'+a.weights)
    if a.no_op_offload:out=out.with_name(out.name+'-opoff')
    if a.partial_layer12_down_gpu:out=out.with_name(out.name+'-partial12downGPU')
    if a.cpu_gate_up_layers:out=out.with_name(out.name+'-cpuGU'+str(a.cpu_gate_up_layers))
    if a.cpu_expert_tail_swap:out=out.with_name(out.name+'-cpuTail12')
    if a.draft_ubatch:out=out.with_name(out.name+'-dub'+str(a.draft_ubatch))
    out.mkdir(exist_ok=False)
    for source,sha in plan['source_sha256'].items():
        raw=pathlib.Path(source).read_bytes()
        if hashlib.sha256(raw).hexdigest()!=sha:raise RuntimeError('Source changed while preparing run')
        snapshot=guard.ROOT/('source-'+sha+'.py')
        if snapshot.exists():
            if snapshot.read_bytes()!=raw:raise RuntimeError('Source evidence differs; preserved')
        else:
            with snapshot.open('xb') as f:f.write(raw)
    (out/'plan.json').write_text(json.dumps(plan,indent=2))
    callback=lambda:perform(out,guard.ALIAS,a.repeats,a.depth,a.task,a.mode)
    limit=max(900 if a.mode=='coding-thinking' else 300 if a.task!='json' else 180 if a.depth else 90,a.repeats*(a.depth/150+60))
    report=guard.run_guard(plan,out,ready_action=callback,action_timeout=limit)
    samples=report['samples'];rows=report.get('action',{}).get('result',[])
    print(json.dumps({'output':str(out),'status':report['status'],'reason':report.get('reason'),
                      'retired':report['retired'],'ready_seconds':report.get('ready_seconds'),
                      'action_error':report.get('action',{}).get('error'),
                      'decode_tps':[r['timings'].get('predicted_per_second') for r in rows],
                      'min_ram_gib':min(s['available_ram'] for s in samples)/guard.GIB if samples else None,
                      'peak_dedicated_gib':max(s['gpu_dedicated'] for s in samples)/guard.GIB if samples else None,
                      'peak_shared_mib':max(s['gpu_shared'] for s in samples)/2**20 if samples else None},indent=2),flush=True)
    if report['status']!='bounded_inference_completed' or not report['retired'] or report.get('retirement_error'):raise SystemExit(1)


if __name__=='__main__':main()
