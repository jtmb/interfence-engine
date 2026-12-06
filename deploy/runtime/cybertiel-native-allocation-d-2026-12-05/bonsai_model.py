"""Pinned, text-only Bonsai Q2_0 profile. No inference or download at import."""
import datetime
import json
from pathlib import Path

import qwen36_allocation_guard as guard
from model_library import owned_model_path, owned_profile

REPO = 'prism-ml/Ternary-Bonsai-2-27B-gguf'
REVISION = '94dd51cdbbec5309ed8b76a12f3268bc4fdceb93'
FILE = 'Ternary-Bonsai-2-27B-Q2_0.gguf'
MODEL = Path(owned_model_path(r'F:\models\prism-ml\Ternary-Bonsai-2-27B-gguf'))/FILE
BYTES = 7626008928
SHA256 = '4f99aed01b8a877e153f9aa6569a4440fe17c59701cc0953e36d7f460549e70e'
RECEIPT = guard.ROOT/'2026-11-02_bonsai-q2-acquisition.json'
HEADER = guard.ROOT/'2026-11-02_bonsai-q2-header.json'
NATIVE = 'ternary-bonsai-2-27b-q2-llamacpp'
ALIAS = 'bonsai2-27b'


def verify_header():
    h=json.loads(HEADER.read_text())
    meta=h['metadata']; names={t['name'] for t in h['tensors']}
    if ((h['repo'],h['revision'],h['file'],h['artifact_bytes'])!=(REPO,REVISION,FILE,BYTES)
            or meta.get('general.architecture')!='qwen35' or meta.get('qwen35.block_count')!=64
            or meta.get('qwen35.nextn_predict_layers',0)!=0
            or len(names)!=851 or any('.nextn.' in n or n.startswith('blk.64.') for n in names)):
        raise guard.GuardError('Pinned Bonsai header/non-MTP identity differs')


def build_plan(cache='q8_0',threads=12,ubatch=128):
    if cache not in ('q8_0','f16') or threads not in (6,8,12) or ubatch not in (128,256):
        raise guard.GuardError('Unreviewed Bonsai precision/batch')
    verify_header()
    args=['-m',str(MODEL),'--ctx-size','131072','--parallel','1','--device','Vulkan0',
        '--n-gpu-layers','99','--flash-attn','on','--cache-type-k',cache,'--cache-type-v',cache,
        '--batch-size','512','--ubatch-size',str(ubatch),'--threads',str(threads),
        '--threads-batch','12','--jinja','--fit','off','--no-context-shift',
        '--load-mode','none','--no-host','--cache-ram','0','--ctx-checkpoints','0','--log-verbosity','4',
        '--host','127.0.0.1','--port',str(guard.PORT),'--alias',NATIVE]
    return {'exe':guard.EXE,'argv':args,'model_id':NATIVE,'context_capacity':131072,
        'artifact_kind':'bonsai2-nonmtp-v1',
        'model':{'path':str(MODEL),'bytes':BYTES,'sha256':SHA256,'quantization':'Q2_0',
            'identity':'Prism ML Ternary Bonsai 2 27B','integrated_mtp':False},
        'verified_head':None,'mtp_requirement':'No NextN/MTP tensors in the selected artifact; speculation disabled',
        'text_only':True,'target_kv':cache,'threads':threads,'batch_threads':12,'ubatch':ubatch,
        'load_mode_requested':'none (ordinary CPU buffers)',
        'cache_tradeoff':'No host prompt cache/checkpoints; repeated input is reprocessed',
        'format_note':'Native ternary weights in stock-compatible Q2_0 packing; requires llama.cpp b11556 or later'}


def verify_artifact(plan):
    verify_header()
    selected=plan.get('model',{})
    if (plan.get('artifact_kind')!='bonsai2-nonmtp-v1'
            or selected!=build_plan(plan['target_kv'],plan['threads'],plan['ubatch'])['model']
            or plan.get('verified_head') is not None
            or any(a.startswith('--spec-') for a in plan['argv'])):
        raise guard.GuardError('Unreviewed Bonsai artifact/head')
    receipt=json.loads(RECEIPT.read_text())
    expected={'repository':REPO,'revision':REVISION,'file':FILE,'bytes':BYTES,'sha256':SHA256,'path':str(MODEL)}
    if receipt.get('state')!='verified' or any((owned_model_path(receipt.get(k)) if k=='path' else receipt.get(k))!=v for k,v in expected.items()):
        raise guard.GuardError('Verified full Bonsai artifact receipt unavailable')
    stat=MODEL.stat()
    if stat.st_size!=BYTES or stat.st_mtime>datetime.datetime.fromisoformat(receipt['verified_utc']).timestamp():
        raise guard.GuardError('Bonsai artifact changed after full verification')


def runtime_plan(config,model,port):
    config=owned_profile(config)
    if (config.get('qwen_guard')!='bonsai-conservative-v1' or model!=NATIVE or port!=19082
            or config.get('exe')!=guard.EXE
            or config.get('exe_sha256')!='da840be53711ad3e0b1a70cf335cae127379b22d96a0cc94e3143a789275f036'):
        raise guard.GuardError('Unreviewed Bonsai runtime binding')
    placement=config.get('bonsai_placement')
    if not isinstance(placement,dict):raise guard.GuardError('Bonsai placement unavailable')
    plan=build_plan(**placement);expected=list(plan['argv'])
    for flag in ('--host','--port','--alias'):
        i=expected.index(flag);del expected[i:i+2]
    if config.get('args')!=expected:raise guard.GuardError('Bonsai launch differs from its selected profile')
    plan.update(argv=expected+['--host','127.0.0.1','--port',str(port),'--alias',model],port=port,
        purpose='Managed Bonsai lifecycle, not a performance benchmark')
    return plan
