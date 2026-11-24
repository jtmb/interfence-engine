"""Preserve unique Linux generated source/IR/log inputs, excluding reproducible compiler products."""
import hashlib,json,pathlib,tarfile
base=pathlib.Path(r'F:\Lean-AMD\generated');evidence=pathlib.Path(r'F:\Lean-AMD\evidence')
archive=evidence/'retired-linux-generated-inputs.tar.gz';receipt=evidence/'strata-linux-generated-preservation.json'
if archive.exists() or receipt.exists():raise RuntimeError('Preserve existing evidence')
files=[];kept=[]
for p in sorted(base.rglob('*')):
    if not p.is_file():continue
    if p.is_symlink():raise RuntimeError('Unexpected reparse input')
    data=p.read_bytes();digest=hashlib.sha256(data).hexdigest()
    compiled=p.suffix in ('.o','.so','.ninja_deps') or (not p.suffix and data[:4]==b'\x7fELF')
    entry={'path':str(p),'relative':p.relative_to(base).as_posix(),'bytes':len(data),'sha256':digest,'compilerProduct':compiled}
    files.append(entry)
    if not compiled:kept.append(entry)
with tarfile.open(archive,'w:gz') as t:
    for entry in kept:t.add(entry['path'],arcname=entry['relative'],recursive=False)
expected={x['relative']:x for x in kept}
with tarfile.open(archive,'r:gz') as t:
    actual={}
    for member in t:
        if not member.isfile():raise RuntimeError('Unexpected archive member')
        data=t.extractfile(member).read();actual[member.name]=hashlib.sha256(data).hexdigest()
    assert actual=={x:y['sha256'] for x,y in expected.items()},'Input preservation mismatch'
result=dict(owner='01a18130-9906-7300-bbbb-c95240186afe',root=str(base),archive=str(archive),archiveSHA256=hashlib.sha256(archive.read_bytes()).hexdigest(),archiveBytes=archive.stat().st_size,verified=True,files=files,
    regeneration='Preserved source/IR/ninja logs in this archive; original port source remains F:\\Strata-data\\lean-qwenflash-audit. build-extensions.sh/build-offload.py/probe-amd.sh and pinned Linux package provenance remain. No Lean runtime is rebuilt or resumed.',
    consumer='Minimal unique generated input and compiler-failure lineage; compiled products have no remaining consumer after explicit Lean retirement')
receipt.write_text(json.dumps(result,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='files'}))
