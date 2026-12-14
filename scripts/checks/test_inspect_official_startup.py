"""Synthetic tests for the read-only official startup inspector.

Every fixture is an ordinary temporary directory. Nothing installed, launched
or imported from a real Strata runtime is touched.
"""

import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import inspect_official_startup as inspector


def build_root(
    base: Path,
    *,
    port: int = 8083,
    metachar=False,
    cd_targets=None,
    python_candidate="candidate-0.1.75.2",
):
    candidate = base / "candidate-0.1.75.2" / "control"
    (candidate / "serve").mkdir(parents=True)
    python_dir = base / python_candidate / "control" / "python"
    python_dir.mkdir(parents=True, exist_ok=True)
    python = python_dir / "python.exe"
    serve = candidate / "serve" / "server.py"
    python.write_bytes(b"MZ-test-python")
    serve.write_text("print('placeholder')\n", encoding="utf-8")
    config = candidate / "strata-qwen4-test.json"
    model = base / "models" / "model.strata"
    model.parent.mkdir()
    model.write_bytes(b"model-bytes")
    config.write_text(
        json.dumps(
            {
                "exe": inspector.CONFIG_EXE,
                "port": port,
                "model_name": "qwen4-test",
                "args": ["--model", str(model), "--max-ctx", "131072"],
                "kv": "int8",
                "secret_token": "SHOULD_NOT_LEAK",
            }
        ),
        encoding="utf-8",
    )
    lines = ["@echo off", "title Qwen4 test", f'cd /d "{candidate}"']
    for target in cd_targets or []:
        lines.append(f'cd /d "{target}"')
    launch = f'"{python}" "{serve}" --engine strata --config "{config}" --port 8083'
    if metachar:
        launch += " & whoami"
    lines += [launch, "if errorlevel 1 pause", "rem inert comment"]
    bat = candidate / "run-qwen4-test.bat"
    bat.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return candidate, bat, config, model, python, serve


def run(args):
    stream = io.StringIO()
    with contextlib.redirect_stdout(stream):
        code = inspector.main(args)
    text = stream.getvalue()
    return code, json.loads(text)


class InspectorTests(unittest.TestCase):
    def test_inspects_plain_fixture_and_hashes_inputs(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            candidate, bat, config, model, python, serve = build_root(base)
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 0, report)
            self.assertEqual(report["status"], "inspected")
            self.assertEqual(report["candidate"], "candidate-0.1.75.2")
            self.assertEqual(
                report["effective_working_directory"], str(candidate.resolve())
            )
            self.assertEqual(
                report["items"]["launcher"]["sha256"],
                inspector.sha256(bat),
            )
            self.assertEqual(
                report["items"]["configuration"]["sha256"],
                inspector.sha256(config),
            )
            self.assertEqual(
                report["items"]["python"]["sha256"], inspector.sha256(python)
            )
            self.assertEqual(
                report["items"]["serve"]["sha256"], inspector.sha256(serve)
            )
            self.assertEqual(report["configuration"]["model_name"], "qwen4-test")
            self.assertEqual(report["configuration"]["max_ctx"], 131072)
            self.assertIn("kv", report["configuration"]["other_key_names"])
            self.assertNotIn("SHOULD_NOT_LEAK", json.dumps(report))
            self.assertIsNone(report["models"][str(model)]["sha256"])

    def test_hashes_model_only_with_declared_models_root(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            _, _, _, model, _, _ = build_root(base)
            code, report = run(["--root", str(base), "--hash-models"])
            self.assertEqual(code, 2)
            self.assertEqual(report["status"], "refused")
            code, report = run(
                [
                    "--root",
                    str(base),
                    "--models-root",
                    str(base / "models"),
                    "--hash-models",
                ]
            )
            self.assertEqual(code, 0, report)
            self.assertEqual(
                report["models"][str(model)]["sha256"], inspector.sha256(model)
            )

    def test_refuses_wrong_port_and_metacharacters(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            build_root(base, port=8084)
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2)
            self.assertIn("port", report["reason"])
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            build_root(base, metachar=True)
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2)
            self.assertIn("metachar", report["reason"])

    def test_refuses_redirect_outside_owned_root(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            outside = Path(temp).parent
            build_root(base, cd_targets=[str(outside)])
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2)
            self.assertIn("cd /d target", report["reason"])

    def test_refuses_outside_redirect_even_when_a_later_redirect_is_inside(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            inside = base / "candidate-0.1.75.2" / "control"
            build_root(base, cd_targets=[str(Path(temp).parent), str(inside)])
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2, report)
            self.assertIn("cd /d target", report["reason"])

    def test_accepts_cross_candidate_interpreter_shape(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            build_root(base, python_candidate="candidate-0.1.52")
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 0, report)
            self.assertIn("candidate-0.1.75.2", report["launcher"])
            self.assertIn("candidate-0.1.52", report["items"]["python"]["path"])

    def test_refuses_relative_root(self):
        code, report = run(["--root", "relative-path"])
        self.assertEqual(code, 2)
        self.assertEqual(report["status"], "refused")

    def test_malformed_configuration_is_unresolved(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            _, _, config, _, _, _ = build_root(base)
            config.write_text("{not json", encoding="utf-8")
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 1)
            self.assertEqual(report["status"], "unresolved")

    def test_refuses_missing_python(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            _, _, _, _, python, _ = build_root(base)
            python.unlink()
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2)
            self.assertEqual(report["status"], "refused")


if __name__ == "__main__":
    unittest.main()
