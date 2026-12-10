"""Suite-enforced pins for the native host-RAM pacing fixture (no MSVC build)."""

import os
from pathlib import Path
import sys
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parent))
import verify_physical_ram_pacing as fixture


class PhysicalRamPacingPins(unittest.TestCase):
    def test_source_pins_and_preallocation_order(self):
        gate = fixture.extract_gate()
        self.assertIn(
            "ram_policy.check(charge_bytes, memory.ullAvailPhys, elapsed)", gate
        )
        self.assertIn(
            "Host RAM allocation admission wait expired before native allocation", gate
        )
        self.assertEqual(fixture.assert_header_pin(), fixture.HEADER_SHA256)
        gate_line, allocation_lines = fixture.assert_preallocation_order()
        self.assertLess(gate_line, min(allocation_lines))
        with self.subTest("compiled probe"):
            probe = os.environ.get("INTERFENCE_PACING_PROBE")
            if not probe:
                self.skipTest(
                    "compiled probe not retained; run verify_physical_ram_pacing.py"
                )
            self.assertTrue(Path(probe).is_file(), probe)


if __name__ == "__main__":
    unittest.main()
