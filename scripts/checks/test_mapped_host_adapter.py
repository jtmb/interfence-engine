"""Reviewed dio + mapped-host allocation adapter and the MOD-05 plan fields; no model or GPU."""
import copy
from pathlib import Path
import sys
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import allocation_adapters as adapters  # noqa: E402
import nvidia_models as m  # noqa: E402
import physical_residency  # noqa: E402

ADAPTER = 'llamacpp-dio-mapped-host-v1'


def plan(load_mode='dio'):
    return {'argv': ['-m', 'x.gguf', '--load-mode', load_mode, '--n-cpu-moe', '28', '--host', '127.0.0.1'],
            'allocation_capabilities': {'adapter': ADAPTER, 'interactive_default': 'file-backed',
                                        'physical_residency_adapter': 'windows-pageable-working-set-v1'}}


class MappedHostAdapterTests(unittest.TestCase):
    def test_prepare_keeps_argv_adds_reviewed_environment_and_restores_exactly(self):
        original = plan()
        prepared = adapters.prepare_interactive_allocation(original)
        self.assertEqual(prepared['argv'], original['argv'])
        self.assertEqual(prepared['environment_overrides'],
                         {'LLAMA_DIO_MAP_HOST': '1', 'GGML_CUDA_REGISTER_HOST': '0'})
        self.assertEqual(prepared['allocation_policy']['effective_mode'], 'mmap')
        self.assertEqual(adapters.restore_allocation_recipe(prepared), original)

    def test_refuses_other_load_modes_and_retransforms(self):
        for mode in ('none', 'mmap', 'auto'):
            with self.assertRaisesRegex(ValueError, 'exactly one explicit --load-mode dio'):
                adapters.prepare_interactive_allocation(plan(mode))
        twice = adapters.prepare_interactive_allocation(plan())
        with self.assertRaisesRegex(ValueError, 'untransformed'):
            adapters.ADAPTERS[ADAPTER].prepare(twice)
        doubled = plan()
        doubled['argv'] += ['--load-mode', 'dio']
        with self.assertRaises(ValueError):
            adapters.prepare_interactive_allocation(doubled)

    def test_tampered_environment_does_not_restore(self):
        prepared = adapters.prepare_interactive_allocation(plan())
        tampered = copy.deepcopy(prepared)
        tampered['environment_overrides']['EXTRA'] = '1'
        with self.assertRaises(ValueError):
            adapters.restore_allocation_recipe(tampered)

    def test_prepared_plan_attaches_the_owned_residency_control(self):
        prepared = adapters.prepare_interactive_allocation(plan())
        policy = {'adaptive_residency_enabled': True, 'physical_residency_headroom_bytes': 2**31,
                  'ram_stop_bytes': 200_000_000, 'pressure_headroom_margin_bytes': 200_000_000,
                  'physical_residency_minimum_working_set_bytes': 2**30, 'pressure_settle_seconds': 2.0,
                  'commit_stop_bytes': 200_000_000, 'pressure_wait_seconds': 30.0}

        class FakeAPI:
            def __init__(self, pid):
                self.original = dict(minimum_bytes=1, maximum_bytes=2, flags=0)

            def close(self):
                pass

        factory = physical_residency.ADAPTERS['windows-pageable-working-set-v1']
        with unittest.mock.patch.dict(physical_residency.ADAPTERS, {
                'windows-pageable-working-set-v1': lambda p, pol, v: factory(p, pol, v, api_factory=FakeAPI)}):
            control = physical_residency.create_physical_residency(prepared, policy, type('P', (), {'pid': 1})(),
                                                                   lambda: None)
        self.assertIsNotNone(control)
        self.assertIsNotNone(physical_residency.startup_residency_window(prepared, policy))


class Mod05AllocationTests(unittest.TestCase):
    def test_mod05_declares_the_adapter_and_dense_models_do_not(self):
        self.assertEqual(m.declaration('MOD-05').host_allocation, ADAPTER)
        self.assertIn('--no-op-offload', m.declaration('MOD-05').engine_args)
        for other in ('MOD-03', 'MOD-04', 'MOD-01'):
            self.assertIsNone(m.declaration(other).host_allocation)
        self.assertIn('b13171-cuda12.4-sm75-maphost', m.LLAMACPP_VARIANTS)

    def test_only_a_package_implementing_the_adapter_is_accepted(self):
        import hashlib
        import tempfile
        self.assertEqual(m.LLAMACPP_VARIANTS['b13171-cuda12.4-sm75-maphost']['host_allocations'], (ADAPTER,))
        self.assertNotIn('host_allocations', m.LLAMACPP_VARIANTS['b13171-cuda12.4-sm75'])
        with tempfile.TemporaryDirectory() as directory:
            exe = Path(directory) / 'llama-server.exe'
            exe.write_bytes(b'fixture-exe')
            sha = hashlib.sha256(b'fixture-exe').hexdigest()
            main = Path(directory) / m.declaration('MOD-05').artifacts[0].filename
            config = {'engine': 'llamacpp', 'exe': str(exe), 'exe_sha256': sha, 'runtime_package': 'fx',
                      'args': ['-m', str(main), '--threads', '12']}
            with self.assertRaisesRegex(m.ContractError, 'does not implement the declared host allocation'):
                m.guarded_plan(config, 'x', 19082, variant_pins={'fx': {'exe_sha256': sha}})
            with self.assertRaises(m.ContractError) as later:
                m.guarded_plan(config, 'x', 19082,
                               variant_pins={'fx': {'exe_sha256': sha, 'host_allocations': (ADAPTER,)}})
            self.assertNotIn('host allocation', str(later.exception))  # passes the adapter gate, fails later


if __name__ == '__main__':
    unittest.main()
