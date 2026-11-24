"""Owned-folder admission and updater safety; CPU-only, no live downloads/models."""
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile
import hashlib
from types import SimpleNamespace

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
import model_library as library
import backend_updates as updates
from model_controller import Controller, ModelMissing


class LibraryTests(unittest.TestCase):
    def test_format_is_allowed_only_in_owned_folder_and_lmstudio_engine_is_excluded(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)/'models';root.mkdir();other=Path(directory)/'models-other';other.mkdir()
            good=root/'publisher.gguf';good.write_bytes(b'GGUF');bad=other/'publisher.gguf';bad.write_bytes(b'GGUF')
            cfg={'engine':'llamacpp','args':['-m',str(good)]}
            self.assertTrue(library.profile_in_library(cfg,root))
            self.assertFalse(library.profile_in_library({**cfg,'engine':'lmstudio'},root))
            self.assertFalse(library.profile_in_library({**cfg,'args':['-m',str(bad)]},root))
            self.assertFalse(library.profile_in_library({**cfg,'args':['-m',str(root/'missing.gguf')]},root))
            self.assertFalse(library.profile_in_library({**cfg,'args':['-m',str(root/'..'/'models-other'/'publisher.gguf')]},root))
    def test_legacy_receipts_normalize_paths_not_model_settings(self):
        cfg={'args':['-m',r'F:\models\publisher\model.gguf','--ctx-size','131072'],'temperature':.6}
        result=library.owned_profile(cfg)
        self.assertEqual(result['args'][1],r'F:\Strata-data\models\publisher\model.gguf')
        self.assertEqual(result['args'][2:],cfg['args'][2:]);self.assertEqual(result['temperature'],.6)
        self.assertEqual(cfg['args'][1],r'F:\models\publisher\model.gguf')
    def test_controller_refuses_lmstudio_before_any_backend_action(self):
        c=Controller({'default_model':'lmstudio:x','models':{'lmstudio:x':{}},'model_library_root':'owned'},None,'fixture')
        with self.assertRaises(ModelMissing):c.resolve('lmstudio:x')


class UpdaterTests(unittest.TestCase):
    def test_activation_requires_the_saved_cli_options_before_selecting_new_binary(self):
        with tempfile.TemporaryDirectory() as directory:
            profile=Path(directory)/'profile.json'
            profile.write_text(json.dumps({'engine':'llamacpp','args':['-m','owned.gguf','--ctx-size','131072']}))
            info={'exe':'verified.exe','payload':directory};catalog={'models':{'owned':{'profile':str(profile)}}}
            with patch.object(updates,'installed',return_value=info),patch.object(updates.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='--ctx-size',stderr='')):
                with self.assertRaisesRegex(RuntimeError,'saved profile options'):updates.verify_compatibility('llamacpp','b123',catalog)
            with patch.object(updates,'installed',return_value=info),patch.object(updates.subprocess,'run',return_value=SimpleNamespace(returncode=0,stdout='-m MODEL --ctx-size N',stderr='')) as run:
                self.assertEqual(updates.verify_compatibility('llamacpp','b123',catalog),info)
                self.assertEqual(run.call_args.args[0],['verified.exe','--help'])
    def test_failed_download_is_preserved_without_blocking_an_explicit_retry(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(updates,'STORE',Path(directory)/'updates'):
            info={'engine':'llamacpp','version':'b123','name':'fixture.zip','bytes':3,
                  'sha256':'0'*64,'url':'https://github.com/public-fixture'}
            with patch.object(updates,'check',return_value=info),patch.object(updates,'open_url',side_effect=lambda _:io.BytesIO(b'bad')),\
                 patch.object(updates.shutil,'disk_usage',return_value=SimpleNamespace(free=100*2**30)):
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError,'checksum'):updates.install('llamacpp','b123')
            self.assertFalse((updates.STORE/'llamacpp/b123').exists())
            self.assertEqual(len(list((updates.STORE/'llamacpp').glob('.staging-*'))),2)
    def test_download_is_hash_verified_before_install_and_modified_payload_is_refused(self):
        stream=io.BytesIO()
        with zipfile.ZipFile(stream,'w') as package:
            package.writestr('bin/llama-server.exe',b'MZ-public-fixture')
            package.writestr('bin/ggml-vulkan.dll',b'public-dll-fixture')
        data=stream.getvalue()
        with tempfile.TemporaryDirectory() as directory,patch.object(updates,'STORE',Path(directory)/'updates'):
            info={'engine':'llamacpp','version':'b123','name':'fixture.zip','bytes':len(data),
                  'sha256':hashlib.sha256(data).hexdigest(),'url':'https://github.com/public-fixture'}
            with patch.object(updates,'check',return_value=info),patch.object(updates,'open_url',return_value=io.BytesIO(data)),\
                 patch.object(updates.shutil,'disk_usage',return_value=SimpleNamespace(free=100*2**30)):
                result=updates.install('llamacpp','b123')
            self.assertTrue(result['installed']);self.assertFalse((updates.STORE/'llamacpp/b123/fixture.zip').exists())
            self.assertEqual(updates.installed('llamacpp','b123')['exe_sha256'],hashlib.sha256(b'MZ-public-fixture').hexdigest())
            (Path(result['payload'])/'bin/ggml-vulkan.dll').write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError,'files changed'):updates.installed('llamacpp','b123')
    def test_official_correct_gpu_package_requires_published_sha256(self):
        repo='ggml-org/llama.cpp';name='llama-b123-bin-win-vulkan-x64.zip'
        asset={'name':name,'digest':'sha256:'+'a'*64,'size':123,'browser_download_url':f'https://github.com/{repo}/releases/download/b123/{name}'}
        release={'tag_name':'b123','prerelease':True,'assets':[asset]}
        self.assertEqual(updates.release_plan('llamacpp',[release])['version'],'b123')
        for change in ({'digest':None},{'name':'llama-bin-win-cuda-x64.zip'},{'browser_download_url':'https://other.test/file.zip'}):
            with self.subTest(change=change),self.assertRaises(RuntimeError):
                updates.release_plan('llamacpp',[{**release,'assets':[{**asset,**change}]}])
    def test_archive_traversal_and_links_never_escape_stage(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory);archive=root/'bad.zip';destination=root/'payload';destination.mkdir()
            with zipfile.ZipFile(archive,'w') as package:package.writestr('../escape.exe',b'bad')
            with self.assertRaises(RuntimeError):updates.unpack(archive,destination)
            self.assertFalse((root/'escape.exe').exists())
    def test_guarded_custom_runtime_cannot_be_overwritten_by_stock_update(self):
        cfg={'engine':'llamacpp','qwen_guard':'cybertiel-conservative-v1','exe':'patched.exe','args':['--spec-type','draft-mtp']}
        with patch.object(updates,'registry',side_effect=AssertionError('Pinned runtime must not consult stock updates')):
            self.assertEqual(updates.runtime_config(cfg),cfg)
    def test_verified_selection_and_rollback_preserve_original_profiles(self):
        with tempfile.TemporaryDirectory() as directory,patch.object(updates,'STORE',Path(directory)):
            info={'version':'b123','exe':'owned.exe','exe_sha256':'a'*64}
            with patch.object(updates,'installed',return_value=info):
                self.assertEqual(updates.activate('llamacpp','b123')['active']['version'],'b123')
                self.assertIsNone(updates.activate('llamacpp',rollback=True)['active'])


if __name__=='__main__':unittest.main()
