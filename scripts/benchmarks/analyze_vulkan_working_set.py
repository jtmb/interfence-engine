"""Saved synthetic GPU-copy/working-set accounting, never a live-model verdict."""

PHASES=['device_ready','payload_initialized','working_set_policy_verified']+['complete_copy_round']*4+[
    'original_limits_restored','owned_buffers_released']


def analyze(receipt):
    if receipt.get('status')!='passed_synthetic_gpu_copy_and_working_set_pair_not_model_or_speed':
        raise ValueError('Complete passing synthetic pair required; no failed-case salvage')
    rows=receipt.get('positions',[])
    if [r.get('arm') for r in rows]!=['ordinary','bounded']:raise ValueError('Exact declared finite pair required')
    compared=[]
    for row in rows:
        native=row.get('native_result',{});phases=row.get('phases',[])
        if (row.get('status')!='passed' or row.get('job_retired') is not True or
                native.get('passed') is not True or native.get('payload_bytes')!=512*2**20 or
                native.get('complete_gpu_byte_checks')!=4 or native.get('original_limits_restored') is not True or
                [p['native']['phase'] for p in phases]!=PHASES or
                phases[-1]['host']['at']<=phases[0]['host']['at'] or
                any(b['host']['at']<a['host']['at'] for a,b in zip(phases,phases[1:]))):
            raise ValueError('Native full bytes, original limits, phase order and positive retirement required')
        owner=row['ownership']
        for phase in phases:
            gpu=phase['gpu']
            if (any(gpu['identity'][key]!=owner[key] for key in ('pid','created','exe')) or
                    any(gpu[group].get('available') is not True for group in ('local','nonlocal'))):
                raise ValueError('Exact owned GPU counter evidence required, not unknown-as-zero')
        initialized,policy,last_copy=phases[1],phases[2],phases[6]
        def movement(a,b):
            return {'host_commit_delta_bytes':b['host']['committed_bytes']-a['host']['committed_bytes'],
                'private_delta_bytes':b['process_memory']['private']-a['process_memory']['private'],
                'working_set_delta_bytes':b['process_memory']['wset']-a['process_memory']['wset'],
                'local_gpu_usage_delta_bytes':b['gpu']['local']['current_usage_bytes']-a['gpu']['local']['current_usage_bytes'],
                'nonlocal_gpu_usage_delta_bytes':b['gpu']['nonlocal']['current_usage_bytes']-a['gpu']['nonlocal']['current_usage_bytes']}
        compared.append({'arm':row['arm'],'policy_step':movement(initialized,policy),
            'complete_copy_window':movement(policy,last_copy),'initialized_to_all_copies':movement(initialized,last_copy)})
    if rows[0]['ownership']['pid']==rows[1]['ownership']['pid'] and rows[0]['ownership']['created']==rows[1]['ownership']['created']:
        raise ValueError('Each fixture arm needs its own positively retired process')
    return {'scope':'One small synthetic ordinary/32MiB working-set pair with identical actual GPU copies and complete byte verification; not a learned model, speed or historical-stop attribution.',
        'positions':compared,'model_loaded':False,'qualified_model_fix_or_speed_gain':False,
        'warning':'Host commitment, process private/working set and GPU usage overlap and are non-atomic. Preserve signed movement; do not add counters or extrapolate512MiB to the17GiB model.'}
