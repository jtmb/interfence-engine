"""Diagnose saved native memory counters, including failures; never qualify speed."""
import math


def analyze(result,guard,host,client_rows,client_summary=None):
    owner=result['engine_owner'];actual=guard['ownership']
    if any(owner[key]!=actual[key] for key in ('pid','created')) or owner['exe'].casefold()!=actual['exe'].casefold():
        raise ValueError('Exact failed or passing engine identity required')
    frames=host.get('samples',[])
    if not 2<=len(frames)<=640:raise ValueError('Finite host observation required')
    times=[row['host']['at'] for row in frames]
    if any(type(value) not in (int,float) or not math.isfinite(value) for value in times) or any(b<=a for a,b in zip(times,times[1:])):
        raise ValueError('Progressing host observation required')
    work=[row for row in frames if row.get('phase') in ('before_native_client','native_work','after_native_client','before_retirement')]
    if len(work)<2:raise ValueError('Actual native-work host window required')
    for frame in work:
        gpu=frame.get('owned_gpu')
        if gpu:
            identity=gpu['identity']
            if any(identity[key]!=owner[key] for key in ('pid','created')) or identity['exe'].casefold()!=owner['exe'].casefold():
                raise ValueError('GPU observation belongs to another engine')
    peak=max(work,key=lambda row:row['host']['committed_bytes']);first=work[0]
    def buckets(frame):return frame['processes']['buckets']
    changes={}
    for name in buckets(first).keys()|buckets(peak).keys():
        a=buckets(first).get(name,{});b=buckets(peak).get(name,{})
        changes[name]={key:b.get(key,0)-a.get(key,0) for key in ('private_bytes','wset_sum_bytes')}
    paired=[]
    for frame in work:
        gpu=frame.get('owned_gpu')
        if gpu and all(gpu[group].get('available') is True for group in ('local','nonlocal')):
            paired.append({'at':frame['host']['at'],'local_usage_bytes':gpu['local']['current_usage_bytes'],
                'local_budget_bytes':gpu['local']['budget_bytes'],'nonlocal_usage_bytes':gpu['nonlocal']['current_usage_bytes']})
    client={'available':False,'reason':'No complete private-client samples supplied; never substitute zero'}
    if client_rows:
        if len(client_rows)>640 or any(b['at_monotonic']<=a['at_monotonic'] for a,b in zip(client_rows,client_rows[1:])):
            raise ValueError('Finite progressing private-client samples required')
        if client_summary is None or client_summary.get('samples')!=len(client_rows):raise ValueError('Client sample count differs')
        identity=client_summary.get('identity',{})
        if (type(identity.get('pid')) is not int or identity.get('pid')!=identity.get('sid') or
                identity.get('pid')!=identity.get('pgid') or not isinstance(identity.get('start_ticks'),str)):
            raise ValueError('Exact private client session identity required')
        for row in client_rows:
            roots=[p for p in row['processes'] if p.get('pid')==identity['pid']]
            if len(roots)!=1 or any(roots[0].get(key)!=identity[key] for key in ('start_ticks','sid','pgid')):
                raise ValueError('Client memory sample belongs to another session')
        client={'available':True,'sample_count':len(client_rows),
            'sampled_peak_session_rss_sum_bytes':max(row['session_rss_sum_bytes'] for row in client_rows),
            'sampled_peak_session_swap_sum_bytes':max(sum(p.get('VmSwap_bytes',0) for p in row['processes']) for row in client_rows),
            'status':client_summary.get('status'),'caveat':'Sampled RSS can double-count shared pages and miss between-sample peaks; not a host commit bound.'}
    return {'scope':'Saved failed/passing memory diagnosis only; no counterfactual prevention, physical-page migration or speed qualification.',
        'original_result_status':result.get('status'),'original_clean_retired':result.get('retired'),
        'guard_reason':guard.get('reason'),'actual_guard_retired':guard.get('retired'),
        'host_probe_retired':host.get('retired'),'observer_error':host.get('error'),
        'native_work_window_seconds':peak['host']['at']-first['host']['at'],
        'native_work_commit_first_peak_bytes':[first['host']['committed_bytes'],peak['host']['committed_bytes']],
        'native_work_commit_increase_bytes':peak['host']['committed_bytes']-first['host']['committed_bytes'],
        'observed_process_bucket_changes_to_commit_peak':changes,
        'unreadable_processes_first_peak':[first['unreadable_processes'],peak['unreadable_processes']],
        'kernel_paged_change_to_commit_peak_bytes':peak['kernel_paged_bytes']-first['kernel_paged_bytes'],
        'kernel_nonpaged_change_to_commit_peak_bytes':peak['kernel_nonpaged_bytes']-first['kernel_nonpaged_bytes'],
        'owned_gpu_counter_samples':len(paired),
        'owned_gpu_sampled_nonlocal_min_max_bytes':([min(r['nonlocal_usage_bytes'] for r in paired),max(r['nonlocal_usage_bytes'] for r in paired)] if paired else None),
        'owned_gpu_sampled_local_usage_minus_budget_min_max_bytes':([min(r['local_usage_bytes']-r['local_budget_bytes'] for r in paired),
            max(r['local_usage_bytes']-r['local_budget_bytes'] for r in paired)] if paired else None),
        'private_client':client,'speed_qualified':False,'exact_host_charge_owner_proven':False,
        'accounting_warning':'Process-private, host commitment, kernel pools and GPU usage are different overlapping counters. Unknown residual is not labeled driver or blamed on user applications.'}
