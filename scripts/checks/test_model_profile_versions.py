"""CPU-only immutable profile revision checks; no model, GPU or service."""

from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import model_profile_versions as versions


ORIGINAL = b'{\n  "model": "fixture",\n  "args": ["--one", "1"]\n}\n'
REPLACEMENT = b'{"model":"fixture","args":["--one","2"]}'


class ProfileVersionTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory(prefix="profile-versions-fixture-")
        self.root = Path(self.temporary.name) / "revisions"
        self.store = versions.ProfileVersions(self.root)

    def tearDown(self):
        self.temporary.cleanup()

    def test_original_bytes_are_retained_and_restore_is_exact(self):
        original = self.store.retain(ORIGINAL)
        seen = []
        replacement = self.store.save(original, REPLACEMENT, seen.append)
        self.assertEqual(seen, [REPLACEMENT])
        self.assertEqual(self.store.restore(original), ORIGINAL)
        self.assertEqual(self.store.restore(replacement), REPLACEMENT)
        self.assertEqual(
            sorted(path.name for path in self.root.iterdir()),
            sorted([original + ".profile", replacement + ".profile"]),
        )

    def test_bad_pin_refuses_before_anything_is_staged(self):
        original = self.store.retain(ORIGINAL)
        with self.assertRaises(versions.ProfilePinMismatch):
            self.store.save("0" * 64, REPLACEMENT, lambda data: None)
        self.assertEqual(self.store.restore(original), ORIGINAL)
        self.assertFalse(
            (self.root / (versions.revision(REPLACEMENT) + ".profile")).exists()
        )

    def test_failed_validation_creates_no_version(self):
        original = self.store.retain(ORIGINAL)

        def refuse(data):
            self.assertEqual(data, REPLACEMENT)
            raise ValueError("backend refused")

        with self.assertRaises(versions.ProfileValidationError) as raised:
            self.store.save(original, REPLACEMENT, refuse)
        self.assertIsInstance(raised.exception.__cause__, ValueError)
        self.assertEqual(self.store.restore(original), ORIGINAL)
        self.assertFalse(
            (self.root / (versions.revision(REPLACEMENT) + ".profile")).exists()
        )
        self.assertEqual(
            [path.name for path in self.root.iterdir()], [original + ".profile"]
        )

    def test_required_validator_cannot_default_to_accept(self):
        original = self.store.retain(ORIGINAL)
        for validate in (None, "accept"):
            with self.subTest(validate=validate), self.assertRaises(TypeError):
                self.store.save(original, REPLACEMENT, validate)

    def test_revision_names_are_validated_digests_only(self):
        for value in ("../escape", "A" * 64, "a" * 63, None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.read(value)

    def test_corrupt_revision_is_refused(self):
        original = self.store.retain(ORIGINAL)
        (self.root / (original + ".profile")).write_bytes(b"{}")
        with self.assertRaises(versions.ProfileCorruption):
            self.store.restore(original)

    def test_concurrent_identical_publication_is_not_replaced(self):
        real_link = versions.os.link
        published = {}

        def racing_link(source, destination):
            Path(destination).write_bytes(ORIGINAL)
            published["stat"] = Path(destination).stat()
            return real_link(source, destination)

        with patch.object(versions.os, "link", side_effect=racing_link):
            digest = self.store.retain(ORIGINAL)
        target = self.root / (digest + ".profile")
        after = target.stat()
        self.assertEqual(target.read_bytes(), ORIGINAL)
        self.assertEqual(
            (after.st_ino, after.st_ctime_ns),
            (published["stat"].st_ino, published["stat"].st_ctime_ns),
        )

    def test_concurrent_conflicting_publication_fails_closed(self):
        real_link = versions.os.link

        def racing_link(source, destination):
            Path(destination).write_bytes(b"{}")
            return real_link(source, destination)

        with patch.object(versions.os, "link", side_effect=racing_link):
            with self.assertRaises(versions.ProfileCorruption):
                self.store.retain(ORIGINAL)
        self.assertEqual(
            [path.name for path in self.root.iterdir() if path.name.endswith(".tmp")],
            [],
        )

    def test_unsupported_hard_link_fails_closed_without_replace(self):
        with patch.object(
            versions.os, "link", side_effect=OSError("hard links unsupported")
        ):
            with self.assertRaises(versions.ProfileVersionError):
                self.store.retain(ORIGINAL)
        self.assertEqual(list(self.root.iterdir()), [])

    def test_false_validator_result_refuses_without_a_version(self):
        original = self.store.retain(ORIGINAL)
        with self.assertRaises(versions.ProfileValidationError):
            self.store.save(original, REPLACEMENT, lambda data: False)
        self.assertFalse(
            (self.root / (versions.revision(REPLACEMENT) + ".profile")).exists()
        )
        self.assertEqual(self.store.restore(original), ORIGINAL)


if __name__ == "__main__":
    unittest.main()
