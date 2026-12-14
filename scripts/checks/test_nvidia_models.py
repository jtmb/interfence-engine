"""Offline fixtures for the selected NVIDIA model/profile contract.

The owner removed Qwen4 Compact and Inkling SQ-10 on 2026-12-10. Ornith remains
as the historical qualified dense model; Granite 4.0 H Tiny is the measured
128K MoE selection. No GPU, service or weights are needed here.
"""
import hashlib
import os
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import nvidia_models as m


def small_artifact(name, data):
    return m.Artifact(name, len(data), hashlib.sha256(data).hexdigest())


def _env_path(name):
    """A target-machine file from the local environment, never a baked-in path."""
    value = os.environ.get(name)
    return Path(value) if value else None


_TEST_CACHE_DIR = None


def setUpModule():
    global _TEST_CACHE_DIR
    _TEST_CACHE_DIR = tempfile.TemporaryDirectory()
    os.environ['INTERFENCE_MODEL_HASH_CACHE'] = str(Path(_TEST_CACHE_DIR.name) / 'model-hashes.json')


def tearDownModule():
    if _TEST_CACHE_DIR is not None:
        _TEST_CACHE_DIR.cleanup()


class DeclarationTests(unittest.TestCase):
    def test_only_ornith_is_declared_and_pinned(self):
        self.assertEqual([model.id for model in m.MODELS], ['MOD-03', 'MOD-04', 'MOD-01', 'MOD-05'])
        ornith = m.declaration('MOD-03')
        self.assertEqual(ornith.total_bytes, 5629108704)
        self.assertEqual(ornith.revision, '3296bc7a404871a72ac3f1903f561459c09b5c17')
        self.assertEqual(ornith.quantization, 'Q4_K_M')
        self.assertEqual(ornith.status, 'qualified')
        self.assertEqual(ornith.route, 'custom_guarded_llamacpp')
        self.assertEqual(len(ornith.revision), 40)
        self.assertTrue(all(a.required for a in ornith.artifacts))
        granite = m.declaration('MOD-04')
        self.assertEqual(granite.total_bytes, 4230976352)
        self.assertEqual(granite.revision, '240a43d5efe7bdcfa4205b0019bb95e4cc6e5315')
        self.assertEqual(granite.artifacts[0].sha256,
                         '5a38b08c441ae1adbafb1d2b8a7167e0d48734d83af68b268cefea1eec553dcd')
        self.assertEqual(granite.status, 'qualified')
        self.assertEqual(granite.route, 'custom_guarded_llamacpp')
        mmq = m.LLAMACPP_VARIANTS['b13146-cuda12.4-mmq']
        self.assertEqual(mmq['exe_sha256'],
                         '96353e93d77a9f943f17236f6488c18fe283715b02db54b8b967498d0e5b50a4')
        self.assertNotEqual(mmq['exe_sha256'],
                            m.LLAMACPP_VARIANTS['b13146-cuda12.4']['exe_sha256'])
        qwen = m.declaration('MOD-01')
        self.assertEqual(qwen.total_bytes, 11489329152 + 11520226288)
        self.assertEqual(qwen.sidecars, ('Qwen4-35B-A3B-PLE-Q4.gguf',))
        self.assertEqual(qwen.quantization, 'Q4')
        self.assertEqual(qwen.route, 'official_strata')
        self.assertEqual(qwen.status, 'failed')

    def test_removed_models_are_not_offered(self):
        for removed in ('MOD-02',):
            with self.assertRaises(m.ContractError):
                m.declaration(removed)
        text = m.dump_catalog()
        for removed in ('Inkling-2-Mini',):
            self.assertNotIn(removed, text)
        self.assertIn('Qwen4-35B-A3B', text)

    def test_wrong_selection_refuses(self):
        with self.assertRaises(m.ContractError):
            m.ModelDeclaration(id='MOD-03', name='x', repository='a/b',
                               revision='0' * 40, route='custom_guarded_llamacpp',
                               quantization='Q8_0', artifacts=(m.Artifact('x.gguf', 1, 'a' * 64),))
        with self.assertRaises(m.ContractError):
            m.ModelDeclaration(id='MOD-02', name='x', repository='a/b',
                               revision='0' * 40, route='official_strata',
                               quantization='SQ-10', artifacts=(m.Artifact('x.strata', 1, 'a' * 64),))

    def test_download_urls_are_revision_pinned(self):
        model = m.declaration('MOD-03')
        url = m.download_url(model, model.artifacts[0])
        self.assertIn('/resolve/' + model.revision + '/', url)
        self.assertNotIn('/main/', url)


class ArtifactTests(unittest.TestCase):
    def test_exact_bytes_and_hash_are_required(self):
        data = b'public-fixture-bytes'
        artifact = small_artifact('fixture.bin', data)
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.bin'
            path.write_bytes(data)
            self.assertEqual(m.verify_artifact(None, artifact, path), path)
            path.write_bytes(data + b'x')
            with self.assertRaisesRegex(m.ContractError, 'bytes differ'):
                m.verify_artifact(None, artifact, path)
            path.write_bytes(b'public-fixture-bytez')
            with self.assertRaisesRegex(m.ContractError, 'SHA-256'):
                m.verify_artifact(None, artifact, path)
            renamed = Path(directory) / 'other.bin'
            path.rename(renamed)
            with self.assertRaisesRegex(m.ContractError, 'name differs'):
                m.verify_artifact(None, artifact, renamed)
            with self.assertRaisesRegex(m.ContractError, 'missing'):
                m.verify_artifact(None, artifact, Path(directory) / 'fixture.bin')

    def test_selection_refuses_extra_files(self):
        data = b'weights'
        model = m.ModelDeclaration(
            id='MOD-03', name='x', repository='a/b', revision='0' * 40,
            route='custom_guarded_llamacpp', quantization='Q4_K_M',
            artifacts=(small_artifact('a.gguf', data),))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'a.gguf').write_bytes(data)
            self.assertTrue(m.verify_selection(model, [root / 'a.gguf']))
            (root / 'extra.mod').write_bytes(b'x')
            with self.assertRaisesRegex(m.ContractError, 'unexpected'):
                m.verify_selection(model, [root / 'a.gguf', root / 'extra.mod'])
            (root / 'a.gguf').unlink()
            with self.assertRaisesRegex(m.ContractError, 'required'):
                m.verify_selection(model, [])

    def test_staging_plan_refuses_without_enough_space(self):
        model = m.declaration('MOD-03')
        self.assertEqual(m.stage_plan(model, model.total_bytes)['bytes'], model.total_bytes)
        with self.assertRaisesRegex(m.ContractError, 'insufficient'):
            m.stage_plan(model, model.total_bytes - 1)
        with self.assertRaises(m.ContractError):
            m.stage_plan(model, -1)


class HashCacheTests(unittest.TestCase):
    def test_small_files_are_never_cached(self):
        data = b'public-fixture-bytes'
        expected = hashlib.sha256(data).hexdigest()
        mutated = hashlib.sha256(b'public-fixture-bytez').hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'fixture.bin'
            path.write_bytes(data)
            self.assertEqual(m.verified_digest(path, expected), expected)
            path.write_bytes(b'public-fixture-bytez')
            self.assertEqual(m.verified_digest(path, expected), mutated)

    def test_large_file_reuse_and_mtime_change_rehash(self):
        block = bytes(range(256)) * 1024
        data = block * 68  # ~17 MiB, above the cache threshold
        expected = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'large.bin'
            path.write_bytes(data)
            self.assertEqual(m.verified_digest(path, expected), expected)
            stat = path.stat()
            path.write_bytes(b'\x00' * len(data))
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            self.assertEqual(m.verified_digest(path, expected), expected)
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
            self.assertNotEqual(m.verified_digest(path, expected), expected)

    def test_corrupt_cache_entry_is_tolerated(self):
        data = bytes(range(256)) * 1024 * 68
        expected = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'large.bin'
            path.write_bytes(data)
            cache_file = m._hash_cache_file()
            cache_file.parent.mkdir(parents=True, exist_ok=True)
            cache_file.write_text('{"' + str(path.resolve()) + '": "x"}', encoding='utf-8')
            self.assertEqual(m.verified_digest(path, expected), expected)

    def test_disabled_cache_rehashes_despite_restored_mtime(self):
        data = bytes(range(256)) * 1024 * 68
        expected = hashlib.sha256(data).hexdigest()
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'large.bin'
            path.write_bytes(data)
            self.assertEqual(m.verified_digest(path, expected), expected)
            stat = path.stat()
            path.write_bytes(b'\x00' * len(data))
            os.utime(path, ns=(stat.st_atime_ns, stat.st_mtime_ns))
            with unittest.mock.patch.dict(os.environ, {'INTERFENCE_DISABLE_HASH_CACHE': '1'}):
                self.assertNotEqual(m.verified_digest(path, expected), expected)


class ProfileTests(unittest.TestCase):
    def test_ornith_profile_is_text_only_4k_on_cuda(self):
        profile = m.profile_document('MOD-03')
        self.assertEqual(profile['context_tokens'], 4096)
        self.assertTrue(profile['text_only'])
        self.assertFalse(profile['vision'])
        self.assertEqual(profile['device'], 'CUDA0')
        self.assertEqual(profile['quantization'], 'Q4_K_M')
        self.assertIn('4096', profile['args'])
        self.assertIn('99', profile['args'])
        self.assertIn('none', profile['args'])

    def test_profile_tampering_refuses(self):
        model = m.declaration('MOD-03')
        base = m.profile_document('MOD-03')
        for change in ({'context_tokens': 8192}, {'vision': True}, {'text_only': False},
                       {'parallel_requests': 2}, {'backend': 'vulkan'}, {'device': 'Vulkan0'},
                       {'engine': 'strata'}, {'quantization': 'Q8_0'}):
            with self.subTest(change=change), self.assertRaises(m.ContractError):
                m.validate_profile({**base, **change}, model)
        for tampered in (
            [*base['args'], '--device', 'Vulkan0'],
            [('32768' if value == '4096' else value) for value in base['args']],
            [arg for arg in base['args'] if arg != '--load-mode'],
        ):
            with self.subTest(args=tampered), self.assertRaisesRegex(m.ContractError, 'launch arguments'):
                m.validate_profile({**base, 'args': tampered}, model)

    def test_threads_come_from_the_host_capability_not_a_hard_coded_machine(self):
        import os
        profile = m.profile_document('MOD-03')
        self.assertEqual(profile['args'][profile['args'].index('--threads') + 1],
                         str(min(12, os.cpu_count() or 12)))
        six = m.profile_document('MOD-03', cpu_threads=6)
        self.assertIn('6', six['args'])
        m.validate_profile(six, m.declaration('MOD-03'), cpu_threads=6)
        with self.assertRaises(m.ContractError):
            m.validate_profile(six, m.declaration('MOD-03'))

    def test_existing_identities_are_not_referenced(self):
        text = m.dump_catalog()
        for existing in ('Ornith-1.5', 'cybertiel', 'qwen3.6', 'lmstudio:'):
            self.assertNotIn(existing, text)
        self.assertEqual(m.dump_catalog(), m.dump_catalog())


class HybridMoeDeclarationTests(unittest.TestCase):
    """MOD-05: Qwen4 UD-IQ1_S hybrid MoE placement is declaration data, not a name branch."""

    def test_qwen4_hybrid_declaration_is_pinned_unqualified(self):
        qwen = m.declaration('MOD-05')
        self.assertEqual(qwen.revision, '3260a77d6f04ad2a5b227b1915b6a1d148140fad')
        self.assertEqual(qwen.total_bytes, 9752076384 + 11520258240)
        self.assertEqual(qwen.sidecars, ('Qwen4-35B-A3B-UD-IQ1_S-00002-of-00002.gguf',))
        self.assertEqual(qwen.status, 'planned_unqualified')
        self.assertEqual(m.GUARDED_KINDS['MOD-05'], 'nvidia-qwen4-moe-v1')
        native = m.LLAMACPP_VARIANTS['b13171-cuda12.4-sm75']
        self.assertEqual(native['exe_sha256'], 'e88a53c7fd8918710e64d28aedd8535408ff1e2d98ca0cc14ccd03c5f3236c6a')
        self.assertIn('llama.dll', native['dll_sha256'])

    def test_profile_args_come_from_engine_args(self):
        args = m.profile_document('MOD-05', cpu_threads=12, context_tokens=131072)['args']
        self.assertEqual(args[:8], ['--ctx-size', '131072', '--parallel', '1', '--device', 'CUDA0', '-ngl', '99'])
        self.assertEqual(args[8:12], ['--threads', '12', '--threads-batch', '12'])
        self.assertEqual(args[12:], list(m.declaration('MOD-05').engine_args))
        self.assertNotIn('none', args)

    def test_dense_default_profile_bytes_are_unchanged(self):
        self.assertEqual(m.profile_document('MOD-03', cpu_threads=12, context_tokens=131072)['args'],
                         ['--ctx-size', '131072', '--parallel', '1', '--device', 'CUDA0', '-ngl', '99',
                          '--load-mode', 'none', '--threads', '12', '--threads-batch', '12',
                          '--flash-attn', 'on', '--batch-size', '512', '--ubatch-size', '256',
                          '--cache-type-k', 'q8_0', '--cache-type-v', 'q8_0'])


class ShardedGuardedPlanTests(unittest.TestCase):
    IDENTITY = {'schema': 1, 'vendor': 'nvidia',
                'name': 'NVIDIA GeForce GTX 1660 Ti', 'backend_device': 'CUDA0'}

    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        root = Path(self.directory.name)
        self.first, self.second = root / 'fixture-00001-of-00002.gguf', root / 'fixture-00002-of-00002.gguf'
        self.first.write_bytes(b'shard-one')
        self.second.write_bytes(b'shard-two')
        self.exe = root / 'llama-server.exe'
        self.exe.write_bytes(b'public-fixture-exe')
        self.patches = [unittest.mock.patch.dict(m.QUANTIZATIONS, {'MOD-99': ('FX',)}),
                        unittest.mock.patch.dict(m.GUARDED_KINDS, {'MOD-99': 'fixture-moe'})]
        for patch in self.patches:
            patch.start()
        self.model = m.ModelDeclaration(
            id='MOD-99', name='sharded fixture', repository='a/b', revision='0' * 40,
            route='custom_guarded_llamacpp', quantization='FX',
            artifacts=(small_artifact(self.first.name, b'shard-one'), small_artifact(self.second.name, b'shard-two')),
            sidecars=(self.second.name,), engine_args=('--n-cpu-moe', '4', '--load-mode', 'dio'))
        self.patches.append(unittest.mock.patch.object(m, 'MODELS', m.MODELS + (self.model,)))
        self.patches.append(unittest.mock.patch.dict(m.BY_ID, {'MOD-99': self.model}))
        for patch in self.patches[2:]:
            patch.start()

    def tearDown(self):
        for patch in reversed(self.patches):
            patch.stop()
        self.directory.cleanup()

    def plan(self):
        digest = hashlib.sha256(b'public-fixture-exe').hexdigest()
        args = ['-m', str(self.first), *m.profile_document('MOD-99', cpu_threads=4, context_tokens=131072)['args']]
        config = {'engine': 'llamacpp', 'exe': str(self.exe), 'exe_sha256': digest,
                  'runtime_package': 'fixture-package', 'qwen_guard': 'nvidia-cuda-v1', 'args': args,
                  'adapter_identity': dict(self.IDENTITY)}
        return m.guarded_plan(config, 'fixture', 19082, variant_pins={'fixture-package': {'exe_sha256': digest}})

    def test_sidecar_is_verified_and_recorded(self):
        plan = self.plan()
        self.assertEqual(plan['artifact_kind'], 'fixture-moe')
        self.assertEqual(plan['load_mode_requested'], 'dio')
        self.assertEqual([Path(s['path']).name for s in plan['model']['sidecars']], [self.second.name])
        self.assertTrue(m.verify_guarded_plan(plan))

    def test_missing_or_changed_sidecar_refuses(self):
        self.second.write_bytes(b'shard-TWO')
        with self.assertRaisesRegex(m.ContractError, 'bytes differ|SHA-256 differs'):
            self.plan()
        self.second.unlink()
        with self.assertRaisesRegex(m.ContractError, 'missing'):
            self.plan()

    def test_sidecar_on_another_drive_via_shard(self):
        with tempfile.TemporaryDirectory() as other:
            moved = Path(other) / self.second.name
            moved.write_bytes(self.second.read_bytes())
            self.second.unlink()
            digest = hashlib.sha256(b'public-fixture-exe').hexdigest()
            canonical = m.profile_document('MOD-99', cpu_threads=4, context_tokens=131072)['args']
            config = {'engine': 'llamacpp', 'exe': str(self.exe), 'exe_sha256': digest,
                      'runtime_package': 'fixture-package', 'qwen_guard': 'nvidia-cuda-v1',
                      'args': ['-m', str(self.first), '--shard', str(moved), *canonical],
                      'adapter_identity': dict(self.IDENTITY)}
            pins = {'fixture-package': {'exe_sha256': digest}}
            plan = m.guarded_plan(config, 'fixture', 19082, variant_pins=pins)
            self.assertEqual(plan['argv'][:4], ['-m', str(self.first), '--shard', str(moved)])
            self.assertEqual(plan['model']['sidecars'][0]['path'], str(moved))
            self.assertTrue(m.verify_guarded_plan(plan))
            moved.write_bytes(b'shard-TWO')
            with self.assertRaises(m.ContractError):
                m.verify_guarded_plan(plan)
            moved.write_bytes(b'shard-two')
            for bad in (['--shard', str(Path(other) / 'unreviewed.gguf')],
                        ['--shard', str(moved), '--shard', str(moved)]):
                with self.assertRaisesRegex(m.ContractError, 'unreviewed or repeated shard'):
                    m.guarded_plan({**config, 'args': ['-m', str(self.first), *bad, *canonical]},
                                   'fixture', 19082, variant_pins=pins)

    def test_verify_guarded_plan_rechecks_sidecar(self):
        plan = self.plan()
        self.second.write_bytes(b'shard-TWO')
        with self.assertRaises(m.ContractError):
            m.verify_guarded_plan(plan)


class GuardedPlanTests(unittest.TestCase):
    IDENTITY = {'schema': 1, 'vendor': 'nvidia',
                'name': 'NVIDIA GeForce GTX 1660 Ti', 'backend_device': 'CUDA0'}

    def config(self, directory, pin_hash):
        exe = Path(directory) / 'llama-server.exe'
        exe.write_bytes(b'public-fixture-exe')
        args = ['-m', str(Path(directory) / 'ornith-1.0-9b-Q4_K_M.gguf'),
                *m.profile_document('MOD-03', cpu_threads=12)['args']]
        return {
            'engine': 'llamacpp', 'exe': str(exe), 'exe_sha256': pin_hash,
            'runtime_package': 'fixture-package', 'model_name': 'ornith-fixture',
            'qwen_guard': 'nvidia-cuda-v1', 'args': args,
            'adapter_identity': dict(self.IDENTITY),
        }

    def test_unreviewed_package_and_executable_refuse(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.config(directory, 'a' * 64)
            with self.assertRaisesRegex(m.ContractError, 'package'):
                m.guarded_plan(config, 'ornith-fixture', 19082, variant_pins={})
            with self.assertRaisesRegex(m.ContractError, 'executable differs'):
                m.guarded_plan(config, 'ornith-fixture', 19082,
                               variant_pins={'fixture-package': {'exe_sha256': 'b' * 64}})

    def test_changed_launch_arguments_refuse_before_hardware(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.config(directory, 'a' * 64)
            digest = hashlib.sha256(b'public-fixture-exe').hexdigest()
            pin = {'fixture-package': {'exe_sha256': digest}}
            config['exe_sha256'] = digest
            with self.assertRaisesRegex(m.ContractError, 'launch arguments'):
                m.guarded_plan({**config, 'args': [*config['args'][:-2], '--ctx-size', '8192']},
                               'ornith-fixture', 19082, variant_pins=pin)

    def test_amd_identity_refuses_for_the_cuda_route(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.config(directory, 'a' * 64)
            digest = hashlib.sha256(b'public-fixture-exe').hexdigest()
            pin = {'fixture-package': {'exe_sha256': digest}}
            config['exe_sha256'] = digest
            config['adapter_identity'] = {'schema': 1, 'vendor': 'amd',
                                          'name': 'AMD Radeon RX 7900 XT', 'backend_device': 'Vulkan0'}
            with self.assertRaisesRegex(m.ContractError, 'NVIDIA CUDA0'):
                m.guarded_plan(config, 'ornith-fixture', 19082, variant_pins=pin)

    def test_verify_guarded_plan_mismatched_contract_refuses(self):
        plan = {'model_contract_id': 'MOD-04',
                'model': {'path': 'ornith-1.0-9b-Q4_K_M.gguf'}}
        with self.assertRaisesRegex(m.ContractError, 'unreviewed model file'):
            m.verify_guarded_plan(plan)

    def test_pinned_component_mismatch_refuses(self):
        with tempfile.TemporaryDirectory() as directory:
            config = self.config(directory, 'a' * 64)
            digest = hashlib.sha256(b'public-fixture-exe').hexdigest()
            pin = {'fixture-package': {'exe_sha256': digest,
                                       'dll_sha256': {'llama-server-impl.dll': 'b' * 64}}}
            config['exe_sha256'] = digest
            with self.assertRaisesRegex(m.ContractError, 'component differs'):
                m.guarded_plan(config, 'ornith-fixture', 19082, variant_pins=pin)

    def test_reviewed_package_and_model_build_the_plan(self):
        exe = _env_path('INTERFENCE_LLAMA_SERVER_EXE')
        weights = _env_path('INTERFENCE_ORNITH_MODEL')
        if exe is None or weights is None or not exe.is_file() or not weights.is_file():
            self.skipTest('set INTERFENCE_LLAMA_SERVER_EXE and the INTERFENCE_*_MODEL env vars to run target package tests')
        config = {
            'engine': 'llamacpp', 'exe': str(exe),
            'exe_sha256': m.LLAMACPP_VARIANTS['b13146-cuda12.4']['exe_sha256'],
            'runtime_package': 'b13146-cuda12.4', 'model_name': 'ornith-1.0-9b-q4-k-m-cuda',
            'qwen_guard': 'nvidia-cuda-v1',
            'args': ['-m', str(weights), *m.profile_document('MOD-03', cpu_threads=12)['args']],
            'adapter_identity': dict(self.IDENTITY),
        }
        plan = m.guarded_plan(config, 'ornith-1.0-9b-q4-k-m-cuda', 19082)
        self.assertEqual(plan['artifact_kind'], m.GUARDED_KIND)
        self.assertEqual(plan['device'], 'CUDA0')
        self.assertEqual(plan['argv'][-6:], ['--host', '127.0.0.1', '--port', '19082',
                                             '--alias', 'ornith-1.0-9b-q4-k-m-cuda'])
        self.assertTrue(m.verify_guarded_plan(plan))

    def test_extended_context_profile_and_guarded_plan(self):
        exe = _env_path('INTERFENCE_LLAMA_SERVER_EXE')
        weights = _env_path('INTERFENCE_ORNITH_MODEL')
        if exe is None or weights is None or not exe.is_file() or not weights.is_file():
            self.skipTest('set INTERFENCE_LLAMA_SERVER_EXE and the INTERFENCE_*_MODEL env vars to run target package tests')
        args = m.profile_document('MOD-03', cpu_threads=12,
                                  context_tokens=m.EXTENDED_CONTEXT_TOKENS)['args']
        self.assertEqual(args[args.index('--ctx-size') + 1], '131072')
        config = {
            'engine': 'llamacpp', 'exe': str(exe),
            'exe_sha256': m.LLAMACPP_VARIANTS['b13146-cuda12.4']['exe_sha256'],
            'runtime_package': 'b13146-cuda12.4', 'model_name': 'ornith-1.0-9b-q4-k-m-cuda',
            'qwen_guard': 'nvidia-cuda-v1',
            'args': ['-m', str(weights), *args],
            'adapter_identity': dict(self.IDENTITY),
        }
        plan = m.guarded_plan(config, 'ornith-1.0-9b-q4-k-m-cuda', 19082)
        self.assertEqual(plan['context_tokens'], m.EXTENDED_CONTEXT_TOKENS)
        self.assertIn('131072', plan['argv'])

    def test_granite_requires_the_extended_context(self):
        with self.assertRaisesRegex(m.ContractError, '131072'):
            m.profile_document('MOD-04')
        profile = m.profile_document('MOD-04', context_tokens=m.EXTENDED_CONTEXT_TOKENS)
        self.assertEqual(profile['context_tokens'], m.EXTENDED_CONTEXT_TOKENS)
        self.assertIn('131072', profile['args'])

    def test_granite_guarded_plan_on_the_target_package(self):
        exe = _env_path('INTERFENCE_LLAMA_SERVER_EXE')
        weights = _env_path('INTERFENCE_GRANITE_MODEL')
        if exe is None or weights is None or not exe.is_file() or not weights.is_file():
            self.skipTest('set INTERFENCE_LLAMA_SERVER_EXE and the INTERFENCE_*_MODEL env vars to run target package tests')
        args = m.profile_document('MOD-04', cpu_threads=12,
                                  context_tokens=m.EXTENDED_CONTEXT_TOKENS)['args']
        config = {
            'engine': 'llamacpp', 'exe': str(exe),
            'exe_sha256': m.LLAMACPP_VARIANTS['b13146-cuda12.4']['exe_sha256'],
            'runtime_package': 'b13146-cuda12.4', 'model_name': 'granite-4.0-h-tiny-q4-k-m-cuda',
            'qwen_guard': 'nvidia-cuda-v1',
            'args': ['-m', str(weights), *args],
            'adapter_identity': dict(self.IDENTITY),
        }
        plan = m.guarded_plan(config, 'granite-4.0-h-tiny-q4-k-m-cuda', 19082)
        self.assertEqual(plan['artifact_kind'], 'nvidia-granite40-v1')
        self.assertEqual(plan['model_contract_id'], 'MOD-04')
        self.assertEqual(plan['context_tokens'], m.EXTENDED_CONTEXT_TOKENS)
        self.assertTrue(m.verify_guarded_plan(plan))


if __name__ == '__main__':
    unittest.main()
