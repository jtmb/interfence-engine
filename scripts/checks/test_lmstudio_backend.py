"""CPU-only ownership and native load-settings preservation checks."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'runtime'))
from lmstudio_backend import LMStudioBackend


class StudioTests(unittest.TestCase):
    def test_externally_loaded_model_blocks_load_without_unloading_it(self):
        backend = LMStudioBackend({'model_key': 'desired'})
        calls = []
        def api(method, path, body=None):
            calls.append((method, path))
            return {'models': [{'key': 'external', 'type': 'llm', 'loaded_instances': [{'id': 'user-owned'}]}]}
        backend.api = api
        with self.assertRaisesRegex(RuntimeError, 'externally loaded'): backend.load()
        self.assertTrue(all(method == 'GET' for method, _ in calls))

    def test_own_model_keeps_native_settings_and_unknown_activity_blocks_unload(self):
        backend = LMStudioBackend({'model_key': 'desired', 'tokenizer_sdk': 'fixture-sdk'})
        loaded, calls = [], []
        def api(method, path, body=None):
            calls.append((method, path, body))
            if path.endswith('/load'):
                loaded.append({'key': 'desired', 'type': 'llm', 'loaded_instances': [{'id': 'managed'}]})
                return {'instance_id': 'managed'}
            if path.endswith('/unload'): loaded.clear(); return {}
            return {'models': loaded}
        backend.api = api
        with patch('lmstudio_meter.LMStudioMeter') as Meter:
            backend.load()
            self.assertIn(('POST', '/api/v1/models/load', {'model': 'desired', 'echo_load_config': True}), calls)
            Meter.return_value.query.return_value = {}
            with self.assertRaisesRegex(RuntimeError, 'unknown'): backend.unload()
            Meter.return_value.query.return_value = {'status': 'generating', 'queued': 1}
            with self.assertRaisesRegex(RuntimeError, 'busy'): backend.unload()
            Meter.return_value.query.return_value = {'status': 'idle', 'queued': 0}
            backend.unload()
            self.assertIn(('POST', '/api/v1/models/unload', {'instance_id': 'managed'}), calls)
            Meter.return_value.close.assert_called_once()
            self.assertIsNone(backend.instance)


if __name__ == '__main__': unittest.main()
