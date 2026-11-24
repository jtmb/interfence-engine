"""CPU-only contracts and independent oracle; importing never loads a GPU."""
import copy
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import build_vulkan_bridge_native as build
import verify_vulkan_bridge as verify


class VulkanBridgeTests(unittest.TestCase):
    def test_builder_reuses_static_build_and_preserves_DLLs(self):
        self.assertIn('BUILD_SHARED_LIBS OR GGML_VULKAN OR GGML_BACKEND_DL OR NOT GGML_CPU',build.CMAKE_APPEND)
        text=Path(build.__file__).read_text()
        self.assertIn("'--target','vulkan-bridge-fixture'",text)
        self.assertNotIn("'--target','ggml-vulkan'",text)
        self.assertIn("WORK/'before-CMakeLists.txt'",text)

    def test_actual_GPU_route_buffer_and_full_input_checks_are_required(self):
        text=(build.REPO/'scripts/checks/native_vulkan_bridge_fixture.cpp').read_text()
        for code in ('ggml_backend_load(argv[1])','ggml_backend_buft_get_device(buft) == device','ggml_backend_graph_compute(gpu.get(), actual.graph)',
                'kb == control.read_bytes(control.k)','actual.verify_inputs(); control.verify_inputs();','ggml_backend_unload(registry)'):
            self.assertIn(code,text)
        self.assertNotIn('ggml_backend_load_all',text)
        self.assertNotIn('GGML_STATUS_ABORTED',text)

    def test_gate_never_claims_MTP_or_recovery_from_bridge_execution(self):
        for name in ('MTP_process_executed','GPU_recovery_qualified','runtime_retry_installed','real_model_loaded'):
            with self.assertRaises(ValueError):verify.validate_frame({'state':'passed_operator_bridge_not_MTP_recovery','fixture':'static-dynamic-vulkan-bridge-v1','absolute_tolerance':0.002,name:True})
        self.assertIn('0.002',Path(verify.__file__).read_text())

    def test_packed_oracle_covers_scales_payload_and_zero_padding(self):
        inputs=verify.fixture_inputs();self.assertEqual(len(inputs),512)
        for which in (0,1):
            packed,decoded=verify.packed_reference(inputs,which)
            self.assertEqual(len(packed),17408);self.assertEqual(len(decoded),4)
            self.assertEqual(packed[4*68:],bytes(252*68))
            self.assertNotEqual(packed[:4*68],bytes(4*68))

    def test_runner_keeps_live_policy_ownership_and_explicit_run(self):
        text=Path(verify.__file__).read_text()
        for code in ('--run','guard.Policy(',"interactive_policy=settings.defaults()",'guard.NativeTelemetry()',"owner.attach(process)",
                '2*2**30+payload','2**30+payload','retire_owned_probe(owner,process)','Vulkan_DLL_absent_after_explicit_owner_retirement'):
            self.assertIn(code,text)
