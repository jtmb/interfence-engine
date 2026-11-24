"""Read saved native attention I/O and split results; no native/GPU execution."""
import hashlib
import json
import math
import struct

from analyze_q8_quant_trace import runtime_fp16_controls
from audit_rotation_capture import analyze_reciprocal,dequantized,f32,hadamard


def tensor(raw,meta):
    dims=meta.get('ne');strides=meta.get('nb');kind=meta.get('type');size={0:4,1:2}.get(kind)
    if (not size or type(dims) is not list or type(strides) is not list or len(dims)!=4 or len(strides)!=4 or
            any(type(n) is not int or not 0<n<=131072 for n in dims) or
            any(type(n) is not int or n<0 or n%size for n in strides) or
            math.prod(dims)>1024*1024 or len(raw)!=meta.get('bytes') or len(raw)>4*2**20 or
            sum((n-1)*s for n,s in zip(dims,strides))+size>len(raw)):
        raise ValueError('Bounded typed attention tensor extent/strides required')
    def get(*coords):
        if len(coords)!=4 or any(type(c) is not int or not 0<=c<n for c,n in zip(coords,dims)):raise ValueError('Attention coordinate out of bounds')
        return struct.unpack_from('<f' if kind==0 else '<e',raw,sum(c*s for c,s in zip(coords,strides)))[0]
    return get


def reference(query,head,query_index):
    keys=[dequantized(0,row)[head//8*256:(head//8+1)*256] for row in range(min(12+query_index,16))]
    values=[dequantized(1,row)[head//8*256:(head//8+1)*256] for row in range(len(keys))]
    scores=[sum(k*q for k,q in zip(key,query))*.125 for key in keys];top=max(scores)
    mass=[math.exp(s-top) for s in scores];total=sum(mass);weights=[m/total for m in mass]
    mixed=[f32(sum(m*v[c]/total for m,v in zip(mass,values))) for c in range(256)]
    return dict(scores=scores,weights=weights,mixed=mixed,output=hadamard(mixed,64))


def split_result(raw,output,heads=16,queries=16,width=256,splits=4,head=8,query=2):
    if len(raw)!=(width+2)*heads*queries*splits*4:raise ValueError('Exact split-buffer layout required')
    data=struct.unpack('<'+str(len(raw)//4)+'f',raw);base=width*heads*queries*splits;rows=[];partials=[]
    for split in range(splits):
        at=width*(heads*(split+splits*query)+head);O=data[at:at+width]
        lm=base+2*heads*(split+splits*query)+head;L=data[lm];M=data[lm+heads]
        if not all(math.isfinite(v) for v in (*O,L,M)) or L<0:raise ValueError('Nonfinite/negative split statistics')
        partials.append((O,L,M));rows.append(dict(split=split,softmax_sum=L,softmax_max=M,output_numerator=list(O),
            nonzero_numerator_values=sum(v!=0 for v in O),numerator_exactly_F16=all(struct.unpack('<e',struct.pack('<e',v))[0]==v for v in O)))
    if not partials[0][1] or any(L or any(O) for O,L,M in partials[1:]):raise ValueError('Expected first14 visible keys in split0 only')
    normalized=[f32(v/partials[0][1]) for v in partials[0][0]]
    error=max(abs(a-b) for a,b in zip(normalized,output))
    if error>2e-7:raise ValueError('Existing split results do not reconstruct actual flash output')
    return dict(rows=rows,CPU_normalized_partial=normalized,max_difference_to_actual_flash=error,
        layout='Last same-input native attention dispatch, synchronized after complete graph; not internal per-key scores.')


def analyze(folder,compiled_spv,prior_folder):
    base=analyze_reciprocal(folder);capture=folder/'capture';text=(folder/'native.stderr.log').read_text();meta={};events=[]
    for line in text.splitlines():
        if line.startswith('STRATA_ATTN_TENSOR '):
            item=json.loads(line.split(' ',1)[1]);name=item['name']
            if name in meta:raise ValueError('Duplicate attention tensor capture')
            meta[name]=item
        if line.startswith('STRATA_ATTN_DIAGNOSTIC '):events.append(json.loads(line.split(' ',1)[1]))
    names=('attention-query','attention-mask','attention-output-before-inverse-V')
    if set(meta)!=set(names) or len(events)>256:raise ValueError('Exact bounded attention I/O evidence required')
    q=tensor((capture/(names[0]+'.bin')).read_bytes(),meta[names[0]])
    mask=tensor((capture/(names[1]+'.bin')).read_bytes(),meta[names[1]])
    out=tensor((capture/(names[2]+'.bin')).read_bytes(),meta[names[2]])
    if meta[names[0]]['ne']!=[256,16,16,1] or meta[names[1]]['ne']!=[256,16,1,1] or meta[names[2]]['ne']!=[256,16,16,1]:raise ValueError('Pinned first-builder geometry differs')
    for b in range(16):
        for h in range(16):
            expected=hadamard([(((h*16+b)*256+c)*3%29-14)/128 for c in range(256)],256)
            if any(q(c,b,h,0)!=v for c,v in enumerate(expected)):raise ValueError('Actual rotated query differs from independent transform')
        if any(mask(row,b,0,0)!=(0 if row<min(12+b,16) else -math.inf) for row in range(256)):raise ValueError('Actual native attention mask differs')
    prior_files=list((prior_folder/'capture').glob('*.bin'))
    if len(prior_files)!=78 or any(p.read_bytes()!=(capture/p.name).read_bytes() for p in prior_files):raise ValueError('Diagnostic changed prior inputs/cache/reference/final outputs')
    dispatch=[e for e in events if e['event']=='dispatch'];shaders={e['pipeline_id']:e for e in events if e['event']=='shader'}
    if len(dispatch)!=11:raise ValueError('Complete first write attention dispatches required')
    first=dispatch[0];shader=shaders[first['pipeline_id']]
    if (any(d['push_words']!=first['push_words'] or d['pipeline_id']!=first['pipeline_id'] or d['groups']!=[8,16,1] for d in dispatch) or
            shader['specialization']!=[256,8,32,256,256,0,8,4,64,0,2,0,8,8,34,34] or shader['push_bytes']!=128):raise ValueError('Selected native scalar pipeline/specialization changed')
    name=shader['shader_file']
    if '/' in name or '\\' in name:raise ValueError('Owned shader capture filename required')
    raw=(folder/'attention-pipeline'/name).read_bytes()
    if raw!=runtime_fp16_controls(compiled_spv):raise ValueError('Captured selected shader differs from exact existing compiled int8/FP16-control module')
    query=[q(c,2,8,0) for c in range(256)];ref=reference(query,8,2);actual=[out(c,8,2,0) for c in range(256)]
    final=struct.unpack('<65536f',(capture/'full-builder-queries-16-span-256-GPU-attention-0.bin').read_bytes())[10240:10496]
    inverted=hadamard(actual,64);rotation_error=max(abs(a-b) for a,b in zip(inverted,final))
    if rotation_error>2e-7 or final[129]!=0.16050532460212708 or ref['output'][129]!=0.16253657639026642:
        raise ValueError('Failing final output/independent inverse-V reconciliation changed')
    result=dict(state='attention_error_observed_before_inverse_V_not_qualification',rotated_query_F32_values_exact=65536,mask_values_exact=4096,
        preceding_packed_cache_bytes_exact=base['packed_bytes_exact'],all78_prior_captures_byte_identical=True,
        selected=dict(query=2,query_head=8,KV_head=1,final_component=129,actual_query=query,reference_scores=ref['scores'],reference_weights=ref['weights'],
            reference_before_inverse_V=ref['mixed'],actual_before_inverse_V=actual,max_flash_output_error=max(abs(a-b) for a,b in zip(actual,ref['mixed'])),
            independent_inverseV_vs_actual_final_max_error=rotation_error,final_actual=final[129],final_reference=ref['output'][129],final_absolute_error=abs(final[129]-ref['output'][129])),
        pipeline=dict(name=shader['name'],specialization=shader['specialization'],groups=first['groups'],push_words=first['push_words'],
            runtime_shader_sha256=hashlib.sha256(raw).hexdigest(),compiled_shader_sha256=hashlib.sha256(compiled_spv).hexdigest(),exact_existing_FP16_controls_reconciled=True),
        original_attention_gate_passed=False,limits='Retained-output diagnostic, unchanged kernels/inputs/numeric gates; actual query/mask/cache exact and inverse-V reconciles, but attention is still failed. Per-key GPU query quantization/scores/PV accumulations unobserved. No live-model memory/ejection or HTTP qualification.')
    partial=capture/'attention-split-partials.bin'
    if partial.exists():
        result['split_capture']=split_result(partial.read_bytes(),actual);result['state']='attention_error_already_in_existing_split_results_not_qualification'
    return result
