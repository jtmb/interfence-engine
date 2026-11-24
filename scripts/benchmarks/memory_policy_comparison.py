"""Saved-only fixed-topology default/pageable memory-policy comparison."""
import math
import re

from native_treatment_comparison import evaluate as evaluate_base,openmp_wait_environment


def validator(packing_bytes):
    if type(packing_bytes) is not int or not 256*2**20<=packing_bytes<=4*2**30 or packing_bytes&(packing_bytes-1):
        raise ValueError('Explicit bounded common packing size required')

    def environment(result,arm):
        if arm not in ('candidate','control'):raise ValueError('Unknown policy arm')
        openmp_wait_environment(result,'candidate')
        normal=arm=='candidate';policy='default' if normal else 'pageable-kv-high'
        priority='default' if normal else 'high'
        row=result.get('buffer_packing_observation',{});buffers=row.get('native_cache_buffers')
        expected={'GGML_VK_SUBALLOCATION_BLOCK_SIZE':str(packing_bytes),'LLAMA_KV_OBSERVE_OWNERS':'1',
            'GGML_VK_ENABLE_MEMORY_PRIORITY':None if normal else '1',
            'GGML_VK_ENABLE_PAGEABLE_MEMORY':None if normal else '1',
            'LLAMA_KV_MEMORY_PRIORITY':None if normal else 'high'}
        modules=result.get('observed_native_modules_sha256',{})
        if (row.get('environment')!=expected or row.get('vulkan_memory_policy')!=policy or
                row.get('requested_suballocation_bytes')!=packing_bytes or row.get('model_effective_cap_queried') is not False or
                row.get('os_priority_or_residency_readback') is not False or not isinstance(buffers,list) or not 1<=len(buffers)<=4096 or
                any(not isinstance(b,dict) or not isinstance(b.get('backend'),str) or not b['backend'] or
                    b.get('priority_hint')!=priority or type(b.get('backing_owners')) is not int or not 1<=b['backing_owners']<=1024 or
                    not isinstance(b.get('reported_size_mib'),str) or not re.fullmatch(r'[0-9]+\.[0-9]+',b['reported_size_mib']) for b in buffers) or
                not {'llama.dll','llama-common.dll','llama-server-impl.dll','ggml-vulkan.dll','libomp.dll'}<=modules.keys() or
                not any(name.startswith('ggml-cpu') and name.endswith('.dll') for name in modules) or
                any(not isinstance(h,str) or not re.fullmatch('[0-9a-f]{64}',h) for h in modules.values())):
            raise ValueError('Actual fixed-topology policy/environment/core evidence differs')
        requests=result.get('requests',[])
        if len(requests)!=1:raise ValueError('One fresh complete speed request required')
        request=requests[0];timings=request.get('timings',{})
        values=[result.get('load_wall_seconds'),request.get('wall_seconds'),request.get('ttft_seconds'),timings.get('predicted_ms'),timings.get('prompt_ms')]
        if any(type(v) not in (int,float) or not math.isfinite(v) or v<=0 for v in values):raise ValueError('Finite positive complete timings required')
    return environment


def evaluate(results,*,packing_bytes):
    value=evaluate_base(results,validate_environment=validator(packing_bytes))
    topology=lambda result:[(b['backend'],b['backing_owners'],b['reported_size_mib']) for b in result['buffer_packing_observation']['native_cache_buffers']]
    if any(topology(r)!=topology(results[0]) for r in results):raise ValueError('Allocation topology/capacity changed, not just memory policy')
    return {**value,'qualified':value['qualified'] and value['first_pair_admits_second'],
        'packing_bytes':packing_bytes,'treatment':'Default versus optional pageable/high-KV-priority policy; same binary, cache topology, sampler and zero-blocktime settings.',
        'physical_page_recovery_or_memory_savings_proven':False,'automatic_public_promotion':False}
