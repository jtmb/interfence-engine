"""CPU-only sparse batching/admission ownership contracts; no native GPU load."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_sparse_backing_native as build
from verify_sparse_backing import analyze_ledger


class SparseBackingTests(unittest.TestCase):
    def test_saved_ledger_requires_exact_object_accounting_policy_and_retirement(self):
        growth='STRATA_SPARSE_BACKING event=grow new_pages=300 new_objects=2 device_objects=2 object_limit=256 device_max=4096 backed_bytes=19660800\n'
        retirement='STRATA_SPARSE_BACKING event=retire freed_objects=2 device_objects=0 allocated_bytes=19660800\n'
        self.assertEqual(analyze_ledger(growth+retirement,19660800)['peak_sparse_owned_objects'],2)
        for text in (growth,growth.replace('new_objects=2','new_objects=300')+retirement,
                growth+retirement.replace('device_objects=0','device_objects=1'),growth+'STRATA_SPARSE_BACKING event=poison\n'+retirement):
            with self.assertRaises(ValueError):analyze_ledger(text,19660800)

    def test_object_plan_precedes_poison_or_any_device_allocation(self):
        text=(build.REPO/'scripts/runtime/patches/native_sparse_kv.hpp').read_text()
        self.assertLess(text.index('sparse_kv::plan_backing'),text.index('ctx->poisoned=true'))
        self.assertLess(text.index('ctx->poisoned=true'),text.index('dev->device.allocateMemory'))
        self.assertIn('allocated.at(b.allocation),b.offset',text)
        self.assertIn('ctx->live.swap(next_live)',text)
        self.assertIn('dev->strata_sparse_memory_objects-=ctx->allocations.size()',text)
        self.assertIn('Unknown sparse growth outcome; retire before clear',text)

    def test_object_bound_and_batch_size_are_independent_of_inventory_and_byte_reserve(self):
        policy=(build.REPO/'scripts/runtime/patches/sparse_kv_ranges.hpp').read_text()
        self.assertIn('16ULL*1024*1024',policy);self.assertIn('backing_object_cap=256',policy)
        self.assertIn('objects>limit-owned',policy);self.assertIn('device_limit/4',policy)
        text=(build.REPO/'scripts/runtime/patches/native_sparse_kv.hpp').read_text()
        self.assertIn('pages.size()>4096',text);self.assertIn('floor=demand+2ULL*1024*1024*1024',text)

    def test_partial_faults_are_separate_fixture_only_and_never_selected_by_qualification_manifest(self):
        text=(build.REPO/'scripts/checks/verify_sparse_capacity.py').read_text()
        self.assertLess(text.index('environment.pop(name,None)'),text.index("manifest.get('sparse_batch_failure_fixture')"))
        self.assertIn("args.protocol!='ggml-kv' or args.mode!='sparse'",text)
        fault=(build.REPO/'scripts/checks/sparse_backing_fixture.hpp').read_text()
        for code in ('fault<=3','snapshot(primary)==grown','Poisoned owner retried or mutated','snapshot(nullptr)[1]==initial[1]'):
            self.assertIn(code,fault)

    def test_private_hooks_do_not_change_normal_allocator_or_attention(self):
        old='struct vk_device_struct {\n};';self.assertIn('strata_sparse_memory_objects=0',build.patch_types(old))
        with self.assertRaises(ValueError):build.patch_types('no native device')
        old='static void * strata_workspace_get_proc(ggml_backend_reg_t, const char * name) {'
        result=build.patch_native(old);self.assertIn('strata_sparse_kv_backing_stats_v1',result)
        self.assertNotIn('flash_attn',result);self.assertNotIn('ggml_backend_vk_buffer_type_alloc_buffer',result)
