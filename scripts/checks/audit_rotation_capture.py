"""Independent saved-byte rotation and Q8 rounding witness; no GPU/native imports."""
import hashlib
import math
import struct


def f32(v):return struct.unpack('<f',struct.pack('<f',v))[0]


def value(which,row,c):return 127/64 if c%32==0 else ((row*31+c*7+which*19)%253-126)/64


def rotated(which,row,width=256,heads=2):
    n=64 if which else width;data=[value(which,row,c) for c in range(width*heads)];result=[]
    for block in range(0,len(data),n):
        for i in range(n):result.append(f32(sum((-1 if (i&j).bit_count()%2 else 1)*data[block+j] for j in range(n))/math.sqrt(n)))
    return result


def quantize(data,even=False):
    if len(data)%32:raise ValueError('Complete Q8 blocks required')
    raw=bytearray();ties=[]
    for block in range(0,len(data),32):
        values=data[block:block+32];scale=f32(max(map(abs,values))/127);inv=f32(1/scale) if scale else 0
        quants=[]
        for i,v in enumerate(values):
            x=f32(v*inv);away=math.floor(x+0.5) if x>=0 else math.ceil(x-0.5)
            if abs(x)%1==0.5:ties.append(dict(component=block+i,scaled_value=x,round_away=away,round_even=round(x)))
            quants.append(round(x) if even else away)
        raw+=struct.pack('<e32b',scale,*quants)
    return bytes(raw),ties


def analyze(folder):
    capture=folder/'capture';snapshots=[]
    for i in range(22):
        path=capture/f'write-0-16-prequant-{i}.bin';raw=path.read_bytes()
        if len(raw)!=16*512*4:raise ValueError('Exact bounded rotation input capture required')
        actual=struct.unpack('<8192f',raw);expected=[v for row in range(16) for v in rotated(i%2,row)]
        if actual!=tuple(expected):raise ValueError('GPU prequant rotation values differ from independent Hadamard')
        snapshots.append(dict(index=i,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),all_F32_values_exact=True))
    stem=capture/'failed-layer-0-which-0-cell-1';actual=stem.with_name(stem.name+'-actual.bin').read_bytes();cpu=stem.with_name(stem.name+'-CPU-reference.bin').read_bytes()
    if len(actual)!=544 or len(cpu)!=544:raise ValueError('Exact complete first failing packed row required')
    away,ties=quantize(rotated(0,1));even,_=quantize(rotated(0,1),even=True)
    if cpu!=away:raise ValueError('Independent half-away Q8 oracle differs from native CPU reference')
    differences=[dict(byte=i,actual=a,CPU_reference=b) for i,(a,b) in enumerate(zip(actual,cpu)) if a!=b]
    arithmetic=[];data=rotated(0,1)
    for item in differences:
        block,offset=divmod(item['byte'],34)
        if offset<2:raise ValueError('Scale divergence needs a separate arithmetic investigation')
        c=block*32+offset-2;amax=max(map(abs,data[block*32:block*32+32]));scale=f32(amax/127);inv=f32(1/scale) if scale else 0
        arithmetic.append(dict(component=c,prequant_value=data[c],block_amax=amax,CPU_scale_f32=scale,CPU_inverse_f32=inv,
            CPU_normalized_f32=f32(data[c]*inv),GPU_quant=struct.unpack_from('<b',actual,item['byte'])[0],CPU_quant=struct.unpack_from('<b',cpu,item['byte'])[0]))
    return dict(state='saved_arithmetic_witness_not_native_fix',GPU_prequant_snapshots=snapshots,F32_values_exact=22*8192,
        CPU_packed_row_independently_reproduced=True,actual_matches_ties_even=actual==even,actual_differs_from_half_away=actual!=away,
        packed_byte_differences=differences,halfway_values=ties,divergent_component_arithmetic=arithmetic,
        limits='One captured key-row witness. No exact halfway cases occur here; ties-to-even does not reproduce GPU bytes. GPU internal division/reciprocal/round intermediates are unobserved. Rotation itself is exact for every captured K/V input; no exact quantizer cause/fix, broader qualification or model/ejection acceptance from this audit.')


def hadamard(data,n):
    if not n or len(data)%n:raise ValueError('Complete Hadamard groups required')
    return [f32(sum((-1 if (i&j).bit_count()%2 else 1)*data[at+j] for j in range(n))/math.sqrt(n))
        for at in range(0,len(data),n) for i in range(n)]


def dequantized(which,row):
    raw,_=quantize(rotated(which,row));values=[]
    for at in range(0,len(raw),34):
        scale,*qs=struct.unpack_from('<e32b',raw,at);values.extend(f32(scale*q) for q in qs)
    return values


def attention_coordinate(index,count=16):
    """Independent F32-query/Q8-cache reference for the pinned captured geometry."""
    b,within=divmod(index,4096);h,c=divmod(within,256)
    if not 0<=b<count:raise ValueError('Captured attention coordinate out of bounds')
    query=hadamard([(((h*count+b)*256+j)*3%29-14)/128 for j in range(256)],256)
    keys=[dequantized(0,row)[(h//8)*256:(h//8+1)*256] for row in range(min(12+b,16))]
    vals=[dequantized(1,row)[(h//8)*256:(h//8+1)*256] for row in range(len(keys))]
    weights=[sum(a*q for a,q in zip(key,query))*.125 for key in keys];top=max(weights)
    weights=[math.exp(w-top) for w in weights];total=sum(weights)
    group=c//64*64
    mixed=[f32(sum(w*val[j]/total for w,val in zip(weights,vals))) for j in range(group,group+64)]
    return hadamard(mixed,64)[c%64]


def analyze_reciprocal(folder):
    """Admit exact packed correction separately from the still-failed numeric gate."""
    capture=folder/'capture';snapshots=[];packed=[];attention=[]
    for i in range(22):
        p=capture/f'write-0-16-prequant-{i}.bin';raw=p.read_bytes()
        if len(raw)!=32768 or struct.unpack('<8192f',raw)!=tuple(v for row in range(16) for v in rotated(i%2,row)):
            raise ValueError('Reciprocal diagnostic prequant inputs changed')
        snapshots.append(dict(name=p.name,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    for part,layers in ((0,10),(1,1)):
        for layer in range(layers):
            for which in (0,1):
                tag=f'write-0-part-{part}-layer-{layer}-which-{which}'
                raw=(capture/(tag+'-GPU-packed.bin')).read_bytes();cpu=(capture/(tag+'-CPU-packed.bin')).read_bytes()
                expected=b''.join(quantize(rotated(which,row))[0] for row in range(16))
                if raw!=expected or cpu!=expected:raise ValueError('Reciprocal candidate packed rows differ from independent Q8 reference')
                packed.append(dict(name=tag,bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest()))
    ref_raw=(capture/'full-builder-queries-16-span-256-CPU-attention.bin').read_bytes()
    if len(ref_raw)!=262144:raise ValueError('Complete native full-builder reference required')
    expected=struct.unpack('<65536f',ref_raw)
    for i in range(11):
        p=capture/f'full-builder-queries-16-span-256-GPU-attention-{i}.bin';raw=p.read_bytes()
        if len(raw)!=len(ref_raw):raise ValueError('Incomplete captured native attention output')
        data=struct.unpack('<65536f',raw)
        if not all(math.isfinite(v) for v in data):raise ValueError('Nonfinite attention output')
        errors=[abs(float(a)-e) for a,e in zip(data,expected)];bad=[j for j,error in enumerate(errors) if error>0.002]
        if bad!=[10369]:raise ValueError('Unexpected reciprocal diagnostic failure coordinate set')
        independently_expected=attention_coordinate(bad[0])
        if independently_expected!=expected[bad[0]]:raise ValueError('Independent failing-coordinate attention oracle differs')
        attention.append(dict(output=i,sha256=hashlib.sha256(raw).hexdigest(),checked_scalars=len(data),outside_tolerance=len(bad),
            first_index=bad[0],actual=data[bad[0]],CPU_reference=expected[bad[0]],independent_CPU_reference=independently_expected,max_abs_error=max(errors)))
    return dict(state='packed_correction_observed_attention_gate_FAILED_not_qualification',prequant_snapshots=snapshots,
        prequant_F32_values_exact=180224,packed_tensors=packed,packed_bytes_exact=sum(p['bytes'] for p in packed),
        first_original_packed_byte_corrected=True,attention_outputs=attention,native_attention_absolute_tolerance=0.002,
        total_attention_scalars_checked=sum(a['checked_scalars'] for a in attention),total_outside_tolerance=sum(a['outside_tolerance'] for a in attention),
        limits='Instrumented retained-output diagnostic with quantizer trace disabled; all initial packed cache rows match independent CPU bytes, but one attention scalar per layer fails the unchanged0.002 gate. No readonly/growth/restore/sparse/model/HTTP acceptance. Internal attention/query arithmetic is unobserved; do not raise tolerance or relabel the original failed candidate a pass.')
