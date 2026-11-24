"""Copy registered native models into independent owned storage; never alter LM Studio."""
import argparse
import hashlib
import json
import os
from pathlib import Path, PureWindowsPath
import shutil

from model_library import MODEL_ROOT, LEGACY_ROOT, owned_profile

ROOT=Path(r'D:\Codex\strata')
WORK=ROOT/'model-library/2026-11-09-isolation'


def digest(path):
    with path.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def plan():
    catalog=json.loads((ROOT/'models.json').read_text('utf-8-sig'))
    assets={}
    for entry in catalog['models'].values():
        cfg=json.loads(Path(entry['profile']).read_text('utf-8-sig'))
        if cfg.get('engine')=='lmstudio':continue
        for arg in cfg.get('args',[]):
            if not isinstance(arg,str):continue
            try:relative=PureWindowsPath(arg).relative_to(LEGACY_ROOT)
            except ValueError:continue
            source=Path(arg)
            if source.is_file() and source.suffix.lower()=='.gguf':
                assets[str(source)]={'source':str(source),'destination':str(MODEL_ROOT/Path(*relative.parts)),
                    'bytes':source.stat().st_size,'mtime_ns':source.stat().st_mtime_ns}
    # The owner's selected IQ4_XS is an owned pending model too. Never copy/replay Q3.
    relative=Path('mradermacher/Qwopus3.8-27B-Coder-Flash-i1-GGUF/Qwopus3.8-27B-Coder-Flash.i1-IQ4_XS.gguf')
    source=Path(str(LEGACY_ROOT))/relative
    if source.is_file():assets[str(source)]={'source':str(source),'destination':str(MODEL_ROOT/relative),
        'bytes':source.stat().st_size,'mtime_ns':source.stat().st_mtime_ns}
    return list(assets.values())


def inactive():
    import psutil
    for process in psutil.process_iter(['name','cmdline']):
        name=(process.info['name'] or '').lower();argv=process.info['cmdline'] or []
        if name in ('llama-server.exe','strata.exe','strata-vision.exe','strata-vision-hip.exe') or (
                name in ('python.exe','pythonw.exe') and any('model_controller.py' in a for a in argv)):
            raise RuntimeError('A model/controller is active; storage/catalog change deferred')


def stage_runtime():
    descriptor=ROOT/'runtime/controller-source.json';before=descriptor.read_bytes();old=json.loads(before)
    if old.get('owner')!='CyberTiel managed OpenCode integration':raise RuntimeError('Controller source ownership differs')
    directory=ROOT/'runtime/model-library-2026-11-09'
    if directory.exists():raise RuntimeError('Existing model-library runtime deployment preserved')
    source=Path(__file__).resolve().parent
    expected_changes={'model_controller.py','routing_backend.py','guarded_qwen_backend.py',
                      'qwen36_allocation_guard.py','cybertiel_model.py','bonsai_model.py'}
    files={}
    for name,expected in old['files'].items():
        if Path(name).name!=name or Path(name).suffix!='.py':raise RuntimeError('Invalid previous source path')
        if digest(Path(old['directory'])/name)!=expected:raise RuntimeError('Current deployed source differs')
        data=(source/name).read_bytes()
        if hashlib.sha256(data).hexdigest()!=expected and name not in expected_changes:
            raise RuntimeError('Unrelated runtime source change: '+name)
        files[name]=data
    for name in ('model_library.py','backend_updates.py'):files[name]=(source/name).read_bytes()
    directory.mkdir()
    try:
        (directory/'controller-source.before.json').write_bytes(before)
        for name,data in files.items():
            (directory/name).write_bytes(data)
            if (directory/name).read_bytes()!=data:raise RuntimeError('Staged source differs')
        replacement={**old,'directory':str(directory),'files':{name:hashlib.sha256(data).hexdigest() for name,data in files.items()}}
        (directory/'controller-source.next.json').write_text(json.dumps(replacement,indent=2)+'\n')
        return descriptor,before,directory
    finally:
        pass  # Durable rollback/runtime, never disposable scratch.


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--copy',action='store_true')
    parser.add_argument('--activate',action='store_true')
    options=parser.parse_args()
    if options.copy and options.activate:parser.error('Copy/verify before a separate activation')
    assets=plan()
    if not options.copy and not options.activate:
        print(json.dumps({'assets':assets,'copy_bytes':sum(a['bytes'] for a in assets),
            'manifest':str(WORK/'assets.json'),'originals':'Preserved for LM Studio; independent copies, no links'},indent=2));return
    inactive()
    if options.copy:
        if WORK.exists():raise RuntimeError('Existing isolation receipt preserved')
        if shutil.disk_usage('F:\\').free-sum(a['bytes'] for a in assets)<15*2**30:
            raise RuntimeError('Keep 15 GiB on F after complete independent copies')
        WORK.mkdir(parents=True)
        try:
            (WORK/'plan.json').write_text(json.dumps(assets,indent=2)+'\n')
            for item in assets:
                source=Path(item['source']);destination=Path(item['destination'])
                if destination.exists():raise RuntimeError('Existing destination preserved: '+str(destination))
                destination.parent.mkdir(parents=True,exist_ok=True)
                if not destination.parent.resolve().is_relative_to(MODEL_ROOT.resolve()):
                    raise RuntimeError('Model destination escapes the owned library')
                partial=destination.with_name(destination.name+'.isolation-partial')
                h=hashlib.sha256()
                with source.open('rb') as src,partial.open('xb') as out:
                    while block:=src.read(8*2**20):h.update(block);out.write(block)
                    out.flush();os.fsync(out.fileno())
                if source.stat().st_size!=item['bytes'] or source.stat().st_mtime_ns!=item['mtime_ns']:
                    raise RuntimeError('Source changed during copying; partial retained')
                if partial.stat().st_size!=item['bytes'] or digest(partial)!=h.hexdigest():
                    raise RuntimeError('Independent copy hash mismatch; partial retained')
                shutil.copystat(source,partial)
                partial.rename(destination)
                item['sha256']=h.hexdigest();item['independent_file']=True
                (WORK/'assets.json').write_text(json.dumps(assets,indent=2)+'\n')
                print(json.dumps({'verified':str(destination),'bytes':item['bytes'],'sha256':item['sha256']}),flush=True)
        finally:
            # Model assets/unique migration witnesses are durable, not scratch.
            pass
        return
    verified=json.loads((WORK/'assets.json').read_text())
    if not verified or not all(a.get('sha256') for a in verified):raise RuntimeError('Copy incomplete')
    for item in verified:
        path=Path(item['destination'])
        if not path.is_file() or path.stat().st_size!=item['bytes'] or path.stat().st_mtime_ns!=item['mtime_ns']:
            raise RuntimeError('Verified copy changed; activation refused')
    catalog_path=ROOT/'models.json';raw=catalog_path.read_bytes();catalog=json.loads(raw)
    backup=WORK/'catalog.before.json'
    with backup.open('xb') as stream:stream.write(raw)
    descriptor,descriptor_before,deployment=stage_runtime()
    for model,entry in catalog['models'].items():
        profile=Path(entry['profile']);old=profile.read_bytes();cfg=json.loads(old)
        if cfg.get('engine')=='lmstudio':continue
        updated=owned_profile(cfg)
        if updated==cfg:continue
        target=ROOT/'profiles/model-library-2026-11-09'/profile.name
        target.parent.mkdir(exist_ok=True)
        data=(json.dumps(updated,indent=2)+'\n').encode()
        with target.open('xb') as stream:stream.write(data)
        entry.update(profile=str(target),profile_sha256=hashlib.sha256(data).hexdigest())
    catalog['model_library_root']=str(MODEL_ROOT)
    catalog['model_library_policy']='owned-native-only-v1'
    if catalog_path.read_bytes()!=raw:raise RuntimeError('Catalog changed during migration')
    temp=WORK/'catalog.next.json'
    with temp.open('xb') as stream:stream.write((json.dumps(catalog,indent=2)+'\n').encode());stream.flush();os.fsync(stream.fileno())
    if descriptor.read_bytes()!=descriptor_before:raise RuntimeError('Controller source changed during staging')
    os.replace(deployment/'controller-source.next.json',descriptor)
    os.replace(temp,catalog_path)
    receipt={'model_library_root':str(MODEL_ROOT),'runtime':str(deployment),'originals_preserved':True,
             'catalog_before_sha256':hashlib.sha256(raw).hexdigest(),'catalog_after_sha256':digest(catalog_path),
             'assets':len(verified),'bytes':sum(a['bytes'] for a in verified),'models_loaded':False}
    (WORK/'activation.json').write_text(json.dumps(receipt,indent=2)+'\n')
    print(json.dumps({'activated':str(MODEL_ROOT),'original_profiles_and_lmstudio_files':'preserved',
        'assets':len(verified),'bytes':sum(a['bytes'] for a in verified)}))


if __name__=='__main__':main()
