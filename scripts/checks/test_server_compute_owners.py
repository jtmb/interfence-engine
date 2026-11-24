"""CPU-only source/admission contracts; native server execution is separate."""
from pathlib import Path
import sys
import unittest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_server_compute_owners as build
from checkpoint_cost_admission import plan_visible_copies


class ServerComputeOwnerTests(unittest.TestCase):
    def test_actual_server_methods_are_not_replaced_by_simulated_compute(self):
        text=(build.REPO/'scripts/checks/native_server_compute_owners.hpp').read_text()
        for code in ('server.decode(n_batch,0)','server.post_decode(8,0)','server.send_final_response','server.process_single_task','first.stop()','server.queue_tasks.start_loop()','common_sampler_last','server.queue_results.send(std::move(delayed))'):
            self.assertIn(code,text)
        self.assertIn('slot.stats.update_prompt_start();slot.stats.update_prompt_last()',text)
        self.assertIn('delayed=std::move(one)',text)
        self.assertNotIn('one->clone()',text)
        self.assertIn('peer_tokens.size()==2',text)
        vocab=(build.REPO/'scripts/checks/native_mtp_processing_vocab.hpp').read_text()
        self.assertIn('#if defined(STRATA_SERVER_COMPUTE_OWNER_FIXTURE)\n    state.init_tokenizer(state.type);',vocab)

    def test_abort_probe_refuses_recovery_instead_of_retrying_unknown_native2(self):
        text=(build.REPO/'scripts/checks/native_server_compute_owners.hpp').read_text()
        self.assertIn('!ok && probe->successful==1 && probe->aborted_returns==1 && n_batch==4',text)
        self.assertIn('do not execute that retry',text)
        self.assertNotIn('checkpoint->restore',text)

    def test_builder_changes_only_fixture_friend_and_include_contract(self):
        result=build.patch_context('struct server_context_impl {\n};')
        self.assertIn('friend bool strata_test_server_compute_owners',result)
        self.assertNotIn('ret == 2',result)
        self.assertIn('BUILD_SHARED_LIBS OR GGML_VULKAN',build.CMAKE_APPEND)

    def test_cost_planning_refuses_known_large_tensor_and_copy_payload(self):
        result=plan_visible_copies([{'owner':'cache','bytes':68*2**20,'count':22}],tensor_limit=16*2**20,group_limit=64*2**20)
        self.assertEqual(result['known_tensor_visible_copy_bytes'],3137339392)
        self.assertFalse(result['known_tensor_copies_fit_limits']);self.assertFalse(result['full_snapshot_admitted'])
        self.assertFalse(result['live_host_commitment_or_savings_measured'])

    def test_small_known_tensor_cost_is_not_full_snapshot_or_host_admission(self):
        result=plan_visible_copies([{'owner':'metadata_fixture','bytes':4096}],tensor_limit=16384,group_limit=65536)
        self.assertTrue(result['known_tensor_copies_fit_limits']);self.assertEqual(result['known_tensor_visible_copy_bytes'],8192)
        self.assertFalse(result['full_snapshot_admitted'])

    def test_cost_planner_validates_before_unbounded_arithmetic_or_allocations(self):
        for value in (True,-1,0,2**64):
            with self.assertRaises(ValueError):plan_visible_copies([{'owner':'unknown','bytes':value}],tensor_limit=16384,group_limit=65536)
        with self.assertRaises(ValueError):plan_visible_copies([{'owner':'unknown','bytes':2**62,'count':4096}],tensor_limit=16384,group_limit=65536)
