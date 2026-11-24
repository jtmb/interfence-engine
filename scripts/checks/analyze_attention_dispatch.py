"""Read captured SPIR-V ABI and actual host dispatch metadata; no GPU/native load."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from analyze_attention_capture import fnv


def inspect_spirv(raw):
    if len(raw)<20 or len(raw)%4 or len(raw)>8*2**20:raise ValueError('Invalid bounded SPIR-V extent')
    words=struct.unpack('<'+str(len(raw)//4)+'I',raw)
    if words[0]!=0x07230203:raise ValueError('SPIR-V magic mismatch')
    spec_ids=set();bindings=set();offsets={};pointers={};push_structs=set();floats={};vectors={};shuffle_types=[]
    at=5
    while at<len(words):
        count,opcode=words[at]>>16,words[at]&0xffff
        if not count or at+count>len(words):raise ValueError('Malformed SPIR-V instruction extent')
        args=words[at+1:at+count]
        if opcode==71 and len(args)>=3:
            if args[1]==1:spec_ids.add(args[2])
            if args[1]==33:bindings.add(args[2])
        if opcode==72 and len(args)>=4 and args[2]==35:offsets.setdefault(args[0],{})[args[1]]=args[3]
        if opcode==22:floats[args[0]]=args[1]
        if opcode==23:vectors[args[0]]=(args[1],args[2])
        if opcode==32:pointers[args[0]]=(args[1],args[2])
        if opcode==59 and args[2]==9:
            if args[0] not in pointers:raise ValueError('Unknown push pointer type')
            push_structs.add(pointers[args[0]][1])
        if opcode==346:shuffle_types.append(args[0])
        at+=count
    if len(push_structs)!=1:raise ValueError('One explicit attention push-constant struct required')
    layout=offsets.get(next(iter(push_structs)),{})
    if layout!={i:i*4 for i in range(32)}:raise ValueError('Shader push layout is not host128-byte/32-word ABI')
    if spec_ids!=set(range(16)) or bindings!=set(range(8)):raise ValueError('Shader specialization/binding ABI differs')
    widths=[]
    for type_id in shuffle_types:
        scalar,count=vectors.get(type_id,(type_id,1))
        if scalar in floats:widths.append({'component_bits':floats[scalar],'components':count})
    return dict(specialization_ids=sorted(spec_ids),binding_ids=sorted(bindings),
        push_member_offsets=[layout[i] for i in range(32)],shuffle_result_types=widths,
        sha256=hashlib.sha256(raw).hexdigest(),fnv_hash=fnv(raw))


def analyze_run(root,native_subgroup=64):
    result=json.loads((root/'result.json').read_text());events=[]
    for line in (root/'stderr.log').read_text().splitlines():
        if line.startswith('STRATA_ATTN_DIAGNOSTIC '):events.append(json.loads(line.split(' ',1)[1]))
    shaders={e['pipeline_id']:e for e in events if e['event']=='shader'}
    dispatches=[e for e in events if e['event']=='dispatch']
    if len(shaders)!=2 or len(dispatches)!=3 or len(result.get('rows',[]))!=3:raise ValueError('Complete three-path scalar dispatch evidence required')
    summaries=[]
    for dispatch,row in zip(dispatches,result['rows']):
        shader=shaders.get(dispatch['pipeline_id'])
        if shader is None:raise ValueError('Dispatch has no shader witness')
        raw=(root/'trace'/shader['shader_file']).read_bytes();abi=inspect_spirv(raw)
        if len(raw)!=shader['shader_bytes'] or fnv(raw)!=shader['shader_hash']:raise ValueError('Shader capture changed')
        spec=shader['specialization'];pc=dispatch['push_words'];bindings=dispatch['bindings']
        if len(spec)!=16 or len(pc)!=32 or len(bindings)!=8 or shader['push_bytes']!=128:raise ValueError('Native attention ABI changed')
        if dispatch['groups']!=[4,1,1] or pc[:14]!=[2,32,2,4,1,2,1,1,1,1,1,4,1,1]:raise ValueError('Attention geometry differs')
        if struct.unpack('<f',struct.pack('<I',pc[23]))[0]!=0.125 or pc[29:]!=[2,32,1]:raise ValueError('Scale/GQA/split policy differs')
        if spec[0:5]!=[128,2,32,64,64] or spec[6:8]!=[8,1] or spec[10]!=2:raise ValueError('Workgroup, mask or unapproved workaround changed')
        path=row['path'];stride=4 if path=='padded-q8' else (2 if path=='materialized-q8' else 16)
        extent=4284 if path=='padded-q8' else (2176 if path=='materialized-q8' else 8192)
        if pc[14:17]!=[64,1024,2048] or pc[17]!=stride or pc[20]!=stride:raise ValueError('Tensor stride constants differ')
        if [b['range'] for b in bindings]!=[2048,extent,extent,256,2048,2048,2048,2048]:raise ValueError('Descriptor ranges differ from captured tensors')
        used=[bindings[i] for i in (0,1,2,3,5)]
        for index,a in enumerate(used):
            for b in used[index+1:]:
                if a['buffer_id']==b['buffer_id'] and max(a['offset'],b['offset'])<min(a['offset']+a['range'],b['offset']+b['range']):
                    raise ValueError('Used attention descriptors overlap')
        actual=shader['required_subgroup'] or native_subgroup
        summaries.append(dict(path=path,specialization=spec,push_words=pc,
            descriptor_offsets=[b['offset'] for b in bindings],descriptor_ranges=[b['range'] for b in bindings],
            descriptor_reused=dispatch['descriptor_reused'],shader_abi=abi,
            actual_subgroup_contract=actual,specialized_subgroup=spec[8],subgroup_contract_matches=actual==spec[8],
            required_subgroup=shader['required_subgroup'],reference_failed=row['failed'],max_absolute_error=row['max_absolute_error']))
    return dict(state=result['state'],Job_retired=result.get('job_retired'),rows=summaries,
        native_subgroup=native_subgroup,native_subgroup_basis='Fresh physical properties; no required subgroup stage was requested and no varying-size flag is enabled.',
        limits='Host dispatch/compiled shader ABI evidence is not instruction tracing or broad model/driver qualification.')


def compare_subgroup_runs(before,after):
    if [r['path'] for r in before['rows']]!=[r['path'] for r in after['rows']]:
        raise ValueError('Compared paths differ')
    for a,b in zip(before['rows'],after['rows']):
        changed=[i for i,(x,y) in enumerate(zip(a['specialization'],b['specialization'])) if x!=y]
        if changed!=[8] or (a['specialized_subgroup'],b['specialized_subgroup'])!=(32,64):
            raise ValueError('Only declared subgroup32-to64 specialization may differ')
        for field in ('push_words','descriptor_offsets','descriptor_ranges','descriptor_reused','shader_abi','required_subgroup'):
            if a[field]!=b[field]:raise ValueError('Unapproved dispatch/shader change: '+field)
        if a['subgroup_contract_matches'] or not b['subgroup_contract_matches']:
            raise ValueError('Observed subgroup mismatch/correction not established')
    return dict(only_specialization_id_8_changed=True,shader_bytes_and_ABI_unchanged=True,
        push_constants_geometry_and_descriptors_unchanged=True,
        before_failures={r['path']:r['reference_failed'] for r in before['rows']},
        after_failures={r['path']:r['reference_failed'] for r in after['rows']},
        all_attention_passed=all(r['reference_failed']==0 for r in after['rows']))


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('run',type=Path)
    parser.add_argument('--native-subgroup',type=int,required=True);parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args();result=analyze_run(args.run,args.native_subgroup)
    with args.output.open('x') as f:json.dump(result,f,indent=2);f.write('\n')
    print(json.dumps({**{k:v for k,v in result.items() if k!='rows'},'rows':[{k:r[k] for k in ('path','specialized_subgroup','actual_subgroup_contract','subgroup_contract_matches','reference_failed')} for r in result['rows']]},indent=2))


if __name__=='__main__':main()
