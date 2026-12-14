"""Offline fixtures for explicit CUDA backend variants alongside Vulkan/HIP.

No network, no GPU and no model load: release documents are synthetic and
every default selection is compared with the previous behaviour.
"""
from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import backend_updates as u


def asset(repo, tag, name, digest='sha256:' + 'a' * 64, size=123):
    return {'name': name, 'digest': digest, 'size': size,
            'browser_download_url': f'https://github.com/{repo}/releases/download/{tag}/{name}'}


class VariantPlanTests(unittest.TestCase):
    def test_llamacpp_default_is_still_vulkan(self):
        repo = 'ggml-org/llama.cpp'
        release = {'tag_name': 'b123', 'prerelease': True,
                   'assets': [asset(repo, 'b123', 'llama-b123-bin-win-vulkan-x64.zip')]}
        plan = u.release_plan('llamacpp', [release])
        self.assertEqual((plan['variant'], plan['backend'], plan['platform']),
                         ('vulkan', 'vulkan', 'windows-x64'))
        self.assertEqual(plan['executable'], 'llama-server.exe')
        self.assertEqual(plan['dependencies'], [])
        self.assertEqual(plan['nightly'], True)

    def test_strata_default_is_still_hip_rdna3(self):
        repo = 'Niko1221/Strata'
        release = {'tag_name': 'v0.2.29',
                   'assets': [asset(repo, 'v0.2.29', 'strata-engine-0.1.77-windows-x86_64-hip-rdna3.tar.gz')]}
        plan = u.release_plan('strata', [release])
        self.assertEqual((plan['variant'], plan['backend'], plan['executable']),
                         ('hip', 'hip', 'strata.exe'))

    def test_cuda_llamacpp_requires_binary_and_cudart_with_exact_provenance(self):
        repo = 'ggml-org/llama.cpp'
        release = {'tag_name': 'b123', 'prerelease': True, 'assets': [
            asset(repo, 'b123', 'llama-b123-bin-win-cuda-12.4-x64.zip'),
            asset(repo, 'b123', 'cudart-llama-bin-win-cuda-12.4-x64.zip'),
        ]}
        plan = u.release_plan('llamacpp', [release], 'cuda')
        self.assertEqual((plan['variant'], plan['backend'], plan['toolchain']),
                         ('cuda', 'cuda', 'CUDA 12.4'))
        self.assertEqual(plan['driver_minimum'], 580)
        self.assertEqual([d['name'] for d in plan['dependencies']],
                         ['cudart-llama-bin-win-cuda-12.4-x64.zip'])
        missing = {'tag_name': 'b123', 'assets': [asset(repo, 'b123', 'llama-b123-bin-win-cuda-12.4-x64.zip')]}
        with self.assertRaises(RuntimeError):
            u.release_plan('llamacpp', [missing], 'cuda')

    def test_cuda_strata_pins_the_cuda13_windows_engine(self):
        repo = 'Niko1221/Strata'
        release = {'tag_name': 'v0.2.29', 'assets': [
            asset(repo, 'v0.2.29', 'strata-q4-lite-0.1.77-windows-x86_64-cuda-cuda13.tar.gz'),
        ]}
        plan = u.release_plan('strata', [release], 'cuda')
        self.assertEqual((plan['variant'], plan['backend'], plan['executable']),
                         ('cuda', 'cuda', 'strata-q4-lite.exe'))
        self.assertEqual(plan['toolchain'], 'CUDA 13')

    def test_bad_variant_refuses(self):
        with self.assertRaises(RuntimeError):
            u.release_plan('llamacpp', [], 'hip')
        with self.assertRaises(RuntimeError):
            u.release_plan('strata', [], 'vulkan')
        with self.assertRaises(RuntimeError):
            u.release_plan('llamacpp', [], 'latest')

    def test_registry_keys_keep_defaults_and_separate_cuda(self):
        self.assertEqual(u.registry_key('llamacpp'), 'llamacpp')
        self.assertEqual(u.registry_key('llamacpp', 'vulkan'), 'llamacpp')
        self.assertEqual(u.registry_key('strata'), 'strata')
        self.assertEqual(u.registry_key('llamacpp', 'cuda'), 'llamacpp#cuda')
        self.assertEqual(u.registry_key('strata', 'cuda'), 'strata#cuda')
        self.assertEqual(u.variants('llamacpp'), ('vulkan', 'cuda'))
        self.assertEqual(u.variants('strata'), ('hip', 'cuda'))


class InstallTests(unittest.TestCase):
    def test_cuda_install_refuses_a_package_without_cuda_runtime_libraries(self):
        import hashlib
        import io
        import tempfile
        import zipfile
        from unittest.mock import patch
        from types import SimpleNamespace

        stream = io.BytesIO()
        with zipfile.ZipFile(stream, 'w') as package:
            package.writestr('bin/llama-server.exe', b'MZ-fixture')
        data = stream.getvalue()
        info = {'engine': 'llamacpp', 'variant': 'cuda', 'backend': 'cuda',
                'version': 'b123', 'name': 'cuda.zip', 'bytes': len(data),
                'sha256': hashlib.sha256(data).hexdigest(),
                'url': 'https://github.com/public-fixture',
                'executable': 'llama-server.exe', 'dependencies': []}
        with tempfile.TemporaryDirectory() as directory:
            with patch.object(u, 'STORE', Path(directory) / 'updates'), \
                    patch.object(u, 'check', return_value=info), \
                    patch.object(u, 'open_url', return_value=io.BytesIO(data)), \
                    patch.object(u.shutil, 'disk_usage', return_value=SimpleNamespace(free=100 * 2**30)):
                with self.assertRaisesRegex(RuntimeError, 'runtime libraries'):
                    u.install('llamacpp', 'b123', 'cuda')
            self.assertFalse((u.STORE / 'llamacpp/b123-cuda').exists())

    def test_cuda_selection_rolls_back_without_touching_the_default_entry(self):
        from unittest.mock import patch
        import tempfile

        with tempfile.TemporaryDirectory() as directory, patch.object(u, 'STORE', Path(directory)):
            info = {'version': 'b123', 'exe': 'owned.exe', 'exe_sha256': 'a' * 64}
            with patch.object(u, 'installed', return_value=info):
                u.activate('llamacpp', 'b1', variant='vulkan')
                u.activate('llamacpp', 'b2', variant='cuda')
                registry = u.registry()
                self.assertEqual(registry['active']['llamacpp']['version'], 'b123')
                self.assertEqual(registry['active']['llamacpp#cuda']['version'], 'b123')
                self.assertEqual(u.activate('llamacpp', rollback=True, variant='cuda')['active'], None)
                registry = u.registry()
                self.assertEqual(registry['active']['llamacpp']['version'], 'b123')
                self.assertNotIn('llamacpp#cuda', registry['active'])

    def test_variant_installs_live_in_separate_directories(self):
        from unittest.mock import patch
        import tempfile
        with tempfile.TemporaryDirectory() as directory, patch.object(u, 'STORE', Path(directory)):
            default = u.install_directory('llamacpp', 'b123')
            cuda = u.install_directory('llamacpp', 'b123', 'cuda')
            self.assertNotEqual(default, cuda)
            self.assertEqual(default.name, 'b123')
            self.assertEqual(cuda.name, 'b123-cuda')
            self.assertEqual(u.install_directory('llamacpp', 'b123', 'vulkan'), default)

    def test_runtime_config_consumes_the_cuda_variant_entry(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        config = {'engine': 'llamacpp', 'backend_variant': 'cuda',
                  'exe': 'old/llama-server.exe', 'exe_sha256': 'b' * 64, 'lib_dirs': ['old']}
        active = {'llamacpp#cuda': {'version': 'b123', 'exe': 'new/llama-server.exe',
                                    'exe_sha256': 'c' * 64}}
        info = {'exe': 'payload/llama-server.exe', 'exe_sha256': 'd' * 64}
        with patch.object(u, 'registry', return_value={'active': active, 'previous': {}}), \
                patch.object(u, 'installed', return_value=info) as installed:
            result = u.runtime_config(config)
        installed.assert_called_once_with('llamacpp', 'b123', 'cuda')
        self.assertEqual(result['exe'], 'payload/llama-server.exe')
        self.assertEqual(result['exe_sha256'], 'd' * 64)
        with self.assertRaises(RuntimeError):
            u.runtime_config({'engine': 'llamacpp', 'backend_variant': 'hip'})

    def test_default_runtime_config_does_not_use_the_cuda_entry(self):
        from unittest.mock import patch
        config = {'engine': 'llamacpp', 'exe': 'old/llama-server.exe', 'lib_dirs': ['old']}
        active = {'llamacpp#cuda': {'version': 'b123', 'exe': 'new/x', 'exe_sha256': 'c' * 64}}
        with patch.object(u, 'registry', return_value={'active': active, 'previous': {}}), \
                patch.object(u, 'installed', side_effect=AssertionError('must not consult CUDA')):
            self.assertEqual(u.runtime_config(config), config)


if __name__ == '__main__':
    unittest.main()
