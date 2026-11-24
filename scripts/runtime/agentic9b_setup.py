"""Stage or explicitly activate pinned 9B screen clones, preserving installed defaults."""
import argparse
import hashlib
import http.client
import json
import os
from pathlib import Path
import re
import subprocess

import agentic9b_models as assets
import agentic9b_runtime as runtime
from inspect_remote_gguf import inspect
from monitor_bootstrap import protected_key


def encode(value):return (json.dumps(value,indent=2)+'\n').encode()


def append_entries(raw,entries,section='models'):
    """Insert only new model entries; retain every pre-existing catalog byte."""
    if section not in ('models','benchmark_models'):raise RuntimeError('Unreviewed catalog section')
    bom=b'\xef\xbb\xbf' if raw.startswith(b'\xef\xbb\xbf') else b''
    text=raw.decode('utf-8-sig');before=json.loads(text)
    if section not in before:raise RuntimeError('Private benchmark catalog is not prepared; do not publish test profiles')
    existing=set(before['models'])|set(before.get('benchmark_models',{}))
    if set(entries)&existing:raise RuntimeError('Screen model identity already registered; inspect before retry')
    match=re.search('"'+section+r'"\s*:\s*\{',text)
    if not match:raise RuntimeError('Catalog models map unavailable')
    start=match.end()-1;models,end=json.JSONDecoder().raw_decode(text,start)
    if models!=before[section]:raise RuntimeError('Ambiguous catalog models span')
    cut=end-1
    while cut>start and text[cut-1].isspace():cut-=1
    lines=json.dumps(entries,indent=2).splitlines()[1:-1]
    fragment='\n'.join('  '+line for line in lines)
    newline='\r\n' if '\r\n' in text else '\n'
    fragment=fragment.replace('\n',newline)
    out=text[:cut]+(',' if models else '')+newline+fragment+text[cut:]
    expected=json.loads(text);expected[section].update(entries)
    if json.loads(out)!=expected:raise RuntimeError('Unrelated catalog semantics changed')
    return bom+out.encode()


def stage(model='ornith'):
    root=assets.ROOT;work=assets.WORK;catalog_path=root/'models.json';raw=catalog_path.read_bytes()
    catalog=json.loads(raw);runtime.baseline();assets.disk_guard(0)
    if catalog.get('model_library_root')!=str(assets.LIBRARY):raise RuntimeError('Owned model library policy differs')
    profiles=work/'profiles';headers=work/'headers'
    if profiles.exists() or headers.exists() or (work/'catalog.before.json').exists():raise RuntimeError('Existing screen preparation preserved')
    entries={};profiles.mkdir();headers.mkdir();(work/'runtime').mkdir(exist_ok=False)
    try:
        variants=([('ornith',depth,False,sampling) for depth,sampling in runtime.ORNITH_SCREEN_VARIANTS]+
            [('ornith',0,True,False)] if model=='ornith' else
            [(selection,0,False,False) for selection in ('empero',*assets.MODELS)])
        for selection,mtp,interactive,backend_sampling in variants:
            item=runtime.pinned(selection);cfg=runtime.profile(selection,mtp=mtp,interactive=interactive,backend_sampling=backend_sampling)
            plan=runtime.runtime_plan(cfg,cfg['model_name'],19082);runtime.verify_artifact(plan)
            header=headers/(selection+'.json')
            if not header.exists():
                doc=inspect(item.get('repository','empero-ai/Qwen3.8-9B-Distill-GGUF'),item.get('revision','verified-isolation-receipt'),
                    Path(item['path']).name,item['bytes'],local_path=item['path'],retain_chat_template=True)
                doc['template_review']=runtime.verify_template(selection,doc['metadata'])
                doc.update(verified_artifact_sha256=item['sha256'],full_artifact_downloaded=True)
                header.write_bytes(encode(doc))
            name=selection+('-mtp'+str(mtp) if mtp else '')+('-gpu-sampling' if backend_sampling else '')+'-q8-'+('interactive' if interactive else 'screen')
            profile=profiles/(name+'.json');data=encode(cfg)
            with profile.open('xb') as output:output.write(data)
            title={'empero':'Empero 9B control','ornith':'Ornith 1.5 9B','qwopus':'Qwopus 3.5 9B Coder'}[selection]
            entries[cfg['model_name']]={'name':title+' · Q8 · '+('interactive' if interactive else 'guarded screen')+(' MTP'+str(mtp) if mtp else '')+(' GPU sampler' if backend_sampling else ''),
                'profile':str(profile),'profile_sha256':hashlib.sha256(data).hexdigest()}
        updated=append_entries(raw,entries,section='benchmark_models')
        (work/'catalog.before.json').write_bytes(raw);(work/'catalog.next.json').write_bytes(updated)
        descriptor=json.loads((root/'runtime/controller-source.json').read_text())
        receipt={'entries':entries,'catalog_before_sha256':hashlib.sha256(raw).hexdigest(),
            'catalog_after_sha256':hashlib.sha256(updated).hexdigest(),'prior_descriptor':descriptor,
            'existing_catalog_bytes_preserved':True,'default_model_unchanged':catalog['default_model'],
            'original_control_profile_sha256':runtime.CONTROL_PROFILE_SHA256,'models_loaded':False,
            'selected_model':model,'pending_performance_target_generated_tps':100 if model=='ornith' else None}
        (work/'preparation.json').write_bytes(encode(receipt));return receipt
    finally:
        # Staged profiles, headers/templates and exact rollback bytes are durable
        # qualification inputs; a failed check protects its specific evidence.
        pass


def stage_pageable(extended_gpu=False,microbatch32=False,parity_engine=False,greedy_draft=False,msvc_parity=False,gpu_mmq=False,sampling_parity=False):
    """Append a changed allocation candidate after the preserved shared-growth stop."""
    root=assets.ROOT;work=assets.WORK/('msvc-gpu-sampling-v1' if sampling_parity else 'msvc-gpu-kernels-v1' if gpu_mmq else 'engine-b12177-msvc-v1' if msvc_parity else 'engine-b12177-greedy-v1' if greedy_draft else 'engine-b12177-v1' if parity_engine else 'microbatch32-v1' if microbatch32 else 'higher-gpu-mtp-v1' if extended_gpu else 'pageable-no-cache-v1');assets.disk_guard(0)
    if work.exists():raise RuntimeError('Existing pageable stage preserved; inspect before retry')
    before=(root/'models.json').read_bytes();catalog=json.loads(before)
    work.mkdir()
    try:
        entries={}
        variants=([(3,False,True),(6,False,True)] if gpu_mmq or sampling_parity else
            [(3,False,True),(6,False,True),(3,True,True)] if greedy_draft or msvc_parity else
            [(0,False,False),(2,False,False),(3,False,False),(6,False,False),(3,False,True),(6,True,False)] if parity_engine else
            [(0,False,False),(6,False,False),(4,False,True),(6,False,True),(6,True,True)] if microbatch32 else
            [(4,False,True),(6,False,True)] if extended_gpu else
            [(depth,False,sampling) for depth,sampling in runtime.ORNITH_SCREEN_VARIANTS]+[(2,True,False)])
        for depth,interactive,sampling in variants:
            cfg=runtime.profile('ornith',mtp=depth,interactive=interactive,backend_sampling=sampling,pageable=True,
                ubatch=128 if gpu_mmq or sampling_parity else 32 if microbatch32 else 256,engine=runtime.MSVC_ENGINE if msvc_parity or gpu_mmq or sampling_parity else runtime.PARITY_ENGINE if parity_engine or greedy_draft else 'b11988',
                draft_sampling='greedy' if greedy_draft or msvc_parity or gpu_mmq else 'probabilistic',gpu_kernel='mmq' if gpu_mmq else 'auto')
            plan=runtime.runtime_plan(cfg,cfg['model_name'],19082);runtime.verify_artifact(plan)
            path=assets.WORK/'profiles'/runtime.profile_basename(cfg);data=encode(cfg)
            with path.open('xb') as out:out.write(data)
            entries[cfg['model_name']]={'name':f'Ornith 1.5 9B · Q8 · pageable MTP{depth}'+(' GPU sampler' if sampling else '')+
                (' u32' if microbatch32 else '')+(' b12177' if parity_engine or greedy_draft else '')+
                (' MSVC parity' if msvc_parity or gpu_mmq or sampling_parity else '')+(' greedy draft' if greedy_draft or msvc_parity or gpu_mmq else '')+
                (' u128 probabilistic GPU' if sampling_parity else '')+
                (' u128 MMQ' if gpu_mmq else '')+(' interactive' if interactive else ' guarded screen'),
                'profile':str(path),'profile_sha256':hashlib.sha256(data).hexdigest()}
        after=append_entries(before,entries,section='benchmark_models')
        (work/'catalog.before.json').write_bytes(before);(work/'catalog.next.json').write_bytes(after)
        receipt={'entries':entries,'catalog_before_sha256':hashlib.sha256(before).hexdigest(),
            'catalog_after_sha256':hashlib.sha256(after).hexdigest(),
            'prior_descriptor':json.loads((root/'runtime/controller-source.json').read_bytes()),
            'default_model_unchanged':catalog['default_model'],'models_loaded':False,
            'reason':('Probabilistic drafts with target GPU sampling actually enabled by omitting the separate reasoning budget; u128 retains the observed bounded reservation. Same original weights/context/Q8 caches/thinking/sampling, all workloads kept running.' if sampling_parity else
                'GPU-side tiled quantized matrix kernels instead of MMVQ; ubatch128 reduces host-buffer reservation after preserved MTP6 shared-growth stop. No CPU placement/thread/affinity or workload change.' if gpu_mmq else
                'Exact LM Studio MSVC standalone server/dependency subset, independently copied and hash-pinned; official same-commit Clang binary did not reproduce120TPS' if msvc_parity else
                'LM Studio engine defaults to greedy drafts; test sample-and-match with target temperature0.6/thinking unchanged, avoiding probabilistic draft distribution transfer' if greedy_draft else
                'LM Studio selects b12177, with upstream RDNA3 small-n split-K and ReBAR changes absent in b11988; isolate the official upstream engine, not LM Studio files' if parity_engine else
                'Changed allocation after preserved shared-GPU-growth stop: non-mmap/no-host, host prompt cache0, recurrent checkpoints0'),
            'tradeoff':'May increase cold/prefix prefill and reduce prompt-state reuse; model/context/cache precision and all resource guards unchanged'}
        (work/'preparation.json').write_bytes(encode(receipt));return receipt
    finally:pass  # Durable reviewed profiles, exact catalog rollback and stop evidence.


def stage_gpu_profile():
    """One private diagnostic, not another visible tuning matrix or engine build."""
    root=assets.ROOT;work=assets.WORK/'gpu-profile-v1';assets.disk_guard(100*2**20)
    if work.exists():raise RuntimeError('Existing GPU diagnostic preserved; inspect before retry')
    before=(root/'models.json').read_bytes();catalog=json.loads(before)
    cfg=runtime.profile('ornith',mtp=3,backend_sampling=True,pageable=True,ubatch=128,
        engine=runtime.MSVC_ENGINE,draft_sampling='greedy',gpu_kernel='profile')
    runtime.verify_artifact(runtime.runtime_plan(cfg,cfg['model_name'],19082))
    path=assets.WORK/'profiles'/runtime.profile_basename(cfg);data=encode(cfg)
    entries={cfg['model_name']:{'name':'Ornith GPU timing diagnostic (not a speed candidate)',
        'profile':str(path),'profile_sha256':hashlib.sha256(data).hexdigest()}}
    after=append_entries(before,entries,section='benchmark_models')
    if json.loads(after)['models']!=catalog['models']:raise RuntimeError('Public picker changed')
    work.mkdir()
    try:
        with path.open('xb') as output:output.write(data)
        (work/'catalog.before.json').write_bytes(before);(work/'catalog.next.json').write_bytes(after)
        receipt={'owner':'Owner requested research and continued120TPS work; instrument the GPU before another optimization',
            'entries':entries,'catalog_before_sha256':hashlib.sha256(before).hexdigest(),
            'catalog_after_sha256':hashlib.sha256(after).hexdigest(),
            'prior_descriptor':json.loads((root/'runtime/controller-source.json').read_bytes()),
            'peak_generated_estimate_bytes':100*2**20,'protected_inputs':'Every weight, public profile, prior failure, credential and active workload',
            'generated_paths':[str(work),str(path)],'regeneration':'agentic9b_setup.py stage --gpu-profile; unique trace is retained evidence',
            'reason':'Native Vulkan timestamp logger identifies operation/shape costs; its additional per-graph waits invalidate speed comparisons',
            'qualified_speed_upgrade':False,'models_loaded':False,'public_map_unchanged':True,'default_model_unchanged':catalog['default_model']}
        (work/'preparation.json').write_bytes(encode(receipt));return receipt
    finally:pass  # One durable input and exact rollback bytes, no scratch or weight copies.


def stage_draft_vocab(linked=False,chunked=False,gpu_budget=False,cpu_sampling=False,no_spec=False):
    """One source-built draft-only candidate plus its exact existing-engine control."""
    if sum((linked,chunked,gpu_budget))>1:raise RuntimeError('Choose one native repair stage')
    if cpu_sampling and not gpu_budget:raise RuntimeError('CPU sampler isolation requires the exact budget-compatible binary')
    if no_spec and not (gpu_budget and cpu_sampling):raise RuntimeError('No-spec reference requires exact budget binary and CPU target sampler')
    work=assets.WORK/('draft-vocab-no-spec-reference-v1' if no_spec else 'draft-vocab-cpu-sampling-v1' if cpu_sampling else 'draft-vocab-gpu-budget-v1' if gpu_budget else 'draft-vocab-chunked-v1' if chunked else 'draft-vocab-linked-v1' if linked else 'draft-vocab-v1');assets.disk_guard(0)
    if work.exists():raise RuntimeError('Existing draft-vocab registration stage preserved')
    before=(assets.ROOT/'models.json').read_bytes();catalog=json.loads(before);entries={};staged=[]
    candidate=runtime.BUDGET_ENGINE if gpu_budget else runtime.CHUNKED_ENGINE if chunked else runtime.LINKED_ENGINE if linked else runtime.VSUB_ENGINE
    variants=((candidate,True),) if no_spec else ((candidate,True),(candidate,False)) if gpu_budget else ((runtime.MSVC_ENGINE,False),(candidate,False))
    for engine,full_head in variants:
        cfg=runtime.profile('ornith',mtp=0 if no_spec else 3,backend_sampling=not cpu_sampling,pageable=True,ubatch=128,engine=engine,draft_sampling='probabilistic' if no_spec else 'greedy',full_draft_head=full_head)
        plan=runtime.runtime_plan(cfg,cfg['model_name'],19082);runtime.verify_artifact(plan)
        if cfg['model_name'] in catalog['models'] or cfg['model_name'] in catalog.get('benchmark_models',{}):continue
        path=assets.WORK/'profiles'/runtime.profile_basename(cfg);data=encode(cfg)
        if path.exists():raise RuntimeError('Unregistered existing profile preserved: '+str(path))
        staged.append((path,data));entries[cfg['model_name']]={'name':'Ornith draft-head '+('candidate' if engine==candidate and not full_head else 'matched control'),
            'profile':str(path),'profile_sha256':hashlib.sha256(data).hexdigest()}
    if not entries:raise RuntimeError('No unregistered draft-vocab candidate')
    after=append_entries(before,entries,section='benchmark_models')
    work.mkdir()
    try:
        for path,data in staged:
            with path.open('xb') as output:output.write(data)
        (work/'catalog.before.json').write_bytes(before);(work/'catalog.next.json').write_bytes(after)
        receipt={'owner':'Owner120TPS goal; GPU trace motivates smaller copied Q8 draft head, unchanged full target',
            'entries':entries,'catalog_before_sha256':hashlib.sha256(before).hexdigest(),'catalog_after_sha256':hashlib.sha256(after).hexdigest(),
            'prior_descriptor':json.loads((assets.ROOT/'runtime/controller-source.json').read_bytes()),
            'public_map_unchanged':json.loads(after)['models']==catalog['models'],'default_model_unchanged':catalog['default_model'],
            'peak_generated_estimate_bytes':1024*1024,'regeneration':'agentic9b_setup.py stage --draft-vocab'+('-no-spec-reference' if no_spec else '-cpu-sampling' if cpu_sampling else '-gpu-budget' if gpu_budget else '-chunked' if chunked else '-linked' if linked else ''),
            'target_sampler':'Original CPU sampler; GPU model placement/threads unchanged' if cpu_sampling else 'GPU sampler',
            'diagnostic_reference_only':no_spec,
            'tradeoff':'Unmerged patch, added copied draft-head memory, incomplete vocabulary coverage may reduce proposal acceptance; target remains full Q8',
            'models_loaded':False,'qualified_speed_upgrade':False}
        (work/'preparation.json').write_bytes(encode(receipt));return receipt
    finally:pass  # Durable profiles and rollback; no weight copies or scratch deletion.


def activate(pageable=False,extended_gpu=False,microbatch32=False,parity_engine=False,greedy_draft=False,msvc_parity=False,gpu_mmq=False,sampling_parity=False,
        *,prepared_work=None,prepared_destination=None,expected_runtime_changes=None,public_initial=None):
    root=assets.ROOT;work=assets.WORK/('msvc-gpu-sampling-v1' if sampling_parity else 'msvc-gpu-kernels-v1' if gpu_mmq else 'engine-b12177-msvc-v1' if msvc_parity else 'engine-b12177-greedy-v1' if greedy_draft else 'engine-b12177-v1' if parity_engine else 'microbatch32-v1' if microbatch32 else 'higher-gpu-mtp-v1' if extended_gpu else 'pageable-no-cache-v1' if pageable else '')
    if prepared_work is not None:
        work=Path(prepared_work)
        if (not work.resolve().is_relative_to(assets.WORK.resolve()) or prepared_destination is None or
                not Path(prepared_destination).resolve().is_relative_to((root/'runtime').resolve()) or
                expected_runtime_changes is None):raise RuntimeError('Prepared activation escaped owned roots')
    record=json.loads((work/'preparation.json').read_text())
    catalog=root/'models.json';before=catalog.read_bytes();next_data=(work/'catalog.next.json').read_bytes()
    if hashlib.sha256(before).hexdigest()!=record['catalog_before_sha256'] or hashlib.sha256(next_data).hexdigest()!=record['catalog_after_sha256']:
        raise RuntimeError('Catalog changed since preparation; preserved')
    descriptor=root/'runtime/controller-source.json';descriptor_before=descriptor.read_bytes();old=json.loads(descriptor_before)
    if old!=record['prior_descriptor'] or old.get('owner')!='CyberTiel managed OpenCode integration':raise RuntimeError('Controller source selection changed')
    source=Path(__file__).resolve().parent;files={};changed=[]
    for name,digest in old['files'].items():
        if hashlib.sha256((Path(old['directory'])/name).read_bytes()).hexdigest()!=digest:raise RuntimeError('Current deployed source differs')
        data=(source/name).read_bytes();files[name]=data
        if hashlib.sha256(data).hexdigest()!=digest:changed.append(name)
    expected_changes=(set() if sampling_parity else {'agentic9b_runtime.py','guarded_qwen_backend.py'} if gpu_mmq else
        {'agentic9b_runtime.py'} if greedy_draft or msvc_parity else {'agentic9b_runtime.py','qwen36_allocation_guard.py'} if parity_engine else
        {'agentic9b_runtime.py'} if pageable or extended_gpu or microbatch32 else {'guarded_qwen_backend.py','qwen36_allocation_guard.py'})
    if prepared_work is not None:expected_changes=set(expected_runtime_changes)
    if set(changed)!=expected_changes:raise RuntimeError('Unrelated runtime changes present: '+str(changed))
    for name in ('agentic9b_runtime.py','agentic9b_models.py'):files[name]=(source/name).read_bytes()
    destination=root/('runtime/ornith9b-msvc-gpu-sampling-2026-11-09' if sampling_parity else 'runtime/ornith9b-msvc-gpu-kernels-2026-11-09' if gpu_mmq else 'runtime/ornith9b-b12177-msvc-2026-11-09' if msvc_parity else 'runtime/ornith9b-b12177-greedy-2026-11-09' if greedy_draft else 'runtime/ornith9b-b12177-2026-11-09' if parity_engine else 'runtime/ornith9b-u32-2026-11-09' if microbatch32 else 'runtime/ornith9b-higher-gpu-2026-11-09' if extended_gpu else
        'runtime/ornith9b-pageable-2026-11-09' if pageable else 'runtime/agentic9b-screen-2026-11-09')
    if prepared_work is not None:destination=Path(prepared_destination)
    if destination.exists() or (work/'activation.json').exists():raise RuntimeError('Existing activation preserved; inspect status before retry')
    key=protected_key()
    def status():
        connection=http.client.HTTPConnection('192.168.0.13',8082,timeout=10)
        try:
            connection.request('GET','/v1/status',headers={'Authorization':'Bearer '+key});response=connection.getresponse()
            if response.status!=200:raise RuntimeError('Controller authentication unavailable')
            value=json.loads(response.read())
            if value.get('service')!='strata' or value.get('controller')!=1:raise RuntimeError('Controller identity differs')
            return value
        finally:connection.close()
    observed=status()
    if observed.get('loaded') or observed.get('transition') or observed.get('activity',{}).get('in_flight'):
        raise RuntimeError('Pre-existing model/work preserved; activation deferred')
    launcher=root/'interfence-engine/control/strata-latest.ps1'
    ps=r'C:\Windows\System32\WindowsPowerShell\v1.0\powershell.exe'
    command=[ps,'-NoProfile','-NonInteractive','-File',str(launcher)]
    subprocess.run([*command,'-Action','Stop'],check=True,timeout=90)
    try:
        from isolate_model_library import inactive
        inactive()
        if catalog.read_bytes()!=before or descriptor.read_bytes()!=descriptor_before:raise RuntimeError('Active files changed while stopping; preserved')
        destination.mkdir()
        (destination/'controller-source.before.json').write_bytes(descriptor_before)
        for name,data in files.items():
            (destination/name).write_bytes(data)
            if (destination/name).read_bytes()!=data:raise RuntimeError('Controller source copy differs')
        after={**old,'directory':str(destination),'files':{name:hashlib.sha256(data).hexdigest() for name,data in files.items()}}
        next_descriptor=destination/'controller-source.next.json';next_descriptor.write_bytes(encode(after))
        os.replace(next_descriptor,descriptor);os.replace(work/'catalog.next.json',catalog)
        receipt={'runtime_source':str(destination),'source_files':len(files),'changed_runtime_files':changed,
            'catalog_sha256':hashlib.sha256(catalog.read_bytes()).hexdigest(),'registered':list(record['entries']),
            'original_control_profile_unchanged':hashlib.sha256(runtime.CONTROL_PROFILE.read_bytes()).hexdigest()==runtime.CONTROL_PROFILE_SHA256,
            'models_loaded':False,'default_model_unchanged':json.loads(catalog.read_bytes())['default_model']==json.loads(before)['default_model']}
        (work/'activation.json').write_bytes(encode(receipt))
    finally:
        public=json.loads(catalog.read_bytes())['models']
        initial=observed['model'] if observed['model'] in public else public_initial or json.loads(catalog.read_bytes())['default_model']
        if initial not in public:raise RuntimeError('Recovery initial model is not a public profile')
        subprocess.run([*command,'-Action','Serve','-Model',initial],check=True,timeout=90)
    final=status()
    if final.get('loaded') or final.get('activity',{}).get('in_flight'):raise RuntimeError('Final unloaded/idle state not confirmed')
    return receipt


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('stage','activate'))
    parser.add_argument('--model',choices=('ornith','all'),default='ornith');parser.add_argument('--pageable',action='store_true')
    parser.add_argument('--extended-gpu',action='store_true');parser.add_argument('--microbatch32',action='store_true')
    parser.add_argument('--parity-engine',action='store_true');parser.add_argument('--greedy-draft',action='store_true')
    parser.add_argument('--msvc-parity',action='store_true');parser.add_argument('--gpu-mmq',action='store_true')
    parser.add_argument('--sampling-parity',action='store_true');parser.add_argument('--gpu-profile',action='store_true')
    parser.add_argument('--draft-vocab',action='store_true');parser.add_argument('--draft-vocab-linked',action='store_true')
    parser.add_argument('--draft-vocab-chunked',action='store_true');parser.add_argument('--draft-vocab-gpu-budget',action='store_true')
    parser.add_argument('--draft-vocab-cpu-sampling',action='store_true');parser.add_argument('--draft-vocab-no-spec-reference',action='store_true');args=parser.parse_args()
    if sum((args.pageable,args.extended_gpu,args.microbatch32,args.parity_engine,args.greedy_draft,args.msvc_parity,args.gpu_mmq,args.sampling_parity,args.gpu_profile,args.draft_vocab,args.draft_vocab_linked,args.draft_vocab_chunked,args.draft_vocab_gpu_budget,args.draft_vocab_cpu_sampling,args.draft_vocab_no_spec_reference))>1:parser.error('Choose one distinct preparation stage')
    if args.draft_vocab_no_spec_reference:
        from curate_model_catalog import PUBLIC_ORNITH
        result=stage_draft_vocab(gpu_budget=True,cpu_sampling=True,no_spec=True) if args.action=='stage' else activate(prepared_work=assets.WORK/'draft-vocab-no-spec-reference-v1',
            prepared_destination=assets.ROOT/'runtime/ornith9b-no-spec-reference-2026-11-09',
            expected_runtime_changes={'agentic9b_runtime.py'},public_initial=PUBLIC_ORNITH)
        print(json.dumps(result,indent=2));return
    if args.draft_vocab_cpu_sampling:
        from curate_model_catalog import PUBLIC_ORNITH
        result=stage_draft_vocab(gpu_budget=True,cpu_sampling=True) if args.action=='stage' else activate(prepared_work=assets.WORK/'draft-vocab-cpu-sampling-v1',
            prepared_destination=assets.ROOT/'runtime/ornith9b-draft-vocab-cpu-sampling-2026-11-09',
            expected_runtime_changes={'agentic9b_runtime.py'},public_initial=PUBLIC_ORNITH)
        print(json.dumps(result,indent=2));return
    if args.draft_vocab_gpu_budget:
        from curate_model_catalog import PUBLIC_ORNITH
        result=stage_draft_vocab(gpu_budget=True) if args.action=='stage' else activate(prepared_work=assets.WORK/'draft-vocab-gpu-budget-v1',
            prepared_destination=assets.ROOT/'runtime/ornith9b-draft-vocab-gpu-budget-2026-11-09',
            expected_runtime_changes={'agentic9b_runtime.py'},public_initial=PUBLIC_ORNITH)
        print(json.dumps(result,indent=2));return
    if args.draft_vocab_chunked:
        from curate_model_catalog import PUBLIC_ORNITH
        result=stage_draft_vocab(chunked=True) if args.action=='stage' else activate(prepared_work=assets.WORK/'draft-vocab-chunked-v1',
            prepared_destination=assets.ROOT/'runtime/ornith9b-draft-vocab-chunked-2026-11-09',
            expected_runtime_changes={'agentic9b_runtime.py'},public_initial=PUBLIC_ORNITH)
        print(json.dumps(result,indent=2));return
    if args.draft_vocab_linked:
        from curate_model_catalog import PUBLIC_ORNITH
        result=stage_draft_vocab(linked=True) if args.action=='stage' else activate(prepared_work=assets.WORK/'draft-vocab-linked-v1',
            prepared_destination=assets.ROOT/'runtime/ornith9b-draft-vocab-linked-2026-11-09',
            expected_runtime_changes={'agentic9b_runtime.py'},public_initial=PUBLIC_ORNITH)
        print(json.dumps(result,indent=2));return
    if args.draft_vocab:
        from curate_model_catalog import PUBLIC_ORNITH
        result=stage_draft_vocab() if args.action=='stage' else activate(prepared_work=assets.WORK/'draft-vocab-v1',
            prepared_destination=assets.ROOT/'runtime/ornith9b-draft-vocab-2026-11-09',
            expected_runtime_changes={'agentic9b_runtime.py'},public_initial=PUBLIC_ORNITH)
        print(json.dumps(result,indent=2));return
    if args.gpu_profile:
        from curate_model_catalog import PUBLIC_ORNITH
        result=stage_gpu_profile() if args.action=='stage' else activate(prepared_work=assets.WORK/'gpu-profile-v1',
            prepared_destination=assets.ROOT/'runtime/ornith9b-gpu-profile-2026-11-09',
            expected_runtime_changes={'agentic9b_runtime.py'},public_initial=PUBLIC_ORNITH)
        print(json.dumps(result,indent=2));return
    print(json.dumps((stage_pageable(args.extended_gpu,args.microbatch32,args.parity_engine,args.greedy_draft,args.msvc_parity,args.gpu_mmq,args.sampling_parity) if args.pageable or args.extended_gpu or args.microbatch32 or args.parity_engine or args.greedy_draft or args.msvc_parity or args.gpu_mmq or args.sampling_parity else stage(args.model))
        if args.action=='stage' else activate(args.pageable,args.extended_gpu,args.microbatch32,args.parity_engine,args.greedy_draft,args.msvc_parity,args.gpu_mmq,args.sampling_parity),indent=2))


if __name__=='__main__':main()
