"""CPU-only explicit MTP control checkpoint source contracts."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_mtp_control_checkpoint as build


class MTPControlCheckpointTests(unittest.TestCase):
    def test_restoration_is_one_shot_and_rejects_owner_or_backend_before_commit(self):
        text=(build.REPO/'scripts/runtime/patches/native_mtp_control_checkpoint.hpp').read_text()
        commit=text.index('std::swap(target.params,params)')
        for guard in ('consumed || !token','owner!=lease','target.params.ctx_tgt!=params.ctx_tgt','backend_active(target)'):
            self.assertLess(text.index(guard),commit)
        self.assertIn('consumed=true',text);self.assertIn('target.checkpoint_batch_inputs.swap(inputs)',text)

    def test_snapshot_tracks_hidden_rows_indices_counters_sampler_config_and_deep_batch(self):
        text=(build.REPO/'scripts/runtime/patches/native_mtp_control_checkpoint.hpp').read_text()
        for field in ('pending_h','verify_h','verify_h_rows','chain_h','i_batch_beg','i_batch_end','i_last','smpls_cfg','n_acc_tokens_per_pos','t_accept_us'):
            self.assertIn('source.'+field,text);self.assertIn('target.'+field,text)
        self.assertIn('new llama_batch_ext(*source.batch)',text)
        self.assertIn('storage->emplace_back(view->data,view->data+n)',text)
        self.assertIn('common_sampler_checkpoint_clone',text)

    def test_resource_and_clone_capabilities_are_checked_before_native_clone(self):
        text=(build.REPO/'scripts/runtime/patches/native_sampler_checkpoint.hpp').read_text()
        clone=text.index('common_sampler_clone(source)')
        for field in ('source->params.backend_sampling','source->grmr','charge(source->cur.size()','!supports(source->rbudget,0)'):
            self.assertLess(text.index(field),clone)
        self.assertIn('depth>16 || ++nodes>128',text)

    def test_no_model_decode_status_retry_or_disk_checkpoint_claim(self):
        text=(build.REPO/'scripts/checks/mtp_control_checkpoint_fixture.cpp').read_text()
        for code in ('actual_partial_decode_recovered",false','MTP_device_checkpoint_qualified",false','runtime_retry_installed",false'):
            self.assertIn(code,text)
        adapter=(build.REPO/'scripts/runtime/patches/native_mtp_control_checkpoint.hpp').read_text()
        for forbidden in ('llama_process(','llama_decode(','get_state(', 'set_state('):self.assertNotIn(forbidden,adapter)

    def test_native_clone_owners_unwind_and_owned_MSVC_build_does_not_assume_C_callbacks_cannot_throw(self):
        policy=build.exception_policy_cmake()
        self.assertIn('target_compile_options(llama PRIVATE /EHc-)',policy)
        self.assertIn('target_compile_options(llama-common PRIVATE /EHc-)',policy)
        self.assertNotIn('CMAKE_CXX_FLAGS',policy)
        import inspect
        chain=inspect.getsource(build.patch_native_chain)
        self.assertIn('child.release()',chain);self.assertIn('result.release()',chain)
        common=inspect.getsource(build.patch_sampler)
        self.assertIn('grammar.release();budget.release();chain.release()',common)

    def test_borrowed_placement_patterns_and_rendered_batch_extents_have_explicit_ownership_and_bounds(self):
        text=(build.REPO/'scripts/runtime/patches/native_mtp_control_checkpoint.hpp').read_text()
        self.assertIn('result->patterns->back().c_str()',text)
        self.assertIn('target.checkpoint_config_patterns.swap(patterns)',text)
        self.assertLess(text.index('source.batch->tokens.size()>4096'),text.index('new llama_batch_ext(*source.batch)'))
        fixture=(build.REPO/'scripts/checks/native_mtp_control_checkpoint_fixture.hpp').read_text()
        for code in ('embd.n_rows=SIZE_MAX','newer->restore(driver,97,error)','backend_restore->restore(driver,99,error)','placement_pattern.assign(4096'):
            self.assertIn(code,fixture)
