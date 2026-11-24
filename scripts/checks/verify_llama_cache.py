"""Read-only evidence contract for the bounded real llama cache-class fixture."""
import hashlib
import json

CAPACITY=34*2**20


def validate_frame(frame,operation,mode,previous):
    if frame.get('fixture')!='llama-cache-v1' or frame.get('mode')!=mode or frame.get('model_loaded') is not False or frame.get('absolute_tolerance')!=0.002:
        raise ValueError('High-level cache fixture contract changed')
    if frame.get('capacity_bytes') not in (0,CAPACITY) or type(frame.get('backed_bytes')) is not int or not 0<=frame['backed_bytes']<=CAPACITY:
        raise ValueError('Unknown/changed bounded capacity')
    if operation not in (None,'baseline','idle','release') and frame['capacity_bytes']!=CAPACITY:raise ValueError('Allocated logical capacity differs')
    for key in ('reference_checks','packed_bytes_verified','refusal_checks','state_bytes','output_hash','state_hash','used_cells','state_write_tensor_calls','state_read_tensor_calls'):
        if type(frame.get(key)) is not int or frame[key]<0:raise ValueError('Missing exact cache evidence: '+key)
    if operation=='create' and (frame['backed_bytes']!=(0 if mode=='sparse' else CAPACITY) or frame['used_cells']):raise ValueError('Empty high-level cache backing/metadata differs')
    if operation=='verify' and (frame['reference_checks']-previous.get('reference_checks',0)!=1024 or frame['output_hash']<=0):raise ValueError('Complete high-level attention references required')
    if operation=='refuse' and mode=='sparse' and (frame['refusal_checks']!=2 or frame['backed_bytes']!=previous['backed_bytes']):raise ValueError('Cancellation/pressure refusal did not preserve backing')
    if operation in ('write','grow') and frame['used_cells']!=(16 if operation=='write' else 17):raise ValueError('Real cache cell allocation incomplete')
    if operation=='save' and (frame['state_bytes']<=0 or frame['state_write_tensor_calls']<=0 or frame['state_hash']<=0):raise ValueError('Actual llama state writer evidence missing')
    if operation=='clear' and (frame['used_cells'] or frame['backed_bytes']!=previous['backed_bytes']):raise ValueError('Cache clear mutated capacity or retained live cells')
    if operation=='restore' and (frame.get('restored') is not True or frame['used_cells']!=17 or frame['state_read_tensor_calls']<=0 or frame['state_hash']!=previous['state_hash']):raise ValueError('Canonical llama state restore evidence missing')
    if operation=='release' and (frame['backed_bytes'] or frame['capacity_bytes']):raise ValueError('Cache not released')


def analyze_pair(dense,sparse):
    from verify_sparse_capacity import operations
    runs={};limits=set();censuses=0
    for mode,folder in (('dense',dense),('sparse',sparse)):
        raw=(folder/'result.json').read_bytes();data=json.loads(raw)
        if data.get('state')!='passed_persistent_capacity_not_model_acceptance' or data.get('job_retired') is not True or data.get('exit')!=0 or data.get('abort_reasons'):
            raise ValueError('Complete owned native cache run required')
        phases=data['phases']
        if [p['operation'] for p in phases]!=['baseline']+operations(mode,'llama-cache'):raise ValueError('Real-cache lifecycle coverage incomplete')
        previous={};address=None;verifications=[]
        for p in phases:
            frame=p['native'];validate_frame(frame,p['operation'],mode,previous);previous=frame
            census=json.loads((folder/p['census_file']).read_text());paired=p['paired']
            if (not census['complete'] or census['summary']['allocations_with_unknown_charge'] or
                    census['identity']!=data['identity'] or census['native_frame']!=frame or census['call_measurement']!=paired):raise ValueError('Unpaired/incomplete native allocation census')
            if paired['host_limit_delta_bytes'] or paired['observer_private_delta_bytes']:raise ValueError('Host capacity or observer cost changed during measured call')
            for key in ('host_before','host_after'):limits.add(paired[key]['commit_limit_bytes'])
            if p['operation']=='create':address=frame['device_address']
            if p['operation'] not in ('baseline','idle','release') and frame['device_address']!=address:raise ValueError('Cache address moved')
            if p['operation']=='verify':verifications.append(frame)
            censuses+=1
        if len(verifications)!=3 or verifications[-1]['reference_checks']!=3072:raise ValueError('All3072 high-level references required')
        if len({p['output_hash'] for p in verifications})!=1:raise ValueError('Growth/restore changed attention outputs')
        restored=next(p['native'] for p in phases if p['operation']=='restore')
        calls={p['operation']:p['paired'] for p in phases}
        runs[mode]=dict(result_sha256=hashlib.sha256(raw).hexdigest(),reference_checks=3072,
            output_hash=verifications[-1]['output_hash'],state_bytes=restored['state_bytes'],state_hash=restored['state_hash'],
            state_write_tensor_calls=restored['state_write_tensor_calls'],state_read_tensor_calls=restored['state_read_tensor_calls'],
            refusal_checks=restored['refusal_checks'],create_backed_bytes=next(p['native']['backed_bytes'] for p in phases if p['operation']=='create'),
            grown_backed_bytes=next(p['native']['backed_bytes'] for p in phases if p['operation']=='grow'),
            initial_create_system_commit_bytes=calls['create']['host_committed_delta_bytes'],
            initial_create_private_bytes=calls['create']['native_private_delta_bytes'],address_stable=True)
    if len(limits)!=1:raise ValueError('Host commit capacity changed across the pair')
    for key in ('output_hash','state_bytes','state_hash'):
        if runs['dense'][key]!=runs['sparse'][key]:raise ValueError('Dense/sparse canonical state or outputs differ')
    if runs['sparse']['refusal_checks']!=2:raise ValueError('Cancellation and pressure refusal witnesses absent')
    return dict(state='passed_bounded_real_cache_class_not_model_acceptance',capacity_bytes=CAPACITY,
        native_attention_references=6144,complete_censuses=censuses,observed_commit_limits=sorted(limits),runs=runs,
        limitations=['No weights, llama_context generation or real-model scheduler/request integration.',
            'Single-stream/non-transposed Q8 cache fixture,256MiB aggregate adapter limit, metadata-only two-layer constructor.',
            'Cancellation before admission/submission and synthetic additive-reserve pressure refusal; not an in-flight GPU abort or real emergency experiment.',
            'Canonical cache state I/O is not whole llama_context/recurrent/MTP session serialization or broad malformed-state recovery.',
            'Normal-workload synthetic memory measurements are not isolated every-byte attribution, live-model benefit or sustained ejection-free inference.'])
