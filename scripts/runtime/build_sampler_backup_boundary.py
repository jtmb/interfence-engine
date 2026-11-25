"""Build only the server DLL in the existing artifacts stage; no activation or inference.

Reuses existing compatible public import libraries and UI library in place. The
same DLL defaults to the old backup path; the explicit child flag enables elision.
"""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess

import build_host_commit_admission as build
from artifact_root import ensure_owned_root, owned_root, system_root

FLAG='VEYRA_SKIP_UNUSED_SAMPLER_BACKUP'
PEAK=56*2**20
SERVER_ENTRIES=('?llama_server@@YAHHPEAPEAD@Z','?llama_server@@YAHAEAUcommon_params@@HPEAPEAD@Z','?llama_server_terminate@@YAXXZ')


def verify_server_export_map(path):
    text=path.read_text()
    if not text.endswith('\n') or not all('\t'+name+'\n' in text for name in SERVER_ENTRIES):
        raise RuntimeError('Incomplete export map; regenerate at a new path, never omit a truncated symbol')
    return text


def link_command(root,stage,row,objects,exports,dependencies):
    raw=row['command'];marker=' && "'+str(build.CMAKE)+'" -E vs_link_dll'
    if marker not in raw or not raw.endswith(' && cd ."'):raise RuntimeError('Unexpected server DLL link wrapper')
    link=build.windows_argv('"'+str(build.CMAKE)+'" -E vs_link_dll'+raw.split(marker,1)[1][:-len(' && cd ."')])
    link=link[link.index('--')+1:]
    link=[value for value in link if not value.lower().endswith(('.obj','.lib')) and
        not value.lower().startswith(('/out:','/implib:','/pdb:','/def:'))]
    link+=['/OUT:'+str(stage/'llama-server-impl.dll'),'/DEF:'+str(exports),'/NOIMPLIB','/NOEXP']
    link+=[str(path) for path in objects]+[str(dependencies[key]) for key in ('ui','mtmd','common','common_base','llama','ggml','base','http')]
    return link+['kernel32.lib','user32.lib','gdi32.lib','winspool.lib','shell32.lib','ole32.lib','oleaut32.lib','uuid.lib','comdlg32.lib','advapi32.lib','ws2_32.lib']


def finish(root,stage,*,repair_link=False):
    if repair_link:raise RuntimeError('Historical truncated-export workaround retired; use inspected --repair-exports recovery')
    import psutil
    prior_path=stage/'build-receipt.json';previous=json.loads(prior_path.read_text())
    destination=stage/('build-receipt-v3.json' if repair_link else 'build-receipt-v2.json')
    if destination.exists() or previous['status']!='failed' or 'output stop margin' not in previous.get('error',''):
        raise RuntimeError('Only the inspected retired output-bound build may finish')
    for name,row in previous['steps'].items():
        if not row['job_retired'] or (psutil.pid_exists(row['pid']) and psutil.Process(row['pid']).create_time()==row['created']):
            raise RuntimeError('Previous compiler/export Job remains active')
        if name.startswith('sampler-object-') and row['status']!='passed':raise RuntimeError('Reusable compile was incomplete')
    if not all(build.sha(Path(path))==digest for path,digest in previous['source_sha256'].items()):
        raise RuntimeError('Server source changed since compilation')
    if not all(build.sha(Path(path))==digest for path,digest in previous['dependency_sha256'].items()):
        raise RuntimeError('Compatible public import/UI input changed')
    cleanup=json.loads((root/'obsolete-vulkan-link-output-cleanup-v5.json').read_text())
    if cleanup['removed_bytes']!=42003968:raise RuntimeError('Inspected output repair receipt missing')
    if build.bytes_under(root)+16*2**20>build.ADDITIONAL_PEAK-32*2**20 or build.bytes_under(root.parent)+16*2**20>=662700032:
        raise RuntimeError('Bounded link finish does not fit after actual cleanup')
    graph=json.loads((stage/'expanded-commands.json').read_text());objects=[stage/(Path(row['file']).stem+'.obj') for row in graph['compile']]
    if len(objects)!=16 or not all(path.is_file() and path.stat().st_size<16*2**20 for path in objects):
        raise RuntimeError('Expected sixteen reusable server objects missing')
    record={'status':'failed','attempt_suffix':'-sampler-v3' if repair_link else '-sampler-v2','reused_build_receipt_sha256':build.sha(prior_path),
        'scope':'Finish only export map and DLL link after exact obsolete-output cleanup; no repeated compilation or inference.',
        'reused_objects_sha256':{str(path):build.sha(path) for path in objects},
        'source_sha256':previous['source_sha256'],'dependency_sha256':previous['dependency_sha256'],
        'prior_generated_export_sha256':build.sha(stage/'exports.def'),'additional_link_peak_bytes':16*2**20}
    try:
        env={key.upper():value for key,value in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):env[key]=str(root/'tmp')
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],cwd=root,capture_output=True,text=True,env=env,timeout=30)
        if prepared.returncode:raise RuntimeError('Existing compiler environment failed')
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);env[key.upper()]=value
        dependencies={key:Path(path) for key,path in json.loads((stage/'link-inputs.json').read_text()).items()}
        dependencies['common_base']=root/'build/common/llama-common-base.lib'
        record['additional_base_library_sha256']=build.sha(dependencies['common_base'])
        definition=stage/'exports.def'
        if repair_link:
            failed_path=stage/'build-receipt-v2.json';failed=json.loads(failed_path.read_text())
            if failed['status']!='failed' or failed['steps']['sampler-link'].get('exit')!=1120 or not failed['steps']['sampler-link']['job_retired']:
                raise RuntimeError('Only the inspected missing-base/generated-STL-export link may be corrected')
            record['preserved_failed_link_sha256']=build.sha(failed_path)
            # CMake auto-export includes one undefined internal STL helper. Keep
            # the failed map; omit only that exact diagnosed non-API declaration.
            lines=definition.read_text().splitlines()
            rejected=[line for line in lines if line.strip().startswith('??$addressof@PEAU?$_Tree_node@U?$pair@$$CBV?$basic_string') and
                'V?$map@V?$basic_string' in line and '_K@std@@' in line]
            if len(rejected)!=1:raise RuntimeError('Expected one diagnosed undefined STL export')
            definition=stage/'exports-link-v3.def'
            with definition.open('x') as stream:stream.write('\n'.join(line for line in lines if line not in rejected)+'\n')
            record['omitted_undefined_internal_export']=rejected[0].strip()
        else:build.run_owned(previous['steps']['sampler-exports']['command'],root,'sampler-exports',env,60,record)
        verify_server_export_map(definition)
        command=link_command(root,stage,graph['link'],objects,definition,dependencies)
        build.run_owned(command,root,'sampler-link',env,180,record,cwd=root/'build')
        record.update(status='built_not_loaded',dll_sha256=build.sha(stage/'llama-server-impl.dll'),
            dll_bytes=(stage/'llama-server-impl.dll').stat().st_size,stage_bytes=build.bytes_under(stage))
    except BaseException as error:record['error']=type(error).__name__+': '+str(error);raise
    finally:
        build.write(destination,record)
        print(json.dumps({key:value for key,value in record.items() if key not in ('steps','source_sha256','dependency_sha256','reused_objects_sha256')},indent=2),flush=True)


def repair_exports(root,stage):
    import psutil
    previous=json.loads((stage/'build-receipt-v3.json').read_text())
    probe=json.loads((stage/'version-probe-v1.json').read_text())
    if previous['status']!='built_not_loaded' or probe['status']!='failed':
        raise RuntimeError('Inspect the failed loader before export repair')
    for receipt in (previous,probe):
        for row in receipt['steps'].values():
            if not row['job_retired'] or (psutil.pid_exists(row['pid']) and psutil.Process(row['pid']).create_time()==row['created']):
                raise RuntimeError('Prior link/probe owner is active')
    for field in ('source_sha256','dependency_sha256','reused_objects_sha256'):
        if not all(build.sha(Path(path))==digest for path,digest in previous[field].items()):
            raise RuntimeError('Pinned repair input differs: '+field)
    if build.bytes_under(root)+20*2**20>build.ADDITIONAL_PEAK-32*2**20 or build.bytes_under(root.parent)+20*2**20>=662700032:
        raise RuntimeError('Export-map repair peak does not fit')
    record={'status':'failed','attempt_suffix':'-sampler-v4','scope':'Recreate the interrupted export map at a NEW path, assert required entries, then link a separate DLL. No compilation/model/settings change.',
        'source_sha256':previous['source_sha256'],'dependency_sha256':previous['dependency_sha256'],
        'reused_objects_sha256':previous['reused_objects_sha256'],'additional_peak_bytes':20*2**20,
        'failed_loader_sha256':build.sha(stage/'version-probe-v1.json'),
        'truncated_map_sha256':build.sha(stage/'exports.def'),'preserved_v3_dll_sha256':build.sha(stage/'llama-server-impl.dll')}
    try:
        env={key.upper():value for key,value in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):env[key]=str(root/'tmp')
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],cwd=root,capture_output=True,text=True,env=env,timeout=30)
        if prepared.returncode:raise RuntimeError('Existing compiler environment failed')
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);env[key.upper()]=value
        definition=stage/'exports-complete-v4.def'
        if definition.exists():raise RuntimeError('Preserve previous export repair')
        build.run_owned([str(build.CMAKE),'-E','__create_def',str(definition),str(stage/'exports.objs')],root,'sampler-complete-exports',env,60,record)
        text=verify_server_export_map(definition)
        record.update(complete_export_sha256=build.sha(definition),complete_export_bytes=definition.stat().st_size,
            complete_export_lines=len(text.splitlines()),required_entry_points=list(SERVER_ENTRIES))
        graph=json.loads((stage/'expanded-commands.json').read_text());objects=[stage/(Path(row['file']).stem+'.obj') for row in graph['compile']]
        dependencies={key:Path(path) for key,path in json.loads((stage/'link-inputs.json').read_text()).items()}
        dependencies['common_base']=root/'build/common/llama-common-base.lib'
        command=link_command(root,stage,graph['link'],objects,definition,dependencies)
        dll=stage/'llama-server-impl-v4.dll'
        command=[('/OUT:'+str(dll)) if value.upper().startswith('/OUT:') else value for value in command]
        build.run_owned(command,root,'sampler-complete-link',env,180,record,cwd=root/'build')
        record.update(status='built_not_loaded',dll_path=str(dll),dll_sha256=build.sha(dll),dll_bytes=dll.stat().st_size)
    except BaseException as error:record['error']=type(error).__name__+': '+str(error);raise
    finally:
        build.write(stage/'build-receipt-v4.json',record)
        print(json.dumps({key:value for key,value in record.items() if key not in ('steps','source_sha256','dependency_sha256','reused_objects_sha256')},indent=2),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output',type=Path,required=True);parser.add_argument('--build',action='store_true')
    parser.add_argument('--finish',action='store_true',help='Finish inspected compiled objects after exact output repair')
    parser.add_argument('--repair-link',action='store_true',help='Correct inspected missing base library/generated internal export, without recompilation')
    parser.add_argument('--repair-exports',action='store_true',help='Regenerate interrupted export map at a new path and require server entry points')
    args=parser.parse_args();root=args.output.resolve();stage=root/'sampler-backup-v1'
    declaration={'scope':'One conditional sampler-backup predicate; original math/sampler/rollback paths preserved. Default off; same DLL supports fresh matched controls.',
        'additional_peak_bytes':PEAK,'task_reservation_bytes':662700032,'project_reserved_peak_bytes':49839709026,
        'target':'llama-server-impl.dll only','source_checkout_copied':False,'dependency_copies':False,
        'model_loaded':False,'activation':False,'flag':FLAG,'generated_root':str(stage)}
    if not args.build:print(json.dumps(declaration,indent=2));return
    if os.name!='nt' or root.name!='native-commit-v1' or not root.is_relative_to(owned_root()):
        raise RuntimeError('Reuse the existing authorized native artifacts stage on Windows')
    if args.repair_exports:repair_exports(root,stage);return
    if args.finish or args.repair_link:finish(root,stage,repair_link=args.repair_link);return
    if stage.exists():raise RuntimeError('Previous server build preserved; inspect it before another action')
    before=build.bytes_under(root);task_before=build.bytes_under(root.parent)
    if before+PEAK>build.ADDITIONAL_PEAK-32*2**20 or task_before+PEAK>=662700032:
        raise RuntimeError('Server DLL peak does not fit existing native/task allowance')
    if shutil.disk_usage(system_root()).free<15*2**30 or shutil.disk_usage(ensure_owned_root()).free<15*2**30+PEAK:
        raise RuntimeError('Existing compiler disk reserves failed')
    cpu_path=root.parent/'sampler-backup-boundary-cpu-v2.json';cpu=json.loads(cpu_path.read_text())
    if not cpu['passed'] or cpu['skipped']:raise RuntimeError('Current native predicate/default/rollback CPU checks required')
    source=build.REPO/'native/llama.cpp';server=source/'tools/server'
    if cpu['sources_sha256'][str(server/'server-context.cpp')]!=build.sha(server/'server-context.cpp'):
        raise RuntimeError('Server source changed since CPU validation')
    before_source=json.loads((root.parent/'sampler-backup-pre-source-v1.json').read_text())
    if before_source['before_sha256']!=build.sha(build.ORIGINAL/'source/tools/server/server-context.cpp'):
        raise RuntimeError('Original server source differs from the preserved parent')
    pins={}
    for path in server.iterdir():
        if not path.is_file() or path.suffix not in ('.cpp','.h'):continue
        if path.name!='server-context.cpp' and build.sha(path)!=build.sha(build.ORIGINAL/'source/tools/server'/path.name):
            raise RuntimeError('Unreviewed server source delta: '+path.name)
        pins[str(path)]=build.sha(path)
    stage.mkdir();receipt={'status':'failed','declaration':declaration,'attempt_suffix':'-sampler-v1',
        'source_sha256':pins,'cpu_receipt_sha256':build.sha(cpu_path),'native_bytes_before':before,'task_bytes_before':task_before}
    try:
        env={k.upper():v for k,v in os.environ.items()}
        for key in ('TEMP','TMP','TMPDIR'):env[key]=str(root/'tmp')
        env['VSCMD_SKIP_SENDTELEMETRY']='1'
        prepared=subprocess.run(['cmd.exe','/d','/c',str(root/'prepare-msvc-v4.cmd')],cwd=root,capture_output=True,text=True,env=env,timeout=30)
        if prepared.returncode:raise RuntimeError('Existing compiler environment failed')
        for line in prepared.stdout.splitlines():
            if '=' in line and not line.startswith('='):
                key,value=line.split('=',1);env[key.upper()]=value
        build.write(stage/'before-cmake-cache.json',{'sha256':build.sha(root/'build/CMakeCache.txt'),
            'server_was_disabled':True,'purpose':'Generate supported compiler/link commands only; no Ninja build or asset download'})
        configure=[str(build.CMAKE),'-S',str(source),'-B',str(root/'build'),'-DLLAMA_BUILD_TOOLS=ON',
            '-DLLAMA_BUILD_SERVER=ON','-DLLAMA_BUILD_UI=OFF','-DLLAMA_USE_PREBUILT_UI=OFF']
        build.run_owned(configure,root,'sampler-configure',env,180,receipt)
        expanded=subprocess.run([str(build.NINJA),'-C',str(root/'build'),'-t','compdb','-x'],capture_output=True,text=True,timeout=30)
        if expanded.returncode:raise RuntimeError('Existing CMake command graph unavailable')
        rows=json.loads(expanded.stdout)
        compiles=[row for row in rows if 'cl.exe' in row['command'].lower() and
            row['output'].replace('\\','/').startswith('tools/server/')]
        links=[row for row in rows if row['output'].replace('\\','/')=='bin/llama-server-impl.dll']
        compiles=[row for row in compiles if Path(row['file']).name!='main.cpp']
        if len(compiles)!=16 or len(links)!=1:raise RuntimeError('Unexpected server-only build graph')
        # The existing UI payload and public MTMD imports are compatible inputs,
        # never rebuilt/copied into this diagnostic stage.
        dependencies={'ui':Path(r'D:\b6\tools\ui\Release\llama-ui.lib'),
            'ui_header':Path(r'D:\b6\tools\ui\ui.h'),
            'mtmd':Path(r'D:\Codex\strata\model-console\native-workspace-v1\build\tools\mtmd\Release\mtmd.lib'),
            'common':Path(r'D:\b6\common\Release\llama-common.lib'),
            'common_base':root/'build/common/llama-common-base.lib',
            'llama':build.ORIGINAL/'build/src/Release/llama.lib',
            'ggml':build.ORIGINAL/'build/ggml/src/Release/ggml.lib',
            'base':build.ORIGINAL/'build/ggml/src/Release/ggml-base.lib',
            'http':root/'build/vendor/cpp-httplib/cpp-httplib.lib'}
        receipt['dependency_sha256']={str(path):build.sha(path) for path in dependencies.values()}
        build.write(stage/'link-inputs.json',{key:str(path) for key,path in dependencies.items()})
        build.write(stage/'expanded-commands.json',{'compile':compiles,'link':links[0]})
        objects=[];exports=[]
        for index,row in enumerate(compiles,1):
            obj=stage/(Path(row['file']).stem+'.obj');command=build.windows_argv(row['command'])
            command=[value for value in command if not value.startswith(('/Fo','/Fd','/showIncludes'))]
            command+=['/Fo'+str(obj),'/I'+str(dependencies['ui_header'].parent)]
            build.run_owned(command,root,'sampler-object-'+str(index),env,180,receipt,cwd=root/'build');objects.append(obj)
            if row['output'].replace('\\','/').startswith('tools/server/CMakeFiles/llama-server-impl.dir/'):
                exports.append(obj)
        definition=stage/'exports.def';listing=stage/'exports.objs'
        with listing.open('x') as stream:stream.write('\n'.join(str(path) for path in exports)+'\n')
        build.run_owned([str(build.CMAKE),'-E','__create_def',str(definition),str(listing)],root,'sampler-exports',env,60,receipt)
        verify_server_export_map(definition)
        link=link_command(root,stage,links[0],objects,definition,dependencies)
        build.run_owned(link,root,'sampler-link',env,180,receipt,cwd=root/'build')
        if not all(build.sha(Path(path))==digest for path,digest in pins.items()):raise RuntimeError('Server source changed during compilation')
        receipt.update(status='built_not_loaded',dll_sha256=build.sha(stage/'llama-server-impl.dll'),
            dll_bytes=(stage/'llama-server-impl.dll').stat().st_size,stage_bytes=build.bytes_under(stage))
    except BaseException as error:receipt['error']=type(error).__name__+': '+str(error);raise
    finally:
        build.write(stage/'build-receipt.json',receipt)
        print(json.dumps({k:v for k,v in receipt.items() if k not in ('steps','source_sha256','dependency_sha256')},indent=2),flush=True)


if __name__=='__main__':main()
