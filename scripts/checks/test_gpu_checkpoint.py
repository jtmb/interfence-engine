"""CPU contracts for explicit GPU transport, owner boundary and poisoned retirement."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_gpu_checkpoint_native as build
import verify_gpu_checkpoint as verify


class GPUCheckpointTests(unittest.TestCase):
    def test_admission_is_before_memory_apply_and_records_real_native_status(self):
        text='''#include "llama-context.h"
llm_graph_result * llama_context::process_ubatch(const llama_ubatch & ubatch, llm_graph_type gtype, llama_memory_context_i * mctx, ggml_status & ret) {
    if (mctx && !mctx->apply()) {}
    ret = GGML_STATUS_SUCCESS;
#if defined(STRATA_CONTEXT_PARTIAL_FIXTURE)
int llama_context::decode(const llama_batch_ext & batch_inp) {
'''
        patched=build.patch_context(text)
        self.assertLess(patched.index('->admit(*this)'),patched.index('mctx->apply()'))
        self.assertNotIn('return 2',patched)
        self.assertIn('strata_checkpoint_poisoned',patched)

    def test_explicit_capability_default_CPU_refusal_and_output_placement_remain(self):
        text=(build.REPO/'scripts/runtime/patches/native_cpu_context_checkpoint.hpp').read_text()
        for fragment in ('device context checkpoint unsupported','transport->backend_supported','t.tensor->buffer!=t.buffer','output placement changed','target.buf_output.get()!=output_owner'):
            self.assertIn(fragment,text)
        self.assertIn('!transport || old.buffer==t->buffer',text)

    def test_transport_output_retains_exact_owner_extent_and_all_bytes(self):
        text=(build.REPO/'scripts/runtime/patches/native_cpu_context_checkpoint.hpp').read_text()
        for fragment in ('target.buf_output.get()!=output_owner','ggml_backend_buffer_get_base(target.buf_output.get())!=output_data','ggml_backend_buffer_get_size(target.buf_output.get())!=output_reference.size()','std::memcpy(output_data,output_reference.data(),output_reference.size())'):
            self.assertIn(fragment,text)
        self.assertNotIn('bytes-32',text)
        group=(build.REPO/'scripts/runtime/patches/native_speculative_group_checkpoint.hpp').read_text()
        self.assertLess(group.index('strata_cpu_context_can_restore(draft.get()'),group.index('strata_context_restore_payload(target.get()'))

    def test_unknown_partial_transfer_poisoning_is_not_atomicity_or_retry(self):
        text=(build.REPO/'scripts/runtime/patches/native_speculative_group_checkpoint.hpp').read_text()
        self.assertLess(text.index('strata_cpu_context_can_restore(target.get()'),text.index('strata_context_restore_payload(target.get()'))
        self.assertIn('strata_context_poison(target.get());strata_context_poison(draft.get())',text)
        transport=(build.REPO/'scripts/runtime/patches/native_vulkan_checkpoint_transport.hpp').read_text()
        self.assertIn('16ULL*1024*1024',transport)
        self.assertIn('ggml_backend_dev_buffer_type(device)',transport)

    def test_boundary_matches_context_lease_identity_and_active_cancellation(self):
        text=(build.REPO/'scripts/runtime/patches/native_context_boundary.hpp').read_text()
        for fragment in ('ggml_backend_sched_synchronize(ctx.sched.get())','ctx.strata_checkpoint_identity!=identity','ctx.strata_checkpoint_lease!=lease','callback(data)','GGML_STATUS_ABORTED'):
            self.assertIn(fragment,text)
        self.assertNotIn('ctx.synchronize()',text)

    def test_fixture_restores_real_partial_compute_and_retains_unknown_failure(self):
        text=(build.REPO/'scripts/checks/native_gpu_checkpoint_fixture.hpp').read_text()
        for fragment in ('common_speculative_process(&candidate.spec,batch)','common_speculative_draft(&candidate.spec)','raw_tensor_bytes_restored()','complete_output_bytes_restored()','fault->fail_at=2','owned_bytes(candidate,tensors)==before','exact_outputs('):
            self.assertIn(fragment,text)
        self.assertIn('unknown_transfer_recovery_qualified",false',text)
        self.assertIn('inflight_Vulkan_cancellation_qualified",false',text)
        self.assertIn('victim.prompts==protected_prompts',text)
        self.assertNotIn('victim.process(4,4)',text)
