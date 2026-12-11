"""The pelican harness must preserve failures without qualifying their output."""

import contextlib
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmarks"))
import pelican_decode as benchmark


SVG = '<svg xmlns="http://www.w3.org/2000/svg"><circle r="12"/></svg>'


class CompletionTests(unittest.TestCase):
    def test_only_clean_natural_full_svg_qualifies(self):
        cases = (
            ("full-stop", benchmark.FULL_TOKEN_LIMIT, "stop", SVG, True, True),
            ("full-invalid", benchmark.FULL_TOKEN_LIMIT, "stop", "<svg>", True, False),
            ("full-length", benchmark.FULL_TOKEN_LIMIT, "length", SVG, True, False),
            ("full-disconnect", benchmark.FULL_TOKEN_LIMIT, "stop", SVG, False, False),
            ("short-probe", benchmark.SHORT_TOKEN_LIMIT, "length", "", True, False),
        )
        for label, limit, finish, content, terminal, complete in cases:
            with self.subTest(label=label), tempfile.TemporaryDirectory() as directory:
                run_dir = Path(directory)
                event = {
                    "id": label, "timings": {"predicted_n": 1},
                    "choices": [{"delta": {"content": content}, "finish_reason": finish}],
                }
                response = b"data: " + json.dumps(event).encode() + b"\n\n"
                if terminal:
                    response += b"data: [DONE]\n\n"
                with patch.object(benchmark, "controller", return_value=io.BytesIO(response)):
                    with contextlib.redirect_stdout(io.StringIO()):
                        body = {"stream": True, "max_tokens": limit}
                        if complete or limit == benchmark.SHORT_TOKEN_LIMIT:
                            benchmark.measure("unused", body, run_dir, label)
                        else:
                            with self.assertRaises(RuntimeError):
                                benchmark.measure("unused", body, run_dir, label)
                result = json.loads((run_dir / f"{label}.json").read_bytes())
                self.assertIs(result["completed_svg"], complete)
                self.assertEqual(result["content"], content)


if __name__ == "__main__":
    unittest.main()
