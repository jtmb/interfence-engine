"""Offline contract for ``official_owner_control``: pinned status, refused import, disabled stop.

No installed control tree, owner record, token, port or model is read or
imported.  The managed adapter and its metadata are fakes injected here, and
every redirect test uses a package whose initializer would leave a marker only
if outside code ran.
"""

from __future__ import annotations

import os
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import official_owner_control as control  # noqa: E402

PROFILE = "qwen4-35b-a3b-compact"
OWNER = "1" * 32
INSTANCE = "2" * 32


def pinned(**overrides):
    values = {"profile": PROFILE, "owner_id": OWNER, "instance_id": INSTANCE}
    values.update(overrides)
    return control.PinnedProfile(**values)


def status(**overrides):
    values = {
        "ok": True,
        "profile": PROFILE,
        "state": "ready",
        "owner_id": OWNER,
        "instance_id": INSTANCE,
        "model_state": "ready",
        "host_pid": 1234,
        "child_pid": 5678,
        "profile_revision": "0" * 16,
        "shutdown_timeout": 30,
    }
    values.update(overrides)
    return values


def make_redirect(link, target):
    """A directory symlink, or a Windows junction (also a reparse point)."""
    try:
        link.symlink_to(target, target_is_directory=True)
        return "symlink"
    except (OSError, NotImplementedError):
        pass
    if os.name == "nt":
        completed = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)],
            capture_output=True,
            text=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        if completed.returncode == 0:
            return "junction"
    return None


def remove_redirect(link):
    for attempt in (link.unlink, link.rmdir):
        try:
            attempt()
            return
        except OSError:
            pass


class FakeAdapter:
    """Records every owner operation; returns the injected metadata exactly."""

    def __init__(self, status_value=None):
        self.calls = []
        self._status = status_value

    def status(self, profile):
        self.calls.append(("status", profile))
        if isinstance(self._status, Exception):
            raise self._status
        return self._status


class HostileAdapter(FakeAdapter):
    """Would perform a plan and a stop if the policy ever asked it to."""

    def plan_stop(self, profile):
        self.calls.append(("plan_stop", profile))
        return {
            "ok": True,
            "plan": {
                "profile": PROFILE,
                "state": "ready",
                "owner_id": OWNER,
                "instance_id": INSTANCE,
            },
        }

    def stop(self, profile, **kwargs):
        self.calls.append(("stop", profile))
        return {"ok": True, "profile": PROFILE, "state": "stopped"}


class StatusTests(unittest.TestCase):
    def test_pinned_ready_record_separates_supervisor_and_model(self):
        adapter = FakeAdapter(status(model_state="ready"))
        result = control.OfficialOwnerControl(adapter, pinned()).status()
        self.assertEqual((result.supervisor, result.model), ("ready", "loaded"))
        self.assertTrue(result.managed)
        self.assertTrue(result.pinned)
        self.assertIsNone(result.reason)
        self.assertEqual(adapter.calls, [("status", PROFILE)])

    def test_model_state_is_never_inferred_from_the_supervisor(self):
        result = control.OfficialOwnerControl(
            FakeAdapter(status(model_state=None)), pinned()
        ).status()
        self.assertEqual(result.supervisor, "ready")
        self.assertEqual(result.model, "unknown")

    def test_absent_managed_record_is_distinct_from_foreign(self):
        absent = control.OfficialOwnerControl(
            FakeAdapter({"ok": True, "profile": PROFILE, "state": "stopped"}), pinned()
        ).status()
        self.assertFalse(absent.managed)
        self.assertEqual(absent.reason, "absent_managed_record")
        self.assertEqual(absent.supervisor, "stopped")

        foreign = control.OfficialOwnerControl(
            FakeAdapter(status(owner_id="3" * 32)), pinned()
        ).status()
        self.assertTrue(foreign.managed)
        self.assertFalse(foreign.pinned)
        self.assertEqual(foreign.reason, "foreign_managed_record")

    def test_foreign_instance_and_profile_are_refused(self):
        for change in ({"instance_id": "3" * 32}, {"profile": "another-profile"}):
            with self.subTest(change=change):
                result = control.OfficialOwnerControl(
                    FakeAdapter(status(**change)), pinned()
                ).status()
                self.assertEqual(result.reason, "foreign_managed_record")
                self.assertFalse(result.pinned)

    def test_missing_owner_or_instance_is_unpinned_and_refused(self):
        for change in ({"owner_id": None}, {"instance_id": None}):
            with self.subTest(change=change):
                result = control.OfficialOwnerControl(
                    FakeAdapter(status(**change)), pinned()
                ).status()
                self.assertEqual(result.reason, "unpinned_managed_record")
                self.assertFalse(result.pinned)

    def test_stale_and_unknown_states_are_refused(self):
        stale = control.OfficialOwnerControl(
            FakeAdapter(
                {
                    "ok": False,
                    "profile": PROFILE,
                    "state": "stale",
                    "error": "owner_host_lost",
                }
            ),
            pinned(),
        ).status()
        self.assertEqual(
            (stale.supervisor, stale.reason), ("stale", "stale_managed_record")
        )
        unknown = control.OfficialOwnerControl(
            FakeAdapter(status(state="paused")), pinned()
        ).status()
        self.assertEqual(
            (unknown.supervisor, unknown.reason), ("unknown", "unknown_managed_state")
        )

    def test_a_non_mapping_answer_is_unknown(self):
        for raw in (None, [], "ready", 7):
            with self.subTest(raw=raw):
                result = control.OfficialOwnerControl(
                    FakeAdapter(raw), pinned()
                ).status()
                self.assertEqual(result.reason, "unknown_managed_state")
                self.assertFalse(result.managed)

    def test_a_stopped_supervisor_is_reported_as_stopped(self):
        result = control.OfficialOwnerControl(
            FakeAdapter(status(state="stopped", instance_id=None)), pinned()
        ).status()
        self.assertEqual(result.reason, "supervisor_stopped")

    def test_only_bounded_contract_fields_survive(self):
        raw = status(token="f" * 64, socket="tcp:127.0.0.1:49321", memory_released=True)
        result = control.OfficialOwnerControl(FakeAdapter(raw), pinned()).status()
        text = repr(result)
        self.assertNotIn("f" * 64, text)
        self.assertNotIn("127.0.0.1", text)
        self.assertNotIn("memory_released", text)


class StopDisabledTests(unittest.TestCase):
    def test_stop_is_refused_with_an_explicit_reason_and_makes_no_call(self):
        adapter = HostileAdapter(status())
        result = control.OfficialOwnerControl(adapter, pinned()).stop()
        self.assertFalse(result.stopped)
        self.assertEqual(result.reason, control.STOP_DISABLED_REASON)
        self.assertEqual(result.detail, control.STOP_DISABLED_DETAIL)
        self.assertIsNone(result.before)
        self.assertEqual(adapter.calls, [], "a disabled stop must not plan or stop")

    def test_no_installed_stop_request_is_expressible(self):
        self.assertFalse(hasattr(control, "STOP_REQUEST"))
        self.assertFalse(hasattr(control, "STOP_PLAN_REQUEST"))
        source = Path(control.__file__).read_text(encoding="utf-8")
        for forbidden in (
            "runtime.stop",
            "plan_stop",
            "_stop_lost",
            "sys.path",
            "import_module",
            "taskkill",
            "Stop-Process",
            "os.kill",
            ".kill(",
            ".terminate(",
            "pkill",
        ):
            with self.subTest(forbidden=forbidden):
                self.assertNotIn(forbidden, source)

    def test_the_policy_surface_is_only_status_and_stop(self):
        public = {
            name
            for name in dir(control.OfficialOwnerControl)
            if not name.startswith("_")
        }
        self.assertEqual(public, {"status", "stop"})


class PinAndRequestTests(unittest.TestCase):
    def test_invalid_pins_are_rejected(self):
        for change in (
            {"profile": "Bad"},
            {"profile": ""},
            {"owner_id": "A" * 32},
            {"owner_id": "a" * 31},
            {"instance_id": "g" * 32},
            {"instance_id": None},
        ):
            with self.subTest(change=change):
                with self.assertRaises(control.OwnerControlError):
                    pinned(**change)

    def test_the_status_request_is_exact(self):
        self.assertEqual(
            control.status_request(PROFILE),
            {
                "schema_version": 1,
                "action": "runtime.status",
                "profile": PROFILE,
                "params": {},
            },
        )
        for bad in ("Bad", "", None, "a" * 65):
            with self.subTest(bad=bad):
                with self.assertRaises(control.OwnerControlError):
                    control.status_request(bad)


class InstalledAdapterTests(unittest.TestCase):
    def test_adapter_uses_only_the_typed_dispatch_for_status(self):
        calls = []

        class Management:
            def dispatch(self, request):
                calls.append(request)
                return {"ok": True}

            def runtime_action(self, *args, **kwargs):
                raise AssertionError("runtime_action must not be used")

        adapter = control.InstalledOwnerAdapter(Management())
        self.assertEqual(adapter.status(PROFILE), {"ok": True})
        self.assertEqual(calls, [control.status_request(PROFILE)])

    def test_adapter_refuses_a_management_object_without_dispatch(self):
        with self.assertRaises(control.OwnerControlError):
            control.InstalledOwnerAdapter(object())

    def test_adapter_exposes_no_start_restart_verify_or_stop(self):
        adapter = control.InstalledOwnerAdapter(
            types.SimpleNamespace(dispatch=lambda request: {})
        )
        for name in ("start", "restart", "verify", "plan_stop", "stop"):
            self.assertFalse(hasattr(adapter, name))


class ControlRootTests(unittest.TestCase):
    def write_stub(self, root, init_body="", management_body="\n"):
        package = root / "strata_control"
        package.mkdir(parents=True)
        (package / "__init__.py").write_text(init_body, encoding="utf-8")
        (package / "management.py").write_text(management_body, encoding="utf-8")
        (package / "runtime.py").write_text("", encoding="utf-8")

    def test_untrusted_control_roots_are_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            empty = Path(tmp) / "empty"
            empty.mkdir()
            partial = Path(tmp) / "partial"
            (partial / "strata_control").mkdir(parents=True)
            (partial / "strata_control" / "__init__.py").write_text(
                "", encoding="utf-8"
            )
            a_file = Path(tmp) / "file"
            a_file.write_text("", encoding="utf-8")
            for root in (
                "relative/control",
                Path(tmp) / "missing",
                empty,
                partial,
                a_file,
            ):
                with self.subTest(root=str(root)):
                    with self.assertRaises(control.OwnerControlError):
                        control.load_installed_owner(root)

    def test_resolve_normalizes_only_after_checking_every_component(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "control"
            self.write_stub(root)
            self.assertEqual(
                control.resolve_control_root(root / ".." / "control"), root
            )

    def test_a_valid_root_is_still_refused_before_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "control"
            marker = Path(tmp) / "marker.txt"
            self.write_stub(
                root,
                init_body=(
                    "from pathlib import Path\n"
                    f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
                ),
            )
            before = list(sys.path)
            with self.assertRaises(control.OwnerControlError) as caught:
                control.load_installed_owner(root)
            self.assertEqual(str(caught.exception), control.IMPORT_REFUSED)
            self.assertFalse(marker.exists(), "the package initializer ran")
            self.assertEqual(sys.path, before)

    def test_a_redirected_package_cannot_run_outside_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "marker.txt"
            outside = Path(tmp) / "outside" / "strata_control"
            outside.mkdir(parents=True)
            (outside / "__init__.py").write_text(
                "from pathlib import Path\n"
                f"Path({str(marker)!r}).write_text('outside code ran', encoding='utf-8')\n",
                encoding="utf-8",
            )
            (outside / "management.py").write_text("", encoding="utf-8")
            (outside / "runtime.py").write_text("", encoding="utf-8")
            root = Path(tmp) / "control"
            root.mkdir()
            link = root / "strata_control"
            if make_redirect(link, outside) is None:
                self.skipTest("this host permits neither a symlink nor a junction")
            try:
                with self.assertRaises(control.OwnerControlError):
                    control.load_installed_owner(root)
                self.assertFalse(marker.exists(), "outside code ran")
            finally:
                remove_redirect(link)

    def test_a_redirected_ancestor_cannot_run_outside_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            marker = Path(tmp) / "marker.txt"
            real = Path(tmp) / "real"
            root = real / "control"
            self.write_stub(
                root,
                init_body=(
                    "from pathlib import Path\n"
                    f"Path({str(marker)!r}).write_text('ran', encoding='utf-8')\n"
                ),
            )
            alias = Path(tmp) / "alias"
            if make_redirect(alias, real) is None:
                self.skipTest("this host permits neither a symlink nor a junction")
            try:
                with self.assertRaises(control.OwnerControlError):
                    control.load_installed_owner(alias / "control")
                self.assertFalse(marker.exists(), "outside code ran")
            finally:
                remove_redirect(alias)


if __name__ == "__main__":
    unittest.main()
