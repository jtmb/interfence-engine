"""Explicit additional owned model roots (catalog model_library_extra_roots); no model load."""
import os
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

    def test_non_string_roots_are_ignored(self):
        self.assertFalse(library.profile_in_library(self.cfg(self.ssd / 'model.gguf'), str(self.primary), [None, 5]))


if __name__ == '__main__':
    import unittest.mock  # noqa: F401
    unittest.main()
