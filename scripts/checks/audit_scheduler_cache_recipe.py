"""Read a pinned historical native log into a bounded cache-only test recipe."""
import hashlib
import re
from decimal import Decimal


def extract(raw):
    if not raw or len(raw)>8*2**20:raise ValueError('Bounded saved native log required')
    text=raw.decode();fields={}
    for name in ('head_count','head_count_kv','key_length','value_length'):
        matches=re.findall(r'\S+\.attention\.'+name+r'\s+u32\s+=\s+(\d+)',text)
        if not matches or len(set(matches))!=1:raise ValueError('Missing/conflicting cache geometry: '+name)
        fields[name]=int(matches[0])
    caches=re.findall(r'llama_kv_cache: size\s*=\s*([0-9.]+) MiB\s*\(\s*(\d+) cells,\s*(\d+) layers,.*?K \(q8_0\).*?V \(q8_0\)',text)
    unique=[]
    for row in caches:
        value=(Decimal(row[0]),int(row[1]),int(row[2]))
        if value not in unique:unique.append(value)
    if len(unique)!=2:raise ValueError('Explicit target/draft cache records required; no guessed aggregation')
    unique.sort(reverse=True);width=fields['key_length'];kv_heads=fields['head_count_kv'];q_heads=fields['head_count']
    if fields['value_length']!=width or width%32 or not 0<width<=512 or not 0<kv_heads<=q_heads<=32 or q_heads%kv_heads:
        raise ValueError('Unsupported bounded test geometry')
    cells=unique[0][1]
    if unique[1][1]!=cells or not 1<=cells<=131072:raise ValueError('Cache capacity differs')
    for mib,count,layers in unique:
        if not 1<=layers<=64 or layers*2*(width*kv_heads//32*34)*cells!=round(mib*2**20):raise ValueError('Native Q8 dimensions do not reproduce announced capacity')
    total=sum(round(row[0]*2**20) for row in unique)
    if total>2*2**30:raise ValueError('Explicit aggregate test ceiling exceeded')
    rotations={}
    for name in ('k','v'):
        found=re.findall(r'llama_kv_cache: n_rot_'+name+r' = (\d+)',text)
        if not found or len(set(found))!=1:raise ValueError('Missing/conflicting rotation metadata')
        rotations['rotation_'+name]=int(found[0])
    if rotations!={'rotation_k':width,'rotation_v':64}:raise ValueError('Unsupported rotation recipe')
    return dict(target_layers=unique[0][2],draft_layers=unique[1][2],head_width=width,query_heads=q_heads,
        kv_heads=kv_heads,cells=cells,target_capacity_bytes=round(unique[0][0]*2**20),
        draft_capacity_bytes=round(unique[1][0]*2**20),total_capacity_bytes=total,
        **rotations,source_sha256=hashlib.sha256(raw).hexdigest(),weights_loaded=False,
        limitation='Saved-run cache geometry only; not a fresh real-model region census or full-context quality/performance test.')
