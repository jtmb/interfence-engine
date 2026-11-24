"""Save and verify a reviewed private speed comparison without starting a model."""
import argparse
import contextlib
import copy
import io
import json
from pathlib import Path
import sys

import cybertiel_ubatch_screen as screen
import cybertiel_model as model
from run import toronto_stamp


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    selection=parser.add_mutually_exclusive_group(required=True)
    selection.add_argument('--ubatch',type=int,choices=(384,512))
    selection.add_argument('--u512-cpu-layers',type=int,choices=(16,17,20,21,22))
    parser.add_argument('--batch',type=int,choices=(512,768),default=512)
    parser.add_argument('--mtp',type=int,choices=(2,3),default=3)
    parser.add_argument('--vision-cpu',action='store_true')
    parser.add_argument('--vision-case',type=Path)
    args=parser.parse_args()
    u512=args.u512_cpu_layers is not None
    if u512 and args.batch!=512:parser.error('U512 placement retains batch512')
    if args.mtp!=3 and args.u512_cpu_layers not in (16,20):parser.error('MTP2 is reviewed only for U512/CPU20 or CPU16/CPU-vision')
    if args.vision_cpu != (args.u512_cpu_layers in (16,17)):parser.error('CPU16/17 requires explicit CPU-vision selection')
    if bool(args.vision_case)!=args.vision_cpu:parser.error('CPU-vision requires the existing predeclared image case')
    ubatch=512 if u512 else args.ubatch
    if args.batch==768 and ubatch!=384:parser.error('Batch768 is reviewed only with ubatch384')
    key='prefill_aligned384' if args.batch==768 else f'prefill{ubatch}'
    selector='--prefill-aligned384' if args.batch==768 else f'--prefill-ubatch{ubatch}'
    selectors=[selector]
    if u512:
        key=f'u512_cpu{args.u512_cpu_layers}'+('_mtp2' if args.mtp==2 else '')
        selectors=['--u512-cpu-layers',str(args.u512_cpu_layers),'--u512-mtp',str(args.mtp)]
        if args.vision_cpu:
            key+='_cpuvision'
            selectors+=['--u512-vision-cpu','--vision-case',str(args.vision_case)]
    argv=sys.argv
    text=io.StringIO()
    try:
        sys.argv=['screen','--matched-cpu26-t16-b12-min1024-none-rebar',
                  '--pageable-cpu-ubatch256']+selectors
        with contextlib.redirect_stdout(text):screen.main()
    finally:
        sys.argv=argv
    manifest=json.loads(text.getvalue())
    candidate,control=manifest['plans'][:2]
    if (manifest['mode']!='plan_only_no_process_started' or
            manifest['order']!=[ubatch,512 if u512 else 256,512 if u512 else 256,ubatch] or
            manifest['matched_arm_order']!=[key,'control','control',key] or
            manifest['guard_options']!=dict(action_timeout=180,extra_startup_reserve=True,
                require_dedicated_vram_reserve=True,limit_shared_gpu_growth=True) or
            manifest['predeclared_request_sha256']!='454e9b311ad2277ea95828a58d96d0ef834d7346ed9aa523718587c76c3b34ab'):
        raise screen.guard.GuardError('Prefill schedule, request or guard declaration differs')
    restored=list(candidate['argv'])
    restored[restored.index('--ubatch-size')+1]='512' if u512 else '256'
    restored[restored.index('--batch-size')+1]='512'
    if u512:
        restored[restored.index('--override-tensor')+1]=control['argv'][control['argv'].index('--override-tensor')+1]
        restored[restored.index('--spec-draft-n-max')+1]='3'
        if args.vision_cpu:restored.remove('--no-mmproj-offload')
    if restored!=control['argv']:
        raise screen.guard.GuardError('Candidate changes more than its reviewed microbatch/batch or expert placement')
    for plan in (candidate,control):
        if (plan['model']['quantization']!='UD-Q4_K_XL' or not plan['model']['integrated_mtp'] or
                (plan['context_capacity'],plan['target_kv'],plan['draft_kv'])!=(131072,'q8_0','q8_0')):
            raise screen.guard.GuardError('Protected CyberTiel capability differs')
        model.verify_artifact(copy.deepcopy(plan))
    screen.guard.preflight_host()
    stamp=toronto_stamp()
    output=screen.guard.ROOT.parents[1]/stamp[:10]/(stamp+'_'+key+'-candidate-first-predeclaration')
    output.mkdir(exist_ok=False)
    try:
        (output/'manifest.json').write_text(text.getvalue(),encoding='utf-8')
        receipt={'output':str(output),'spawn_attempted':False,'artifact_verified':True,
            'host_preflight_passed':True,'candidate_target_ubatch':ubatch,'control_target_ubatch':512 if u512 else 256,
            'candidate_cpu_gate_up_layers':candidate['benchmark_cpu_gate_up_layers'],
            'control_cpu_gate_up_layers':control['benchmark_cpu_gate_up_layers'],
            'objective_decode_tps':manifest.get('objective_decode_tps'),
            'candidate_mtp_max':args.mtp,'control_mtp_max':3,
            'candidate_vision_backend':'CPU' if args.vision_cpu else 'Vulkan0',
            'real_image_check_required':args.vision_cpu,
            'candidate_logical_batch':args.batch,'control_logical_batch':512,
            'quantization':'UD-Q4_K_XL','context_capacity':131072,'target_and_draft_kv':'q8_0',
            'initial_candidate_prefill_floor_tps':manifest['initial_candidate_prefill_floor_tps'],
            'initial_candidate_decode_floor_tps':manifest['initial_candidate_decode_floor_tps'],
            'guard_options':manifest['guard_options'],
            'admission_limit':'No model allocation yet; real GPU/RAM admission still required during guarded execution'}
        (output/'verification.json').write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    finally:
        pass  # Declaration and any partial evidence are durable, not disposable scratch.
    print(json.dumps(receipt,indent=2))


if __name__=='__main__':
    main()
