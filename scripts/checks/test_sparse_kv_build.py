"""CPU-only exact opt-in source hook contracts; never build or load Vulkan."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_sparse_kv_native as builder


class SparseKVBuildTests(unittest.TestCase):
    def test_extension_only_adds_opt_in_private_API_not_default_allocator_or_model_routes(self):
        old='#include "native_workspace_vulkan.hpp"\nstatic void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {\nreturn nullptr;\n}'
        result=builder.patch_native(old)
        self.assertIn('strata_sparse_kv_graph_v1',result)
        self.assertNotIn('ggml_backend_vk_buffer_type_alloc_buffer',result)
        for broken in ('unrecognized',old+old):
            with self.assertRaises(ValueError):builder.patch_native(broken)

    def test_growth_is_admitted_zeroes_new_pages_and_poisoned_outcomes_cannot_retry(self):
        text=(builder.REPO/'scripts/runtime/patches/native_sparse_kv.hpp').read_text()
        for value in ('ctx->poisoned','ctx->poisoned=true','ctx->poisoned=false','const uint64_t floor=demand+2ULL*1024*1024*1024',
                'observation.available_ram<floor+ctx->extra_reserve','range.offset,0,range.bytes','STRATA_VK_SPARSE_KV_FIXTURE',
                'row<0 || row>=cache->ne[1]','ids->op!=GGML_OP_NONE'):
            self.assertIn(value,text)
        self.assertNotIn('ggml_vk_cleanup(',text)


if __name__=='__main__':unittest.main()
