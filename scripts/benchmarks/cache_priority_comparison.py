"""Saved-only cache-priority comparison using existing frozen correctness gates."""
import math
import re

from native_treatment_comparison import evaluate as evaluate_base,openmp_wait_environment


def environment(result,arm):
    if arm not in ('candidate','control'):raise ValueError('Unknown comparison arm')
    # Both priority arms keep the same explicit zero-blocktime CPU path.
    openmp_wait_environment(result,'candidate')
    level,value=('low','0.0') if arm=='candidate' else ('high','1.0')
    observed=result.get('kv_memory_priority_observation',{})
    expected={'GGML_VK_ENABLE_MEMORY_PRIORITY':'1','GGML_VK_ENABLE_PAGEABLE_MEMORY':'1','LLAMA_KV_MEMORY_PRIORITY':level}
    hints=observed.get('native_cache_owner_hints')
    modules=result.get('observed_native_modules_sha256',{})
    if (observed.get('environment')!=expected or observed.get('os_priority_or_residency_readback') is not False or
            not isinstance(hints,list) or not 1<=len(hints)<=4096 or
            any(not isinstance(row,(list,tuple)) or len(row)!=2 or not isinstance(row[0],str) or
                not row[0] or row[1]!=value for row in hints) or
            not {'llama.dll','llama-common.dll','llama-server-impl.dll','ggml-vulkan.dll','libomp.dll'}<=modules.keys() or
            not any(name.startswith('ggml-cpu') and name.endswith('.dll') for name in modules) or
            any(not isinstance(digest,str) or not re.fullmatch('[0-9a-f]{64}',digest) for digest in modules.values())):
        raise ValueError('Exact cache-owner hint/environment/core mapping evidence differs')
    rows=result.get('requests',[])
    if len(rows)!=1:raise ValueError('One complete speed request required')
    row=rows[0];timing=row.get('timings',{})
    values=[result.get('load_wall_seconds'),row.get('wall_seconds'),row.get('ttft_seconds'),
        timing.get('predicted_ms'),timing.get('prompt_ms')]
    if any(type(value) not in (int,float) or not math.isfinite(value) or value<=0 for value in values):
        raise ValueError('Finite positive complete timing evidence required')


def evaluate(results):
    value=evaluate_base(results,validate_environment=environment)
    topology=[row[0] for row in results[0]['kv_memory_priority_observation']['native_cache_owner_hints']]
    if any([row[0] for row in result['kv_memory_priority_observation']['native_cache_owner_hints']]!=topology for result in results):
        raise ValueError('Native cache-owner topology differs between arms')
    return {**value,'qualified':value['qualified'] and value['first_pair_admits_second'],
        'treatment':'Only low versus high KV allocation priority; same binary/pageable feature, zero blocktime, sampler path and model settings.',
        'os_priority_or_physical_page_readback':False,'automatic_public_promotion':False}
