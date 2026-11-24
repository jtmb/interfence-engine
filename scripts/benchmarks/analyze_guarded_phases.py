"""Analyze saved owned-process guard counters within recorded request windows."""
import math


def analyze(result,report):
    if (result.get('status')!='passed' or result.get('retired') is not True or
            any(report.get(key) is not True for key in ('retired','action_worker_retired','telemetry_worker_retired')) or
            report.get('reason') or report.get('retirement_error')):
        raise ValueError('Complete passing request and retired guard evidence required')
    owner=result['engine_owner'];actual=report['ownership']
    if any(owner[key]!=actual[key] for key in ('pid','created')) or owner['exe'].casefold()!=actual['exe'].casefold():
        raise ValueError('Guard process identity differs')
    samples=[row for row in report['samples'] if row.get('owned_process_memory')]
    if any(b['at']<=a['at'] for a,b in zip(samples,samples[1:])):raise ValueError('Guard sample time reset')
    requests=[]
    for request in result['requests']:
        if request.get('correct') is not True or request.get('finish')!='stop':raise ValueError('Incorrect or partial request')
        start=request['started_monotonic'];first=request['first_token_monotonic'];end=request['finished_monotonic']
        if not start<first<end:raise ValueError('Request phase time reset')
        phases=[]
        for phase,lo,hi in (('prefill',start,first),('decode',first,end)):
            rows=[row for row in samples if lo<=row['at']<=hi]
            if len(rows)<2:raise ValueError('Insufficient samples inside phase')
            a,b=rows[0],rows[-1];seconds=b['at']-a['at'];coverage=seconds/(hi-lo)
            if coverage<.9:raise ValueError('Phase sample coverage below90%')
            deltas=[y['owned_process_memory']['num_page_faults']-x['owned_process_memory']['num_page_faults'] for x,y in zip(rows,rows[1:])]
            if min(deltas)<0:raise ValueError('Owned process fault counter reset')
            faults=sum(deltas)
            if any(not math.isfinite(row['pages_input']) or row['pages_input']<0 for row in rows):raise ValueError('Invalid system paging metadata')
            phases.append({'phase':phase,'recorded_request_phase_seconds':hi-lo,'observed_interval_seconds':seconds,
                'inside_phase_coverage_fraction':coverage,'process_fault_delta_including_soft':faults,
                'process_faults_per_second':faults/seconds,
                'system_pages_input_sample_mean_not_owned_charge':sum(row['pages_input'] for row in rows)/len(rows),
                'working_set_first_last_bytes':[a['owned_process_memory']['wset'],b['owned_process_memory']['wset']],
                'private_first_last_bytes':[a['owned_process_memory']['private'],b['owned_process_memory']['private']]})
        requests.append({'request_id':request['request_id'],'phases':phases})
    return {'scope':'Saved samples strictly inside recorded request intervals, no inference replay or speed promotion',
        'requests':requests,'limitations':'Boundary gaps excluded, not interpolated. Total process faults include soft faults; system pages_input is not model-attributed. No CPU/GPU bottleneck or physical VRAM migration is inferred.'}
