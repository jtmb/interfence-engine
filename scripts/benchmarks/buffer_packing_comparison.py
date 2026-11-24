"""Saved-only same-binary allocation-topology comparison; never starts a model."""
import re

from cache_priority_comparison import environment as common_environment
from native_treatment_comparison import evaluate as evaluate_base


def validator(sizes):
    if (set(sizes)!={'candidate','control'} or sizes['candidate']==sizes['control'] or
            any(type(size) is not int or not 256*2**20<=size<=4*2**30 or size&(size-1) for size in sizes.values())):
        raise ValueError('Two explicit bounded distinct packing sizes required')

    def environment(result,arm):
        # Both arms keep high KV priority and the same zero-blocktime/sampler path.
        common_environment(result,'control')
        row=result.get('buffer_packing_observation',{});key='GGML_VK_SUBALLOCATION_BLOCK_SIZE'
        buffers=row.get('native_cache_buffers')
        if (arm not in sizes or row.get('environment')!={key:str(sizes[arm])} or
                row.get('requested_suballocation_bytes')!=sizes[arm] or row.get('model_effective_cap_queried') is not False or
                not isinstance(buffers,list) or not 1<=len(buffers)<=4096 or any(
                    not isinstance(buffer,dict) or not isinstance(buffer.get('backend'),str) or not buffer['backend'] or
                    buffer.get('priority_hint')!='1.0' or type(buffer.get('backing_owners')) is not int or
                    not 1<=buffer['backing_owners']<=1024 or not isinstance(buffer.get('reported_size_mib'),str) or
                    not re.fullmatch('[0-9]+\\.[0-9]+',buffer['reported_size_mib']) for buffer in buffers) or
                [buffer['backend'] for buffer in buffers]!=[hint[0] for hint in result['kv_memory_priority_observation']['native_cache_owner_hints']]):
            raise ValueError('Actual packing environment/concrete-owner evidence differs')
    return environment


def evaluate(results,*,sizes):
    value=evaluate_base(results,validate_environment=validator(sizes))
    buffers=[result['buffer_packing_observation']['native_cache_buffers'] for result in results]
    identity=lambda rows:[(row['backend'],row['reported_size_mib'],row['priority_hint']) for row in rows]
    if any(identity(rows)!=identity(buffers[0]) for rows in buffers):
        raise ValueError('Cache logical sizes/backend/priority differ, not only packing')
    owners=lambda rows:[row['backing_owners'] for row in rows]
    if owners(buffers[0])==owners(buffers[1]):raise ValueError('Declared packing topology did not change')
    if len(results)==4 and (owners(buffers[0])!=owners(buffers[3]) or owners(buffers[1])!=owners(buffers[2])):
        raise ValueError('Same-arm allocation topology changed across positions')
    return {**value,'qualified':value['qualified'] and value['first_pair_admits_second'],
        'packing_sizes_bytes':sizes,'cache_backing_owners_by_position':[owners(rows) for rows in buffers],
        'treatment':'Only existing Vulkan suballocation limit changes; same binary/high KV priority/zero-blocktime/sampler/model settings.',
        'physical_page_recovery_or_memory_savings_proven':False,'automatic_public_promotion':False}
