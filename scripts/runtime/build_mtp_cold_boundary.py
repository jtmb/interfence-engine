"""Build baseline/cold-boundary common DLLs in the existing artifacts native stage.

Reuses compatible import libraries, compiler and expanded CMake commands. Does not
run Ninja targets, regenerate shaders, install a runtime or load a model.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

import build_host_commit_admission as build
from artifact_root import ensure_owned_root, owned_root, system_root

RESET='''                // A full prefill has no hidden state from a preceding token.
                if (k == i_batch_beg[seq_id] && t.pos[0] == 0) {
                    std::fill(pending_h[seq_id].begin(), pending_h[seq_id].end(), 0.0f);
                }

'''


def copy_new(source,target):
    with source.open('rb') as src,target.open('xb') as dst:shutil.copyfileobj(src,dst,1024*1024)


def finish_compilation(root):
    import psutil
    output=root/'cold-boundary-v1';previous_path=output/'build-receipt-v2.json'
    previous=json.loads(previous_path.read_text());receipt_path=output/'build-receipt-v3.json'
    if receipt_path.exists():raise RuntimeError('Previous finish outcome preserved')
    if previous.get('status')!='failed' or not previous.get('baseline_common_sha256'):
        raise RuntimeError('Only the verified baseline-linked partial build can finish')
    for step in previous['steps'].values():
        if not step['job_retired'] or (psutil.pid_exists(step['pid']) and psutil.Process(step['pid']).create_time()==step['created']):
            raise RuntimeError('Prior build process retirement missing')
    if build.sha(output/'baseline-llama-common.dll')!=previous['baseline_common_sha256']:
        raise RuntimeError('Preserved baseline DLL changed')
    source=build.REPO/'native/llama.cpp'
    if not all(build.sha(source/path)==digest for path,digest in previous['source_sha256'].items()):
        raise RuntimeError('Common source changed after baseline')
    if build.bytes_under(root)+8*2**20>build.ADDITIONAL_PEAK-32*2**20:
        raise RuntimeError('Bounded DLL-only finish does not fit')
    record={'status':'failed','attempt_suffix':'-cold-v3','reused_receipt_sha256':build.sha(previous_path),
        'scope':'Recompile only cold-boundary object and link DLL without unneeded import/export sidecars.',
        'source_sha256':previous['source_sha256'],'original_speculative_sha256':previous['original_speculative_sha256'],
        'cpu_receipt_sha256':previous['cpu_receipt_sha256'],'baseline_common_sha256':previous['baseline_common_sha256']}
    try:
        environment={k.upper():v for k,v in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):environment[key]=str(root/'tmp')
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],cwd=root,
            capture_output=True,text=True,env=environment,timeout=30)
        if prepared.returncode:raise RuntimeError('Existing compiler environment failed')
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);environment[key.upper()]=value
        command=previous['steps']['common-cold-object']['command']
        build.run_owned(command,root,'common-cold-object',environment,180,record,cwd=root/'build')
        command=[v for v in previous['steps']['common-baseline-link']['command'] if not v.lower().startswith('/implib:')]
        command+=['/NOIMPLIB','/NOEXP']
        build.run_owned(command,root,'common-cold-dll-only-link',environment,180,record,cwd=root/'build')
        copy_new(root/'build/bin/llama-common.dll',output/'candidate-llama-common.dll')
        record.update(status='built_not_model_qualified',candidate_common_sha256=build.sha(output/'candidate-llama-common.dll'),
            retained_native_output_bytes=build.bytes_under(root))
    except BaseException as error:
        record['error']=type(error).__name__+': '+str(error);raise
    finally:
        build.write(receipt_path,record)
        print(json.dumps({k:v for k,v in record.items() if k not in ('source_sha256','steps')},indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--build',action='store_true')
    parser.add_argument('--resume',action='store_true',help='Reuse hash-verified completed objects after an inspected output-bound failure')
    parser.add_argument('--finish',action='store_true',help='Finish the verified baseline-linked build using DLL-only linker output')
    args=parser.parse_args()
    declaration={'scope':'Baseline versus one cold MTP input-row reset; native models/settings/guards unchanged.',
        'additional_compile_peak_bytes':80*2**20,'entire_existing_native_stage_ceiling_bytes':build.ADDITIONAL_PEAK,
        'combined_reserved_peak_bytes':49839709026,'maximum_compile_seconds_each':180,
        'maximum_link_seconds_each':180,'no_shader_regeneration':True,'no_activation_or_model':True}
    if not args.build:print(json.dumps(declaration,indent=2));return
    if os.name!='nt':raise RuntimeError('Existing Windows compiler required')
    root=args.output.resolve();allowed=owned_root()
    if not root.is_relative_to(allowed) or root.name!='native-commit-v1':raise RuntimeError('Reuse the existing authorized native stage')
    if args.finish:
        finish_compilation(root);return
    output=root/'cold-boundary-v1'
    previous=None;receipt_path=output/'build-receipt.json';attempt='-cold-v1'
    if output.exists():
        if not args.resume:raise RuntimeError('Prior cold-boundary build preserved; inspect before another action')
        previous=json.loads(receipt_path.read_text())
        if previous['status']!='failed' or previous.get('baseline_common_sha256') or not all(s['job_retired'] for s in previous['steps'].values()):
            raise RuntimeError('Only a retired partial compilation can resume here')
        for row in previous['generated_objects']:
            if build.sha(Path(row['path']))!=row['sha256']:raise RuntimeError('Reusable compiled object changed')
        attempt='-cold-v2';receipt_path=output/'build-receipt-v2.json'
        if receipt_path.exists():raise RuntimeError('Prior resumed outcome preserved')
        declaration['additional_compile_peak_bytes']=40*2**20
    before=build.bytes_under(root)
    if before+declaration['additional_compile_peak_bytes']>build.ADDITIONAL_PEAK-32*2**20:
        raise RuntimeError('Declared compile peak does not fit the existing native stage')
    if shutil.disk_usage(system_root()).free<15*2**30 or shutil.disk_usage(ensure_owned_root()).free<15*2**30+declaration['additional_compile_peak_bytes']:
        raise RuntimeError('Unchanged disk reserves failed')
    source=build.REPO/'native/llama.cpp';baseline=build.ORIGINAL/'source'
    current=source/'common/speculative.cpp';original=baseline/'common/speculative.cpp'
    text=current.read_text(encoding='utf-8');old=original.read_text(encoding='utf-8')
    if text.count(RESET)!=1 or text.replace(RESET,'')!=old:raise RuntimeError('Exactly one reviewed cold-boundary source delta required')
    pins={}
    for path in (source/'common').rglob('*'):
        if not path.is_file():continue
        relative=path.relative_to(source)
        if relative.as_posix()!='common/speculative.cpp' and build.sha(path)!=build.sha(baseline/relative):
            raise RuntimeError('Unreviewed common source delta: '+relative.as_posix())
        pins[relative.as_posix()]=build.sha(path)
    cpu=json.loads((root.parent/'mtp-cold-boundary-cpu-v3.json').read_text())
    if not cpu['passed'] or cpu['skipped']:raise RuntimeError('Cold-boundary native CPU block gate missing')
    original_runtime=json.loads((build.ORIGINAL/'build-receipt.json').read_text())
    if not all(build.sha(build.ORIGINAL/'runtime'/row['name'])==row['sha256'] for row in original_runtime['files']):
        raise RuntimeError('Protected original runtime changed')
    if previous and previous['source_sha256']!=pins:raise RuntimeError('Source changed since partial compilation')
    output.mkdir(exist_ok=args.resume);receipt={'status':'failed','declaration':declaration,'source_sha256':pins,
        'original_speculative_sha256':build.sha(original),'cpu_receipt_sha256':build.sha(root.parent/'mtp-cold-boundary-cpu-v3.json'),
        'attempt_suffix':attempt,'starting_native_output_bytes':before,'generated_objects':[]}
    if previous:receipt.update(reused_receipt_sha256=build.sha(output/'build-receipt.json'),steps=dict(previous['steps']))
    try:
        environment={k.upper():v for k,v in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):environment[key]=str(root/'tmp')
        environment['VSCMD_SKIP_SENDTELEMETRY']='1'
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],cwd=root,
            capture_output=True,text=True,env=environment,timeout=30)
        if prepared.returncode:raise RuntimeError('Existing compiler environment failed')
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);environment[key.upper()]=value
        result=subprocess.run([str(build.NINJA),'-C',str(root/'build'),'-t','compdb','-x'],
            capture_output=True,text=True,timeout=30)
        if result.returncode:raise RuntimeError('Expanded existing CMake commands unavailable')
        rows=json.loads(result.stdout)
        compiles=[r for r in rows if 'cl.exe' in r['command'].lower() and
            (r['output'].replace('\\','/').startswith('common/') or r['output'].replace('\\','/').startswith('vendor/cpp-httplib/'))]
        archives=[r for r in rows if r['output'].replace('\\','/') in ('common/llama-common-base.lib','vendor/cpp-httplib/cpp-httplib.lib')]
        links=[r for r in rows if r['output'].replace('\\','/')=='bin/llama-common.dll']
        if not 1<=len(compiles)<=80 or len(archives)!=2 or len(links)!=1:raise RuntimeError('Unexpected common build graph')
        expanded={'compile':compiles,'archives':archives,'link':links[0]}
        if previous:
            if json.loads((output/'expanded-commands.json').read_text())!=expanded:raise RuntimeError('Expanded commands changed')
        else:build.write(output/'expanded-commands.json',expanded)
        spec_row=None
        for index,row in enumerate(compiles,1):
            obj=root/'build'/row['output']
            old_object=next((x for x in previous['generated_objects'] if Path(x['path'])==obj),None) if previous else None
            if old_object:
                receipt['generated_objects'].append(old_object)
                if Path(row['file']).name=='speculative.cpp':spec_row=row
                continue
            if obj.exists():
                failed_step=(previous or {}).get('steps',{}).get('common-object-'+str(index),{})
                if failed_step.get('status')!='failed' or not failed_step.get('job_retired'):
                    raise RuntimeError('Unexpected preexisting object; preserve it: '+str(obj))
                receipt.setdefault('partial_object_replaced',[]).append({'path':str(obj),'bytes':obj.stat().st_size,'sha256':build.sha(obj)})
                obj.unlink()
            command=build.windows_argv(row['command']);obj.parent.mkdir(parents=True,exist_ok=True)
            if Path(row['file']).name=='speculative.cpp':
                spec_row=row;command[-1]=str(original)
            build.run_owned(command,root,'common-object-'+str(index),environment,180,receipt,cwd=root/'build')
            receipt['generated_objects'].append({'path':str(obj),'bytes':obj.stat().st_size,'sha256':build.sha(obj)})
        if spec_row is None:raise RuntimeError('Exact speculative input missing')
        for index,row in enumerate(archives,1):
            command=row['command'].split(' && ',1)[1].rsplit(' && ',1)[0]
            build.run_owned(build.windows_argv(command),root,'common-archive-'+str(index),environment,180,receipt,cwd=root/'build')
        link=links[0]['command'];marker=' && "'+str(build.CMAKE)+'" -E vs_link_dll'
        if marker not in link or not link.endswith(' && cd ."'):raise RuntimeError('Unrecognized expanded DLL link wrapper')
        command=build.windows_argv('"'+str(build.CMAKE)+'" -E vs_link_dll'+link.split(marker,1)[1][:-len(' && cd ."')])
        # Only reuse the compatible original public import libraries, never rebuild llama/ggml.
        replacements={'src\\llama.lib':build.ORIGINAL/'build/src/Release/llama.lib',
            'ggml\\src\\ggml.lib':build.ORIGINAL/'build/ggml/src/Release/ggml.lib',
            'ggml\\src\\ggml-base.lib':build.ORIGINAL/'build/ggml/src/Release/ggml-base.lib'}
        command=[str(replacements.get(value,value)) for value in command]
        objects=[root/'build'/r['output'] for r in compiles if r['output'].replace('\\','/').startswith('common/CMakeFiles/llama-common.dir/')]
        export_root=root/'build/common/CMakeFiles/llama-common.dir';exports=export_root/'exports.def.objs'
        if exports.exists():
            listed=[(root/'build'/line.strip()).resolve() for line in exports.read_text().splitlines() if line.strip()]
            if listed!=[p.resolve() for p in objects]:raise RuntimeError('Existing generated export input differs; preserved')
        else:
            with exports.open('x',encoding='utf-8') as stream:stream.write('\n'.join(str(p) for p in objects)+'\n')
        build.run_owned([str(build.CMAKE),'-E','__create_def',str(export_root/'exports.def'),str(exports)],root,'common-export-map',environment,180,receipt,cwd=root/'build')
        build.run_owned(command,root,'common-baseline-link',environment,180,receipt,cwd=root/'build')
        copy_new(root/'build/bin/llama-common.dll',output/'baseline-llama-common.dll')
        receipt['baseline_common_sha256']=build.sha(output/'baseline-llama-common.dll')
        build.run_owned(build.windows_argv(spec_row['command']),root,'common-cold-object',environment,180,receipt,cwd=root/'build')
        build.run_owned(command,root,'common-cold-link',environment,180,receipt,cwd=root/'build')
        copy_new(root/'build/bin/llama-common.dll',output/'candidate-llama-common.dll')
        receipt.update(status='built_not_model_qualified',candidate_common_sha256=build.sha(output/'candidate-llama-common.dll'),
            retained_native_output_bytes=build.bytes_under(root))
        if not all(build.sha(source/path)==digest for path,digest in pins.items()):raise RuntimeError('Source changed during compilation')
        if not all(build.sha(build.ORIGINAL/'runtime'/row['name'])==row['sha256'] for row in original_runtime['files']):
            raise RuntimeError('Protected original runtime changed')
    except BaseException as error:
        receipt.update(status='failed',error=type(error).__name__+': '+str(error));raise
    finally:
        build.write(receipt_path,receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('source_sha256','generated_objects','steps')},indent=2),flush=True)


if __name__=='__main__':main()
