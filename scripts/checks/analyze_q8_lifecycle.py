"""Read completed dense/sparse synthetic Q8 evidence; never initialize a backend."""
import hashlib
import json
import math
from pathlib import Path

from analyze_attention_capture import analyze
from analyze_q8_attention import reference_values
from verify_sparse_capacity import CAPACITY, operations, validate


def numeric_outputs(outputs):
    refs=reference_values();result={}
    for name,output in outputs.items():
        values=output['values'];errors=[]
        if len(values)!=512 or not all(math.isfinite(v) for v in values):raise ValueError('Incomplete/nonfinite output witness')
        for (b,h,c),(ref,lo,hi) in refs.items():errors.append(abs(values[(b*2+h)*64+c]-ref))
        result[name]=dict(reference_checks=512,failed=sum(e>0.002 for e in errors),max_abs_error=max(errors),sha256=output['sha256'])
    if len(result)!=3 or any(r['failed'] for r in result.values()):raise ValueError('All three unchanged attention oracles must pass')
    return result


def analyze_pair(dense,sparse):
    digest=lambda p:hashlib.sha256(p.read_bytes()).hexdigest()
    runs={};limits=set();censuses=0
    for mode,root in (('dense',dense),('sparse',sparse)):
        data=json.loads((root/'result.json').read_text())
        if data.get('state')!='passed_persistent_capacity_not_model_acceptance' or data.get('exit')!=0 or data.get('job_retired') is not True or data.get('abort_reasons'):
            raise ValueError('Complete successful owned retirement required')
        phases=data['phases']
        if [r['operation'] for r in phases]!=['baseline']+operations(mode,'ggml-q8'):raise ValueError('Lifecycle phase coverage changed')
        previous={};address=None
        for phase in phases:
            frame=phase['native'];validate(frame,phase['operation'],mode,previous,'ggml-q8');previous=frame
            census=json.loads((root/phase['census_file']).read_text())
            if (not census['complete'] or census['summary']['allocations_with_unknown_charge'] or
                    census['identity']!=data['identity'] or census['native_frame']!=frame or census['call_measurement']!=phase['paired']):
                raise ValueError('Incomplete or unpaired system/private allocation census')
            measurement=phase['paired']
            # Both paired endpoint samples must retain the exact observed host limit.
            for endpoint in ('host_before','host_after'):limits.add(measurement[endpoint]['commit_limit_bytes'])
            if measurement['host_limit_delta_bytes']!=0:raise ValueError('Host commit capacity changed')
            if measurement['observer_private_delta_bytes']!=0:raise ValueError('Observer charge changed at a measured call')
            if phase['operation']=='create':address=frame['device_address']
            if phase['operation'] not in ('baseline','idle','release') and frame['device_address']!=address:
                raise ValueError('Cache virtual address moved during lifecycle')
            censuses+=1
        steps={}
        for step in (0,512,1024):
            capture=analyze(root/'capture',step)
            steps[str(step)]=dict(inputs_exact=capture['input_tensors_byte_verified'],readonly_unchanged=capture['readonly_inputs_unchanged'],
                outputs=numeric_outputs(capture['outputs']))
        for name in steps['512']['outputs']:
            if steps['512']['outputs'][name]['sha256']!=steps['1024']['outputs'][name]['sha256']:
                raise ValueError('Read-only restored attention output differs from preclear')
        frames={p['operation']:p['native'] for p in phases}
        if frames['restore']['restore_checks']!=2584 or frames['clear']['clear_checks']!=524288 or frames['recheck']['negative_checks']!=10:
            raise ValueError('Packed restore, live-page clear or invalid-index coverage incomplete')
        runs[mode]=dict(result_sha256=digest(root/'result.json'),phases=phases,steps=steps,
            address_stable=True,restored_bytes=2584,negative_refusals=10)
    for a,b in zip(runs['dense']['phases'],runs['sparse']['phases']):
        for key in ('full_data_hash','packed_state_hash','GGML_compute_checks','Q8_reference_checks','zero_checks','preserve_checks','negative_checks','clear_checks','restore_checks','saved_state_bytes'):
            if a['native'][key]!=b['native'][key]:raise ValueError('Dense/sparse state/numeric evidence differs: '+key)
    for step in ('0','512','1024'):
        if runs['dense']['steps'][step]!=runs['sparse']['steps'][step]:raise ValueError('Dense/sparse captured outputs differ')
    if len(limits)!=1:raise ValueError('Host commit capacity changed between runs')
    sparse_frames=[p['native']['backed_bytes'] for p in runs['sparse']['phases']]
    if sparse_frames!=[0,0,0,393216,393216,524288,524288,524288,524288,524288,524288,0,0]:
        raise ValueError('Unexpected sparse allocation extent at lifecycle phase')
    def initial(mode,key):return sum(p['paired'][key] for p in runs[mode]['phases'] if p['operation'] in ('create','allocate'))
    return dict(state='passed_bounded_Q8_lifecycle_not_model_acceptance',capacity_bytes=CAPACITY,
        sparse_initial_backing_bytes=393216,sparse_grown_backing_bytes=524288,complete_censuses=censuses,
        captured_input_checks=132,captured_attention_reference_checks=9216,
        observed_commit_limits=sorted(limits),runs={mode:{**{k:v for k,v in run.items() if k!='phases'},
            'phase_summary':[dict(operation=p['operation'],backed_bytes=p['native']['backed_bytes'],
                output_hash=p['native']['full_data_hash'],packed_hash=p['native']['packed_state_hash']) for p in run['phases']]}
            for mode,run in runs.items()},
        initial_create_and_prepare={mode:dict(system_commit_delta_bytes=initial(mode,'host_committed_delta_bytes'),
            private_delta_bytes=initial(mode,'native_private_delta_bytes')) for mode in runs},
        exact_initial_unused_backing_avoided_bytes=CAPACITY-393216,
        limits=['One synthetic normal-workload pair; system commit deltas include outside activity, not isolated exact owned cost.',
            'GPU placement stays device-local, but sparse backing is non-host-visible and uses native transfer I/O; no fictitious shared contiguous mapping.',
            'Bounded packed-row state replay, not complete llama state I/O, copy/cancellation/pressure behavior or high-level model allocation integration.',
            'Full occupied capacity ultimately requires full backing. Model weights unaffected. No live-model benefit or sustained ejection-free inference proven.'])
