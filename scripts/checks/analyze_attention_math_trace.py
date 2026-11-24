"""Decode saved active-partition arithmetic and compare independent CPU stages."""
import hashlib
import math
import struct

from audit_rotation_capture import f32,hadamard


def f16(value):return struct.unpack('<e',struct.pack('<e',value))[0]
def floats(words):return struct.unpack('<'+str(len(words))+'f',struct.pack('<'+str(len(words))+'I',*words))
def signed(word):return struct.unpack('<i',struct.pack('<I',word))[0]


def tree(values,rounding):
    result=list(values);step=1
    while step<len(result):
        previous=result;result=[rounding(v+previous[i^step]) for i,v in enumerate(previous)];step*=2
    return result[0]


def decode(raw):
    if len(raw)!=128*1024:raise ValueError('Exact declared arithmetic extent required')
    w=struct.unpack('<32768I',raw)
    if w[1] not in (1,2) or w[:1]+w[2:16]!=(0x41544d31,8,2,8,32,8,4,64,256,256,4,64,256,32768,1):raise ValueError('Unknown attention trace ABI/geometry')
    used=set(range(16))|set(range(16,2064))|set(range(3072,3330))
    for key in range(14):used.update(range(2304+8*key,2304+8*key+8));used.update(range(4096+key*1024,4096+(key+1)*1024))
    if w[1]==2:used.update(range(20000,22080));used.update(range(23040,25088))
    if any(v for i,v in enumerate(w) if i not in used):raise ValueError('Unexpected arithmetic output writes')
    query=[];scores=[];pv=[]
    for c in range(256):
        at=16+c*8;a= floats(w[at:at+7]);q=signed(w[at+7])
        if not all(math.isfinite(v) for v in a) or q!=a[5] or not -127<=q<=127:raise ValueError('Invalid stored query arithmetic')
        query.append(dict(component=c,input=a[0],amax=a[1],scale=a[2],inverse=a[3],normalized=a[4],rounded=a[5],stored_scale=a[6],quant=q))
    for key in range(14):
        at=2304+key*8;a=floats(w[at:at+7])
        if w[at+7]!=key or not all(math.isfinite(v) for v in a):raise ValueError('Invalid visible-key arithmetic')
        scores.append(dict(key=key,raw=a[0],masked=a[1],local_max=a[2],exp_f32=a[3],probability=a[4],local_sum_after=a[5],initial_rescale=a[6]))
        pv.append([floats(w[4096+(key*256+c)*4:4100+(key*256+c)*4]) for c in range(256)])
    result=dict(abi=w[1],query=query,scores=scores,pv=pv,final_numerator=floats(w[3072:3328]),final_sum=floats(w[3328:3329])[0],final_max=floats(w[3329:3330])[0])
    if w[1]==2:result.update(rescaled=[floats(w[20000+j*256:20000+(j+1)*256]) for j in range(8)],
        rescale_statistics=[floats(w[22048+j*4:22052+j*4]) for j in range(8)],reduced=[floats(w[23040+j*256:23040+(j+1)*256]) for j in range(8)])
    return result


def analyze(folder):
    capture=folder/'capture';raw=(capture/'attention-arithmetic.bin').read_bytes();r=decode(raw)
    q_input=struct.unpack('<65536f',(capture/'attention-query.bin').read_bytes())[10240:10496]
    K=(capture/'write-0-part-1-layer-0-which-0-GPU-packed.bin').read_bytes()
    V=(capture/'write-0-part-1-layer-0-which-1-GPU-packed.bin').read_bytes()
    def block(data,key,b):return struct.unpack_from('<e32b',data,key*544+(8+b)*34)
    for c,q in enumerate(r['query']):
        expected=f32(q_input[c]*.125);block_values=[f32(v*.125) for v in q_input[c//32*32:c//32*32+32]]
        if (q['input']!=expected or q['amax']!=max(map(abs,block_values)) or q['scale']!=f32(q['amax']/127) or
                q['stored_scale']!=f16(q['scale']) or q['normalized']!=f32(expected*q['inverse'])):
            raise ValueError('Query arithmetic does not reconcile to actual F32 input/shared scale')
    score_errors=[];pv_product_mismatches=0;pv_add_mismatches=0;pv_fused_add_mismatches=0;before=[[0.0]*256 for _ in range(8)]
    score_from_actual_query=[];V_dequant=[]
    for key,row in enumerate(r['scores']):
        contributions=[];values=[]
        for b in range(8):
            kd,*ks=block(K,key,b);vd,*vs=block(V,key,b);values.extend(f32(vd*v) for v in vs)
            acc=sum(ks[j]*r['query'][b*32+j]['quant'] for j in range(32))
            contributions.append(f32(f32(acc*r['query'][b*32]['stored_scale'])*kd))
        # D-lane reduction order is XOR4,2,1.
        reduced=list(contributions)
        for step in (4,2,1):reduced=[f32(x+reduced[i^step]) for i,x in enumerate(reduced)]
        score_from_actual_query.append(reduced[0]);score_errors.append(abs(reduced[0]-row['raw']))
        if row['raw']!=row['masked'] or row['probability']!=f16(row['exp_f32']):raise ValueError('Visible score/probability stores differ')
        for c,(val,product,half_product,after) in enumerate(r['pv'][key]):
            if val!=f16(values[c]) or product!=f32(row['probability']*val):raise ValueError('Observed V/product differs from cache/probability')
            if half_product!=f16(product):pv_product_mismatches+=1
            if after!=f16(before[key%8][c]+half_product):pv_add_mismatches+=1
            if after!=f16(before[key%8][c]+product):pv_fused_add_mismatches+=1
            before[key%8][c]=after
        V_dequant.append(values)
    if max(score_errors)>2e-7:raise ValueError('Stored shared query/K quanta do not reconstruct actual scores')
    # Reconstruct observed half rescale/reduction using actual local maxima.
    local_max=[r['scores'][j]['local_max'] for j in range(8)];numerator=[]
    for c in range(256):
        rescaled=[f16(before[j][c]*f16(f32(math.exp(local_max[j]-r['final_max'])))) for j in range(8)]
        numerator.append(tree(rescaled,f16))
    numerator_errors=[abs(a-b) for a,b in zip(numerator,r['final_numerator'])]
    split=struct.unpack('<264192f',(capture/'attention-split-partials.bin').read_bytes());offset=256*(16*(4*2)+8)
    stored=split[offset:offset+256];first_lane_mismatches=sum(a!=b for a,b in zip(r['final_numerator'],stored))
    if r['final_sum']!=split[262144+32*8+8] or r['final_max']!=split[262144+32*8+24]:raise ValueError('Traced softmax statistics differ from split stores')
    all_lane_reconstruction=None
    if r['abi']==2:
        reduced=[tree([r['rescaled'][j][c] for j in range(8)],f16) for c in range(256)]
        if any(tuple(lane)!=stored for lane in r['reduced']) or any(a!=b for a,b in zip(reduced,stored)):
            raise ValueError('All-lane half reduction does not reconstruct stored numerator')
        all_lane_reconstruction=True
    # Saved actual score/probability values permit separate F32-PV reconstructions.
    M=r['final_max'];f32_mass=[f32(math.exp(row['raw']-M)) for row in r['scores']];mass=sum(f32_mass)
    f32_values=[f32(sum(w*v[c]/mass for w,v in zip(f32_mass,V_dequant))) for c in range(256)]
    local_mass=[row['probability']*math.exp(row['local_max']-M) for row in r['scores']];total=sum(local_mass)
    widened_PV=[f32(sum(w*f16(v[c])/total for w,v in zip(local_mass,V_dequant))) for c in range(256)]
    final=struct.unpack('<65536f',(capture/'full-builder-queries-16-span-256-GPU-attention-0.bin').read_bytes())[10240:10496]
    ref=struct.unpack('<65536f',(capture/'full-builder-queries-16-span-256-CPU-attention.bin').read_bytes())[10240:10496]
    return dict(state='actual_attention_arithmetic_observed_not_native_correction',trace_sha256=hashlib.sha256(raw).hexdigest(),
        query=r['query'],scores=r['scores'],pv=r['pv'],final_numerator=list(r['final_numerator']),final_sum=r['final_sum'],final_max=r['final_max'],
        actual_shared_query_reconstructs_scores_max_error=max(score_errors),half_product_mismatches=pv_product_mismatches,half_post_add_mismatches=pv_add_mismatches,
        half_fused_post_add_mismatches=pv_fused_add_mismatches,trace_abi=r['abi'],first_lane_vs_actual_store_mismatches=first_lane_mismatches,
        all_lanes_reduction_reconciled=all_lane_reconstruction,
        half_rescale_reduction_reconstruction_max_error=max(numerator_errors),actual_final_component129=final[129],reference_final_component129=ref[129],
        offline_actual_scores_F32_PV_component129=hadamard(f32_values,64)[129],offline_keep_probability_and_V_narrowing_F32_PV_component129=hadamard(widened_PV,64)[129],
        limits='Actual traced kernel operands/partial arithmetic, same-input last dispatch. Offline F32 reconstructions are diagnostic mechanisms, not a native pass, a full-error budget or model/ejection acceptance. Query/cache types, stored scales and original0.002 gate remain unchanged.')
