"""Register a selected guarded benchmark profile, preserving other routes bytewise."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

import qwen36_allocation_guard as guard
from guarded_qwen_backend import runtime_plan


def wsl_path(value):
    p = Path(value).resolve()
    return '/mnt/'+p.drive[0].lower()+p.as_posix()[2:]


def prepare(run, weights):
    folder = (guard.ROOT/run).resolve()
    if not folder.is_relative_to(guard.ROOT.resolve()): raise RuntimeError('Run outside declared task root')
    report = json.loads((folder/'result.json').read_text())
    if report['status'] != 'bounded_inference_completed' or report.get('retired') is not True or report.get('retirement_error'):
        raise RuntimeError('Only a completed, retired guarded screen can be selected')
    plan = report['plan']; args = list(plan['argv'])
    if plan.get('screen_request',{}).get('erase_between'):
        raise RuntimeError('Cache-erase diagnostic is not the interactive runtime behavior; no profile promotion')
    quant=plan.get('quant_key','q4km')
    expected = guard.QWOPUS_QUANTS[quant][0] if weights == 'qwopus' else guard.UNSLOTH_MODEL if weights == 'unsloth' else guard.MODEL
    if plan['model']['path'] != expected: raise RuntimeError('Run/model selection differs')
    rows = json.loads((folder/'measurements.json').read_text())
    if not rows or any(r.get('correct') is not True or r.get('finish') != 'stop' for r in rows):
        raise RuntimeError('Selected screen has incomplete/incorrect output')
    if not all(r['timings'].get('draft_n',0) > 0 for r in rows):
        raise RuntimeError('Actual MTP execution not observed')
    for flag in ('--host','--port','--alias'):
        if args.count(flag) != 1: raise RuntimeError('Conflicting native binding')
        i = args.index(flag); del args[i:i+2]
    if weights == 'qwopus':
        from qwopus_model import ALIAS as alias, NATIVE as native
        if quant!='q4km':alias+='-'+quant;native=native.replace('q4km',quant)
        name = 'Qwopus3.8 27B Coder Flash — '+guard.QWOPUS_QUANTS[quant][5]+' MTP'
    else:
        alias = 'qwen36-unsloth' if weights == 'unsloth' else 'qwen36-uncensored'
        native = 'qwen3.6-35b-a3b-'+('unsloth-q4km-mtp' if weights=='unsloth' else 'hauhaucs-q4km')+'-llamacpp'
        name = 'Qwen3.6 35B-A3B '+('Unsloth MTP' if weights=='unsloth' else 'Uncensored')+' — Q4_K_M'
    config = {'engine':'llamacpp','exe':plan['exe'],
              'exe_sha256':'da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036',
              'model_name':native,'max_context':131072,'qwen_guard':'conservative-v1','args':args,
              'screen_reference':str(folder),'qualification':'User-selected exploratory profile; not a universal quality or speed guarantee'}
    if weights == 'qwopus':
        config['qwopus_placement']={'gpu_layers':plan['gpu_layers'],'mtp':plan['draft_max'],
            'ubatch':plan['ubatch'],'threads':plan['threads'],'cpu_ffn':plan['cpu_ffn_layers'],
            'repack':plan.get('cpu_repack',False),'cache':plan.get('target_kv','q8_0'),'kv_gpu':plan.get('kv_gpu',True),
            'ffn_mode':plan.get('cpu_ffn_mode','all'),'batch_threads':plan.get('batch_threads',plan['threads']),
            'backend_sampling':plan.get('backend_sampling',False),'draft_p_min':plan.get('draft_p_min',0.)}
        if quant!='q4km':config['qwopus_placement']['quant']=quant
        if plan.get('cpu_affinity','none')!='none':config['qwopus_placement']['cpu_affinity']=plan['cpu_affinity']
        if plan.get('no_op_offload',False):config['qwopus_placement']['no_op_offload']=True
        if plan.get('target_kv_v',plan.get('target_kv'))!=plan.get('target_kv'):
            config['qwopus_placement']['cache_v']=plan['target_kv_v']
        if plan.get('draft_sampling','probabilistic')!='probabilistic':config['qwopus_placement']['draft_sampling']=plan['draft_sampling']
        kv_name=config['qwopus_placement']['cache'].upper()
        if 'cache_v' in config['qwopus_placement']:kv_name+='/'+config['qwopus_placement']['cache_v'].upper()
        name += ' ('+kv_name+' KV)'
    runtime_plan(config,native,19082)  # no process, sensor or model loading
    profile = Path(r'D:\Codex\strata\profiles')/(alias+'-guarded.json')
    raw = (json.dumps(config,indent=2)+'\n').encode()
    if profile.exists():
        if profile.read_bytes() != raw: raise RuntimeError('Existing selected profile differs; preserved')
    else:
        with profile.open('xb') as f: f.write(raw)
    fast = {'temperature':0,'top_k':1,'top_p':1,'min_p':0,'repeat_penalty':1,
            'frequency_penalty':0,'presence_penalty':0,'chat_template_kwargs':{'enable_thinking':False}}
    thinking = {'temperature':.6,'top_k':20,'top_p':.95,'min_p':0,'repeat_penalty':1,
                'frequency_penalty':0,'presence_penalty':0,'chat_template_kwargs':{'enable_thinking':True}}
    entry = {'name':name,'modelID':native,'limit':{'context':131072,'output':8192},
             'capabilities':{'tools':True,'input':['text'],'output':['text']},
             'body':fast,'variants':[{'id':'fast','body':fast},{'id':'thinking','body':thinking}]}
    if weights == 'qwopus':
        def publisher(effort):
            return {'temperature':plan.get('screen_request',{}).get('temperature',1.),'top_p':.95,'top_k':20,'min_p':0,'repeat_penalty':1.,
                'presence_penalty':0,'frequency_penalty':0,
                'chat_template_kwargs':{'enable_thinking':True,'reasoning_effort':effort}}
        entry.update(body=publisher('medium'),compatibility={'reasoningField':'reasoning_content'},
            limit={'context':131072,'output':16384},
            variants=[{'id':effort,'body':publisher(effort)} for effort in ('low','medium')])
    payload = {'catalogModels':{native:{'name':name,'profile':str(profile),'profile_sha256':hashlib.sha256(raw).hexdigest()}},
               'providerModels':{alias:entry},'mapping':{alias:native},
               'receipt':wsl_path(guard.ROOT/(alias+'-opencode-registration.json'))}
    return alias, profile, payload


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',required=True)
    p.add_argument('--weights',choices=['hauhaucs','unsloth','qwopus'],required=True)
    p.add_argument('--register',action='store_true')
    p.add_argument('--node',default='node',help='Existing native Kali Node executable; never installs one')
    p.add_argument('--idle-service',action='store_true',help='Permit existing native service only after idle work/goal checks')
    a = p.parse_args()
    alias,profile,payload = prepare(a.run,a.weights)
    (guard.ROOT/(alias+'-registration-plan.json')).write_text(json.dumps(payload,indent=2)+'\n')
    if not a.register:
        print(json.dumps({'alias':alias,'profile':str(profile),'native_config_changed':False})); return
    source = Path(__file__).with_name('register_qwen36_opencode.mjs')
    parser = Path(__file__).resolve().parents[3]/'strata/.agents/skills/opencode-playwright-setup/scripts/opencode-playwright-setup'
    command=['wsl.exe','-d','kali-linux','-u','root','--',a.node,wsl_path(source),wsl_path(parser)]
    if a.idle_service:command.append('--idle-service')
    result = subprocess.run(command,
                            input=json.dumps(payload),capture_output=True,text=True,timeout=45)
    if result.returncode: raise RuntimeError('Scoped registration failed; sources preserved: '+result.stderr[:700])
    print(result.stdout.strip())


if __name__ == '__main__': main()
