"""CPU source contracts for actual context partial-processing fixtures."""
from pathlib import Path
import inspect
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_context_partial_native as build


class ContextPartialTests(unittest.TestCase):
    def test_probe_arms_standard_abort_after_real_compute_success_without_rewriting_decode_status(self):
        patch=inspect.getsource(build.patch_context)
        self.assertIn('ret = GGML_STATUS_SUCCESS;',patch)
        self.assertIn('synchronize();++strata_partial_probe->successful;',patch)
        self.assertNotIn('GGML_STATUS_ABORTED',patch)
        self.assertNotIn('return -2',patch)

    def test_fixture_executes_real_context_decode_with_hybrid_and_draft_owners(self):
        text=(build.REPO/'scripts/checks/native_context_partial_fixture.hpp').read_text()
        for fragment in ('target.decode(*a)==0 && draft.decode(*b)==0','target.decode(*a)','probe.successful==1',
                'dynamic_cast<llama_memory_hybrid *>','GGML_TYPE_Q8_0','cp.abort_callback=strata_context_partial_probe::abort'):
            self.assertIn(fragment,text)
        self.assertNotIn('h.vocab_only=true',text)

    def test_graph_uses_real_native_attention_cache_and_recurrent_tensor_ops_without_weight_files(self):
        text=(build.REPO/'scripts/checks/native_context_partial_model.hpp').read_text()
        for fragment in ('build_inp_mem_hybrid()','build_attn(memory->get_attn()','build_rs(recurrent,storage',
                'ggml_cpy(ctx0,updated,destination)','Partial fixture refuses weight files'):
            self.assertIn(fragment,text)
        self.assertNotIn('llama_model_load_from_file',text)
        self.assertNotIn('vocab_only=true',text)

    def test_synthetic_graph_is_not_mislabeled_as_whole_model_or_rollback_acceptance(self):
        text=(build.REPO/'scripts/checks/context_partial_fixture.cpp').read_text()
        for code in ('synthetic_graph_not_learned_model",true','GPU_or_trained_model_recovery_qualified",false','runtime_retry_installed",false'):
            self.assertIn(code,text)

    def test_cpu_snapshot_refuses_unsupported_and_rebuilds_derived_state_without_disk_restore(self):
        text=(build.REPO/'scripts/runtime/patches/native_cpu_context_checkpoint.hpp').read_text()
        for code in ('GGML_BACKEND_DEVICE_TYPE_CPU','target.abort_callback(target.abort_callback_data)','typeid(llama_kv_cache)',
                'std::memcpy(t.data,t.content.data(),t.bytes)','target.balloc.swap(allocator)','target.sched_need_reserve=true'):
            self.assertIn(code,text)
        self.assertNotIn('state_read(',text)
        self.assertNotIn('llama_decode(',text)

    def test_group_restores_exact_external_owners_only_after_all_component_preflights(self):
        text=(build.REPO/'scripts/runtime/patches/native_speculative_group_checkpoint.hpp').read_text()
        self.assertLess(text.index('strata_cpu_context_can_restore(target.get()'),text.index('consumed=true'))
        self.assertLess(text.index('b.result!=a.result'),text.index('item.result->swap'))
        self.assertIn('strata_cpu_context_commit_preflighted(target.get())',text)
        self.assertLess(text.index('if (!result->control) return {}'),text.index('strata_cpu_context_publish('))
        fixture=(build.REPO/'scripts/checks/native_context_group_fixture.hpp').read_text()
        for code in ('checkpoint->raw_tensor_bytes_restored()','out[9]==2048','target_control','same_distribution(distribution0,q0_before)'):
            self.assertIn(code,fixture)

    def test_wrapper_checkpoint_fields_preserve_existing_aggregate_initializer_order(self):
        text='''struct common_speculative {
    common_speculative_draft_params_vec dparams;
    std::vector<double> synth_probs;
};
    for (auto & impl : spec->impls) {
        common_time_meas tm(impl->t_begin_us, !impl->gen_perf);
'''
        patched=build.patch_wrapper(text)
        self.assertLess(patched.index('dparams;'),patched.index('strata_checkpoint_identity;'))
        self.assertLess(patched.index('synth_probs;'),patched.index('strata_checkpoint_identity;'))
        self.assertIn('spec->strata_checkpoint_identity.reset()',patched)
