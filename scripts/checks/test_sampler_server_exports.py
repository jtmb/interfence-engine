"""Pure export-map completeness guards; no compiler/model/runtime execution."""
import os
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'runtime'))
from build_sampler_backup_boundary import SERVER_ENTRIES,finish,verify_server_export_map


class ServerExportTests(unittest.TestCase):
    def test_interrupted_maps_and_missing_entry_refuse_without_symbol_omission(self):
        with tempfile.TemporaryDirectory(dir=os.environ.get('STRATA_TEST_TMP')) as directory:
            path=Path(directory)/'exports.def';complete='EXPORTS\n'+''.join('\t'+entry+'\n' for entry in SERVER_ENTRIES)
            path.write_text(complete);self.assertEqual(verify_server_export_map(path),complete)
            for text in (complete[:-1],complete.replace('\t'+SERVER_ENTRIES[0]+'\n',''),'EXPORTS\n\tpartial_symbol'):
                path.write_text(text)
                with self.assertRaises(RuntimeError):verify_server_export_map(path)
        with self.assertRaisesRegex(RuntimeError,'retired'):finish(None,None,repair_link=True)


if __name__=='__main__':unittest.main()
