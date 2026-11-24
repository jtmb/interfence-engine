"""CPU-only pressure-boundary source/ownership contracts; no model or native GPU."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_request_pressure_native as build


class RequestPressureTests(unittest.TestCase):
    def test_gate_is_before_all_batch_preparation_and_does_not_reinterpret_compute_errors(self):
        text='#include "server-queue.h"\n    std::vector<server_slot> slots;\n    void update_slots() {\n pre_decode();\n}\n                        if (slot.task && slot.task->id == task.id_target) {\n                            slot.release();\n'
        result=build.patch_context(text)
        self.assertLess(result.index('if (pressure_before_prepare()) return;'),result.index('pre_decode();'))
        gate=result[result.index('    bool pressure_before_prepare()'):result.index('    void update_slots()')]
        for forbidden in ('slot.release','prompt_clear','llama_process','set_abort_callback','return -2','ret == 2'):
            self.assertNotIn(forbidden,gate)
        self.assertIn('llama_synchronize(ctx_tgt)',gate);self.assertIn('wait_for_tasks(50)',gate)
        self.assertIn('server_request_pressure::enabled()',gate)
        with self.assertRaises(ValueError):build.patch_context('unrecognized source')

    def test_queue_wait_is_bounded_interruptible_and_does_not_consume_or_mutate_tasks(self):
        text=build.patch_queue('void server_queue::terminate() {')
        self.assertIn('milliseconds<0 || milliseconds>1000',text)
        self.assertIn('!running || !queue_tasks.empty()',text)
        for forbidden in ('pop_front','clear()','callback_new_task','detach()'):
            self.assertNotIn(forbidden,text)

    def test_actual_return_codes_are_not_treated_as_safe_retry_and_host_probe_fails_closed(self):
        text=(build.REPO/'scripts/runtime/patches/server_request_pressure.hpp').read_text()
        self.assertIn('2ULL*1024*1024*1024',text);self.assertIn('pause_bytes+256ULL*1024*1024',text)
        self.assertIn('blocked=!observation.valid',text);self.assertIn('CommitTotal>performance.CommitLimit',text)
        self.assertIn('UINT64_MAX/performance.PageSize',text)
        self.assertIn('if (!active) return false;',text);self.assertNotIn('blocked=false;return',text)
        self.assertNotIn('llama_',text);self.assertNotIn('200000000',text)

    def test_fixture_uses_real_queue_readers_and_http_but_explicitly_simulates_the_model(self):
        text=(build.REPO/'scripts/checks/request_pressure_fixture.cpp').read_text()
        for code in ('server_response_reader reader','bind_to_any_port("127.0.0.1")','gate.defer','stale_cancel(old_owner)',
            'passed_CPU_native_queue_HTTP_with_simulated_model','post_submission_abort_recovery_qualified'):
            self.assertIn(code,text)
        self.assertNotIn('llama_model_load',text);self.assertNotIn('llama_backend_init',text)
