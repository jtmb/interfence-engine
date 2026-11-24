"""Separate agent-owned benchmark profiles from the user's model picker; no weights removed."""
import argparse
import copy
import hashlib
import json
from pathlib import Path, PureWindowsPath

import agentic9b_models as assets
import agentic9b_runtime as runtime
import agentic9b_setup as setup

PUBLIC_ORNITH=runtime.ORNITH_NATIVE+'-pageable-b12177-msvc-greedy-draft'
WORK=assets.WORK/'catalog-curation-v1'


def curate(catalog,profiles):
    """Pure transformation: retain one existing Ornith choice and all unrelated entries."""
    if PUBLIC_ORNITH not in catalog['models']:raise RuntimeError('Selected existing Ornith profile unavailable')
    result=copy.deepcopy(catalog);public=result['models'];private=result.setdefault('benchmark_models',{})
    if not isinstance(private,dict) or set(public)&set(private):raise RuntimeError('Ambiguous public/private model identity')
    moved=[]
    for model,entry in list(public.items()):
        if not model.startswith('ornith-1.5-9b-q8_0-'):continue
        cfg=profiles.get(model,{})
        args=cfg.get('args',[])
        owned=PureWindowsPath(entry.get('profile','')).is_relative_to(PureWindowsPath(str(assets.WORK/'profiles')))
        if (not owned or cfg.get('agentic9b_selection')!='ornith' or cfg.get('model_name')!=model or
                args.count('-m')!=1 or args[args.index('-m')+1]!=runtime.pinned('ornith')['path']):
            raise RuntimeError('Unverified Ornith entry preserved: '+model)
        if model==PUBLIC_ORNITH:
            entry['name']='Ornith 1.5 9B · Q8_0'
        else:
            private[model]=public.pop(model);moved.append(model)
    if len([m for m in public if m.startswith('ornith-1.5-9b-q8_0-')])!=1:
        raise RuntimeError('Expected one public Ornith entry')
    if result['default_model']!=catalog['default_model']:raise RuntimeError('Unrelated default changed')
    for model,entry in catalog['models'].items():
        if not model.startswith('ornith-1.5-9b-q8_0-') and result['models'].get(model)!=entry:
            raise RuntimeError('Unrelated model changed')
    return result,moved


def stage():
    assets.disk_guard(0)
    if WORK.exists():raise RuntimeError('Existing curation receipt preserved; inspect before retry')
    raw=(assets.ROOT/'models.json').read_bytes();before=json.loads(raw);profiles={}
    for model,entry in before['models'].items():
        if not model.startswith('ornith-1.5-9b-q8_0-'):continue
        data=Path(entry['profile']).read_bytes()
        if hashlib.sha256(data).hexdigest()!=entry['profile_sha256']:raise RuntimeError('Profile changed; preserve catalog')
        profiles[model]=json.loads(data)
    after,moved=curate(before,profiles)
    cfg=profiles[PUBLIC_ORNITH]
    runtime.verify_artifact(runtime.runtime_plan(cfg,PUBLIC_ORNITH,19082))
    data=setup.encode(after)
    WORK.mkdir()
    try:
        (WORK/'catalog.before.json').write_bytes(raw);(WORK/'catalog.next.json').write_bytes(data)
        receipt={'owner':'Owner requested removal of45-model picker clutter before more GPU tuning',
            'entries':{},'public_ornith':PUBLIC_ORNITH,'moved_to_private_benchmarks':moved,
            'catalog_before_sha256':hashlib.sha256(raw).hexdigest(),'catalog_after_sha256':hashlib.sha256(data).hexdigest(),
            'prior_descriptor':json.loads((assets.ROOT/'runtime/controller-source.json').read_bytes()),
            'public_catalog_before':len(before['models']),'public_catalog_after':len(after['models']),
            'benchmark_profiles':len(after['benchmark_models']),'model_files_deleted':False,'profile_files_deleted':False,
            'default_model_unchanged':before['default_model'],'peak_generated_estimate_bytes':1024*1024,
            'regeneration':'curate_model_catalog.py stage; exact original catalog retained for rollback',
            'qualified_speed_upgrade':False,'reason':'39 Ornith profiles shared one owned weight; keep one existing interactive choice without changing its settings'}
        (WORK/'preparation.json').write_bytes(setup.encode(receipt));return receipt
    finally:pass  # Durable catalog rollback and curation receipt, never raw-state deletion.


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('action',choices=('stage','activate'));args=parser.parse_args()
    result=stage() if args.action=='stage' else setup.activate(prepared_work=WORK,
        prepared_destination=assets.ROOT/'runtime/catalog-curation-2026-11-09',
        expected_runtime_changes={'model_controller.py'},public_initial=PUBLIC_ORNITH)
    print(json.dumps(result,indent=2))


if __name__=='__main__':main()
