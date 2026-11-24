"""CPU contracts for explicit actual GPU MTP qualification, never GPU startup."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_gpu_mtp_native as build
import verify_gpu_mtp as verify


class GPUMTPTests(unittest.TestCase):
    def test_native_initializer_is_bounded_fixture_owned_and_not_profile_routing(self):
        text=(build.REPO/'scripts/checks/native_gpu_mtp_placement.hpp').read_text()
        for part in ('STRATA_GPU_MTP_FIXTURE','!model.pimpl->ctxs_bufs.empty()','make_gpu_buft_list','model.pimpl->dev_layer.resize'):
            self.assertIn(part,text)
        self.assertNotIn('llama_model_load_from_file',text)

    def test_actual_process_draft_accept_and_GPU_scheduler_are_observed(self):
        text=(build.REPO/'scripts/checks/native_gpu_mtp_fixture.hpp').read_text()
        for part in ('common_speculative_process','common_speculative_draft','common_speculative_accept','ggml_backend_sched_get_tensor_backend','device_tensor(tensor, device)','GGML_OP_SET_ROWS'):
            self.assertIn(part,text)
        self.assertNotIn('ggml_set_rows(',text)

    def test_refusal_preserves_raw_outputs_and_complete_cache_recurrent_roots(self):
        text=(build.REPO/'scripts/checks/native_gpu_mtp_fixture.hpp').read_text()
        for part in ('strata_gpu_mtp_inspector::output','device context checkpoint unsupported','owned_bytes(gpu, tensors) == before','tensors.size() == 6','get_mem_recr()->r_l'):
            self.assertIn(part,text)
        self.assertNotIn('GGML_STATUS_ABORTED',text)

    def test_Q8_oracle_is_exact_and_rejects_nonfinite(self):
        values=[127/64]+[-5/64]*31
        self.assertEqual(verify.quantize_row(values*2),(b'\x00\x24'+bytes([127]+[251]*31))*2)
        with self.assertRaises(ValueError):verify.quantize_row([float('nan')]*64)

    def test_native_return_statuses_and_production_routes_are_not_patched(self):
        text=Path(build.__file__).read_text()
        self.assertIn("'--target','gpu-mtp-fixture'",text)
        self.assertNotIn('patch_abort',text)
        self.assertNotIn('llama-server.exe',text)
        self.assertIn('BUILD_SHARED_LIBS OR GGML_VULKAN',build.CMAKE_APPEND)
