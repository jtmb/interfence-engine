"""CPU-only launch admission source contracts; native fixture is a separate check."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_request_launch_native as build


class RequestLaunchTests(unittest.TestCase):
    def test_launch_gate_precedes_CLI_tokenization_and_all_slot_cache_mutations(self):
        text='''                    // special case: if input is provided via CLI, tokenize it first
task.cli; get_available_slot(); launch_slot_with_task(); prompt_clear();
        return request_pressure.defer(active,server_observe_pressure(),[&]() {
            llama_synchronize(ctx_tgt);if (ctx_dft) llama_synchronize(ctx_dft);
        },[&]() {queue_tasks.wait_for_tasks(50);},[&]() {
            server_task next(SERVER_TASK_TYPE_NEXT_RESPONSE);next.id=queue_tasks.get_new_id();queue_tasks.post(std::move(next));
        });'''
        result=build.patch_context(text)
        self.assertLess(result.index('request_pressure.admit'),result.index('task.cli'))
        self.assertIn('queue_tasks.defer(std::move(task));',result)
        self.assertIn('queue_tasks_deferred_size()>0',result)
        self.assertIn('request_pressure.defer(active || pending',result)
        self.assertIn('queue_tasks.pop_deferred_task(-1);\n            if (!active) return true;',result)
        with self.assertRaises(ValueError):build.patch_context('unknown native source')

    def test_cancellation_cleans_up_again_under_queue_lock_at_dispatch(self):
        text='''        server_task task = std::move(queue_tasks.front());
        queue_tasks.pop_front();
        lock.unlock();'''
        result=build.patch_queue(text)
        self.assertLess(result.index('cleanup_pending_task(task.id_target)'),result.index('lock.unlock()'))
        self.assertIn('task.type == SERVER_TASK_TYPE_CANCEL',result)

    def test_native_fixture_does_not_substitute_synthetic_state_for_actual_owners(self):
        text=(build.REPO/'scripts/checks/request_native_state_fixture.hpp').read_text()
        for fragment in ('std::make_unique<llama_memory_hybrid>','std::make_unique<llama_kv_cache>',
                'hybrid->state_write(w);draft->state_write(w);','llama_sampler_clone(source)',
                'cell.src0','r->rs_idx','ggml_nbytes(tensor)','capture()==original'):
            self.assertIn(fragment,text)
        self.assertEqual(text.count('Native state fixture refuses weights'),6)
        self.assertIn('Native state fixture refuses inference',text)
        self.assertNotIn('llama_decode(',text)

    def test_no_unproven_MTP_checkpoint_or_compute_retry_is_installed(self):
        text=(build.REPO/'scripts/checks/request_launch_fixture.cpp').read_text()
        for fragment in ('MTP_carryover_qualified",false','post_submission_abort_qualified",false',
                'cancel_post_pop_defer_race','f.pressure=4;f.until'):
            self.assertIn(fragment,text)
        self.assertNotIn('set_abort_callback',text)

    def test_real_sequence_removal_requires_peer_state_and_sampler_continuation_unchanged(self):
        text=(build.REPO/'scripts/checks/request_native_state_fixture.hpp').read_text()
        for fragment in ('!hybrid->seq_rm(1,1,-1)','hybrid->seq_rm(0,0,-1) && draft->seq_rm(0,0,-1)',
                'before.bytes==after.bytes','sampler_before==continuation(samplers[1].get())','samplers[0].reset()'):
            self.assertIn(fragment,text)
