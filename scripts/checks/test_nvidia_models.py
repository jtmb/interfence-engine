"""Offline fixtures for the three exact NVIDIA model/profile contracts."""
import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import nvidia_models as m


def small_artifact(name, data):
    return m.Artifact(name, len(data), hashlib.sha256(data).hexdigest())


class DeclarationTests(unittest.TestCase):
    def test_every_selection_is_pinned_and_complete(self):
        self.assertEqual([model.id for model in m.MODELS], ['MOD-01', 'MOD-02', 'MOD-03'])
        qwen = m.declaration('MOD-01')
        self.assertEqual(qwen.total_bytes, 11489329152 + 11520226288)
        self.assertEqual(qwen.sidecars, ('Qwen4-35B-A3B-PLE-Q4.gguf',))
        self.assertEqual(qwen.quantization, 'Q4')
        for model in m.MODELS:
            self.assertEqual(len(model.revision), 40)
            self.assertEqual(model.status, 'qualified' if model.id == 'MOD-03' else 'planned_unqualified')
            self.assertTrue(all(a.required for a in model.artifacts))

    def test_wrong_selection_refuses(self):
        with self.assertRaises(m.ContractError):
            m.ModelDeclaration(id='MOD-03', name='x', repository='a/b',
                               revision='0' * 40, route='custom_guarded_llamacpp',
                               quantization='Q8_0', artifacts=(m.Artifact('x.gguf', 1, 'a' * 64),))
        with self.assertRaises(m.ContractError):
            m.ModelDeclaration(id='MOD-02', name='x', repository='a/b',
                               revision='0' * 39, route='official_strata',
                               quantization='SQ-10', artifacts=(m.Artifact('x.strata', 1, 'a' * 64),))
        with self.assertRaises(m.ContractError):
            m.ModelDeclaration(id='MOD-02', name='x', repository='a/b', revision='0' * 40,
                               route='official_strata', quantization='SQ-10',
                               artifacts=(m.Artifact('x.strata', 1, 'a' * 64),),
                               sidecars=('missing.gguf',))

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

    def test_selection_requires_the_ple_sidecar_and_refuses_extras(self):
        pack = b'pack'
        ple = b'ple'
        model = m.ModelDeclaration(
            id='MOD-01', name='x', repository='a/b', revision='0' * 40,
            route='official_strata', quantization='Q4',
            artifacts=(small_artifact('a.strata', pack), small_artifact('a-ple.gguf', ple)),
            sidecars=('a-ple.gguf',))
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'a.strata').write_bytes(pack)
            (root / 'a-ple.gguf').write_bytes(ple)
            self.assertTrue(m.verify_selection(model, [root / 'a.strata', root / 'a-ple.gguf']))
            (root / 'a-ple.gguf').unlink()
            with self.assertRaisesRegex(m.ContractError, 'required artifact missing|sidecar missing'):
                m.verify_selection(model, [root / 'a.strata'])
            (root / 'a-ple.gguf').write_bytes(ple)
            (root / 'extra.mod').write_bytes(b'x')
            with self.assertRaisesRegex(m.ContractError, 'unexpected'):
                m.verify_selection(model, [root / 'a.strata', root / 'a-ple.gguf', root / 'extra.mod'])

    def test_staging_plan_refuses_without_enough_space(self):
        model = m.declaration('MOD-01')
        self.assertEqual(m.stage_plan(model, model.total_bytes)['bytes'], model.total_bytes)
        with self.assertRaisesRegex(m.ContractError, 'insufficient'):
            m.stage_plan(model, model.total_bytes - 1)
        with self.assertRaises(m.ContractError):
            m.stage_plan(model, -1)


class ProfileTests(unittest.TestCase):
    def test_all_three_profiles_are_text_only_4k_on_cuda(self):
        for model in m.MODELS:
            profile = m.profile_document(model.id)
            self.assertEqual(profile['context_tokens'], 4096)
            self.assertTrue(profile['text_only'])
            self.assertFalse(profile['vision'])
            self.assertEqual(profile['device'], 'CUDA0')
        ornith = m.profile_document('MOD-03')
        self.assertIn('4096', ornith['args'])
        self.assertEqual(ornith['quantization'], 'Q4_K_M')
        qwen = m.profile_document('MOD-01')
        self.assertEqual(qwen['artifacts'], ['Qwen4-35B-A3B-Compact.strata', 'Qwen4-35B-A3B-PLE-Q4.gguf'])
        self.assertEqual(qwen['engine_args'], [])
        inkling = m.profile_document('MOD-02')
        self.assertEqual(inkling['engine_args'], ['--ram-experts-gb', '9'])
        with self.assertRaisesRegex(m.ContractError, 'placement'):
            m.validate_profile({**inkling, 'engine_args': ['--ssd-experts']}, m.declaration('MOD-02'))

    def test_profile_tampering_refuses(self):
        model = m.declaration('MOD-03')
        base = m.profile_document('MOD-03')
        for change in ({'context_tokens': 8192}, {'vision': True}, {'text_only': False},
                       {'parallel_requests': 2}, {'backend': 'vulkan'}, {'device': 'Vulkan0'},
                       {'engine': 'strata'}, {'quantization': 'Q8_0'}):
            with self.subTest(change=change), self.assertRaises(m.ContractError):
                m.validate_profile({**base, **change}, model)
        qwen = m.declaration('MOD-01')
        with self.assertRaisesRegex(m.ContractError, 'every required'):
            m.validate_profile({**m.profile_document('MOD-01'), 'artifacts': ['x.strata']}, qwen)
        # The launch payload is part of the contract, not just the top-level fields.
        ornith = m.declaration('MOD-03')
        base = m.profile_document('MOD-03')
        for tampered in (
            [*base['args'], '--device', 'Vulkan0'],
            [('32768' if value == '4096' else value) for value in base['args']],
            [arg for arg in base['args'] if arg != '--load-mode'],
        ):
            with self.subTest(args=tampered), self.assertRaisesRegex(m.ContractError, 'launch arguments'):
                m.validate_profile({**base, 'args': tampered}, ornith)
        qwen_base = m.profile_document('MOD-01')
        with self.assertRaisesRegex(m.ContractError, 'MTP'):
            m.validate_profile({**qwen_base, 'mtp': 'disabled'}, qwen)

    def test_threads_come_from_the_host_capability_not_a_hard_coded_machine(self):
        import os
        self.assertEqual(m.profile_document('MOD-03')['args'][m.profile_document('MOD-03')['args'].index('--threads') + 1],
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


if __name__ == '__main__':
    unittest.main()
