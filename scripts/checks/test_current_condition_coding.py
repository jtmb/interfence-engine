"""Frozen long-form screen contracts; no model load or request."""
import copy
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'benchmarks'))
import current_condition_coding as screen


class CodingScreenTests(unittest.TestCase):
    def test_projector_mapping_requires_actual_selector_and_bounded_native_loader_evidence(self):
        descriptor={'cpu_projector_mapping':True};environment={'VEYRA_MTMD_CPU_MMAP':'1'}
        text='load_tensors: readonly CPU mapped projector weights = 12.50 MiB, 17 tensors\n'
        value=screen.cpu_projector_mapping_observation(descriptor,environment,text)
        self.assertEqual(value['native_mapped_loads'],[{'reported_size_mib':'12.50','tensors':17}])
        for log in ('',text.replace('17 tensors','0 tensors'),text.replace('17 tensors','65537 tensors'),text.replace('12.50','8192.01')):
            with self.assertRaises(RuntimeError):screen.cpu_projector_mapping_observation(descriptor,environment,log)
        with self.assertRaises(RuntimeError):screen.cpu_projector_mapping_observation(descriptor,{},text)
        descriptor['cpu_projector_mapping']=False
        self.assertFalse(screen.cpu_projector_mapping_observation(descriptor,{},'normal CPU weights')['enabled'])
        with self.assertRaises(RuntimeError):screen.cpu_projector_mapping_observation(descriptor,{},text)

    def test_normal_memory_policy_observes_owners_without_enabling_priority(self):
        descriptor={'vulkan_suballocation_bytes':256*2**20,'vulkan_memory_policy':'default'}
        environment={'GGML_VK_SUBALLOCATION_BLOCK_SIZE':str(256*2**20),'LLAMA_KV_OBSERVE_OWNERS':'1'}
        text='llama_kv_cache: Vulkan0 KV backing observation = 7 owners, priority = default\nllama_kv_cache: Vulkan0 KV buffer size = 1360.00 MiB\n'
        value=screen.buffer_packing_observation(descriptor,environment,text)
        self.assertEqual(value['native_cache_buffers'][0]['backing_owners'],7)
        self.assertFalse(value['os_priority_or_residency_readback'])
        for log in ('',text.replace('7 owners','0 owners'),text.replace('7 owners','1025 owners'),
                text.replace('priority = default','priority = high'),text+'KV memory priority hint = 1.0'):
            with self.assertRaises(RuntimeError):screen.buffer_packing_observation(descriptor,environment,log)
        for key in ('GGML_VK_ENABLE_MEMORY_PRIORITY','GGML_VK_ENABLE_PAGEABLE_MEMORY','LLAMA_KV_MEMORY_PRIORITY'):
            with self.assertRaises(RuntimeError):screen.buffer_packing_observation(descriptor,{**environment,key:'0'},text)
        with self.assertRaises(RuntimeError):screen.buffer_packing_observation(descriptor,{},text)
        descriptor['vulkan_memory_policy']='pageable-kv-high'
        environment.update(GGML_VK_ENABLE_MEMORY_PRIORITY='1',GGML_VK_ENABLE_PAGEABLE_MEMORY='1',LLAMA_KV_MEMORY_PRIORITY='high')
        text=text.replace('priority = default','priority = high')
        with self.assertRaises(RuntimeError):screen.buffer_packing_observation(descriptor,environment,text)
        text='llama_kv_cache: Vulkan0 KV memory priority hint = 1.0 (not an OS residency guarantee), 7 backing owners\n'+text
        self.assertEqual(screen.buffer_packing_observation(descriptor,environment,text)['vulkan_memory_policy'],'pageable-kv-high')

    def test_buffer_packing_requires_actual_environment_and_all_concrete_cache_owners(self):
        descriptor={'vulkan_suballocation_bytes':2*2**30}
        environment={'GGML_VK_SUBALLOCATION_BLOCK_SIZE':str(2*2**30)}
        one='llama_kv_cache: Vulkan0 KV memory priority hint = 1.0 (not an OS residency guarantee), 1 backing owners\nllama_kv_cache: Vulkan0 KV buffer size = 1360.00 MiB\n'
        value=screen.buffer_packing_observation(descriptor,environment,one)
        self.assertEqual(value['native_cache_buffers'][0]['backing_owners'],1)
        self.assertEqual(value['native_cache_buffers'][0]['reported_size_mib'],'1360.00')
        self.assertFalse(value['model_effective_cap_queried'])
        for text in ('',one.replace('1 backing owners','0 backing owners'),one.replace('1 backing owners','1025 backing owners'),
                one.replace('hint = 1.0','hint = 0.0'),one+'llama_kv_cache: Vulkan0 KV buffer size = 136.00 MiB\n'):
            with self.assertRaises(RuntimeError):screen.buffer_packing_observation(descriptor,environment,text)
        with self.assertRaises(RuntimeError):screen.buffer_packing_observation(descriptor,{},one)
        with self.assertRaises(RuntimeError):screen.buffer_packing_observation({'vulkan_suballocation_bytes':True},environment,one)

    def test_cache_priority_checks_every_native_cache_owner_without_claiming_os_readback(self):
        descriptor={'kv_memory_priority':'low'}
        environment={'GGML_VK_ENABLE_MEMORY_PRIORITY':'1','GGML_VK_ENABLE_PAGEABLE_MEMORY':'1','LLAMA_KV_MEMORY_PRIORITY':'low'}
        one='llama_kv_cache: Vulkan0 KV memory priority hint = 0.0 (not an OS residency guarantee)\nllama_kv_cache: Vulkan0 KV buffer size = 1360 MiB\n'
        result=screen.kv_priority_observation(descriptor,environment,one*2)
        self.assertEqual(len(result['native_cache_owner_hints']),2)
        self.assertFalse(result['os_priority_or_residency_readback'])
        for text in ('',one.replace('hint = 0.0','hint = 1.0'),one+'llama_kv_cache: Vulkan0 KV buffer size = 136 MiB\n'):
            with self.assertRaises(RuntimeError):screen.kv_priority_observation(descriptor,environment,text)
        with self.assertRaises(RuntimeError):screen.kv_priority_observation(descriptor,{},one)

    def test_openmp_wait_needs_actual_environment_and_unambiguous_native_readback(self):
        descriptor={'openmp_wait':{'runtime':'llvm-libomp','blocktime_ms':0}}
        environment={'KMP_BLOCKTIME':'0','KMP_SETTINGS':'1'}
        self.assertEqual(screen.openmp_wait_observation(descriptor,environment,'  KMP_BLOCKTIME=0\n')['native_blocktime_ms'],0)
        self.assertEqual(screen.openmp_wait_observation(descriptor,environment,'KMP_BLOCKTIME=0\nKMP_BLOCKTIME=0\n')['native_blocktime_ms'],0)
        for text in ('','KMP_BLOCKTIME=200\n','KMP_BLOCKTIME=0\nKMP_BLOCKTIME=200\n'):
            with self.assertRaises(RuntimeError):screen.openmp_wait_observation(descriptor,environment,text)
        with self.assertRaises(RuntimeError):screen.openmp_wait_observation(descriptor,{**environment,'OMP_WAIT_POLICY':'active'},'KMP_BLOCKTIME=0\n')
        descriptor['openmp_wait']['blocktime_ms']='default'
        value=screen.openmp_wait_observation(descriptor,{'KMP_SETTINGS':'1','KMP_BLOCKTIME':'200'},'KMP_BLOCKTIME=200\nKMP_BLOCKTIME=200ms\n')
        self.assertEqual(value['native_blocktime_ms'],200)
        with self.assertRaises(RuntimeError):screen.openmp_wait_observation(descriptor,{'KMP_SETTINGS':'1'},'KMP_BLOCKTIME=200\n')
        with self.assertRaises(RuntimeError):screen.openmp_wait_observation(descriptor,{'KMP_SETTINGS':'1','KMP_BLOCKTIME':'100'},'KMP_BLOCKTIME=100\n')

    def test_native_mapping_identity_accepts_hardlink_names_but_refuses_identical_copies(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
            root=Path(directory);runtime=root/'runtime';runtime.mkdir();mapped=root/'mapped';mapped.mkdir()
            paths=[]
            for index,name in enumerate(('llama-server-impl.dll','llama-common.dll','ggml-vulkan.dll')):
                target=runtime/name;target.write_bytes(name.encode());alias=mapped/(str(index)+'.dll')
                os.link(target,alias);paths.append(str(alias))
            self.assertEqual(set(screen.native_module_hashes(runtime/'llama-server.exe',paths)),
                {'llama-server-impl.dll','llama-common.dll','ggml-vulkan.dll'})
            copied=mapped/'copy.dll';copied.write_bytes((runtime/'llama-server-impl.dll').read_bytes())
            with self.assertRaises(RuntimeError):screen.native_module_hashes(runtime/'llama-server.exe',[str(copied),*paths[1:]])

    def test_private_routes_are_explicit_and_only_model_alias_can_normalize(self):
        catalog={'models':{'public':{'profile':'kept'}},'benchmark_models':{'candidate':{'profile':'isolated'}}}
        self.assertEqual(screen.registered_entry(catalog,'candidate',True),{'profile':'isolated'})
        for model,private in [('candidate',False),('public',True),('missing',True)]:
            with self.assertRaises(ValueError):screen.registered_entry(catalog,model,private)
        import hashlib,json
        bodies=[{'model':'public','messages':[{'role':'user','content':'exact'}],'max_tokens':8192}]*2
        reference={'requests':bodies,'request_sha256':[hashlib.sha256(json.dumps(b,sort_keys=True).encode()).hexdigest() for b in bodies]}
        actual=copy.deepcopy(bodies)
        for body in actual:body['model']='candidate'
        self.assertFalse(screen.frozen_reference_matches(actual,reference))
        self.assertTrue(screen.frozen_reference_matches(actual,reference,'public'))
        self.assertEqual(actual[0]['model'],'candidate')
        with self.assertRaises(ValueError):screen.frozen_reference_matches(actual,reference,'wrong')
        for key,value in [('max_tokens',8191),('temperature',0),('messages',[])]:
            changed=copy.deepcopy(actual);changed[0][key]=value
            self.assertFalse(screen.frozen_reference_matches(changed,reference,'public'))

    def test_fresh_12k_isolation_selects_exact_second_request_without_prior_completion(self):
        frozen=[{'request':'8k'},{'request':'12k'}]
        self.assertEqual(screen.selected_requests(frozen,True),[(2,frozen[1],12392)])
        self.assertIs(screen.selected_requests(frozen,True)[0][1],frozen[1])
        self.assertEqual(screen.selected_requests(frozen,False),[(1,frozen[0],8538),(2,frozen[1],12392)])
        with self.assertRaises(ValueError):screen.selected_requests(frozen[:1],True)
        self.assertEqual(screen.selected_requests(frozen,False,fresh_8k=True),[(1,frozen[0],8538)])
        with self.assertRaises(ValueError):screen.selected_requests(frozen,True,fresh_8k=True)

    def test_effective_controller_plan_not_saved_parent_identifies_side_by_side_engine(self):
        plan={'exe':'owned-candidate/llama-server.exe','argv':['--alias','selected-model']}
        self.assertEqual(screen.plan_executable(plan,'selected-model'),'owned-candidate/llama-server.exe')
        for bad in ({'exe':'candidate','argv':['--alias','other']},{'exe':'','argv':['--alias','selected-model']},
                {'exe':'candidate','argv':['--alias','selected-model','--alias','selected-model']}):
            with self.assertRaises(RuntimeError):screen.plan_executable(bad,'selected-model')

    def row(self):
        return {'request_id':'new','finish':'stop','usage':{'prompt_tokens':8538,'completion_tokens':1000},
            'timings':{'prompt_n':8538,'predicted_n':1000,'cache_n':0,'draft_n':100,'draft_n_accepted':70}}

    def test_complete_cold_count_matched_mtp_row_is_eligible(self):
        seen=set();screen.validate_row(self.row(),8538,seen);self.assertEqual(seen,{'new'})

    def test_short_truncated_reused_cached_mismatched_or_non_mtp_rows_refuse(self):
        changes=[lambda r:r.update(finish='length'),lambda r:r['timings'].update(cache_n=10),
            lambda r:r['timings'].update(predicted_n=99),lambda r:r['usage'].update(prompt_tokens=8000),
            lambda r:r['timings'].update(draft_n_accepted=0)]
        for change in changes:
            row=copy.deepcopy(self.row());change(row)
            with self.assertRaises(RuntimeError):screen.validate_row(row,8538,set())
        with self.assertRaises(RuntimeError):screen.validate_row(self.row(),8538,{'new'})
        row=self.row();row['usage']['completion_tokens']=row['timings']['predicted_n']=511
        with self.assertRaisesRegex(RuntimeError,'too short'):screen.validate_row(row,8538,set())


if __name__=='__main__':unittest.main()
