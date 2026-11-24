"""Bounded CPU arithmetic witness on saved synthetic inputs; no GPU/native imports."""
import math
from pathlib import Path
import struct

from analyze_attention_capture import analyze


def f32(value):
    return struct.unpack('<f',struct.pack('<f',value))[0]


def f16(value):
    try:return struct.unpack('<e',struct.pack('<e',float(value)))[0]
    except OverflowError:return math.copysign(float('inf'),value)


def scaled_dot(acc,query_scale,key_scale):
    # Mirror the proposed shader operation; Sf still has its original ACC_TYPE.
    return f16(f32(f32(float(acc)*query_scale)*key_scale))


def audit(capture):
    evidence=analyze(capture)
    query=struct.unpack('<512f',(capture/'step-0-before-query.bin').read_bytes())
    keys=(capture/'step-0-before-materialized-k-q8.bin').read_bytes()
    groups=[];all_partials=0;overflow=[]
    for b in range(4):
        for h in range(2):
            vals=[f32(v*0.125) for v in query[(h*4+b)*64:(h*4+b+1)*64]]
            quants=[];scales=[]
            for start in (0,32):
                qd=f32(max(abs(v) for v in vals[start:start+32])/127)
                inv=f32(1/qd) if qd else 0
                quants+=list(map(round,(f32(v*inv) for v in vals[start:start+32])))
                scales+=[f16(qd)]*32
            witnesses=[];maximum=0
            for row in range(12+b):
                for start in range(0,64,8):
                    block=row*68+(start//32)*34
                    kscale=struct.unpack_from('<e',keys,block)[0]
                    kq=struct.unpack_from('<8b',keys,block+2+start%32)
                    acc=sum(q*k for q,k in zip(quants[start:start+8],kq));all_partials+=1
                    maximum=max(maximum,abs(acc))
                    if not math.isfinite(f16(acc)):
                        witness=dict(batch=b,head=h,key_row=row,component_start=start,integer_partial=acc,
                            query_quants=quants[start:start+8],key_quants=list(kq),
                            stored_query_scale=scales[start],stored_key_scale=kscale,
                            scaled_F32=f32(f32(acc*scales[start])*kscale),scaled_then_F16=scaled_dot(acc,scales[start],kscale))
                        witnesses.append(witness);overflow.append(witness)
            groups.append(dict(batch=b,head=h,max_abs_integer_partial=maximum,overflow_partials=len(witnesses)))
    return dict(input_snapshots_verified=evidence['input_tensors_byte_verified'],partial_dot_checks=all_partials,
        overflowing_raw_F16_conversions=len(overflow),groups_with_overflow=sum(g['overflow_partials']>0 for g in groups),
        groups=groups,witnesses=overflow,scaled_witnesses_finite=all(math.isfinite(w['scaled_then_F16']) for w in overflow),
        limits='Offline arithmetic witness, not internal GPU value tracing. Four groups overflow; five output groups failed. Do not claim full causal coverage before native validation.',
        changed_accumulator_precision=False,model_acceptance=False)
