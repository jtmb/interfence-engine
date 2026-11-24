"""Admit finite same-binary B/A,A/B decode comparisons; no runtime actions."""
import hashlib
import math


ORDER=('candidate','control','control','candidate')


def sampler_backup_environment(result,arm):
    expected='1' if arm=='candidate' else None
    if result.get('sampler_backup_environment')!={'expected':expected,'observed':expected}:
        raise ValueError('Actual treatment flag differs')


def openmp_wait_environment(result,arm):
    if result.get('sampler_backup_environment')!={'expected':'1','observed':'1'}:
        raise ValueError('Common sampler path differs in waiting comparison')
    row=result.get('openmp_wait_observation',{});candidate=arm=='candidate'
    expected={'KMP_BLOCKTIME':'0' if candidate else '200','OMP_WAIT_POLICY':None,'KMP_SETTINGS':'1'}
    if (row.get('environment')!=expected or row.get('explicit_blocktime_ms')!=(0 if candidate else 'default') or
            type(row.get('native_blocktime_ms')) is not int or
            row['native_blocktime_ms']!=(0 if candidate else 200)):
        raise ValueError('Actual native OpenMP waiting environment/readback differs')


def metrics(result,arm,*,validate_environment=sampler_backup_environment):
    gates=('retired','exact_engine_retired','guard_settings_unchanged','protected_files_unchanged','frozen_reference_matched')
    if result.get('status')!='passed' or any(result.get(key) is not True for key in gates):
        raise ValueError('Failed/partial/unretired treatment cannot qualify speed')
    declaration=result['declaration']
    if declaration.get('instrumented_not_speed_qualification') or declaration['maximum_output_tokens_each']!=8192:
        raise ValueError('Instrumented or changed output-cap treatment')
    validate_environment(result,arm)
    rows=result['requests']
    if len(rows)!=1:raise ValueError('One fresh frozen request per comparison arm required')
    row=rows[0];timing=row['timings'];usage=row['usage']
    if (row.get('correct') is not True or row.get('ordered_retrieval_correct') is not True or
            row.get('oracle',{}).get('exit')!=0 or row.get('finish')!='stop' or timing.get('cache_n')!=0 or
            usage.get('prompt_tokens')!=8538 or timing.get('prompt_n')!=8538 or
            not 512<=usage.get('completion_tokens',0)<=8192 or usage['completion_tokens']!=timing.get('predicted_n') or
            not timing.get('draft_n') or not timing.get('draft_n_accepted') or timing.get('predicted_ms',0)<=0 or timing.get('prompt_ms',0)<=0):
        raise ValueError('Independent correctness/retrieval/natural/count/MTP gate failed')
    return {'tokens':timing['predicted_n'],'decode_seconds':timing['predicted_ms']/1000,
        'decode_tps':timing['predicted_n']*1000/timing['predicted_ms'],
        'prefill_seconds':timing['prompt_ms']/1000,'request_seconds':row['wall_seconds'],
        'ttft_seconds':row['ttft_seconds'],'load_seconds':result['load_wall_seconds'],
        'response_sha256':hashlib.sha256((row['content']+'\0'+row['reasoning']).encode()).hexdigest()}


def evaluate(results,*,validate_environment=sampler_backup_environment):
    if len(results) not in (2,4):raise ValueError('Exactly first pair or complete sealed comparison required')
    measured=[metrics(result,arm,validate_environment=validate_environment) for result,arm in zip(results,ORDER)]
    first=results[0];declaration=first['declaration'];identities=set();requests=set()
    for result,row in zip(results,measured):
        current=result['declaration'];owner=result['engine_owner'];identity=(owner['pid'],owner['created'])
        request=result['requests'][0]['request_id']
        if identity in identities or request in requests:raise ValueError('Repeated engine/request identity')
        identities.add(identity);requests.add(request)
        for key in ('sources_sha256','reference_inputs_sha256'):
            if current[key]!=declaration[key]:raise ValueError('Pinned comparison source/reference differs')
        if current['guard_settings_before']['values']!=declaration['guard_settings_before']['values']:
            raise ValueError('Saved guard policy differs between arms')
        if result['observed_native_modules_sha256']!=first['observed_native_modules_sha256']:
            raise ValueError('Actual native binary set differs between arms')
        if (row['response_sha256'],row['tokens'])!=(measured[0]['response_sha256'],measured[0]['tokens']):
            raise ValueError('Output/reasoning differs; not an identical-token-path comparison')
    pairs=[measured[0]['decode_tps']/measured[1]['decode_tps']]
    if len(results)==4:pairs.append(measured[3]['decode_tps']/measured[2]['decode_tps'])
    candidate=[row for row,arm in zip(measured,ORDER) if arm=='candidate']
    control=[row for row,arm in zip(measured,ORDER) if arm=='control']
    pooled=lambda rows:sum(row['tokens'] for row in rows)/sum(row['decode_seconds'] for row in rows)
    ratio=pooled(candidate)/pooled(control);geometric=math.prod(pairs)**(1/len(pairs))
    spread=max(row['decode_tps'] for row in control)/min(row['decode_tps'] for row in control)
    complete=len(results)==4
    return {'complete':complete,'positions':list(ORDER[:len(results)]),'metrics':measured,
        'pair_decode_ratios':pairs,'pooled_candidate_control_tps':[pooled(candidate),pooled(control)],
        'pooled_ratio':ratio,'paired_geometric_ratio':geometric,'control_spread':spread,
        'first_pair_admits_second':pairs[0]>=1.05,
        'qualified':complete and min(pairs)>1 and ratio>=1.05 and geometric>=1.05 and spread<=1.05,
        'scope':'Reasoning-inclusive engine decode on identical correct complete token paths at frozen8K, not broad quality,128K or automatic public promotion'}
