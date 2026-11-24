"""CPU-only scheduler source, recipe, admission and evidence checks."""
from pathlib import Path
import json
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_scheduler_cache_native as build
from audit_scheduler_cache_recipe import extract
from verify_sparse_capacity import admission_payload
from verify_scheduler_cache import validate_frame,analyze_pair


class SchedulerCacheTests(unittest.TestCase):
    def test_saved_geometry_must_independently_reproduce_full_Q8_footprint(self):
        source='\n'.join('x.attention.'+name+' u32 = '+str(value) for name,value in [('head_count',16),('head_count_kv',2),('key_length',256),('value_length',256)])
        source+='\nllama_kv_cache: size = 1360.00 MiB (131072 cells, 10 layers, K (q8_0) V (q8_0)\nllama_kv_cache: size = 136.00 MiB (131072 cells, 1 layers, K (q8_0) V (q8_0)\nllama_kv_cache: n_rot_k = 256\nllama_kv_cache: n_rot_v = 64'
        self.assertEqual(extract(source.encode())['total_capacity_bytes'],1568669696)
        for bad in (source.replace('1360.00','1361.00'),source.replace('n_rot_v = 64','n_rot_v = 0'),source+'\nx.attention.key_length u32 = 64'):
            with self.assertRaises(ValueError):extract(bad.encode())

    def test_larger_admission_cannot_silently_use_old_260MiB_payload(self):
        declaration=dict(capacity_bytes=1568669696,workspace_admission_bytes=256*2**20)
        self.assertEqual(admission_payload('scheduler-cache',declaration,declaration),1837105152)
        for bad in ({},{**declaration,'workspace_admission_bytes':4*2**20},{**declaration,'capacity_bytes':3*2**30}):
            with self.assertRaises(ValueError):admission_payload('scheduler-cache',bad,bad)
        self.assertEqual(admission_payload('llama-cache',{},{}),260*2**20)

    def test_standard_abort_registration_stays_behind_native_adapter(self):
        source='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
        patched=build.patch_native(source)
        self.assertIn('"ggml_backend_set_abort_callback"',patched)
        self.assertIn('strata_sparse_kv_buffer_type_v2',patched)
        with self.assertRaises(ValueError):build.patch_types('unrecognized')
        text=(build.REPO/'scripts/runtime/patches/native_sparse_cache_adapter.hpp').read_text()
        self.assertIn('STRATA_VK_SPARSE_LARGE_FIXTURE',text)
        self.assertIn('return strata_sparse_make_type(backend,256ULL*1024*1024)',text)

    def test_fixture_uses_scheduler_copies_and_keeps_userdata_until_synchronize(self):
        text=(build.REPO/'scripts/checks/llama_scheduler_cache_fixture.hpp').read_text()
        for token in ('ggml_backend_sched_alloc_graph','ggml_backend_sched_graph_compute_async','ggml_backend_tensor_get_async','ggml_backend_sched_synchronize',
                'state()==before','GGML_STATUS_ABORTED:GGML_STATUS_ALLOC_FAILED','f.set_abort(f.gpu,nullptr,nullptr)'):
            self.assertIn(token,text)
        self.assertNotIn('ggml_backend_tensor_copy(',text)
        self.assertNotIn('attn_rot=false',text)
        self.assertLess(text.index('ggml_backend_sched_synchronize(f.sched);++f.synchronized'),text.index('f.set_abort(f.gpu,nullptr,nullptr)'))

    def test_empty_frame_cannot_conceal_unretired_request(self):
        fields=('capacity_bytes','backed_bytes','device_address','reference_checks','verified_bytes','refusal_checks','state_bytes','full_data_hash','state_hash','used_cells',
            'requests_submitted','requests_synchronized','requests_retired','abort_callback_checks','host_input_checks','scheduler_splits','cache_buffers','cache_layers','head_width','query_heads','kv_heads','cells','rotation_k','rotation_v','restored')
        frame=dict.fromkeys(fields,0);frame.update(fixture='scheduler-cache-v1',mode='sparse',model_loaded=False,absolute_tolerance=0.002)
        validate_frame(frame,None,'sparse',{})
        with self.assertRaises(ValueError):validate_frame({**frame,'requests_submitted':1},'release','sparse',{})

    def test_nonisolated_native_analysis_keeps_strict_memory_gate_and_contamination_visible(self):
        from verify_sparse_capacity import operations
        class File:
            def __init__(self,files,name=''):self.files=files;self.name=name
            def __truediv__(self,name):return File(self.files,name)
            def read_bytes(self):return json.dumps(self.files[self.name]).encode()
            def read_text(self):return self.read_bytes().decode()
        recipe=dict(total_capacity_bytes=34*2**20,target_layers=1,draft_layers=1,head_width=64,query_heads=2,kv_heads=1,cells=131072,rotation_k=64,rotation_v=64)
        def run(mode):
            files={};phases=[]
            frame=dict(fixture='scheduler-cache-v1',mode=mode,model_loaded=False,absolute_tolerance=0.002)
            fields=('capacity_bytes','backed_bytes','device_address','reference_checks','verified_bytes','refusal_checks','state_bytes','full_data_hash','state_hash','used_cells',
                'requests_submitted','requests_synchronized','requests_retired','abort_callback_checks','host_input_checks','scheduler_splits','cache_buffers','cache_layers','head_width','query_heads','kv_heads','cells','rotation_k','rotation_v','restored')
            frame.update(dict.fromkeys(fields,0))
            for i,op in enumerate(['baseline']+operations(mode,'scheduler-cache')):
                if op=='create':frame.update(capacity_bytes=34*2**20,backed_bytes=0 if mode=='sparse' else 34*2**20,device_address=42,cache_layers=2,cache_buffers=1,**{k:recipe[k] for k in ('head_width','query_heads','kv_heads','cells','rotation_k','rotation_v')})
                if op=='write':frame.update(used_cells=16,host_input_checks=64,scheduler_splits=1,backed_bytes=262144 if mode=='sparse' else 34*2**20)
                if op=='verify':frame.update(reference_checks=frame['reference_checks']+1024,full_data_hash=42,verified_bytes=4096)
                if op=='refuse' and mode=='sparse':frame['refusal_checks']=2
                if op=='grow':frame['used_cells']=17
                if op=='save':frame.update(state_bytes=4900,state_hash=24)
                if op=='clear':frame['used_cells']=0
                if op=='restore':frame.update(used_cells=17,restored=1)
                if op=='release':frame.update(dict.fromkeys(fields,0))
                paired=dict(host_limit_delta_bytes=0,observer_private_delta_bytes=4096 if mode=='sparse' and op=='write' else 0,
                    host_before=dict(commit_limit_bytes=64*2**30),host_after=dict(commit_limit_bytes=64*2**30),host_committed_delta_bytes=0,native_private_delta_bytes=0)
                name=str(i);snapshot=dict(frame);phases.append(dict(operation=op,native=snapshot,paired=paired,census_file=name))
                files[name]=dict(complete=True,summary=dict(allocations_with_unknown_charge=0),identity={},native_frame=snapshot,call_measurement=paired)
            files['result.json']=dict(state='passed_persistent_capacity_not_model_acceptance',exit=0,job_retired=True,abort_reasons=[],admission_payload_bytes=recipe['total_capacity_bytes']+256*2**20,phases=phases,identity={})
            return File(files)
        dense,sparse=run('dense'),run('sparse')
        with self.assertRaises(ValueError):analyze_pair(dense,sparse,recipe)
        result=analyze_pair(dense,sparse,recipe,report_nonisolated_native=True)
        self.assertFalse(result['zero_observer_measurement_gate_passed']);self.assertFalse(result['exact_host_attribution_qualified'])
        self.assertEqual(result['observer_private_changes'],[dict(mode='sparse',operation='write',delta_bytes=4096)])
