"""Package a private source-built candidate and freeze independent draft-vocab inputs."""
import argparse
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import agentic9b_models as assets
import agentic9b_runtime as runtime
import build_ornith_draft_vocab as build
from inspect_remote_gguf import inspect
from backend_updates import sha

VERSION='b12177-vsub'
DESTINATION=assets.ROOT/'backend-updates/llamacpp'/VERSION
INPUTS=assets.WORK/'draft-vocab-inputs-v1'
FILES=('llama-server.exe','llama-server-impl.dll','llama-common.dll','mtmd.dll','llama.dll',
    'ggml.dll','ggml-base.dll','ggml-cpu.dll','ggml-vulkan.dll')
STDLIB=('ast.py','base64.py','bisect.py','calendar.py','collections/__init__.py','configparser.py',
    'contextlib.py','csv.py','dataclasses.py','datetime.py','decimal.py','enum.py','fnmatch.py','fractions.py',
    'functools.py','heapq.py','inspect.py','ipaddress.py','json/__init__.py','json/decoder.py','json/encoder.py',
    'logging/__init__.py','pathlib.py','pathlib/__init__.py','pprint.py','random.py','re/__init__.py',
    'shlex.py','statistics.py','string.py','textwrap.py','tokenize.py','traceback.py','urllib/parse.py')


def choose_ids(types,counts,count=65536):
    if not 0<count<len(types):raise ValueError('Invalid fixed subset size')
    # GGUF token types CONTROL=3, USER_DEFINED=4; do not remove control/EOG proposals.
    keep={i for i,value in enumerate(types) if value in (3,4)}
    if len(keep)>count or any(type(i) is not int or not 0<=i<len(types) for i in counts):raise ValueError('Invalid tokenizer/corpus identity')
    fixed=len(keep)
    for i in sorted(counts,key=lambda i:(-counts[i],i)):
        if len(keep)>=count:break
        keep.add(i)
    for i in range(len(types)):
        if len(keep)>=count:break
        keep.add(i)
    return sorted(keep),fixed


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true');args=parser.parse_args()
    declaration={'owner':'Independent inputs for draft-only Q8 head optimization toward120TPS',
        'generated_paths':[str(INPUTS),str(DESTINATION)],'peak_generated_estimate_bytes':128*2**20,
        'regeneration':'prepare_ornith_draft_vocab.py --run; public Python stdlib input paths/hashes retained',
        'protected_inputs':'All permanent weights, active runtimes, public profiles, credentials, user sessions, frozen fixtures/oracles and previous failures',
        'corpus':'Only explicitly allowlisted installed Python standard-library files; no evaluation answers, prompts or verifier code',
        'subset_size':65536,'quantization':'Unchanged Q8 rows; full target vocabulary remains248320',
        'inference_sent':False,'model_weights_loaded':False,'automatic_promotion':False}
    if not args.run:print(json.dumps(declaration,indent=2));return
    if os.name!='nt':raise RuntimeError('Windows owned-runtime preparation only')
    if INPUTS.exists() or DESTINATION.exists():raise RuntimeError('Existing candidate preparation preserved; inspect before retry')
    assets.disk_guard(0)
    if shutil.disk_usage(assets.ROOT).free<15*2**30+declaration['peak_generated_estimate_bytes']:raise RuntimeError('D: stage headroom unavailable')
    receipt=json.loads((build.WORK/'build-receipt.native-checks.json').read_text())
    if receipt.get('state')!='built_cpu_checked' or not receipt.get('fixture_cpu_tests'):raise RuntimeError('Native CPU build checks unavailable')
    binary=build.WORK/'build/bin/Release'
    for name in (*FILES,'llama-tokenize.exe'):
        if sha(binary/name)!=receipt['native_files'][name]['sha256']:raise RuntimeError('Built native input changed: '+name)
    item=runtime.pinned('ornith');cfg=runtime.profile('ornith');runtime.verify_artifact(runtime.runtime_plan(cfg,cfg['model_name'],19082))
    header=inspect(item['repository'],item['revision'],Path(item['path']).name,item['bytes'],local_path=item['path'],retain_token_types=True)
    types=header['metadata']['tokenizer.ggml.token_type']
    if not isinstance(types,list) or len(types)!=248320:raise RuntimeError('Unexpected full target tokenizer')
    documents=[];input_hashes={};stdlib=Path(sys.base_prefix)/'Lib'
    for name in STDLIB:
        path=stdlib/name
        if not path.is_file():continue
        data=path.read_bytes();documents.append(data.decode('utf-8'));input_hashes[str(path)]=hashlib.sha256(data).hexdigest()
    if len(documents)<25 or sum(len(s.encode()) for s in documents)>4*2**20:raise RuntimeError('Unexpected independent corpus footprint')
    INPUTS.mkdir()
    report={'declaration':declaration,'state':'preparing','input_source_sha256':input_hashes,'tokenizer_field_sha256':header['tokenizer_field_sha256']}
    try:
        (INPUTS/'declaration.json').write_text(json.dumps(declaration,indent=2)+'\n')
        train=[text for i,text in enumerate(documents) if i%5!=4];held=[text for i,text in enumerate(documents) if i%5==4]
        for name,docs in (('train.txt',train),('heldout.txt',held)):
            (INPUTS/name).write_text('\n'.join(docs),encoding='utf-8',newline='\n')
        counts=Counter();held_ids=[];commands=[]
        for name in ('train','heldout'):
            argv=[str(binary/'llama-tokenize.exe'),'-m',item['path'],'-f',str(INPUTS/(name+'.txt')),'--ids','--no-bos','--no-escape','--log-disable']
            result=subprocess.run(argv,cwd=INPUTS,capture_output=True,text=True,encoding='utf-8',errors='strict',timeout=90)
            (INPUTS/(name+'-tokenizer.stderr')).write_text(result.stderr,encoding='utf-8')
            if result.returncode:raise RuntimeError('Vocab-only tokenization failed: '+result.stderr[-3000:])
            ids=json.loads(result.stdout)
            if not isinstance(ids,list) or any(type(i) is not int or not 0<=i<len(types) for i in ids):raise RuntimeError('Native tokenizer IDs invalid')
            if name=='train':counts.update(ids)
            else:held_ids=ids
            commands.append({'argv':argv,'tokens':len(ids),'vocab_only':True})
        ids,fixed=choose_ids(types,counts);path=INPUTS/'vocab65536.json';path.write_text(json.dumps(ids)+'\n')
        if header['metadata']['tokenizer.ggml.eos_token_id'] not in ids:raise RuntimeError('EOG not retained')
        DESTINATION.mkdir();payload=DESTINATION/'payload';payload.mkdir()
        for name in FILES:
            shutil.copy2(binary/name,payload/name)
            if sha(payload/name)!=receipt['native_files'][name]['sha256']:raise RuntimeError('Packaged dependency differs')
        files={name:sha(payload/name) for name in FILES};exe=payload/'llama-server.exe'
        installed={'engine':'llamacpp','version':VERSION,'exe':str(exe),'exe_sha256':sha(exe),'files':files,'payload':str(payload),'installed':True,
            'source_commit':build.COMMIT,'patch_head':build.PR_HEAD,'native_cpu_fixture_passed':True,'global_engine_activation':False,
            'build_receipt_sha256':sha(build.WORK/'build-receipt.native-checks.json')}
        (DESTINATION/'installed.json').write_text(json.dumps(installed,indent=2)+'\n')
        selected=set(ids)
        report.update(state='prepared',commands=commands,vocab_file=str(path),vocab_sha256=sha(path),vocab_size=len(ids),control_ids_retained=fixed,
            train_tokens=sum(counts.values()),train_distinct_ids=len(counts),heldout_tokens=len(held_ids),
            heldout_coverage=sum(i in selected for i in held_ids)/len(held_ids),
            exe=str(exe),exe_sha256=sha(exe),bundle_sha256=hashlib.sha256(json.dumps(files,sort_keys=True,separators=(',',':')).encode()).hexdigest(),
            native_files=files,global_engine_activation=False,profiles_registered=False,inference_sent=False,model_weights_loaded=False)
    except BaseException as error:
        report.update(state='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        (INPUTS/'preparation.json').write_text(json.dumps(report,indent=2)+'\n')
        print(json.dumps({key:report.get(key) for key in ('state','vocab_file','vocab_sha256','vocab_size','heldout_coverage','exe','exe_sha256','bundle_sha256','error','inference_sent')}),flush=True)


if __name__=='__main__':main()
