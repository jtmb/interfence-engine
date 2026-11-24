"""Read bounded synthetic GPU captures; reconstruct inputs without native libraries."""
import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct

from analyze_q8_attention import input_value, reference_values


def fnv(data):
    value=1469598103934665603
    for byte in data:value=((value^byte)*1099511628211)&((1<<64)-1)
    return value


def q8_row(which,row):
    if row>=16:return bytes(68)
    values=[round(input_value(which,row,c)*64) for c in range(64)]
    return b''.join(struct.pack('<e',1/64)+bytes(v&255 for v in values[start:start+32]) for start in (0,32))


def expected_inputs(expanded=False):
    query=struct.pack('<512f',*((i*3%29-14)/128 for i in range(512)))
    mask=b''.join(struct.pack('<e',0 if r<12+b else float('-inf')) for b in range(4) for r in range(32))
    selected=list(range(0,32,2))+[400000,(128*2**20)//68-1]
    if expanded:selected.append(650000)
    result={'query':query,'mask':mask,'write-ids':struct.pack('<'+str(len(selected))+'q',*selected),
        'gather-ids':struct.pack('<'+str(len(selected))+'i',*selected)}
    for which,name in enumerate(('k','v')):
        result['write-'+name]=struct.pack('<'+str(64*len(selected))+'f',*(input_value(which,r,c) for r in range(len(selected)) for c in range(64)))
        result['materialized-'+name+'-f32']=struct.pack('<2048f',*(input_value(which,r,c) if r<16 else 0 for r in range(32) for c in range(64)))
        result['materialized-'+name+'-q8']=b''.join(q8_row(which,r) for r in range(32))
        padded=bytearray(4284)
        for r in range(16):padded[r*136:r*136+68]=q8_row(which,r)
        result['padded-'+name+'-q8']=bytes(padded)
    return result


def analyze(root,step=0):
    if step not in (0,512,1024):raise ValueError('Unknown declared Q8 lifecycle capture step')
    expected=expected_inputs(expanded=step>0);checks=[];seen={};outputs={}
    for phase in ('before','after'):
        names=list(expected) if phase=='after' else [n for n in expected if not n.startswith('padded-')]
        if phase=='after':names+=['output-padded-q8','output-materialized-q8','output-materialized-f32']
        for name in names:
            stem=f'step-{step}-{phase}-{name}';meta_path=root/(stem+'.json');bin_path=root/(stem+'.bin')
            raw=meta_path.read_bytes();metadata=json.loads(raw)
            if bin_path.stat().st_size>1024*1024:raise ValueError('Capture exceeds declared byte ceiling')
            data=bin_path.read_bytes()
            if (metadata.get('step')!=step or metadata.get('phase')!=phase or metadata.get('name')!=name or
                    type(metadata.get('bytes')) is not int or metadata['bytes']!=len(data) or fnv(data)!=metadata.get('actual_hash')):
                raise ValueError('Capture metadata/bytes/hash differs')
            if name in expected:
                if (metadata.get('reference_present') is not True or metadata.get('matches') is not True or
                        fnv(expected[name])!=metadata.get('expected_hash') or data!=expected[name]):
                    raise ValueError('GPU input differs from independent reconstructed byte oracle: '+stem)
                if name.startswith('padded-') and (metadata.get('ne')!=[64,32,1,1] or metadata.get('nb',[0,0])[1]!=136):
                    raise ValueError('Padded Q8 layout changed')
                if phase=='after' and name in seen and seen[name]!=data:raise ValueError('Read-only input changed during graph')
                if phase=='before':seen[name]=data
            else:
                if len(data)!=2048 or metadata.get('reference_present') is not False:raise ValueError('Output extent/oracle marker invalid')
                outputs[name]={'sha256':hashlib.sha256(data).hexdigest(),'values':list(struct.unpack('<512f',data))}
            checks.append(dict(name=name,phase=phase,bytes=len(data),binary_sha256=hashlib.sha256(data).hexdigest(),
                metadata_sha256=hashlib.sha256(raw).hexdigest(),input_exactly_reproduced=name in expected))
    return dict(input_tensors_byte_verified=sum(c['input_exactly_reproduced'] for c in checks),
        readonly_inputs_unchanged=len(seen),output_tensors_captured=len(outputs),
        captured_bytes=sum(c['bytes'] for c in checks),checks=checks,outputs=outputs,
        all_input_bytes_reproduce=True,attention_acceptance=False,model_acceptance=False,
        limitations=['Readback verifies API-visible bytes before/after the graph, not what a shader descriptor or instruction actually read.',
            'Successful byte readback alone does not validate graph ordering, pipeline bindings, dispatch or attention results.',
            'These are fixed bounded synthetic inputs, not real-model tensors or an ejection-prevention result.'])


def analyze_single_op(text):
    pattern=re.compile(r'^SINGLE_ATTN_REFERENCE path=(padded-q8|materialized-q8|materialized-f32) '
        r'b=(\d+) h=(\d+) c=(\d+) actual=(\S+) expected=(\S+)$')
    expected=reference_values();paths={p:{} for p in ('padded-q8','materialized-q8','materialized-f32')}
    for line in text.splitlines():
        if not line.startswith('SINGLE_ATTN_REFERENCE '):continue
        match=pattern.fullmatch(line)
        if not match:raise ValueError('Malformed single-op trace')
        name,b,h,c,actual,reference=match.groups();key=tuple(map(int,(b,h,c)))
        actual,reference=float(actual),float(reference)
        if (key not in expected or key in paths[name] or not math.isfinite(actual) or
                abs(reference-expected[key][0])>1e-9):raise ValueError('Invalid/duplicate single-op numeric witness')
        paths[name][key]=actual
    result={}
    for name,values in paths.items():
        if set(values)!=set(expected):raise ValueError('Complete512-scalar witness required for every path')
        errors={key:abs(values[key]-expected[key][0]) for key in values}
        bad=[key for key,error in errors.items() if error>0.002]
        first=bad[0] if bad else None
        result[name]=dict(scalars=512,failed=len(bad),max_absolute_error=max(errors.values()),
            first_bad_coordinate=list(first) if first else None,
            first_bad_actual=values[first] if first else None,first_bad_expected=expected[first][0] if first else None)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('capture_dir',type=Path)
    parser.add_argument('--output',type=Path,required=True);args=parser.parse_args();result=analyze(args.capture_dir)
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k not in ('checks','outputs')},indent=2))


if __name__=='__main__':main()
