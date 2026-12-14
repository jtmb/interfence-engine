"""Offline capabilities/resolver contracts; no GPU, model, service or network."""
import sys
from pathlib import Path
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))

from hardware_capabilities import (CapabilityError, GpuRecord, InstallationDescriptor,
                                   dump_record, qualification_request, resolve)

GIB = 1024 ** 3

AMD_RX7900XT = GpuRecord(vendor='amd', name='AMD Radeon RX 7900 XT', backend_device='Vulkan0',
                         dedicated_memory_bytes=20 * GIB, features=frozenset({'vulkan', 'hip'}))
GTX_1660_TI = GpuRecord(vendor='nvidia', name='NVIDIA GeForce GTX 1660 Ti', backend_device='CUDA0',
                        dedicated_memory_bytes=6 * GIB, compute_capability=(7, 5),
                        adapter_luid='0x0000:0x0000', features=frozenset({'cuda', 'mmq'}))
RTX_4090 = GpuRecord(vendor='nvidia', name='NVIDIA GeForce RTX 4090', backend_device='CUDA0',
                     dedicated_memory_bytes=24 * GIB, compute_capability=(8, 9),
                     features=frozenset({'cuda', 'mmq', 'tensor_cores'}))
UNKNOWN = GpuRecord(vendor='unknown', name='Unidentified display adapter', backend_device='')

INSTALLATION = InstallationDescriptor(
    runtime_root=r'%STRATA_ROOT%', model_root=r'%STRATA_MODELS%',
    controller_origin='http://127.0.0.1:8082', official_origin='http://127.0.0.1:8083',
    component_registry=r'%LOCALAPPDATA%\Strata\components',
    credential_reference='windows-dpapi:Strata/uncensored-api-key.dpapi',
    package_manifest_references=('deploy/manifest.json',))


class ResolverTests(unittest.TestCase):
    def test_amd_vulkan_selection_is_unchanged(self):
        decision = resolve(qualification_request('llamacpp', 'vulkan'), AMD_RX7900XT)
        self.assertTrue(decision.supported)
        self.assertEqual(decision.backend_device, 'Vulkan0')
        self.assertEqual(decision.reasons, ())
        self.assertEqual(decision.warnings, ())

    def test_amd_cuda_is_refused_with_a_reason(self):
        decision = resolve(qualification_request('llamacpp', 'cuda'), AMD_RX7900XT)
        self.assertFalse(decision.supported)
        self.assertIsNone(decision.backend_device)
        self.assertTrue(any('requires a nvidia adapter' in reason for reason in decision.reasons))

    def test_nvidia_vulkan_is_refused(self):
        decision = resolve(qualification_request('llamacpp', 'vulkan'), GTX_1660_TI)
        self.assertFalse(decision.supported)
        self.assertTrue(any('requires a amd adapter' in reason for reason in decision.reasons))

    def test_gtx1660ti_cuda_is_supported_with_the_mmq_warning(self):
        decision = resolve(qualification_request('llamacpp', 'cuda'), GTX_1660_TI)
        self.assertTrue(decision.supported)
        self.assertEqual(decision.backend_device, 'CUDA0')
        self.assertEqual(len(decision.warnings), 1)
        self.assertIn('no tensor cores', decision.warnings[0])
        self.assertIn('MMQ', decision.warnings[0])

    def test_gtx1660ti_without_mmq_declaration_is_warned_as_unqualified(self):
        bare = GpuRecord(vendor='nvidia', name='NVIDIA GeForce GTX 1660 Ti', backend_device='CUDA0',
                         compute_capability=(7, 5), features=frozenset({'cuda'}))
        decision = resolve(qualification_request('llamacpp', 'cuda'), bare)
        self.assertTrue(decision.supported)
        self.assertIn('unqualified', decision.warnings[0])

    def test_cuda_without_compute_capability_refuses_instead_of_guessing(self):
        unknown_capability = GpuRecord(vendor='nvidia', name='NVIDIA adapter', backend_device='CUDA0',
                                       features=frozenset({'cuda', 'mmq'}))
        decision = resolve(qualification_request('llamacpp', 'cuda'), unknown_capability)
        self.assertFalse(decision.supported)
        self.assertIn('compute capability is unknown', decision.reasons[0])

    def test_old_compute_capability_refuses_with_both_numbers(self):
        old = GpuRecord(vendor='nvidia', name='NVIDIA legacy adapter', backend_device='CUDA0',
                        compute_capability=(3, 5), features=frozenset({'cuda', 'mmq'}))
        decision = resolve(qualification_request('llamacpp', 'cuda'), old)
        self.assertFalse(decision.supported)
        self.assertIn('3.5', decision.reasons[0])
        self.assertIn('5.0', decision.reasons[0])

    def test_tensor_core_nvidia_has_no_warning(self):
        decision = resolve(qualification_request('llamacpp', 'cuda'), RTX_4090)
        self.assertTrue(decision.supported)
        self.assertEqual(decision.warnings, ())

    def test_unknown_adapter_refuses_every_backend(self):
        for backend in ('vulkan', 'hip', 'cuda'):
            decision = resolve(qualification_request('llamacpp', backend), UNKNOWN)
            self.assertFalse(decision.supported, backend)
            self.assertTrue(decision.reasons, backend)

    def test_memory_refusal_reports_exact_numbers(self):
        decision = resolve(qualification_request('llamacpp', 'cuda', required_gpu_bytes=8 * GIB),
                           GTX_1660_TI)
        self.assertFalse(decision.supported)
        reason = decision.reasons[0]
        self.assertIn(str(8 * GIB), reason)
        self.assertIn(str(6 * GIB), reason)

    def test_unknown_memory_refuses_admission(self):
        decision = resolve(qualification_request('llamacpp', 'cuda', required_gpu_bytes=GIB),
                           GpuRecord(vendor='nvidia', name='NVIDIA adapter', backend_device='CUDA0',
                                     compute_capability=(7, 5), features=frozenset({'cuda', 'mmq'})))
        self.assertFalse(decision.supported)
        self.assertIn('memory is unknown', decision.reasons[0])

    def test_missing_required_feature_refuses(self):
        decision = resolve(qualification_request('llamacpp', 'cuda', required_features={'tensor_cores'}),
                           GTX_1660_TI)
        self.assertFalse(decision.supported)
        self.assertIn('tensor_cores', decision.reasons[0])

    def test_qualification_default_is_text_only_4096(self):
        request = qualification_request('llamacpp', 'cuda')
        self.assertEqual(request.context_tokens, 4096)
        self.assertEqual(request.required_features, frozenset())
        self.assertIsNone(request.required_gpu_bytes)

    def test_installation_descriptor_is_type_checked(self):
        with self.assertRaisesRegex(CapabilityError, 'InstallationDescriptor'):
            resolve(qualification_request('llamacpp', 'cuda'), GTX_1660_TI, {'runtime_root': 'x'})


class RecordTests(unittest.TestCase):
    def test_gpu_record_round_trips_through_json(self):
        restored = GpuRecord.from_json(GTX_1660_TI.to_json())
        self.assertEqual(restored, GTX_1660_TI)
        self.assertEqual(restored.compute_capability, (7, 5))

    def test_gpu_record_refuses_unknown_fields_and_features(self):
        document = GTX_1660_TI.to_json()
        document['mystery'] = True
        with self.assertRaisesRegex(CapabilityError, 'unknown GPU record fields'):
            GpuRecord.from_json(document)
        with self.assertRaisesRegex(CapabilityError, 'unknown features'):
            GpuRecord(vendor='nvidia', name='x', backend_device='CUDA0',
                      features=frozenset({'teleportation'}))

    def test_descriptor_round_trips_and_dumps_stably(self):
        restored = InstallationDescriptor.from_json(INSTALLATION.to_json())
        self.assertEqual(restored, INSTALLATION)
        text = dump_record(INSTALLATION)
        self.assertEqual(text, dump_record(restored))
        self.assertNotIn('api-key', text.split('credential_reference')[0])

    def test_descriptor_refuses_an_unknown_schema(self):
        document = INSTALLATION.to_json()
        document['schema'] = 99
        with self.assertRaisesRegex(CapabilityError, 'unsupported installation descriptor schema'):
            InstallationDescriptor.from_json(document)

    def test_descriptor_refuses_a_non_url_origin(self):
        with self.assertRaisesRegex(CapabilityError, 'origin URL'):
            InstallationDescriptor(
                runtime_root='runtime', model_root='models', controller_origin='not-a-url',
                official_origin='http://127.0.0.1:8083', component_registry='components',
                credential_reference='windows-dpapi:key.dpapi')

    def test_descriptor_refuses_a_pasted_credential(self):
        with self.assertRaisesRegex(CapabilityError, 'not a pasted credential'):
            InstallationDescriptor(
                runtime_root='runtime', model_root='models',
                controller_origin='http://127.0.0.1:8082', official_origin='http://127.0.0.1:8083',
                component_registry='components',
                credential_reference='sk abcdef0123456789')
        with self.assertRaisesRegex(CapabilityError, 'supported reference scheme'):
            InstallationDescriptor(
                runtime_root='runtime', model_root='models',
                controller_origin='http://127.0.0.1:8082', official_origin='http://127.0.0.1:8083',
                component_registry='components',
                credential_reference='abcdef0123456789abcdef0123456789')


if __name__ == '__main__':
    unittest.main()
