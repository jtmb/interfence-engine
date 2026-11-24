"""Read actual saved Q8 shader arithmetic; no GPU/native execution."""
import hashlib
import math
import struct

from audit_rotation_capture import f32,rotated,quantize


def runtime_fp16_controls(raw):
    """Reproduce the pinned native pipeline's two supported FP16 controls exactly."""
    if len(raw)<20 or len(raw)%4:raise ValueError('Complete compiled SPIR-V required')
    words=list(struct.unpack('<'+str(len(raw)//4)+'I',raw))
    if words[0]!=0x07230203:raise ValueError('SPIR-V magic differs')
    pos=5;cap=ext=execution=5;entry=0
    while pos<len(words):
        op=words[pos]&0xffff;size=words[pos]>>16
        if not size or pos+size>len(words):raise ValueError('Malformed SPIR-V instruction')
        if op==17:cap=ext=pos+size
        elif op==10:ext=pos+size
        elif op==15:
            if size<3:raise ValueError('Missing entrypoint ID')
            entry=words[pos+2];execution=pos+size
        elif op in (16,331):execution=pos+size
        elif entry:break
        pos+=size
    if not entry:raise ValueError('Compiled shader entrypoint required')
    words[execution:execution]=[(4<<16)|16,entry,4462,16]
    words[execution:execution]=[(4<<16)|16,entry,4459,16]
    name=b'SPV_KHR_float_controls\0';name+=bytes((-len(name))%4)
    words[ext:ext]=[((1+len(name)//4)<<16)|10,*struct.unpack('<'+str(len(name)//4)+'I',name)]
    words[cap:cap]=[(2<<16)|17,4467]
    words[cap:cap]=[(2<<16)|17,4464]
    return struct.pack('<'+str(len(words))+'I',*words)


def decode(raw):
    if len(raw)!=4096:raise ValueError('Exact bounded Q8 trace extent required')
    words=struct.unpack('<1024I',raw)
    if words[:8]!=(0x51543831,1,608,19,512,16,32,8) or any(words[264:]):raise ValueError('Unknown trace ABI/first-block geometry or extra writes')
    rows=[];source=rotated(0,1)[96:128];amax=max(map(abs,source));d=f32(amax/127);inv=f32(1/d)
    for j in range(32):
        at=8+j*8
        if words[at]!=j:raise ValueError('Missing or reordered Q8 trace component')
        values=struct.unpack('<6f',struct.pack('<6I',*words[at+1:at+7]));a,scale,inverse,value,x,rounded=values
        q=struct.unpack('<i',struct.pack('<I',words[at+7]))[0]
        if (not all(math.isfinite(v) for v in values) or a!=amax or scale!=d or value!=source[j] or
                x!=f32(value*inverse) or rounded!=q or not -127<=q<=127):raise ValueError('Actual trace operands/result do not reconcile')
        expected_x=f32(value*inv);expected_q=math.floor(expected_x+.5) if expected_x>=0 else math.ceil(expected_x-.5)
        rows.append(dict(component=96+j,GPU_amax=a,GPU_scale=scale,GPU_inverse=inverse,CPU_inverse=inv,
            GPU_input=value,GPU_normalized=x,CPU_normalized=expected_x,GPU_rounded=rounded,GPU_quant=q,CPU_quant=expected_q,
            GPU_inverse_bits=words[at+3],CPU_inverse_bits=struct.unpack('<I',struct.pack('<f',inv))[0]))
    return rows


def analyze(folder,baseline_spv):
    raw=(folder/'capture/quantizer-intermediates.bin').read_bytes();rows=decode(raw)
    actual=(folder/'capture/failed-layer-0-which-0-cell-1-actual.bin').read_bytes();expected=(folder/'capture/failed-layer-0-which-0-cell-1-CPU-reference.bin').read_bytes()
    independently_expected,_=quantize(rotated(0,1))
    if expected!=independently_expected or len(actual)!=544:raise ValueError('Original packed witness differs')
    for row in rows:
        q=struct.unpack_from('<b',actual,3*34+2+row['component']-96)[0]
        if q!=row['GPU_quant']:raise ValueError('Trace does not match actual stored Q8 bytes')
    stock=(folder/'quant-trace/set_rows_f32_q8_0_i64.spv').read_bytes()
    if stock!=runtime_fp16_controls(baseline_spv):raise ValueError('Runtime stock shader differs from exact existing FP16-control construction')
    differences=[r for r in rows if r['GPU_quant']!=r['CPU_quant']]
    if len(differences)!=1 or differences[0]['component']!=120:raise ValueError('Captured first packed difference does not reconcile')
    return dict(state='actual_GPU_reciprocal_divergence_observed_not_a_fix',trace_sha256=hashlib.sha256(raw).hexdigest(),
        runtime_stock_SPIRV_matches_compiled_baseline_plus_existing_FP16_controls=True,
        compiled_baseline_sha256=hashlib.sha256(baseline_spv).hexdigest(),runtime_stock_sha256=hashlib.sha256(stock).hexdigest(),
        all_input_amax_scale_bits_match_CPU=True,
        first_diverging_stage='F32 reciprocal of the matching F32 scale',rows=rows,divergent_quantum=differences[0],
        reciprocal_ULP_delta=differences[0]['GPU_inverse_bits']-differences[0]['CPU_inverse_bits'],
        limits='Instrumented real SET_ROWS shader, separate4096-byte BDA output; same failed packed byte as previous controls. This observes the reciprocal error in the diagnostic, not every uninstrumented native instruction, a universal driver bug, model quality or an ejection fix.')
