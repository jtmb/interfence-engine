"""The allocation guard routes every reviewed NVIDIA declaration, not a fixed list of names."""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'runtime'))
import nvidia_models  # noqa: E402
import qwen36_allocation_guard as guard  # noqa: E402


class NvidiaKindRoutingTests(unittest.TestCase):
    def test_every_guarded_kind_reaches_the_nvidia_contract_verifier(self):
        for kind in nvidia_models.GUARDED_KINDS.values():
            plan = {'artifact_kind': kind, 'model': {'path': 'not-a-reviewed-file.gguf', 'bytes': 1}}
            with self.assertRaisesRegex(nvidia_models.ContractError, 'unreviewed model file'):
                guard.verify_artifact(plan)

    def test_preflight_pins_the_executable_for_every_guarded_kind(self):
        for kind in nvidia_models.GUARDED_KINDS.values():
            plan = {'artifact_kind': kind, 'runtime_package': 'not-reviewed', 'exe_sha256': 'a' * 64,
                    'exe': 'missing.exe'}
            with patch.object(guard, 'preflight_host'):
                with self.assertRaisesRegex(guard.GuardError, 'reviewed CUDA package'):
                    guard.preflight(plan)

    def test_a_new_declaration_is_routed_without_a_guard_change(self):
        with patch.dict(nvidia_models.GUARDED_KINDS, {'MOD-98': 'fixture-kind-v1'}):
            with patch.object(guard, 'preflight_host'):
                with self.assertRaisesRegex(guard.GuardError, 'reviewed CUDA package'):
                    guard.preflight({'artifact_kind': 'fixture-kind-v1', 'runtime_package': 'x',
                                     'exe_sha256': 'a' * 64, 'exe': 'missing.exe'})


if __name__ == '__main__':
    unittest.main()
