"""CPU-only allocation adapter contracts; no GPU initialization or model request."""
import copy
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import allocation_adapters as allocation
import native_allocation_runtime as native
import qwen36_allocation_guard as guard
import guarded_qwen_backend as managed
from interactive_guard_settings import defaults


class NativeAllocationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory(prefix='allocation-contract-',dir=os.environ.get('STRATA_TEST_TMP'))
        self.root=Path(self.temp.name);self.base=self.root/'original';self.base.mkdir()
        self.runtime=self.root/'stage/runtime';self.runtime.mkdir(parents=True)
        for name,value in (('llama-server.exe',b'fixture server'),('ggml.dll',b'fixture core'),('ggml-vulkan.dll',b'original vulkan')):
            (self.base/name).write_bytes(value);(self.runtime/name).write_bytes(value)
        (self.runtime/'ggml-vulkan.dll').write_bytes(b'candidate allocation gate')
        self.manifest=self.runtime.parent/'build-receipt.json'
        self.data={'state':'built_not_model_qualified','native_policy_cpu_tests':True,'model_loaded':False,
            'installed_runtime_unchanged':True,'runtime_directory':str(self.runtime),
            'files':[{'name':p.name,'bytes':p.stat().st_size,'sha256':native.sha(p)} for p in sorted(self.runtime.iterdir())]}
        self.descriptor={'adapter':native.ADAPTER,'manifest':str(self.manifest)};self.save()
        self.owner=patch.object(native,'OWNED_ROOT',self.root);self.owner.start()
        self.plan={'exe':str(self.base/'llama-server.exe'),'argv':['--load-mode','none','--ctx-size','131072','--alias','canonical'],
            'artifact_kind':'cybertiel-mtp-q4xl-v1','environment_overrides':{'EXISTING_FLAG':'unchanged'},
            'allocation_capabilities':{'adapter':'llamacpp-file-backed-v1','interactive_default':'file-backed'}}

    def tearDown(self):
        self.owner.stop();self.temp.cleanup()

    def save(self):
        self.manifest.write_text(json.dumps(self.data));self.descriptor['manifest_sha256']=native.sha(self.manifest)

    def test_exact_round_trip_preserves_complete_recipe_and_existing_environment(self):
        before=copy.deepcopy(self.plan);prepared=native.prepare_plan(self.plan,self.descriptor,'private-candidate')
        self.assertEqual(self.plan,before)
        self.assertEqual(prepared['argv'][:-1],self.plan['argv'][:-1])
        self.assertEqual(prepared['environment_overrides'],self.plan['environment_overrides'])
        self.assertEqual(native.restore_plan(prepared),self.plan)

    def test_original_authority_survives_native_and_mapped_adapters(self):
        prepared=native.prepare_plan(self.plan,self.descriptor,'private-candidate')
        mapped=allocation.prepare_interactive_allocation(prepared)
        mapped['effective_interactive_policy']=defaults()
        mapped['native_allocation_admission']=native.policy_record(defaults())
        with patch('cybertiel_model.verify_artifact') as verify:
            guard.verify_artifact(mapped)
        original=verify.call_args.args[0]
        self.assertEqual(original['exe'],self.plan['exe']);self.assertEqual(original['argv'],self.plan['argv'])
        self.assertNotIn('native_allocation_adapter',original);self.assertNotIn('native_allocation_admission',original)

    def test_saved_guards_drive_only_process_local_allocation_timing(self):
        prepared=native.prepare_plan(self.plan,self.descriptor,'private-candidate');policy=defaults()
        env={'EXISTING':'retained'};changed,record=native.environment_for_plan(prepared,policy,env)
        self.assertEqual(env,{'EXISTING':'retained'});self.assertEqual(changed['EXISTING'],'retained')
        self.assertEqual(changed[native.ENV],'1;200000000;200000000;30000')
        self.assertEqual(record['commit_floor_bytes'],200000000)
        with self.assertRaises(ValueError):native.environment_for_plan(prepared,policy,{native.ENV:'1;0;0;0'})
        self.assertNotIn(native.RAM_ENV,changed)
        with self.assertRaisesRegex(ValueError,'Inherited native RAM'):
            native.environment_for_plan(prepared,policy,{native.RAM_ENV:'1;0;0;0'})
        for key,value in (('commit_stop_bytes',True),('commit_stop_bytes',-1),('pressure_wait_seconds',float('nan')),
                ('pressure_wait_seconds',301),('pressure_headroom_margin_bytes',2**40+1)):
            bad=copy.deepcopy(policy);bad[key]=value
            with self.assertRaises(ValueError):native.policy_record(bad)

    def test_changed_context_alias_executable_or_policy_refuses(self):
        prepared=native.prepare_plan(self.plan,self.descriptor,'private-candidate')
        for key in ('context','alias','exe','policy'):
            bad=copy.deepcopy(prepared)
            if key=='context':bad['argv'][3]='8192'
            elif key=='alias':bad['argv'][-1]='other'
            elif key=='exe':bad['exe']=self.plan['exe']
            else:
                bad['effective_interactive_policy']=defaults();bad['native_allocation_admission']=native.policy_record(defaults())
                bad['native_allocation_admission']['commit_floor_bytes']=0
            with self.assertRaises(ValueError):native.restore_plan(bad)

    def test_nesting_benchmark_and_unknown_descriptors_refuse(self):
        for key in ('native_allocation_adapter','native_workspace_adapter','benchmark_guard','allocation_policy'):
            with self.assertRaises(ValueError):native.prepare_plan({**self.plan,key:{}},self.descriptor,'candidate')
        for descriptor in ({**self.descriptor,'adapter':'unknown'},{**self.descriptor,'extra':True}):
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,descriptor,'candidate')

    def test_unpinned_dependencies_and_extra_members_refuse(self):
        (self.runtime/'ggml.dll').write_bytes(b'changed dependency')
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        (self.runtime/'ggml.dll').write_bytes((self.base/'ggml.dll').read_bytes())
        (self.runtime/'extra.dll').write_bytes(b'unreviewed')
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')

    def test_build_cpu_gate_and_manifest_owner_are_required(self):
        self.data['native_policy_cpu_tests']=False;self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.data['native_policy_cpu_tests']=True;self.data['runtime_directory']=str(self.base);self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')

    def test_cold_boundary_is_separate_explicit_adapter_with_exact_two_member_delta(self):
        self.descriptor['adapter']=native.COLD_ADAPTER
        (self.base/'llama-common.dll').write_bytes(b'original common')
        (self.runtime/'llama-common.dll').write_bytes(b'cold boundary common')
        self.data.update(original_shaders_byte_identical=True,complete_shader_array_order_identical=True,
            mtp_cold_boundary={'changed_sources':['common/speculative.cpp'],'input_row_cpu_tests':True,
                'complete_common_source_delta_verified':True,'original_source_sha256':'1'*64,
                'candidate_source_sha256':'2'*64,'cpu_receipt_sha256':'3'*64,'baseline_common_sha256':'4'*64})
        self.data['files']=[{'name':p.name,'bytes':p.stat().st_size,'sha256':native.sha(p)} for p in sorted(self.runtime.iterdir())]
        self.save();prepared=native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.assertEqual(native.restore_plan(prepared),self.plan)
        self.descriptor['adapter']=native.ADAPTER;self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.descriptor['adapter']=native.COLD_ADAPTER
        for key in ('input_row_cpu_tests','complete_common_source_delta_verified','cpu_receipt_sha256'):
            original=self.data['mtp_cold_boundary'].pop(key);self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
            self.data['mtp_cold_boundary'][key]=original

    def test_private_selector_uses_existing_canonical_model_adapter(self):
        config={'engine':'llamacpp','qwen_guard':'cybertiel-conservative-v1','model_name':'canonical',
            'native_allocation':self.descriptor}
        with patch.object(managed,'owned_profile',side_effect=lambda c:c),patch('cybertiel_model.runtime_plan',return_value=self.plan) as base:
            result=managed.runtime_plan(config,'private-selector',19082)
        base.assert_called_once_with({k:v for k,v in config.items() if k!='native_allocation'},'canonical',19082)
        self.assertEqual(result['argv'][-1],'private-selector')

    def test_sampler_backup_is_explicit_three_member_adapter_with_default_control_and_inherited_refusal(self):
        for name in ('llama-common.dll','llama-server-impl.dll'):
            (self.base/name).write_bytes(b'original '+name.encode())
            (self.runtime/name).write_bytes(b'candidate '+name.encode())
        self.data.update(original_shaders_byte_identical=True,complete_shader_array_order_identical=True,
            mtp_cold_boundary={'changed_sources':['common/speculative.cpp'],'input_row_cpu_tests':True,
                'complete_common_source_delta_verified':True,'original_source_sha256':'1'*64,
                'candidate_source_sha256':'2'*64,'cpu_receipt_sha256':'3'*64,'baseline_common_sha256':'4'*64},
            sampler_backup_boundary={'changed_sources':['tools/server/server-context.cpp'],'native_boundary_cpu_tests':True,
                'source_delta_verified':True,'default_path_preserved':True,'runtime_environment_flag':native.SAMPLER_ENV,
                'source_sha256':'5'*64,'cpu_receipt_sha256':'6'*64,'build_receipt_sha256':'7'*64})
        self.data['files']=[{'name':p.name,'bytes':p.stat().st_size,'sha256':native.sha(p)} for p in sorted(self.runtime.iterdir())]
        self.descriptor.update(adapter=native.SAMPLER_ADAPTER,sampler_backup_elision=False);self.save()
        control=native.prepare_plan(self.plan,self.descriptor,'control')
        control_env,_=native.environment_for_plan(control,defaults(),{})
        self.assertNotIn(native.SAMPLER_ENV,control_env)
        self.assertEqual(native.restore_plan(control),self.plan)
        self.descriptor['sampler_backup_elision']=True
        candidate=native.prepare_plan(self.plan,self.descriptor,'candidate')
        candidate_env,_=native.environment_for_plan(candidate,defaults(),{})
        self.assertEqual(candidate_env,{**control_env,native.SAMPLER_ENV:'1'})
        self.assertEqual(native.restore_plan(candidate),self.plan)
        with self.assertRaises(ValueError):native.environment_for_plan(candidate,defaults(),{native.SAMPLER_ENV:'1'})
        for key in ('native_boundary_cpu_tests','source_delta_verified','default_path_preserved','source_sha256'):
            value=self.data['sampler_backup_boundary'].pop(key);self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
            self.data['sampler_backup_boundary'][key]=value
        for value in (None,1,'1'):
            self.descriptor['sampler_backup_elision']=value;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.descriptor.update(adapter=native.GPU_TIMING_ADAPTER,sampler_backup_elision=True,
            gpu_timing={'concurrent':True,'print_every_graphs':256});self.save()
        diagnostic=native.prepare_plan(self.plan,self.descriptor,'diagnostic')
        diagnostic_env,_=native.environment_for_plan(diagnostic,defaults(),{})
        self.assertEqual(diagnostic_env,{**candidate_env,**native.GPU_TIMING_ENV})
        self.assertEqual(native.restore_plan(diagnostic),self.plan)
        for key in native.GPU_TIMING_ENV:
            with self.assertRaises(ValueError):native.environment_for_plan(control,defaults(),{key:'1'})
        for value in ({'concurrent':False,'print_every_graphs':256},{'concurrent':True,'print_every_graphs':1},
                {'concurrent':1,'print_every_graphs':256},{'concurrent':True,'print_every_graphs':256.0},None):
            self.descriptor['gpu_timing']=value;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'diagnostic')
        self.descriptor.pop('gpu_timing')
        self.descriptor.update(adapter=native.OPENMP_WAIT_ADAPTER,openmp_wait={'runtime':'llvm-libomp','blocktime_ms':'default'})
        self.save();wait_control=native.prepare_plan(self.plan,self.descriptor,'wait-control')
        environment,_=native.environment_for_plan(wait_control,defaults(),{})
        self.assertEqual(environment,{**candidate_env,'KMP_SETTINGS':'1'})
        self.descriptor['openmp_wait']['blocktime_ms']=0;self.save()
        wait_candidate=native.prepare_plan(self.plan,self.descriptor,'wait-candidate')
        environment,_=native.environment_for_plan(wait_candidate,defaults(),{})
        self.assertEqual(environment,{**candidate_env,'KMP_BLOCKTIME':'0','KMP_SETTINGS':'1'})
        self.assertEqual(native.restore_plan(wait_candidate),self.plan)
        for key in ('KMP_BLOCKTIME','OMP_WAIT_POLICY','KMP_SETTINGS'):
            with self.assertRaises(ValueError):native.environment_for_plan(wait_candidate,defaults(),{key:'0'})
        for value in (None,{}, {'runtime':'msvc-vcomp','blocktime_ms':0},
                {'runtime':'llvm-libomp','blocktime_ms':False},{'runtime':'llvm-libomp','blocktime_ms':0.0},
                {'runtime':'llvm-libomp','blocktime_ms':'0'},{'runtime':'llvm-libomp','blocktime_ms':1},
                {'runtime':'llvm-libomp','blocktime_ms':0,'threads':1}):
            self.descriptor['openmp_wait']=value;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'wait-candidate')

    def test_priority_environment_is_refused_for_every_unselected_adapter(self):
        plan=native.prepare_plan(self.plan,self.descriptor,'candidate')
        for key in {*native.KV_PRIORITY_ENV,native.BUFFER_PACKING_ENV,native.OWNER_OBSERVATION_ENV,native.PROJECTOR_MAPPING_ENV}:
            with self.assertRaises(ValueError):native.environment_for_plan(plan,defaults(),{key:'1'})

    def test_private_priority_requires_four_exact_members_and_frozen_native_gates(self):
        self.test_sampler_backup_is_explicit_three_member_adapter_with_default_control_and_inherited_refusal()
        self.descriptor.update(adapter=native.KV_PRIORITY_ADAPTER,
            openmp_wait={'runtime':'llvm-libomp','blocktime_ms':0},kv_memory_priority='low')
        (self.base/'llama.dll').write_bytes(b'original cache owner')
        (self.runtime/'llama.dll').write_bytes(b'candidate cache priority owner')
        self.data['files']=[{'name':p.name,'bytes':p.stat().st_size,'sha256':native.sha(p)} for p in sorted(self.runtime.iterdir())]
        self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.data['kv_memory_priority']={'changed_sources':['ggml/src/ggml-vulkan/ggml-vulkan-types.h',
            'ggml/src/ggml-vulkan/ggml-vulkan.cpp','src/llama-kv-cache.cpp'],
            'native_owner_refusals_and_bytes_passed':True,'default_path_preserved':True,'cache_only_hook_verified':True,
            'native_receipt_sha256':'8'*64,'vulkan_build_receipt_sha256':'9'*64,'llama_build_receipt_sha256':'a'*64}
        self.save();prepared=native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.assertEqual(native.restore_plan(prepared),self.plan)
        environment,_=native.environment_for_plan(prepared,defaults(),{})
        self.assertEqual(environment['LLAMA_KV_MEMORY_PRIORITY'],'low')
        self.assertEqual(environment['GGML_VK_ENABLE_PAGEABLE_MEMORY'],'1')
        self.assertEqual(environment['GGML_VK_ENABLE_MEMORY_PRIORITY'],'1')
        self.assertEqual(environment['KMP_BLOCKTIME'],'0')
        self.descriptor['kv_memory_priority']='high';control=native.prepare_plan(self.plan,self.descriptor,'control')
        control_env,_=native.environment_for_plan(control,defaults(),{})
        self.assertEqual(control_env,{**environment,'LLAMA_KV_MEMORY_PRIORITY':'high'})
        for value in (None,0,False,'0','medium',{},[]):
            self.descriptor['kv_memory_priority']=value
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.descriptor['kv_memory_priority']='low'
        for key in ('default_path_preserved','cache_only_hook_verified','native_owner_refusals_and_bytes_passed','native_receipt_sha256'):
            original=self.data['kv_memory_priority'].pop(key);self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
            self.data['kv_memory_priority'][key]=original

    def test_buffer_packing_is_default_off_bounded_and_the_only_new_factor(self):
        self.test_private_priority_requires_four_exact_members_and_frozen_native_gates()
        self.descriptor.update(adapter=native.BUFFER_PACKING_ADAPTER,kv_memory_priority='high',vulkan_suballocation_bytes=2*2**30)
        self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.data['buffer_packing']={'runtime_environment_flag':native.BUFFER_PACKING_ENV,
            'native_allocator_bytes_and_cap_readback_passed':True,'same_native_binary':True,
            'default_path_preserved':True,'native_receipt_sha256':'b'*64}
        self.save();candidate=native.prepare_plan(self.plan,self.descriptor,'candidate')
        candidate_env,_=native.environment_for_plan(candidate,defaults(),{})
        self.assertEqual(native.restore_plan(candidate),self.plan)
        self.assertEqual(candidate_env[native.BUFFER_PACKING_ENV],str(2*2**30))
        self.assertEqual(candidate_env['LLAMA_KV_MEMORY_PRIORITY'],'high')
        self.descriptor['vulkan_suballocation_bytes']=2**30;self.save()
        control=native.prepare_plan(self.plan,self.descriptor,'control')
        control_env,_=native.environment_for_plan(control,defaults(),{})
        self.assertEqual(candidate_env,{**control_env,native.BUFFER_PACKING_ENV:str(2*2**30)})
        with self.assertRaises(ValueError):native.environment_for_plan(control,defaults(),{native.BUFFER_PACKING_ENV:str(2**30)})
        for value in (None,False,0,-1,65536,3*2**30,8*2**30,float(2**30),'2147483648'):
            self.descriptor['vulkan_suballocation_bytes']=value
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.descriptor['vulkan_suballocation_bytes']=2*2**30;self.descriptor['kv_memory_priority']='low'
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
        self.descriptor['kv_memory_priority']='high'
        for key in ('native_allocator_bytes_and_cap_readback_passed','same_native_binary','default_path_preserved','native_receipt_sha256'):
            value=self.data['buffer_packing'].pop(key);self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'candidate')
            self.data['buffer_packing'][key]=value

    def test_real_managed_constructor_derives_policy_without_reducing_any_guard(self):
        import cybertiel_model as model
        config=model.managed_profile(model.MANAGED_ADAPTIVE);before=copy.deepcopy(config)
        config['native_allocation']=self.descriptor
        with patch.object(native,'verified_bundle',return_value=self.runtime/'llama-server.exe'):
            session=managed.GuardedQwen(config,model.NATIVE,19082,Mock(),'fixture-key')
        self.assertEqual({k:v for k,v in config.items() if k!='native_allocation'},before)
        self.assertEqual(session.environment[native.ENV],'1;200000000;200000000;30000')
        self.assertEqual(session.snapshot()['hard_commit_floor_bytes'],200000000)
        self.assertEqual(session.snapshot()['hard_ram_floor_bytes'],200000000)
        self.assertEqual(session.snapshot()['native_allocation_admission']['commit_floor_bytes'],200000000)
        self.assertEqual(session.plan['argv'][session.plan['argv'].index('--ctx-size')+1],'131072')

    def test_memory_policy_uncouples_packing_without_reinterpreting_legacy_adapters(self):
        self.test_buffer_packing_is_default_off_bounded_and_the_only_new_factor()
        self.data['buffer_packing']['native_receipt_sha256']='b'*64
        self.descriptor.pop('kv_memory_priority')
        self.descriptor.update(adapter=native.MEMORY_POLICY_ADAPTER,vulkan_memory_policy='default')
        self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'normal')
        self.data['memory_policy']={'runtime_owner_observation_flag':native.OWNER_OBSERVATION_ENV,
            'changed_core_sources':['src/llama-kv-cache.cpp'],'native_disabled_priority_refused':True,
            'native_enabled_priority_and_bytes_passed':True,'native_owner_observation_and_refusals_passed':True,
            'default_path_preserved':True,'same_vulkan_binary':True,'native_receipt_sha256':'c'*64,
            'core_build_receipt_sha256':'d'*64}
        self.save();prepared=native.prepare_plan(self.plan,self.descriptor,'normal')
        normal,_=native.environment_for_plan(prepared,defaults(),{'EXISTING':'preserved'})
        self.assertEqual(native.restore_plan(prepared),self.plan)
        self.assertFalse(native.KV_PRIORITY_ENV&normal.keys())
        self.assertEqual(normal[native.BUFFER_PACKING_ENV],str(2*2**30))
        self.assertEqual(normal[native.OWNER_OBSERVATION_ENV],'1')
        self.descriptor['vulkan_memory_policy']='pageable-kv-high';self.save()
        prepared=native.prepare_plan(self.plan,self.descriptor,'pageable')
        pageable,_=native.environment_for_plan(prepared,defaults(),{'EXISTING':'preserved'})
        self.assertEqual(pageable,{**normal,'GGML_VK_ENABLE_MEMORY_PRIORITY':'1',
            'GGML_VK_ENABLE_PAGEABLE_MEMORY':'1','LLAMA_KV_MEMORY_PRIORITY':'high'})
        for key in (*native.KV_PRIORITY_ENV,native.OWNER_OBSERVATION_ENV,native.BUFFER_PACKING_ENV):
            with self.assertRaises(ValueError):native.environment_for_plan(prepared,defaults(),{key:'0'})
        for value in (None,False,0,'normal','high',''):
            self.descriptor['vulkan_memory_policy']=value;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'invalid')
        self.descriptor['vulkan_memory_policy']='default'
        for key in ('native_disabled_priority_refused','native_enabled_priority_and_bytes_passed',
                'native_owner_observation_and_refusals_passed','default_path_preserved','same_vulkan_binary',
                'native_receipt_sha256','core_build_receipt_sha256'):
            original=self.data['memory_policy'].pop(key);self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'invalid')
            self.data['memory_policy'][key]=original

    def test_projector_mapping_needs_five_exact_members_and_actual_image_commit_gates(self):
        self.test_memory_policy_uncouples_packing_without_reinterpreting_legacy_adapters()
        (self.base/'mtmd.dll').write_bytes(b'original vision')
        (self.runtime/'mtmd.dll').write_bytes(b'candidate readonly vision')
        self.data['files']=[{'name':p.name,'bytes':p.stat().st_size,'sha256':native.sha(p)} for p in sorted(self.runtime.iterdir())]
        self.descriptor.update(adapter=native.PROJECTOR_MAPPING_ADAPTER,cpu_projector_mapping=False)
        self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'private')
        self.data['cpu_projector_mapping']={'runtime_environment_flag':native.PROJECTOR_MAPPING_ENV,
            'changed_sources':['tools/mtmd/clip.cpp','tools/mtmd/readonly-cpu-weights.hpp'],
            'native_readonly_owner_and_extent_refusals_passed':True,'all_stored_weight_bytes_identical':True,
            'actual_image_embedding_bytes_identical':True,'material_private_commit_gate_passed':True,
            'default_path_preserved':True,'original_mtmd_exports_identical':True,
            'native_metadata_default_mapped_estimation_passed':True,'native_metadata_invalid_selector_refused':True,
            'native_owner_receipt_sha256':'e'*64,'vision_build_receipt_sha256':'f'*64,'baseline_mtmd_sha256':native.sha(self.base/'mtmd.dll'),
            'native_metadata_receipt_sha256':'2'*64}
        self.save();control=native.prepare_plan(self.plan,self.descriptor,'private')
        control_env,_=native.environment_for_plan(control,defaults(),{})
        self.assertNotIn(native.PROJECTOR_MAPPING_ENV,control_env)
        self.descriptor['cpu_projector_mapping']=True;candidate=native.prepare_plan(self.plan,self.descriptor,'mapped')
        candidate_env,_=native.environment_for_plan(candidate,defaults(),{})
        self.assertEqual(candidate_env,{**control_env,native.PROJECTOR_MAPPING_ENV:'1'})
        self.assertEqual(native.restore_plan(candidate),self.plan)
        with self.assertRaises(ValueError):native.environment_for_plan(candidate,defaults(),{native.PROJECTOR_MAPPING_ENV:'0'})
        for value in (None,0,1,'1',{}):
            self.descriptor['cpu_projector_mapping']=value;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'invalid')
        self.descriptor['cpu_projector_mapping']=True
        for key in ('native_readonly_owner_and_extent_refusals_passed','all_stored_weight_bytes_identical',
                'actual_image_embedding_bytes_identical','material_private_commit_gate_passed','default_path_preserved',
                'original_mtmd_exports_identical','native_metadata_default_mapped_estimation_passed','native_metadata_invalid_selector_refused',
                'native_owner_receipt_sha256','vision_build_receipt_sha256','baseline_mtmd_sha256','native_metadata_receipt_sha256'):
            value=self.data['cpu_projector_mapping'].pop(key);self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'invalid')
            self.data['cpu_projector_mapping'][key]=value

    def test_host_ram_version_requires_native_gates_preserves_recipe_and_uses_saved_floors(self):
        self.test_projector_mapping_needs_five_exact_members_and_actual_image_commit_gates()
        self.descriptor.update(adapter=native.HOST_RAM_ADAPTER,host_ram_admission=False)
        self.save()
        with self.assertRaisesRegex(ValueError,'Host RAM admission lacks'):
            native.prepare_plan(self.plan,self.descriptor,'new-control')
        self.data['host_ram_admission']={'runtime_environment_flag':native.RAM_ENV,
            'changed_sources':['ggml/src/ggml-vulkan/ggml-vulkan-buffers.cpp'],
            'exact_native_gate_cpu_regression_passed':True,'native_default_and_enabled_full_bytes_passed':True,
            'native_ram_and_commit_refusals_passed':True,'original_shader_bytes_and_order_preserved':True,
            'native_receipt_sha256':'1'*64,'cpu_receipt_sha256':'2'*64,
            'vulkan_build_receipt_sha256':'3'*64,'shader_receipt_sha256':'4'*64}
        self.plan['effective_interactive_policy']=defaults();self.save()
        control=native.prepare_plan(self.plan,self.descriptor,'new-control')
        control_env,control_record=native.environment_for_plan(control,defaults(),{'EXISTING':'keep'})
        self.assertNotIn(native.RAM_ENV,control_env)
        self.descriptor['host_ram_admission']=True;self.save()
        candidate=native.prepare_plan(self.plan,self.descriptor,'new-candidate')
        candidate_env,record=native.environment_for_plan(candidate,defaults(),{'EXISTING':'keep'})
        self.assertEqual(candidate_env,{**control_env,native.RAM_ENV:'1;200000000;200000000;30000'})
        self.assertEqual(record['ram_floor_bytes'],200000000)
        candidate['native_allocation_admission']=record
        self.assertEqual(native.restore_plan(candidate),self.plan)
        candidate['native_allocation_admission']={**record,'ram_floor_bytes':0}
        with self.assertRaises(ValueError):native.restore_plan(candidate)
        for bad in (True,-1,2**40+1,'200000000'):
            policy={**defaults(),'ram_stop_bytes':bad}
            with self.assertRaises(ValueError):native.environment_for_plan(control|{'native_allocation_adapter':candidate['native_allocation_adapter']},policy,{})
        for bad in (None,0,1,'1',{}):
            self.descriptor['host_ram_admission']=bad;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'bad')
        self.descriptor['host_ram_admission']=True
        for key in self.data['host_ram_admission']:
            original=self.data['host_ram_admission'][key]
            self.data['host_ram_admission'][key]=False;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'bad-gate')
            self.data['host_ram_admission'][key]=original

    def test_projector_forwarders_pin_only_original_dependency_and_actual_loader_evidence(self):
        self.test_projector_mapping_needs_five_exact_members_and_actual_image_commit_gates()
        forwarding={'path':str(self.base/'mtmd.dll'),'sha256':native.sha(self.base/'mtmd.dll'),
            'symbols':['??private_helper@std@@YAXXZ'],'loader_addresses_verified':True,'verification_receipt_sha256':'1'*64}
        self.data['cpu_projector_mapping']['preserved_export_forwarders']=forwarding;self.save()
        prepared=native.prepare_plan(self.plan,self.descriptor,'forwarded')
        self.assertEqual(native.restore_plan(prepared),self.plan)
        mutations={'path':str(self.runtime/'mtmd.dll'),'sha256':'0'*64,'symbols':['public_c_api'],
            'loader_addresses_verified':False,'verification_receipt_sha256':'not-a-hash'}
        for key,value in mutations.items():
            original=forwarding[key];forwarding[key]=value;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'invalid')
            forwarding[key]=original
        for symbols in ([],['?one@std@@','?one@std@@'],['?bad name@std@@'],['?bad"name@std@@']):
            forwarding['symbols']=symbols;self.save()
            with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'invalid')
        forwarding['symbols']=['??private_helper@std@@YAXXZ']
        (self.base/'mtmd.dll').write_bytes(b'changed original');self.save()
        with self.assertRaises(ValueError):native.prepare_plan(self.plan,self.descriptor,'changed-dependency')


if __name__=='__main__':unittest.main()
