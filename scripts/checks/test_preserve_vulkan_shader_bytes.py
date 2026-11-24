"""Generated-byte replacement contracts only; no shader/model execution."""
import hashlib
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parent))
from preserve_vulkan_shader_bytes import replace_array


class ShaderPreservationTests(unittest.TestCase):
    def test_exact_expected_array_only_is_replaced_and_length_tracks_payload(self):
        before='prefix\nconst uint64_t sample_len = 2;\nconst unsigned char sample_data[2] = {0x1,0x2,};\nsuffix'
        after=replace_array(before,'sample',b'\x03\x04\x05',hashlib.sha256(b'\x01\x02').hexdigest())
        self.assertTrue(after.startswith('prefix\n'));self.assertTrue(after.endswith('\nsuffix'))
        self.assertIn('sample_len = 3;',after);self.assertIn('sample_data[3]',after);self.assertIn('0x3,0x4,0x5,',after)

    def test_ambiguous_tampered_or_nonliteral_generated_definitions_refuse(self):
        text='const uint64_t sample_len = 2;\nconst unsigned char sample_data[2] = {0x1,0x2,};'
        expected=hashlib.sha256(b'\x01\x02').hexdigest()
        for bad in (text+text,text.replace('sample_len = 2','sample_len = 3'),text.replace('0x2,','0x2,other,'),text.replace('0x2','0x3')):
            with self.assertRaises(ValueError):replace_array(bad,'sample',b'\x03',expected)


if __name__=='__main__':unittest.main()
