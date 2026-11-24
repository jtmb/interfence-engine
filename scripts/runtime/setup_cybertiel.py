"""Install the pinned CyberTiel profile/catalog and Ubuntu/Kali entries. No inference."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import uuid

import cybertiel_model as model
import qwen36_allocation_guard as guard
from guarded_qwen_backend import runtime_plan
from monitor_bootstrap import protected_key

SOURCE=Path(__file__).resolve().parent
PARSER=SOURCE.parents[2]/'strata/.agents/skills/opencode-playwright-setup/scripts/opencode-playwright-setup'
PLUGIN_ROOT='file:///mnt/c/Users/james/OneDrive/Documents/ChatGPT/strata/plugins'
RETIRED='qwen3.6-35b-a3b-unsloth-q4km-mtp-llamacpp'
BASE='http://192.168.0.13:8082/v1'
CLIENTS=[('Ubuntu','brajam','/home/brajam/.local/bin/node','/home/brajam/.config/opencode/opencode.jsonc'),
         ('kali-linux','root','/root/.nvm/versions/node/v20.20.2/bin/node','/root/.config/opencode/opencode.json')]


def mounted(p):
    p=Path(p).resolve();return '/mnt/'+p.drive[0].lower()+p.as_posix()[2:]


def native(distro,user,args,data=None,timeout=60):
    r=subprocess.run(['wsl.exe','-d',distro,'-u',user,'--exec',*args],input=data,
        capture_output=True,text=True,timeout=timeout)
    if r.returncode:raise RuntimeError('Native operation failed in '+distro+'; exit '+str(r.returncode))
    return r.stdout


def install():
    for key in ('TEMP','TMP','TMPDIR'):
        if not Path(os.environ.get(key,'')).resolve().is_relative_to(Path(r'D:\Codex\strata')):
            raise RuntimeError('Temporary storage outside the declared root')
    plan=model.build_plan();model.verify_artifact(plan)
    cfg=model.profile();runtime_plan(cfg,model.NATIVE,19082)
    profile=Path(r'D:\Codex\strata\profiles\cybertiel35b-q4xl-mtp-guarded.json')
    raw=(json.dumps(cfg,indent=2)+'\n').encode()
    if profile.exists() and profile.read_bytes()!=raw:raise RuntimeError('Existing CyberTiel profile differs; preserved')
    if not profile.exists():profile.write_bytes(raw)
    entry={'name':'CyberTiel35B-A3B — UD-Q4_K_XL MTP (128K)','modelID':model.NATIVE,
        'limit':{'context':131072,'output':16384},
        'capabilities':{'tools':True,'input':['text'],'output':['text']},
        'compatibility':{'reasoningField':'reasoning_content'},
        'body':{'temperature':0.6,'top_p':0.95,'top_k':20,'min_p':0,
                'repeat_penalty':1,'presence_penalty':0,'frequency_penalty':0}}
    provider={'name':'llama.cpp local','package':'@opencode/ai/providers/openai-compatible',
        'env':['STRATA_API_KEY'],'settings':{'baseURL':BASE},'models':{model.ALIAS:entry}}
    payload={'alias':model.ALIAS,'native':model.NATIVE,'modelEntry':entry,'provider':provider,
        'retireNative':[RETIRED],'mapping':{model.ALIAS:model.NATIVE},'pluginRoot':PLUGIN_ROOT,'baseURL':BASE,
        'catalogEntry':{'name':entry['name'],'profile':str(profile),'profile_sha256':hashlib.sha256(raw).hexdigest()}}
    results=[]
    # One shared Windows catalog; both clients select the same single backend.
    for kind,distro,user,node,file,label in [
            ('catalog',*CLIENTS[1][:3],'/mnt/d/Codex/strata/models.json','catalog'),
            *[('client',d,u,n,f,d.lower()) for d,u,n,f in CLIENTS]]:
        receipt=guard.ROOT/('2026-11-05_cybertiel-'+label+'-registration.json')
        result=native(distro,user,[node,mounted(SOURCE/'configure_cybertiel_opencode.mjs'),
            file,mounted(PARSER),mounted(receipt)],json.dumps({**payload,'kind':kind}))
        results.append(json.loads(result))
    key=protected_key()
    try:
        for distro,user,node,config in CLIENTS:
            binary='/root/.opencode/bin/opencode' if user=='root' else '/home/'+user+'/.opencode/bin/opencode'
            data=json.loads(native(distro,user,[binary,'api','GET','/api/integration']))['data']
            integration=next((x for x in data if x['id']=='llamacpp'),{})
            if integration.get('connections'):continue
            creds=[{'id':'cred_'+uuid.uuid4().hex,'integrationID':'llamacpp',
                'label':'Existing local Windows controller','active':True,'value':{'type':'key','key':key}}]
            native(distro,user,[binary,'auth','import'],json.dumps(creds))
    finally:key=None
    result={'profile':str(profile),'clients':results,'benchmarks':False,'models_loaded':False,
        'guard':'Unchanged conservative admission/telemetry/ownership policy; separate CyberTiel admission latch'}
    receipt=guard.ROOT/'2026-11-05_cybertiel-setup.json'
    if not receipt.exists():receipt.write_text(json.dumps(result,indent=2)+'\n')
    print(json.dumps(result),flush=True)


if __name__=='__main__':install()
