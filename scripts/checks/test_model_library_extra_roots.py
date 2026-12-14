"""Explicit additional owned model roots (catalog model_library_extra_roots); no model load."""
import os
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
import unittest.mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import model_library as library  # noqa: E402


class ExtraRootTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP'))
        base = Path(self.tmp.name)
        self.primary, self.ssd, self.other = base / 'library', base / 'ssd-models', base / 'elsewhere'
        for folder in (self.primary, self.ssd, self.other):
            folder.mkdir()
        (self.ssd / 'model.gguf').write_bytes(b'x')
        (self.other / 'model.gguf').write_bytes(b'x')

    def tearDown(self):
        self.tmp.cleanup()

    def cfg(self, path):
        return {'engine': 'llamacpp', 'args': ['-m', str(path)]}

    def test_model_on_a_declared_extra_root_is_owned(self):
        self.assertFalse(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary)))
        self.assertTrue(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary), [str(self.ssd)]))

    def test_undeclared_or_escaping_paths_are_refused(self):
        self.assertFalse(library.profile_in_library(self.cfg(self.other / 'model.gguf'), str(self.primary), [str(self.ssd)]))
        escape = self.ssd / '..' / 'elsewhere' / 'model.gguf'
        self.assertFalse(library.profile_in_library(self.cfg(escape), str(self.primary), [str(self.ssd)]))
        self.assertFalse(library.profile_in_library(self.cfg(self.ssd / 'missing.gguf'), str(self.primary), [str(self.ssd)]))

    def test_lm_studio_library_is_never_an_owned_root(self):
        legacy = str(library.LEGACY_ROOT)
        with unittest.mock.patch.object(library, 'LEGACY_ROOT', library.PureWindowsPath(str(self.ssd))):
            self.assertFalse(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary), [str(self.ssd)]))
        self.assertEqual(str(library.LEGACY_ROOT), legacy)

    def legacy(self):
        return unittest.mock.patch.object(library, 'LEGACY_ROOT', library.PureWindowsPath(str(self.other)))

    def test_a_parent_root_does_not_admit_the_lm_studio_library(self):
        parent = str(self.other.parent)
        with self.legacy():
            self.assertFalse(library.profile_in_library(self.cfg(self.other / 'model.gguf'), str(self.primary), [parent]))
            # the parent is refused as a whole, so it admits nothing else either
            self.assertFalse(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary), [parent]))
            self.assertTrue(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary), [str(self.ssd)]))

    def test_a_link_root_to_the_lm_studio_library_is_refused(self):
        link = Path(self.tmp.name) / 'link-root'
        if os.name == 'nt':
            made = subprocess.run(['cmd', '/c', 'mklink', '/J', str(link), str(self.other)],
                                  capture_output=True).returncode == 0
        else:
            try:
                link.symlink_to(self.other, target_is_directory=True)
                made = True
            except OSError:
                made = False
        if not made:
            self.skipTest('cannot create a directory link here')
        with self.legacy():
            self.assertFalse(library.profile_in_library(self.cfg(link / 'model.gguf'), str(self.primary), [str(link)]))
        # without the legacy patch the same link resolves to an undeclared folder and is still refused
        self.assertFalse(library.profile_in_library(self.cfg(link / 'model.gguf'), str(self.primary), [str(self.ssd)]))

    def test_relative_roots_are_ignored(self):
        cwd = os.getcwd()
        try:
            os.chdir(self.tmp.name)
            self.assertFalse(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary), ['ssd-models']))
        finally:
            os.chdir(cwd)

    def test_non_string_roots_are_ignored(self):
        self.assertFalse(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary), [None, 5]))


if __name__ == '__main__':
    unittest.main()
