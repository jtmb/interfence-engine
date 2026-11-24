"""Reversible CyberTiel managed deployment. Default checks only; never loads a model."""
import argparse
import hashlib
import json
import os
from pathlib import Path

import cybertiel_model as model
import qwen36_allocation_guard as guard

ROOT=Path(r'D:\Codex\strata')
CATALOG=ROOT/'models.json'
DEPLOY=ROOT/'runtime/cybertiel-2026-11-08'
DESCRIPTOR=ROOT/'runtime/controller-source.json'
LAUNCHER=Path(r'C:\Users\james\OneDrive\Documents\ChatGPT\strata-workbench\scripts\runtime\start_runtime.py')
SOURCES=('model_controller.py','routing_backend.py','native_backend.py','amd_windows.py',
    'generation_meter.py','lmstudio_backend.py','lmstudio_meter.py','guarded_qwen_backend.py',
    'qwen36_allocation_guard.py','cybertiel_model.py','qwopus_model.py','bonsai_model.py')
ORIGINAL_SHA='05fbc3caab6f785acec1d6432b7833847bb3df6d95d47036bd3b40f155210a3f'
LAUNCHER_BEFORE_SHA='6df29494dfd3865050d7a46a3324381b47eaaf05bf24ec77e9b02b390009a703'


def digest(raw):return hashlib.sha256(raw).hexdigest()


def encode(value):return (json.dumps(value,indent=2)+'\n').encode()


def replace_entry(raw,old,new):
    before=json.loads(raw)
    out=raw
    for key in ('profile','profile_sha256'):
        needle=json.dumps(old[key]).encode();replacement=json.dumps(new[key]).encode()
        if out.count(needle)!=1:raise RuntimeError('Catalog span is ambiguous; preserved')
        out=out.replace(needle,replacement,1)
    expected=json.loads(raw);expected['models'][model.NATIVE]=new
    if json.loads(out)!=expected or before['default_model']!=expected['default_model']:
        raise RuntimeError('Unrelated catalog change; preserved')
    return out


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--apply',action='store_true',help='Deploy source/profiles and select GPU-vision fallback; controller must be stopped')
    parser.add_argument('--select',choices=('fast','gpu-vision','original'),help='Select an already deployed profile; controller must be stopped')
    args=parser.parse_args()
    if args.apply and args.select:parser.error('Choose initial apply or an existing profile selection')
    if args.select=='fast':parser.error('CPU16 fast failed native multi-turn VRAM admission; repair/requalification required, not an unchanged replay')
    raw=CATALOG.read_bytes();catalog=json.loads(raw);old=catalog['models'][model.NATIVE]
    paths={name:ROOT/f'profiles/cybertiel35b-q4xl-mtp-{name}.json' for name in ('fast','gpu-vision')}
    profiles={name:model.managed_profile(identity) for name,identity in
        (('fast',model.MANAGED_FAST),('gpu-vision',model.MANAGED_FALLBACK))}
    for cfg in profiles.values():
        plan=model.runtime_plan(cfg,model.NATIVE,19082)
        guard.verify_artifact(plan)
    if not args.apply and not args.select:
        print(json.dumps({'status':'verified_no_load','selected_profile':old,'profiles':list(profiles),
            'protected_context':131072,'kv':'q8_0','strict_memory_guards':True,
            'generated_root':str(DEPLOY),'stage_estimate_bytes':2**20,'model_spawned':False},indent=2))
        return
    guard.preflight_host()  # Refuse all resident engines/controllers/unknown ports.
    if args.apply:
        if DEPLOY.exists() or DESCRIPTOR.exists():raise RuntimeError('Existing deployment preserved; use --select')
        if digest(Path(old['profile']).read_bytes())!=ORIGINAL_SHA or old['profile_sha256']!=ORIGINAL_SHA:
            raise RuntimeError('Original CyberTiel profile differs; preserved')
        if digest(LAUNCHER.read_bytes())!=LAUNCHER_BEFORE_SHA:
            raise RuntimeError('Existing Windows launcher differs; preserved')
        DEPLOY.mkdir()
        # Durable rollback/evidence, not disposable scratch. No model/runtime binaries copied.
        (DEPLOY/'catalog.before.json').write_bytes(raw)
        (DEPLOY/'launcher.before.py').write_bytes(LAUNCHER.read_bytes())
        (DEPLOY/'original-entry.json').write_bytes(encode(old))
        source=Path(__file__).resolve().parent
        files={}
        for name in SOURCES:
            data=(source/name).read_bytes();(DEPLOY/name).write_bytes(data);files[name]=digest(data)
        for name,cfg in profiles.items():
            data=encode(cfg)
            if paths[name].exists():raise RuntimeError('Existing staged profile preserved')
            paths[name].write_bytes(data)
        DESCRIPTOR.write_bytes(encode({'owner':'CyberTiel managed OpenCode integration',
            'directory':str(DEPLOY),'files':files}))
        LAUNCHER.write_bytes((source/'start_runtime.py').read_bytes())
    original=json.loads((DEPLOY/'original-entry.json').read_text())
    known=[original]+[{**original,'profile':str(paths[name]),'profile_sha256':digest(encode(cfg))}
        for name,cfg in profiles.items()]
    if old not in known:raise RuntimeError('Current CyberTiel catalog entry differs; preserved')
    selection=args.select or 'gpu-vision'
    new=original if selection=='original' else known[1 if selection=='fast' else 2]
    if digest(Path(new['profile']).read_bytes())!=new['profile_sha256']:
        raise RuntimeError('Selected profile changed; preserved')
    updated=replace_entry(raw,old,new) if old!=new else raw
    if CATALOG.read_bytes()!=raw:raise RuntimeError('Catalog changed during staging; preserved')
    temp=CATALOG.with_suffix('.cybertiel-stage')
    with temp.open('xb') as stream:stream.write(updated);stream.flush();os.fsync(stream.fileno())
    os.replace(temp,CATALOG)
    receipt={'selection':selection,'before_sha256':digest(raw),'after_sha256':digest(updated),
        'profile':new,'unrelated_catalog_bytes_preserved':True,'models_loaded':False,
        'original_profile_sha256':ORIGINAL_SHA,'source_descriptor':str(DESCRIPTOR)}
    (DEPLOY/f'selection-{selection}.json').write_bytes(encode(receipt))
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':main()
