"""Saved CPU/residency/WDDM usage correlation, not physical-page attribution."""
import math

from analyze_phase_probe import analyze as cpu_analysis


def analyze(result,observation):
    if result.get('status')!='passed' or result.get('retired') is not True:
        raise ValueError('Passing retired diagnostic required, not failed-speed salvage')
    owner=result['engine_owner'];observed=observation['identity']
    if any(owner[key]!=observed[key] for key in ('pid','created')) or owner['exe'].casefold()!=observed['exe'].casefold():
        raise ValueError('Diagnostic process identity differs')
    cpu=cpu_analysis(observation)
    gpu=observation.get('gpu_budget_samples',[]);samples=observation['samples']
    if not 2<=len(gpu)<=900 or not samples or any(b['at']<=a['at'] for a,b in zip(gpu,gpu[1:])):
        raise ValueError('Finite progressing GPU-budget evidence required')
    binding=result['declaration']['gpu_budget_luid_high_low'];rows=[]
    for frame in gpu:
        if (list(frame['adapter_luid_high_low'])!=list(binding) or frame['physical_adapter_index']!=0 or
                any(frame['identity'][key]!=owner[key] for key in ('pid','created')) or
                frame['identity']['exe'].casefold()!=owner['exe'].casefold() or
                not math.isfinite(frame['query_seconds']) or not 0<frame['query_seconds']<=5):
            raise ValueError('GPU-budget identity/binding/query bounds differ')
        for group in ('local','nonlocal'):
            row=frame[group]
            if row.get('available') is not True or any(type(row.get(key)) is not int or row[key]<0 for key in
                    ('budget_bytes','current_usage_bytes','current_reservation_bytes','available_for_reservation_bytes')):
                raise ValueError('Unknown/invalid GPU counters cannot become zero')
        nearest=min(samples,key=lambda sample:abs(sample['at']-frame['at']))
        skew=abs(nearest['at']-frame['at'])
        if skew>1:raise ValueError('CPU/GPU observation gap exceeds correlation bound')
        rows.append({'at':frame['at'],'cpu_gpu_sample_skew_seconds':skew,
            'local_usage_bytes':frame['local']['current_usage_bytes'],'local_budget_bytes':frame['local']['budget_bytes'],
            'local_over_budget':frame['local']['current_usage_bytes']>frame['local']['budget_bytes'],
            'nonlocal_usage_bytes':frame['nonlocal']['current_usage_bytes'],
            'working_set_bytes':nearest['process_memory']['wset'],'available_ram_bytes':nearest['host']['available_ram_bytes'],
            'owned_process_fault_count_including_soft':nearest['process_memory']['num_page_faults']})
    if not any(row['local_usage_bytes']>0 for row in rows):raise ValueError('No engine GPU usage for the declared binding')
    return {'scope':'Saved exact-process CPU/page sample and WDDM segment-group usage counters; instrumented, not speed or page-migration qualification',
        'identity':owner,'adapter_luid_high_low':binding,'gpu_samples':len(rows),'cpu':cpu,
        'local_usage_first_last_bytes':[rows[0]['local_usage_bytes'],rows[-1]['local_usage_bytes']],
        'local_usage_min_max_bytes':[min(row['local_usage_bytes'] for row in rows),max(row['local_usage_bytes'] for row in rows)],
        'local_budget_min_max_bytes':[min(row['local_budget_bytes'] for row in rows),max(row['local_budget_bytes'] for row in rows)],
        'local_usage_minus_budget_min_max_bytes':[min(row['local_usage_bytes']-row['local_budget_bytes'] for row in rows),
            max(row['local_usage_bytes']-row['local_budget_bytes'] for row in rows)],
        'nonlocal_usage_min_max_bytes':[min(row['nonlocal_usage_bytes'] for row in rows),max(row['nonlocal_usage_bytes'] for row in rows)],
        'local_over_budget_samples':sum(row['local_over_budget'] for row in rows),
        'maximum_cpu_gpu_sample_skew_seconds':max(row['cpu_gpu_sample_skew_seconds'] for row in rows),
        'rows':rows,'physical_model_page_migration_proven':False,
        'limitations':'Usage changes may include allocation lifetime and residency accounting, not identified model pages. Local/nonlocal reads are not atomic. CPU faults include soft faults; do not sum GPU usage with process private commitment or infer a sole bottleneck.'}
