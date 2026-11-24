"""Explicit private Vulkan allocation timing adapter; never changes model math."""
import copy
import hashlib
import json
from pathlib import Path

from allocation_adapters import argv_hash

ADAPTER='vulkan-host-commit-admission-v1'
COLD_ADAPTER='vulkan-admission-mtp-cold-boundary-v1'
SAMPLER_ADAPTER='vulkan-admission-mtp-sampler-backup-v1'
GPU_TIMING_ADAPTER='vulkan-admission-mtp-gpu-timing-v1'
OPENMP_WAIT_ADAPTER='vulkan-admission-mtp-openmp-wait-v1'
KV_PRIORITY_ADAPTER='vulkan-admission-mtp-kv-priority-v1'
BUFFER_PACKING_ADAPTER='vulkan-admission-mtp-buffer-packing-v1'
KV_PRIORITY_ADAPTERS={KV_PRIORITY_ADAPTER,BUFFER_PACKING_ADAPTER}
SAMPLER_ADAPTERS={SAMPLER_ADAPTER,GPU_TIMING_ADAPTER,OPENMP_WAIT_ADAPTER,*KV_PRIORITY_ADAPTERS}
WAIT_ADAPTERS={OPENMP_WAIT_ADAPTER,*KV_PRIORITY_ADAPTERS}
KV_PRIORITY_ENV={'GGML_VK_ENABLE_MEMORY_PRIORITY','GGML_VK_ENABLE_PAGEABLE_MEMORY','LLAMA_KV_MEMORY_PRIORITY'}
BUFFER_PACKING_ENV='GGML_VK_SUBALLOCATION_BLOCK_SIZE'
SAMPLER_ENV='VEYRA_SKIP_UNUSED_SAMPLER_BACKUP'
GPU_TIMING_ENV={'GGML_VK_PERF_LOGGER':'1','GGML_VK_PERF_LOGGER_CONCURRENT':'1','GGML_VK_PERF_LOGGER_FREQUENCY':'256'}
CHANGED_MEMBERS={ADAPTER:{'ggml-vulkan.dll'},COLD_ADAPTER:{'ggml-vulkan.dll','llama-common.dll'},
    SAMPLER_ADAPTER:{'ggml-vulkan.dll','llama-common.dll','llama-server-impl.dll'},
    GPU_TIMING_ADAPTER:{'ggml-vulkan.dll','llama-common.dll','llama-server-impl.dll'},
    OPENMP_WAIT_ADAPTER:{'ggml-vulkan.dll','llama-common.dll','llama-server-impl.dll'},
    KV_PRIORITY_ADAPTER:{'ggml-vulkan.dll','llama.dll','llama-common.dll','llama-server-impl.dll'},
    BUFFER_PACKING_ADAPTER:{'ggml-vulkan.dll','llama.dll','llama-common.dll','llama-server-impl.dll'}}
ENV='STRATA_VK_HOST_COMMIT_ADMISSION'
OWNED_ROOT=Path(r'H:\AgentArtifacts\projects\veyra')


def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()


def verified_bundle(descriptor,original_exe):
    expected={'adapter','manifest','manifest_sha256'}
    if descriptor.get('adapter') in SAMPLER_ADAPTERS:expected.add('sampler_backup_elision')
    if descriptor.get('adapter')==GPU_TIMING_ADAPTER:expected.add('gpu_timing')
    if descriptor.get('adapter') in WAIT_ADAPTERS:expected.add('openmp_wait')
    if descriptor.get('adapter') in KV_PRIORITY_ADAPTERS:expected.add('kv_memory_priority')
    if descriptor.get('adapter')==BUFFER_PACKING_ADAPTER:expected.add('vulkan_suballocation_bytes')
    if (set(descriptor)!=expected or descriptor['adapter'] not in CHANGED_MEMBERS or
            (descriptor['adapter'] in SAMPLER_ADAPTERS and type(descriptor['sampler_backup_elision']) is not bool) or
            (descriptor['adapter']==GPU_TIMING_ADAPTER and
                (descriptor['sampler_backup_elision'] is not True or descriptor['gpu_timing']!={'concurrent':True,'print_every_graphs':256} or
                 type(descriptor['gpu_timing'].get('concurrent')) is not bool or type(descriptor['gpu_timing'].get('print_every_graphs')) is not int))):
        raise ValueError('Unreviewed native allocation adapter descriptor')
    if descriptor['adapter'] in WAIT_ADAPTERS:
        wait=descriptor['openmp_wait']
        if (not isinstance(wait,dict) or set(wait)!={'runtime','blocktime_ms'} or wait['runtime']!='llvm-libomp' or
                not (wait['blocktime_ms']=='default' or type(wait['blocktime_ms']) is int and wait['blocktime_ms']==0) or
                descriptor['sampler_backup_elision'] is not True):
            raise ValueError('Unreviewed native OpenMP wait policy')
    if descriptor['adapter'] in KV_PRIORITY_ADAPTERS:
        if (descriptor['kv_memory_priority'] not in ('low','high') or
                descriptor['openmp_wait']['blocktime_ms']!=0):
            raise ValueError('Unreviewed KV priority policy')
    if descriptor['adapter']==BUFFER_PACKING_ADAPTER:
        size=descriptor['vulkan_suballocation_bytes']
        if (type(size) is not int or not 256*2**20<=size<=4*2**30 or size&(size-1) or
                descriptor['kv_memory_priority']!='high'):
            raise ValueError('Unreviewed Vulkan buffer-packing policy')
    manifest=Path(descriptor['manifest'])
    if not manifest.resolve().is_relative_to(OWNED_ROOT.resolve()) or manifest.stat().st_size>256*1024:
        raise ValueError('Native allocation manifest is outside the owned H root or too large')
    if sha(manifest)!=descriptor['manifest_sha256']:raise ValueError('Native allocation build receipt changed')
    data=json.loads(manifest.read_text())
    if descriptor['adapter'] in KV_PRIORITY_ADAPTERS:
        priority=data.get('kv_memory_priority',{})
        if (priority.get('changed_sources')!=['ggml/src/ggml-vulkan/ggml-vulkan-types.h',
                'ggml/src/ggml-vulkan/ggml-vulkan.cpp','src/llama-kv-cache.cpp'] or
                any(priority.get(key) is not True for key in
                    ('native_owner_refusals_and_bytes_passed','default_path_preserved','cache_only_hook_verified')) or
                any(not isinstance(priority.get(key),str) or len(priority[key])!=64 or
                    any(c not in '0123456789abcdef' for c in priority[key]) for key in
                    ('native_receipt_sha256','vulkan_build_receipt_sha256','llama_build_receipt_sha256'))):
            raise ValueError('KV priority adapter lacks native ownership/byte/default/cache-only gates')
    if descriptor['adapter']==BUFFER_PACKING_ADAPTER:
        packing=data.get('buffer_packing',{})
        if (packing.get('runtime_environment_flag')!=BUFFER_PACKING_ENV or
                any(packing.get(key) is not True for key in
                    ('native_allocator_bytes_and_cap_readback_passed','same_native_binary','default_path_preserved')) or
                not isinstance(packing.get('native_receipt_sha256'),str) or
                len(packing['native_receipt_sha256'])!=64 or
                any(c not in '0123456789abcdef' for c in packing['native_receipt_sha256'])):
            raise ValueError('Buffer packing lacks actual native allocator/byte/readback gates')
    if descriptor['adapter'] in {COLD_ADAPTER,*SAMPLER_ADAPTERS}:
        cold=data.get('mtp_cold_boundary',{})
        if (cold.get('changed_sources')!=['common/speculative.cpp'] or cold.get('input_row_cpu_tests') is not True or
                cold.get('complete_common_source_delta_verified') is not True or
                data.get('original_shaders_byte_identical') is not True or
                data.get('complete_shader_array_order_identical') is not True or
                any(not isinstance(cold.get(key),str) or len(cold[key])!=64 or
                    any(c not in '0123456789abcdef' for c in cold[key]) for key in
                    ('original_source_sha256','candidate_source_sha256','cpu_receipt_sha256','baseline_common_sha256'))):
            raise ValueError('Cold-boundary adapter lacks its exact source/CPU/original-shader gates')
    if descriptor['adapter'] in SAMPLER_ADAPTERS:
        backup=data.get('sampler_backup_boundary',{})
        if (backup.get('changed_sources')!=['tools/server/server-context.cpp'] or
                backup.get('native_boundary_cpu_tests') is not True or
                backup.get('source_delta_verified') is not True or backup.get('default_path_preserved') is not True or
                backup.get('runtime_environment_flag')!=SAMPLER_ENV or
                any(not isinstance(backup.get(key),str) or len(backup[key])!=64 or
                    any(c not in '0123456789abcdef' for c in backup[key]) for key in
                    ('source_sha256','cpu_receipt_sha256','build_receipt_sha256'))):
            raise ValueError('Sampler-backup adapter lacks its exact source/default/CPU gates')
    if (data.get('state')!='built_not_model_qualified' or data.get('native_policy_cpu_tests') is not True or
            data.get('model_loaded') is not False or data.get('installed_runtime_unchanged') is not True):
        raise ValueError('Native allocation bundle lacks its declared isolated build/CPU gates')
    runtime=Path(data['runtime_directory']);baseline=Path(original_exe).parent
    if runtime.resolve().parent!=manifest.resolve().parent or runtime.name!='runtime':
        raise ValueError('Native allocation runtime is outside its build owner')
    files=data.get('files')
    if not isinstance(files,list) or not 1<=len(files)<=32:raise ValueError('Native bundle member bound exceeded')
    names=set();changed=set()
    for row in files:
        if set(row)!={'name','bytes','sha256'}:raise ValueError('Native bundle member fields differ')
        name=row['name'];path=runtime/name
        if Path(name).name!=name or name.casefold() in names or path.suffix.lower() not in ('.dll','.exe'):
            raise ValueError('Invalid or duplicate native bundle member')
        names.add(name.casefold())
        if (not path.resolve().is_relative_to(runtime.resolve()) or type(row['bytes']) is not int or
                not 0<row['bytes']<=128*2**20 or path.stat().st_size!=row['bytes'] or sha(path)!=row['sha256']):
            raise ValueError('Native allocation bundle changed: '+name)
        original=baseline/name
        if not original.is_file():raise ValueError('Unreviewed additional native runtime member: '+name)
        if sha(original)!=row['sha256']:changed.add(name)
    if changed!=CHANGED_MEMBERS[descriptor['adapter']] or Path(original_exe).name.casefold() not in names:
        raise ValueError('Native adapter changed members outside its exact reviewed DLL set')
    if {p.name.casefold() for p in runtime.iterdir() if p.is_file()}!=names:
        raise ValueError('Unpinned additional runtime files')
    return runtime/Path(original_exe).name


def prepare_plan(plan,descriptor,alias):
    if any(key in plan for key in ('native_allocation_adapter','native_workspace_adapter','benchmark_guard','allocation_policy')):
        raise ValueError('Native allocation adapter requires an untransformed interactive parent')
    args=plan['argv']
    if args.count('--alias')!=1 or args.index('--alias')+1>=len(args):raise ValueError('One explicit alias required')
    executable=verified_bundle(descriptor,plan['exe']);result=copy.deepcopy(plan);index=args.index('--alias')+1
    result['exe']=str(executable);result['argv'][index]=alias
    result['native_allocation_adapter']={'descriptor':copy.deepcopy(descriptor),'original_exe':plan['exe'],
        'original_alias':args[index],'original_argv_sha256':argv_hash(args),'effective_alias':alias}
    return result


def policy_record(policy):
    floor=policy['commit_stop_bytes'];margin=policy['pressure_headroom_margin_bytes'];wait=policy['pressure_wait_seconds']
    if (type(floor) is not int or not 0<=floor<=2**40 or type(margin) is not int or not 0<=margin<=2**40 or
            type(wait) not in (int,float) or not 0<=wait<=300):
        raise ValueError('Invalid native allocation admission settings')
    return {'adapter':ADAPTER,'commit_floor_bytes':floor,'headroom_margin_bytes':margin,
        'maximum_wait_ms':int(wait*1000),
        'scope':'Before each exact native Vulkan memory allocation, not an OS reservation or private-commit reduction.',
        'preserves':'Model bytes, all experts, placement, context, KV precision, sampling and emergency guards.'}


def environment_for_plan(plan,policy,environment):
    if 'native_allocation_adapter' not in plan:raise ValueError('No explicit native allocation capability')
    if ENV in environment:raise ValueError('Inherited native allocation override is not permitted')
    if SAMPLER_ENV in environment:raise ValueError('Inherited sampler-backup treatment is not permitted')
    if set(GPU_TIMING_ENV)&set(environment):raise ValueError('Inherited GPU timing instrumentation is not permitted')
    if KV_PRIORITY_ENV&set(environment):raise ValueError('Inherited KV priority override is not permitted')
    if BUFFER_PACKING_ENV in environment:raise ValueError('Inherited Vulkan buffer-packing override is not permitted')
    result=dict(environment);record=policy_record(policy)
    result[ENV]='1;'+str(record['commit_floor_bytes'])+';'+str(record['headroom_margin_bytes'])+';'+str(record['maximum_wait_ms'])
    descriptor=plan['native_allocation_adapter']['descriptor']
    if descriptor['adapter'] in WAIT_ADAPTERS:
        if {'KMP_BLOCKTIME','OMP_WAIT_POLICY','KMP_SETTINGS'}&set(environment):raise ValueError('Inherited OpenMP waiting override is not permitted')
        result['KMP_SETTINGS']='1'
        if descriptor['openmp_wait']['blocktime_ms']==0:result['KMP_BLOCKTIME']='0'
    if descriptor['adapter'] in KV_PRIORITY_ADAPTERS:
        result.update(GGML_VK_ENABLE_MEMORY_PRIORITY='1',GGML_VK_ENABLE_PAGEABLE_MEMORY='1',
            LLAMA_KV_MEMORY_PRIORITY=descriptor['kv_memory_priority'])
    if descriptor['adapter']==BUFFER_PACKING_ADAPTER:
        result[BUFFER_PACKING_ENV]=str(descriptor['vulkan_suballocation_bytes'])
    if descriptor['adapter'] in SAMPLER_ADAPTERS and descriptor['sampler_backup_elision']:
        result[SAMPLER_ENV]='1'
    if descriptor['adapter']==GPU_TIMING_ADAPTER:result.update(GPU_TIMING_ENV)
    return result,record


def restore_plan(plan):
    result=copy.deepcopy(plan);marker=result.pop('native_allocation_adapter')
    if set(marker)!={'descriptor','original_exe','original_alias','original_argv_sha256','effective_alias'}:
        raise ValueError('Native allocation transformation metadata differs')
    record=result.pop('native_allocation_admission',None)
    if record is not None and record!=policy_record(result['effective_interactive_policy']):
        raise ValueError('Native allocation policy differs from the effective saved guards')
    expected=verified_bundle(marker['descriptor'],marker['original_exe'])
    if result['exe']!=str(expected):raise ValueError('Native allocation executable changed')
    args=result['argv']
    if args.count('--alias')!=1 or args[args.index('--alias')+1]!=marker['effective_alias']:
        raise ValueError('Native allocation effective alias changed')
    args[args.index('--alias')+1]=marker['original_alias'];result['exe']=marker['original_exe']
    if argv_hash(args)!=marker['original_argv_sha256']:raise ValueError('Native allocation parent recipe changed')
    checked=copy.deepcopy(plan);checked.pop('native_allocation_admission',None)
    if prepare_plan(result,marker['descriptor'],marker['effective_alias'])!=checked:
        raise ValueError('Native allocation transformation changed')
    return result
