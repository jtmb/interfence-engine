"""CPU contracts for actual native MTP process/draft recovery qualification."""
from pathlib import Path
import inspect
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_mtp_processing_native as build


class MTPProcessingTests(unittest.TestCase):
    def test_native_mtp_entrypoints_not_seeded_field_replacements(self):
        text=(build.REPO/'scripts/checks/native_mtp_processing_fixture.hpp').read_text()
        for code in ('common_speculative_process(&candidate.spec,incoming)','common_speculative_draft(&candidate.spec)',
                'common_speculative_accept(&f->spec,0,1)','candidate.probe.aborted_returns==1','same_distributions(candidate,control)'):
            self.assertIn(code,text)
        self.assertNotIn('driver->pending_h[0].assign',text)
        self.assertNotRegex(text,r'driver->n_call_draft\s*=(?!=)')

    def test_abort_observer_records_existing_native_branch_without_rewriting_outcomes(self):
        text='int llama_context::decode() {\n                case GGML_STATUS_ABORTED:      return  2;'
        out=build.patch_abort_observer(text)
        self.assertIn('++strata_partial_probe->aborted_returns',out)
        self.assertEqual(out.count('return 2;'),1)
        self.assertNotIn('GGML_STATUS_ALLOC_FAILED',out)

    def test_fixture_graph_consumes_tokens_and_hidden_state_with_real_q8_memory(self):
        text=(build.REPO/'scripts/checks/native_mtp_processing_model.hpp').read_text()
        for code in ('llm_graph_input_embd_h','ggml_scale(ctx0,input->h,0.5f)','build_inp_mem_hybrid()',
                'build_attn_inp_kv()','ggml_mul_mat(ctx0,fixture.projection,selected)'):
            self.assertIn(code,text)
        vocab=(build.REPO/'scripts/checks/native_mtp_processing_vocab.hpp').read_text()
        self.assertIn('!vocab.pimpl->id_to_token.empty()',vocab)
        self.assertIn('STRATA_MTP_PROCESS_FIXTURE',vocab)

    def test_real_cancel_is_refused_only_injected_fault_is_cleared(self):
        text=(build.REPO/'scripts/checks/native_mtp_processing_fixture.hpp').read_text()
        self.assertIn('!checkpoint->restore(candidate.spec,501,error)',text)
        self.assertIn('!checkpoint->restore(candidate.spec,502,error)',text)
        self.assertIn('candidate.clear_owned_fault()',text)
        self.assertIn('checkpoint->complete_output_bytes_restored()',text)

    def test_no_gpu_model_or_server_retry_claim(self):
        text=(build.REPO/'scripts/checks/mtp_processing_fixture.cpp').read_text()
        for code in ('synthetic_graph_not_learned_weights",true','GPU_recovery_qualified",false',
                'server_request_recovery_qualified",false','runtime_retry_installed",false'):
            self.assertIn(code,text)
        source=inspect.getsource(build.main)
        self.assertIn('BUILD_SHARED_LIBS OR GGML_VULKAN',source)
        self.assertNotIn('llama-server.exe',source)

    def test_nonempty_vocab_cpu_fallback_table_is_owned_without_enabling_backend_sampling(self):
        text=(build.REPO/'scripts/runtime/patches/native_cpu_context_checkpoint.hpp').read_text()
        self.assertIn('s.token_ids_full_vocab.size()!=context.model.vocab.n_tokens()',text)
        self.assertIn('s.token_ids_full_vocab[i]!=llama_token(i)',text)
        self.assertIn('target.sampling.token_ids_full_vocab.swap(fallback_token_ids)',text)
        self.assertIn('!s.samplers.empty() || s.logits.data',text)

    def test_actual_caller_tail_retirement_preserves_accepted_prefix_before_catchup(self):
        text=(build.REPO/'scripts/checks/native_mtp_processing_fixture.hpp').read_text()
        cleanup=text.index('llama_memory_seq_rm(llama_get_memory(f->draft.get()),seq,8,-1)')
        self.assertLess(cleanup,text.index('common_batch verify(f->target.get())'))
        self.assertIn('state(*f->draft)==draft_before_drafting',text)
        self.assertIn('Actual target proposal verification/MTP catch-up failed',text)
