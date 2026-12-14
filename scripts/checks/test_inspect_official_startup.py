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
    models = base / "models"
    models.mkdir()
    model = models / "model.strata"
    ple = models / "ple.gguf"
    vision = models / "vision.strata"
    mtp = models / "mtp.strata"
    tokenizer = models / "tokenizer"
    tokenizer.mkdir()
    for path, data in (
        (model, b"model-bytes"),
        (ple, b"ple-bytes"),
        (vision, b"vision-bytes"),
        (mtp, b"mtp-bytes"),
        (tokenizer / "tokenizer.json", b"tokenizer-bytes"),
        (tokenizer / "vocab.json", b"vocab-bytes"),
    ):
        path.write_bytes(data)
    config.write_text(
        json.dumps(
            {
                "exe": inspector.CONFIG_EXE,
                "port": port,
                "model_name": "qwen4-test",
                "args": [
                    "--model",
                    str(model),
                    "--ple-gguf",
                    str(ple),
                    "--max-ctx",
                    "131072",
                    "--vision",
                    str(vision),
                ],
                "cwd": str(candidate),
                "tokenizer": str(tokenizer),
                "qwen4_mtp": str(mtp),
                "qwen4_mtp_mode": "auto",
                "effort": "high",
                "thinking": "on",
                "backend": "hip",
                "arch": "qwen4exp_q4_lite",
                "drafting": "off",
                "open_browser": False,
                "shape_title": "Qwen4 test",
                "state_epoch": 1,
                "log": str(base / "logs" / "engine.log"),
                "lib_dirs": [],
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
            self.assertIsNone(report["assets"][str(model)]["sha256"])
            self.assertFalse(report["extra_assets"]["tokenizer"]["hashed"])
            self.assertEqual(report["extra_assets"]["tokenizer"]["count"], 2)
            self.assertTrue(
                all(
                    row["sha256"] is None
                    for row in report["extra_assets"]["tokenizer"]["files"]
                )
            )
            self.assertFalse(report["log_metadata"]["content_read"])
            self.assertFalse(report["log_metadata"]["exists"])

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
                report["assets"][str(model)]["sha256"], inspector.sha256(model)
            )
            self.assertTrue(report["extra_assets"]["tokenizer"]["hashed"])
            by_name = {
                row["name"]: row for row in report["extra_assets"]["tokenizer"]["files"]
            }
            self.assertEqual(
                by_name["tokenizer.json"]["sha256"],
                inspector.sha256(base / "models" / "tokenizer" / "tokenizer.json"),
            )
            self.assertEqual(
                by_name["vocab.json"]["sha256"],
                inspector.sha256(base / "models" / "tokenizer" / "vocab.json"),
            )
            self.assertEqual(
                report["extra_assets"]["qwen4_mtp"]["sha256"],
                inspector.sha256(base / "models" / "mtp.strata"),
            )

    def test_component_root_fingerprints_top_files_and_rocm_dlls(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            build_root(base)
            component = base / "component"
            (component / "rocm" / "bin").mkdir(parents=True)
            (component / "nested").mkdir()
            (component / "strata.exe").write_bytes(b"exe-bytes")
            (component / "BUILD.json").write_bytes(b"{}")
            (component / "rocm" / "bin" / "hip.dll").write_bytes(b"dll-bytes")
            (component / "nested" / "data.txt").write_bytes(b"data")
            code, report = run(
                ["--root", str(base), "--component-root", str(component)]
            )
            self.assertEqual(code, 0, report)
            hashes = {
                row["path"]: row["sha256"]
                for row in report["engine_component"]["hashed"]
            }
            self.assertEqual(
                hashes["strata.exe"], inspector.sha256(component / "strata.exe")
            )
            self.assertEqual(
                hashes["rocm/bin/hip.dll"],
                inspector.sha256(component / "rocm" / "bin" / "hip.dll"),
            )
            self.assertIn("strata.exe", hashes)
            self.assertIn("BUILD.json", hashes)
            self.assertEqual(
                report["engine_component"]["directory_aggregates"]["nested"],
                {"files": 1, "total_size": 4},
            )
            code, report = run(
                ["--root", str(base), "--component-root", str(component / "missing")]
            )
            self.assertEqual(code, 2)
            self.assertEqual(report["status"], "refused")

    def test_refuses_tokenizer_directory_outside_roots(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp) / "root"
            base.mkdir()
            outside = Path(temp) / "outside-tokenizer"
            outside.mkdir()
            (outside / "tokenizer.json").write_bytes(b"x")
            _, _, config, _, _, _ = build_root(base)
            data = json.loads(config.read_text(encoding="utf-8"))
            data["tokenizer"] = str(outside)
            config.write_text(json.dumps(data), encoding="utf-8")
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2)
            self.assertIn("tokenizer directory", report["reason"])

    def test_refuses_declared_cwd_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            _, _, config, _, _, _ = build_root(base)
            data = json.loads(config.read_text(encoding="utf-8"))
            data["cwd"] = str(base)
            config.write_text(json.dumps(data), encoding="utf-8")
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2)
            self.assertIn("cwd", report["reason"])

    def test_refuses_non_digit_max_ctx(self):
        with tempfile.TemporaryDirectory() as temp:
            base = Path(temp)
            _, _, config, _, _, _ = build_root(base)
            data = json.loads(config.read_text(encoding="utf-8"))
            args = data["args"]
            args[args.index("--max-ctx") + 1] = "13_1072"
            config.write_text(json.dumps(data), encoding="utf-8")
            code, report = run(["--root", str(base)])
            self.assertEqual(code, 2)
            self.assertIn("max-ctx", report["reason"])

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
