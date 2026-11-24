"""CPU-only sampler clone transform and fixture scope checks."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_sampler_owner_native as build


class SamplerOwnerTests(unittest.TestCase):
    def test_clone_rebases_candidate_pointer_without_changing_sampling_policy(self):
        text='''struct common_sampler * common_sampler_clone(common_sampler * gsmpl) {
    return new common_sampler {
        /* .rng     = */ gsmpl->rng,
    };
}

void common_sampler_copy'''
        result=build.patch_clone(text)
        self.assertIn('result->cur_p.data = gsmpl->cur_p.data ? result->cur.data() : nullptr;',result)
        self.assertIn('return result;',result)
        self.assertIn('gsmpl->rng',result)
        for forbidden in ('common_sampler_reset','sampler_init','temperature','set_abort','get_state'):
            self.assertNotIn(forbidden,result)
        with self.assertRaises(ValueError):build.patch_clone(result)

    def test_baseline_detects_alias_before_freeing_any_source_storage(self):
        text=(build.REPO/'scripts/checks/native_sampler_owner_fixture.hpp').read_text()
        self.assertLess(text.index('if (!out[1] || out[2] || !out[3]) return false;'),text.index('source.reset();'))
        for code in ('common_sampler_clone(source.get())','common_sampler_copy(source.get(),oracle.get())','step<128',
                'common_reasoning_budget_get_state','source->cur.assign(4096','clone2->cur_p.data!=clone->cur_p.data'):
            self.assertIn(code,text)

    def test_MTP_fixture_uses_actual_object_and_real_but_vocab_only_contexts(self):
        text=(build.REPO/'scripts/checks/native_mtp_owner_fixture.hpp').read_text()
        for code in ('h.vocab_only=true','llama_context target(model,cp)','common_speculative_impl_draft_mtp mtp(params,2)',
                'mtp.accept(0,1,false)','!mtp.get_state(0,disk_state)','target.get_sched()==nullptr'):
            self.assertIn(code,text)
        self.assertNotIn('llama_decode(',text)
        self.assertNotIn('llama_process(',text)

    def test_no_checkpoint_retry_or_production_activation_claim(self):
        text=(build.REPO/'scripts/checks/sampler_owner_fixture.cpp').read_text()
        for code in ('actual_server_slot_partial_decode",false','post_submit_rollback_qualified",false',
                'MTP_draft_process_or_backend_execution",false','real_model_loaded",false'):
            self.assertIn(code,text)

    def test_actual_slot_fixture_calls_real_cancel_dispatch_not_a_simulated_release_adapter(self):
        text=(build.REPO/'scripts/checks/native_slot_owner_fixture.hpp').read_text()
        for code in ('server.process_single_task(std::move(task),yielding)','!cancel(100,true)','seed(0,102)',
                'server.slots[0].task_prev->id==100','server.slots[1].smpl.get()==peer_sampler'):
            self.assertIn(code,text)
        patched=build.patch_slot_fixture('struct server_context_impl {')
        self.assertIn('STRATA_NATIVE_SLOT_OWNER_FIXTURE',patched)
        self.assertNotIn('llama_decode',patched)

    def test_active_view_offset_is_retained_and_validated_before_mutating_copy_destination(self):
        text=(build.REPO/'scripts/checks/native_sampler_owner_fixture.hpp').read_text()
        self.assertIn('llama_sampler_init_xtc(1.0f,0.05f,1,42)',text)
        self.assertIn('sliced_copy->cur.data()+offset',text)
        self.assertIn('invalid<4',text)
        import inspect
        transform=inspect.getsource(build.patch_candidate_views)
        self.assertIn('source->cur_p.size > source->cur.size() - offset',transform)
        self.assertIn('if (offset != 0) dst->cur_p.data += offset;',transform)
        self.assertIn('common_sampler_candidate_offset(src);',transform)
