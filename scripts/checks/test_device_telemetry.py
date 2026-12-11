"""Offline fixtures for identity-checked AMD/NVIDIA device telemetry.

No GPU is initialized, no service is started and no model is loaded. The
readers themselves are hardware; these tests exercise the selection, binding
and sample-validation boundary that a guarded admission depends on.
"""
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import device_telemetry as t
import qwen36_allocation_guard as guard

AMD = t.AdapterIdentity(vendor='amd', name='AMD Radeon RX 7900 XT', backend_device='Vulkan0')
CUDA = t.AdapterIdentity(vendor='nvidia', name='NVIDIA GeForce GTX 1660 Ti', backend_device='CUDA0')


class FakeAdapter:
    def __init__(self, name='NVIDIA GeForce GTX 1660 Ti', total=6 * 2**30, bus=43, luid=(1, 2), ok=True):
        self._name, self.total, self.bus, self._luid, self._ok = name, total, bus, luid, ok
        self.closed = False

    def ok(self):
        return self._ok

    def name(self):
        return self._name

    def _luid_of_bus(self, bus):
        return self._luid if bus == self.bus else None

    def close(self):
        self.closed = True


def sample(now=100.0, **changes):
    out = {
        'available_ram': 9 * guard.GIB,
        'committed': 20 * guard.GIB,
        'commit_limit': 40 * guard.GIB,
        'gpu_dedicated': 2 * guard.GIB,
        'gpu_shared': 100 * 2**20,
        'gpu_total': 6 * guard.GIB,
        'pages_input': 0,
        'pages_output': 0,
        'gpu_adapter': CUDA.name,
        'gpu_backend_device': 'CUDA0',
        'at': now,
        'events_ok': True,
        'new_errors': [],
    }
    out.update(changes)
    return out


class PciAddressTests(unittest.TestCase):
    def test_nvml_bus_id_is_parsed_with_device_and_function(self):
        import nvidia_windows as n
        self.assertEqual(n.parse_pci_bus_id('00000000:2B:00.0'), (0x2B, 0x00, 0x0))
        self.assertEqual(n.parse_pci_bus_id('0000:01:1F.3'), (1, 0x1F, 3))
        for bad in (None, '', '0000:01:1F', 'zz:01:00.0', '0000:100:00.0', 7):
            self.assertIsNone(n.parse_pci_bus_id(bad), bad)

    def test_match_rule_requires_the_exact_device_and_function(self):
        import nvidia_windows as n
        # Same adapter.
        self.assertTrue(n.address_matches(0x2B, 0, 0, 0x2B, 0, 0))
        # Another function on the same bus and device must not match.
        self.assertFalse(n.address_matches(0x2B, 0, 1, 0x2B, 0, 0))
        # Same bus, another device.
        self.assertFalse(n.address_matches(0x2B, 1, 0, 0x2B, 0, 0))
        # Without a known address the bus alone is the documented weaker match.
        self.assertTrue(n.address_matches(0x2B, 9, 9, 0x2B))


class IdentityTests(unittest.TestCase):
    def test_vendor_device_pairing_is_explicit(self):
        with self.assertRaises(t.AdapterError):
            t.AdapterIdentity(vendor='nvidia', name='x', backend_device='Vulkan0')
        with self.assertRaises(t.AdapterError):
            t.AdapterIdentity(vendor='amd', name='x', backend_device='CUDA0')
        with self.assertRaises(t.AdapterError):
            t.AdapterIdentity(vendor='intel', name='x', backend_device='CUDA0')

    def test_name_and_index_are_validated(self):
        for name in ('', '   ', None, 7):
            with self.assertRaises(t.AdapterError):
                t.AdapterIdentity(vendor='nvidia', name=name, backend_device='CUDA0')
        for index in (-1, 1.5, True, '0'):
            with self.assertRaises(t.AdapterError):
                t.AdapterIdentity(vendor='nvidia', name='x', backend_device='CUDA0', index=index)

    def test_json_round_trip_and_unknown_fields(self):
        document = json.loads(json.dumps(CUDA.to_json()))
        self.assertEqual(t.AdapterIdentity.from_json(document), CUDA)
        document['extra'] = 1
        with self.assertRaises(t.AdapterError):
            t.AdapterIdentity.from_json(document)
        with self.assertRaises(t.AdapterError):
            t.AdapterIdentity.from_json({'schema': 2, 'vendor': 'nvidia', 'name': 'x', 'backend_device': 'CUDA0'})


class BindTests(unittest.TestCase):
    def test_binds_exact_adapter_and_luid(self):
        bound = t.bind_adapter(CUDA, FakeAdapter())
        self.assertEqual(bound['name'], CUDA.name)
        self.assertEqual(bound['total'], 6 * 2**30)
        self.assertEqual(bound['luid'], 'luid_0x00000001_0x00000002_phys_0')

    def test_wrong_adapter_refuses_instead_of_renaming(self):
        with self.assertRaisesRegex(t.AdapterError, 'identity differs'):
            t.bind_adapter(CUDA, FakeAdapter(name='AMD Radeon RX 7900 XT'))
        with self.assertRaisesRegex(t.AdapterError, 'identity differs'):
            t.bind_adapter(AMD, FakeAdapter())

    def test_unreadable_adapter_and_luid_refuse(self):
        with self.assertRaises(t.AdapterError):
            t.bind_adapter(CUDA, FakeAdapter(ok=False))
        with self.assertRaises(t.AdapterError):
            t.bind_adapter(CUDA, FakeAdapter(total=0))
        with self.assertRaises(t.AdapterError):
            t.bind_adapter(CUDA, FakeAdapter(luid=None))

    def test_open_adapter_closes_on_refusal(self):
        adapter = FakeAdapter(name='something else')
        with self.assertRaises(t.AdapterError):
            t.open_adapter(CUDA, factory=lambda vendor, index: adapter)
        self.assertTrue(adapter.closed)


class SampleTests(unittest.TestCase):
    def test_watchdog_can_identify_the_windows_call_in_progress(self):
        reader = t.GuardedTelemetry.__new__(t.GuardedTelemetry)
        reader.identity = CUDA
        expected = sample()
        reader.bound = {'name': CUDA.name, 'total': expected['gpu_total']}
        reader.query = None
        reader.counters = {field: field for field in t.SAMPLE_FIELDS
                           if field not in ('at', 'gpu_total')}
        stages = []

        def events():
            stages.append(reader.stage)
            return []

        def collect(query):
            stages.append(reader.stage)
            return 0

        def format_counter(counter, format_, kind, result):
            stages.append(reader.stage)
            result._obj.value = expected[counter]
            return 0

        reader.events = SimpleNamespace(read=events)
        reader.pdh = SimpleNamespace(PdhCollectQueryData=collect,
                                     PdhGetFormattedCounterValue=format_counter)
        observed = reader.sample()
        self.assertEqual(stages, ['System events', 'PDH collect'] +
                         ['PDH format ' + field for field in reader.counters])
        self.assertEqual(reader.stage, 'idle')
        self.assertEqual(observed['available_ram'], expected['available_ram'])

    def test_valid_sample_passes_the_unchanged_guard_policy(self):
        sample_ = sample()
        t.validate_sample(sample_, CUDA, 100.0)
        self.assertIsNone(guard.Policy(sample_, 100.0).check(sample_, 100.0))

    def test_missing_or_malformed_fields_refuse(self):
        for key in t.SAMPLE_FIELDS:
            broken = sample()
            del broken[key]
            with self.assertRaisesRegex(t.AdapterError, 'invalid/missing'):
                t.validate_sample(broken, CUDA, 100.0)
        for change in ({'available_ram': float('nan')}, {'committed': -1},
                       {'gpu_total': float('inf')}, {'pages_input': '4'},
                       {'commit_limit': True}):
            with self.assertRaises(t.AdapterError):
                t.validate_sample(sample(**change), CUDA, 100.0)

    def test_stale_future_and_inconsistent_samples_refuse(self):
        with self.assertRaisesRegex(t.AdapterError, 'stale'):
            t.validate_sample(sample(), CUDA, 100.0 + t.MAX_AGE + 0.01)
        with self.assertRaisesRegex(t.AdapterError, 'stale'):
            t.validate_sample(sample(at=100.5), CUDA, 100.0)
        with self.assertRaisesRegex(t.AdapterError, 'inconsistent'):
            t.validate_sample(sample(committed=41 * guard.GIB), CUDA, 100.0)
        with self.assertRaisesRegex(t.AdapterError, 'inconsistent'):
            t.validate_sample(sample(gpu_dedicated=7 * guard.GIB), CUDA, 100.0)
        with self.assertRaisesRegex(t.AdapterError, 'positive'):
            t.validate_sample(sample(gpu_total=0, gpu_dedicated=0), CUDA, 100.0)

    def test_wrong_adapter_sample_refuses(self):
        with self.assertRaisesRegex(t.AdapterError, 'bound to'):
            t.validate_sample(sample(gpu_adapter='AMD Radeon RX 7900 XT'), CUDA, 100.0)
        broken = sample()
        del broken['gpu_adapter']
        with self.assertRaises(t.AdapterError):
            t.validate_sample(broken, CUDA, 100.0)

    def test_event_telemetry_is_required(self):
        for change in ({'events_ok': False}, {'events_ok': None}, {'new_errors': None}, {'new_errors': 'none'}):
            with self.assertRaises(t.AdapterError):
                t.validate_sample(sample(**change), CUDA, 100.0)

    def test_amd_default_identity_is_unchanged(self):
        amd_sample = sample(gpu_adapter=AMD.name, gpu_backend_device='Vulkan0',
                            gpu_total=20 * guard.GIB, gpu_dedicated=guard.GIB)
        t.validate_sample(amd_sample, AMD, 100.0)
        self.assertIsNone(guard.Policy(amd_sample, 100.0).check(amd_sample, 100.0))


if __name__ == '__main__':
    unittest.main()
