"""CPU-only opt-in source/growth/evidence tests; no native or GPU initialization."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_llama_sparse_cache as build
from verify_llama_cache import CAPACITY,validate_frame
from verify_sparse_capacity import operations


class LlamaSparseCacheTests(unittest.TestCase):
    def test_metadata_fixture_refuses_weight_loading_and_verifies_real_generated_index_transfer(self):
        text=(build.REPO/'scripts/checks/llama_sparse_cache_fixture.hpp').read_text()
        self.assertEqual(text.count('throw std::runtime_error("Metadata fixture cannot load weights")'),6)
        for code in ('Metadata fixture cannot build inference','cache->set_input_k_idxs','cache->set_input_v_idxs',
                'ggml_backend_tensor_copy(tensors.first,tensors.second)','actual[i]==physical[i]',
                'cache->state_write','cache->state_read','current.bytes==original.bytes'):
            self.assertIn(code,text)
        self.assertNotIn('llama_model_load_from_file(',text)

    def test_internal_cache_adapter_is_explicit_and_generic(self):
        source='const char * name_tag) :\n        ggml_context * ctx = ctx_for_buft(buft);'
        patched=build.patch_cache(source)
        self.assertIn('buffer_adapter(buft, type_k, type_v, n_stream, v_trans)',patched)
        self.assertNotIn('Vulkan',patched);self.assertNotIn('getenv(',patched)
        with self.assertRaises(ValueError):build.patch_cache(patched)

    def test_normal_backend_preflight_is_before_graph_submission(self):
        source='#include "native_sparse_kv.hpp"\n    ggml_backend_vk_context * ctx = (ggml_backend_vk_context *)backend->context;\n\n    ctx->device->diag_cgraph = nullptr;\nstatic void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
        result=build.patch_native(source)
        self.assertLess(result.index('strata_sparse_cache_admit(backend, cgraph)'),result.index('ctx->device->diag_cgraph'))
        for name in ('capabilities','buffer_type','policy'):self.assertIn('strata_sparse_kv_'+name+'_v1',result)

    def test_native_growth_policy_cannot_reduce_existing_host_floor_or_reclaim_live_data(self):
        text=(build.REPO/'scripts/runtime/patches/native_sparse_kv.hpp').read_text()
        for code in ('const uint64_t floor=demand+2ULL*1024*1024*1024','ctx->extra_reserve>UINT64_MAX-floor',
                'floor+ctx->extra_reserve','ctx->poisoned','ctx->cancel(ctx->cancel_data)'):
            self.assertIn(code,text)
        adapter=(build.REPO/'scripts/runtime/patches/native_sparse_cache_adapter.hpp').read_text()
        for code in ('caches.empty()','GGML_STATUS_ABORTED','GGML_STATUS_ALLOC_FAILED','owner->live','owner->virtual_bytes'):
            self.assertIn(code,adapter)
        self.assertNotIn('decommit',adapter)

    def test_llama_evidence_requires_actual_state_and_all_lifecycle_stages(self):
        row=dict(fixture='llama-cache-v1',mode='sparse',model_loaded=False,absolute_tolerance=0.002,
            capacity_bytes=CAPACITY,backed_bytes=262144,reference_checks=1024,packed_bytes_verified=4352,
            refusal_checks=0,state_bytes=0,output_hash=42,state_hash=0,used_cells=16,state_write_tensor_calls=0,state_read_tensor_calls=0)
        validate_frame(row,'verify','sparse',{})
        for key,value in (('reference_checks',1023),('absolute_tolerance',0.02),('output_hash',0)):
            with self.assertRaises(ValueError):validate_frame({**row,key:value},'verify','sparse',{})
        with self.assertRaises(ValueError):validate_frame(row,'save','sparse',row)
        with self.assertRaises(ValueError):validate_frame(row,'restore','sparse',row)
        self.assertEqual(operations('sparse','llama-cache').count('verify'),3)
