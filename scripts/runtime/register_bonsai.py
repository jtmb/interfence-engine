"""Prepare/register a completed guarded Bonsai screen; preserve existing config bytes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

import bonsai_model as model
import qwen36_allocation_guard as guard
from register_guarded_qwen36 import wsl_path


def prepare(run):
    folder=(guard.ROOT/run).resolve()
    if not folder.is_relative_to(guard.ROOT.resolve()):raise RuntimeError('Run outside owned root')
    report=json.loads((folder/'result.json').read_text());plan=report['plan']
    rows=json.loads((folder/'measurements.json').read_text())
    if (report.get('status')!='bounded_inference_completed' or report.get('retired') is not True
            or report.get('retirement_error') or plan.get('artifact_kind')!='bonsai2-nonmtp-v1'
            or len(rows)!=plan['screen_request']['repeats']
            or any(r.get('correct') is not True or r.get('finish')!='stop'
                or r.get('mode')!='bonsai-medium' or not r.get('reasoning_text') for r in rows)):
        raise RuntimeError('Complete, correct, medium-thinking Bonsai screen required')
    model.verify_artifact(plan)
    args=list(plan['argv'])
    for flag in ('--host','--port','--alias'):
        if args.count(flag)!=1:raise RuntimeError('Duplicate/missing binding')
        i=args.index(flag);del args[i:i+2]
    config={'engine':'llamacpp','exe':plan['exe'],
        'exe_sha256':'da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036',
        'model_name':model.NATIVE,'max_context':131072,'qwen_guard':'bonsai-conservative-v1',
        'args':args,'bonsai_placement':{'cache':plan['target_kv'],'threads':plan['threads'],'ubatch':plan['ubatch']},
        'screen_reference':str(folder),
        'qualification':'Guarded setup screen only; no MTP in this artifact or general quality/speed guarantee'}
    model.runtime_plan(config,model.NATIVE,19082)
    profile=Path(r'D:\Codex\strata\profiles\bonsai2-27b-guarded.json')
    raw=(json.dumps(config,indent=2)+'\n').encode()
    if profile.exists():
        if profile.read_bytes()!=raw:raise RuntimeError('Existing Bonsai profile differs; preserved')
    else:
        with profile.open('xb') as f:f.write(raw)
    body={'temperature':1.,'top_p':.95,'top_k':20,'min_p':.05,'repeat_penalty':1.,
        'presence_penalty':0,'frequency_penalty':0,
        'chat_template_kwargs':{'enable_thinking':True,'reasoning_effort':'medium'}}
    entry={'name':'Bonsai 2 27B — Ternary Q2_0','modelID':model.NATIVE,
        'limit':{'context':131072,'output':16384},
        'capabilities':{'tools':True,'input':['text'],'output':['text']},
        'compatibility':{'reasoningField':'reasoning_content'},'body':body,
        'variants':[{'id':'medium','body':body}]}
    return {'catalogModels':{model.NATIVE:{'name':entry['name'],'profile':str(profile),
                'profile_sha256':hashlib.sha256(raw).hexdigest()}},
        'providerModels':{model.ALIAS:entry},'mapping':{model.ALIAS:model.NATIVE},
        'receipt':wsl_path(guard.ROOT/'bonsai2-27b-opencode-registration.json')}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',required=True);p.add_argument('--register',action='store_true')
    p.add_argument('--idle-service',action='store_true')
    p.add_argument('--node',default='/root/.nvm/versions/node/v20.20.2/bin/node')
    a=p.parse_args();payload=prepare(a.run)
    (guard.ROOT/'bonsai2-27b-registration-plan.json').write_text(json.dumps(payload,indent=2)+'\n')
    if not a.register:
        print(json.dumps({'prepared':True,'native_config_changed':False}));return
    source=Path(__file__).with_name('register_qwen36_opencode.mjs')
    parser=Path(__file__).resolve().parents[3]/'strata/.agents/skills/opencode-playwright-setup/scripts/opencode-playwright-setup'
    command=['wsl.exe','-d','kali-linux','-u','root','--',a.node,wsl_path(source),wsl_path(parser)]
    if a.idle_service:command.append('--idle-service')
    result=subprocess.run(command,input=json.dumps(payload),capture_output=True,text=True,timeout=45)
    if result.returncode:raise RuntimeError('Scoped registration refused; state preserved: '+result.stderr[:700])
    print(result.stdout.strip())


if __name__=='__main__':main()
