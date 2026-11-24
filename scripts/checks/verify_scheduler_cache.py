"""Read-only full-footprint scheduler cache evidence; not a model acceptance gate."""
import hashlib
import json


def validate_frame(frame,operation,mode,previous,*,expected_fixture='scheduler-cache-v1'):
    if frame.get('fixture')!=expected_fixture or frame.get('mode')!=mode or frame.get('model_loaded') is not False or frame.get('absolute_tolerance')!=0.002:
        raise ValueError('Scheduler fixture identity/tolerance changed')
    fields=('capacity_bytes','backed_bytes','device_address','reference_checks','verified_bytes','refusal_checks','state_bytes','full_data_hash','state_hash','used_cells',
        'requests_submitted','requests_synchronized','requests_retired','abort_callback_checks','host_input_checks','scheduler_splits','cache_buffers','cache_layers','head_width','query_heads','kv_heads','cells','rotation_k','rotation_v','restored')
    if any(type(frame.get(k)) is not int or frame[k]<0 for k in fields):raise ValueError('Missing exact scheduler evidence')
    if operation in (None,'baseline','idle','release') and not frame['capacity_bytes']:
        if any(frame[k] for k in fields):raise ValueError('Unreleased native scheduler/cache owner')
        return
    width,heads,kv,layers,cells=(frame[k] for k in ('head_width','query_heads','kv_heads','cache_layers','cells'))
    if not (0<width<=512 and width%64==0 and 0<kv<=heads<=32 and heads%kv==0 and 0<layers<=128 and 65536<=cells<=131072):raise ValueError('Unsupported scheduler cache geometry')
    capacity=2*layers*(width*kv//32*34)*cells
    if (frame['capacity_bytes']!=capacity or capacity>2*2**30 or not 0<=frame['backed_bytes']<=capacity or frame['rotation_k']!=width or frame['rotation_v']!=64 or not frame['cache_buffers']):
        raise ValueError('Cache footprint or original rotation metadata differs')
    if mode=='dense' and frame['backed_bytes']!=capacity:raise ValueError('Dense capacity not fully backed')
    if not frame['requests_submitted']==frame['requests_synchronized']==frame['requests_retired']:raise ValueError('Request userdata retired before synchronization')
    if operation=='create' and (frame['used_cells'] or (mode=='sparse' and frame['backed_bytes'])):raise ValueError('Initial sparse/cache state not empty')
    if operation=='verify' and (frame['reference_checks']-previous.get('reference_checks',0)!=layers*width*heads*4 or not frame['full_data_hash'] or not frame['verified_bytes']):raise ValueError('Complete scheduled numeric/packed verification required')
    if operation=='refuse' and mode=='sparse' and (frame['refusal_checks']!=2 or frame['backed_bytes']!=previous['backed_bytes'] or frame['used_cells']!=previous['used_cells']):raise ValueError('Scheduler refusal mutated cache state/backing')
    if operation in ('write','grow') and (frame['used_cells']!=(16 if operation=='write' else 17) or not frame['host_input_checks'] or not frame['scheduler_splits']):raise ValueError('Scheduled input transfer/cell update evidence absent')
    if operation=='save' and (not frame['state_bytes'] or not frame['state_hash']):raise ValueError('Canonical component state absent')
    if operation=='clear' and (frame['used_cells'] or frame['backed_bytes']!=previous['backed_bytes']):raise ValueError('Cache clear changed backing or left live metadata')
    if operation=='restore' and (frame['restored']!=1 or frame['used_cells']!=17 or frame['state_hash']!=previous['state_hash']):raise ValueError('Canonical component restore incomplete')
    if mode=='sparse' and frame['requests_submitted'] and not frame['abort_callback_checks']:raise ValueError('Standard backend abort callback never reached')


def analyze_pair(dense,sparse,recipe,*,report_nonisolated_native=False,protocol='scheduler-cache'):
    from verify_sparse_capacity import operations
    if protocol not in ('scheduler-cache','rotation-cache'):raise ValueError('Explicit supported scheduler protocol required')
    runs={};limits=set();censuses=0;observer_changes=[]
    for mode,folder in (('dense',dense),('sparse',sparse)):
        raw=(folder/'result.json').read_bytes();data=json.loads(raw)
        if data.get('state')!='passed_persistent_capacity_not_model_acceptance' or data.get('exit')!=0 or data.get('job_retired') is not True or data.get('abort_reasons'):
            raise ValueError('Complete successful native ownership required')
        if data.get('admission_payload_bytes',0)<recipe['total_capacity_bytes']+256*2**20:raise ValueError('Full cache plus workspace not admitted')
        phases=data['phases'];previous={};address=None;checks=[];restored=None
        if [p['operation'] for p in phases]!=['baseline']+operations(mode,protocol):raise ValueError('Scheduled lifecycle coverage incomplete')
        for p in phases:
            frame=p['native'];validate_frame(frame,p['operation'],mode,previous,expected_fixture=protocol+'-v1');previous=frame
            census=json.loads((folder/p['census_file']).read_text());paired=p['paired']
            if (not census['complete'] or census['summary']['allocations_with_unknown_charge'] or census['identity']!=data['identity'] or
                census['native_frame']!=frame or census['call_measurement']!=paired):raise ValueError('Incomplete or unpaired native census')
            if paired['host_limit_delta_bytes']:raise ValueError('Host capacity changed at measured endpoint')
            observer=paired['observer_private_delta_bytes']
            if observer:
                observer_changes.append(dict(mode=mode,operation=p['operation'],delta_bytes=observer))
                if not report_nonisolated_native:raise ValueError('Host limit/observer changed at measured endpoint')
            for key in ('host_before','host_after'):limits.add(paired[key]['commit_limit_bytes'])
            if p['operation']=='create':address=frame['device_address']
            if p['operation'] not in ('baseline','idle','release') and frame['device_address']!=address:raise ValueError('Full-cache buffer addresses moved')
            if frame['capacity_bytes'] and frame['capacity_bytes']!=recipe['total_capacity_bytes']:raise ValueError('Pinned saved full footprint differs')
            if frame['capacity_bytes']:
                expected={k:recipe[k] for k in ('head_width','query_heads','kv_heads','cells','rotation_k','rotation_v')}
                expected['cache_layers']=recipe['target_layers']+recipe['draft_layers']
                if any(frame[k]!=v for k,v in expected.items()):raise ValueError('Pinned saved geometry differs')
            if p['operation']=='verify':checks.append(frame)
            if p['operation']=='restore':restored=frame
            censuses+=1
        if len(checks)!=3 or len({f['full_data_hash'] for f in checks})!=1:raise ValueError('Growth or canonical restore changed scheduled outputs')
        created=next(p for p in phases if p['operation']=='create');write=next(p for p in phases if p['operation']=='write')
        runs[mode]=dict(result_sha256=hashlib.sha256(raw).hexdigest(),final=checks[-1],
            initial_backing_bytes=write['native']['backed_bytes'],restored=restored,
            create_system_commit_bytes=created['paired']['host_committed_delta_bytes'],create_private_bytes=created['paired']['native_private_delta_bytes'])
    if len(limits)!=1:raise ValueError('Host capacity changed across pair')
    for field in ('full_data_hash','state_hash','state_bytes','reference_checks','verified_bytes','used_cells'):
        if runs['dense']['final'][field]!=runs['sparse']['final'][field]:raise ValueError('Dense/sparse final state/output differs: '+field)
    return dict(state=('native_qualified_host_isolation_unqualified_not_model_acceptance' if observer_changes else 'passed_full_footprint_metadata_scheduler_not_model_acceptance'),capacity_bytes=recipe['total_capacity_bytes'],
        numeric_reference_checks=sum(r['final']['reference_checks'] for r in runs.values()),complete_censuses=censuses,
        observed_commit_limits=sorted(limits),runs=runs,zero_observer_measurement_gate_passed=not observer_changes,
        observer_private_changes=observer_changes,exact_host_attribution_qualified=False,
        limitations=['Saved geometry, no model weights/generation or HTTP request owner.',
            'Actual cache rotation metadata retained; synthetic stored-space inputs do not test rotation-producing graphs.',
            'Pre-submit request cancellation and injected additive-reserve refusal, not in-flight abort or actual RAM exhaustion.',
            'No recurrent state, MTP inference or whole llama_context state; no material live-model saving or sustained ejection prevention proven.'])
