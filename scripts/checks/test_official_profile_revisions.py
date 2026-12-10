"""CPU-only official effort candidate checks; no model, GPU, service or write."""

import hashlib
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "runtime"))
import model_profile_versions as versions
import official_profile_revisions as official


ORIGINAL = (
    b"{\n"
    b'  "model_name": "fixture",\n'
    b'  "effort": "high",\n'
    b'  "thinking": "on",\n'
    b'  "ui_thinking_written": "on",\n'
    b'  "args": ["--model", "fixture"]\n'
    b"}\n"
)
SOURCE = hashlib.sha256(ORIGINAL).hexdigest()


def capability(enabled=official.EFFORT_VALUES, source=SOURCE):
    return official.EffortCapability(source_sha256=source, enabled=enabled)


def profile(document):
    import json

    return json.dumps(document, indent=2).encode() + b"\n"


def pinned(document):
    data = profile(document)
    return data, hashlib.sha256(data).hexdigest()


class EffortCandidateTests(unittest.TestCase):
    def test_accepts_one_value_and_preserves_every_other_byte(self):
        candidate = official.build_effort_candidate(ORIGINAL, capability(), "low")
        expected = ORIGINAL.replace(b'"effort": "high"', b'"effort": "low"')
        self.assertEqual(candidate.data, expected)
        self.assertEqual(candidate.source_sha256, SOURCE)
        self.assertEqual(candidate.effort, "low")
        self.assertEqual(candidate.sha256, hashlib.sha256(expected).hexdigest())
        self.assertTrue(candidate.validate(candidate.data))
        self.assertFalse(candidate.validate(ORIGINAL))

    def test_nested_effort_is_not_touched(self):
        original = b'{"effort": "high", "nested": {"effort": "low", "list": [1, 2]}}'
        digest = hashlib.sha256(original).hexdigest()
        candidate = official.build_effort_candidate(
            original, capability(source=digest), "xhigh"
        )
        self.assertEqual(
            candidate.data,
            b'{"effort": "xhigh", "nested": {"effort": "low", "list": [1, 2]}}',
        )

    def test_unicode_and_escapes_round_trip_outside_the_edit(self):
        original = (
            '{\n  "note": "caf\u00e9 \\u2014 raw",\n  "effort": "high",\n'
            '  "nested": {"x": [1, 2.5, true, null]}\n}\n'
        ).encode()
        digest = hashlib.sha256(original).hexdigest()
        candidate = official.build_effort_candidate(
            original, capability(source=digest), "off"
        )
        self.assertEqual(
            candidate.data,
            original.replace(b'"effort": "high"', b'"effort": "off"'),
        )

    def test_noop_edit_returns_the_same_reviewed_digest(self):
        candidate = official.build_effort_candidate(ORIGINAL, capability(), "high")
        self.assertEqual(candidate.data, ORIGINAL)
        self.assertEqual(candidate.sha256, SOURCE)

    def test_original_bytes_are_recoverable_through_profile_versions(self):
        candidate = official.build_effort_candidate(ORIGINAL, capability(), "low")
        with tempfile.TemporaryDirectory(prefix="official-effort-fixture-") as tmp:
            store = versions.ProfileVersions(Path(tmp) / "revisions")
            current = store.retain(ORIGINAL)
            self.assertEqual(current, SOURCE)
            published = store.save(current, candidate.data, candidate.validate)
            self.assertEqual(published, candidate.sha256)
            self.assertEqual(store.restore(current), ORIGINAL)
            self.assertEqual(store.restore(published), candidate.data)

    def test_validate_refuses_anything_but_the_reviewed_bytes(self):
        candidate = official.build_effort_candidate(ORIGINAL, capability(), "low")
        tampered = candidate.data.replace(b'"fixture"', b'"other"')
        for value in (ORIGINAL, tampered, b"{}", "low", None, 1):
            with self.subTest(value=value):
                self.assertFalse(candidate.validate(value))
        self.assertTrue(candidate.validate(bytearray(candidate.data)))

    def test_wrong_full_sha_is_refused_even_for_equal_json(self):
        other = b'{"effort":"high"}'
        spaced = b'{"effort": "high"}'
        digest = hashlib.sha256(other).hexdigest()
        with self.assertRaises(official.ProfileIdentityMismatch):
            official.build_effort_candidate(spaced, capability(source=digest), "low")
        official.build_effort_candidate(other, capability(source=digest), "low")

    def test_malformed_source_digest_is_refused_at_capability(self):
        for value in ("0" * 63, "A" * 64, "0" * 65, None, 1):
            with self.subTest(value=value), self.assertRaises(ValueError):
                official.EffortCapability(source_sha256=value)

    def test_unknown_or_disabled_effort_is_refused(self):
        for value in ("medium", "x-high", "HIGH", "true", "none", "", None, 1, ["low"]):
            with (
                self.subTest(value=value),
                self.assertRaises(official.EffortValueRefused),
            ):
                official.build_effort_candidate(ORIGINAL, capability(), value)
        narrow = capability(enabled=("off", "low"))
        with self.assertRaises(official.EffortValueRefused):
            official.build_effort_candidate(ORIGINAL, narrow, "high")
        official.build_effort_candidate(ORIGINAL, narrow, "low")

    def test_invalid_capability_is_refused(self):
        for enabled in ((), ("high", "high"), ("medium",), ["high"], "high", None):
            with self.subTest(enabled=enabled), self.assertRaises(ValueError):
                capability(enabled=enabled)
        with self.assertRaises(ValueError):
            official.EffortCapability(source_sha256=SOURCE, version=2)
        with self.assertRaises(TypeError):
            official.build_effort_candidate(ORIGINAL, None, "low")

    def test_reasoning_effort_override_is_refused(self):
        for value in ("low", "high", False, 0, ["low"]):
            data, digest = pinned({"effort": "high", "reasoning_effort": value})
            with (
                self.subTest(value=value),
                self.assertRaises(official.EffortOverrideConflict),
            ):
                official.build_effort_candidate(data, capability(source=digest), "low")
        for value in (None, ""):
            data, digest = pinned({"effort": "high", "reasoning_effort": value})
            with self.subTest(value=value):
                official.build_effort_candidate(data, capability(source=digest), "low")

    def test_persons_thinking_off_override_is_refused(self):
        data, digest = pinned(
            {"effort": "high", "thinking": "off", "ui_thinking_written": "on"}
        )
        with self.assertRaises(official.EffortOverrideConflict):
            official.build_effort_candidate(data, capability(source=digest), "low")
        for written in (None, "off"):
            document = {"effort": "high", "thinking": "off"}
            if written is not None:
                document["ui_thinking_written"] = written
            data, digest = pinned(document)
            with self.subTest(written=written):
                official.build_effort_candidate(data, capability(source=digest), "low")

    def test_recognized_thinking_states_are_accepted(self):
        for document in (
            {"effort": "high", "thinking": "on", "ui_thinking_written": "on"},
            {"effort": "high", "ui_thinking_written": "on"},
            {"effort": "high", "thinking": "off", "ui_thinking_written": "off"},
        ):
            data, digest = pinned(document)
            with self.subTest(document=document):
                official.build_effort_candidate(data, capability(source=digest), "low")

    def test_unrecognized_thinking_words_are_refused(self):
        for document in (
            {"effort": "high", "thinking": "true"},
            {"effort": "high", "thinking": None},
            {"effort": "high", "thinking": "off", "ui_thinking_written": None},
            {"effort": "high", "ui_thinking_written": "yes"},
        ):
            data, digest = pinned(document)
            with (
                self.subTest(document=document),
                self.assertRaises(official.EffortOverrideConflict),
            ):
                official.build_effort_candidate(data, capability(source=digest), "low")

    def test_effort_flags_in_args_are_refused(self):
        for args in (
            ["--effort", "high"],
            ["--thinking=off"],
            ["--reasoning-effort", "low"],
            ["--no-thinking"],
        ):
            data, digest = pinned({"effort": "high", "args": args})
            with (
                self.subTest(args=args),
                self.assertRaises(official.EffortOverrideConflict),
            ):
                official.build_effort_candidate(data, capability(source=digest), "low")
        data, digest = pinned(
            {"effort": "high", "args": ["--model", "thinking-model.gguf"]}
        )
        official.build_effort_candidate(data, capability(source=digest), "low")

    def test_unrecognized_args_shape_is_refused(self):
        for args in ("--effort high", {"effort": "high"}, ["--model", 1]):
            data, digest = pinned({"effort": "high", "args": args})
            with (
                self.subTest(args=args),
                self.assertRaises(official.UnsupportedOfficialProfile),
            ):
                official.build_effort_candidate(data, capability(source=digest), "low")

    def test_effort_field_must_be_present_and_typed(self):
        for document in (
            {"thinking": "on"},
            {"effort": 3},
            {"effort": None},
            {"effort": ["high"]},
        ):
            data, digest = pinned(document)
            with (
                self.subTest(document=document),
                self.assertRaises(official.UnsupportedOfficialProfile),
            ):
                official.build_effort_candidate(data, capability(source=digest), "low")

    def test_unrecognized_current_effort_is_refused(self):
        data, digest = pinned({"effort": "medium"})
        with self.assertRaises(official.UnsupportedOfficialProfile):
            official.build_effort_candidate(data, capability(source=digest), "low")

    def test_strict_json_refusals(self):
        for raw in (
            b"[]",
            b'"high"',
            b"{",
            b'{"effort": "high", "effort": "low"}',
            b'{"effort": "high", "n": NaN}',
            b'{"effort": "high", "n": Infinity}',
            b"\xff\xfe",
            b'\xef\xbb\xbf{"effort": "high"}',
        ):
            digest = hashlib.sha256(raw).hexdigest()
            with (
                self.subTest(raw=raw),
                self.assertRaises(official.UnsupportedOfficialProfile),
            ):
                official.build_effort_candidate(raw, capability(source=digest), "low")

    def test_exponent_overflow_is_refused_at_any_depth(self):
        for raw in (
            b'{"effort": "high", "n": 1e400}',
            b'{"effort": "high", "n": -1e400}',
            b'{"effort": "high", "nested": {"x": [1e400]}}',
            b'{"effort": "high", "nested": [{"x": -1e400}]}',
        ):
            digest = hashlib.sha256(raw).hexdigest()
            with (
                self.subTest(raw=raw),
                self.assertRaises(official.UnsupportedOfficialProfile),
            ):
                official.build_effort_candidate(raw, capability(source=digest), "low")

    def test_finite_exponents_are_accepted_and_kept_verbatim(self):
        raw = b'{"effort": "high", "n": 1e3, "nested": {"x": [-2.5e-3]}}'
        digest = hashlib.sha256(raw).hexdigest()
        candidate = official.build_effort_candidate(
            raw, capability(source=digest), "low"
        )
        self.assertEqual(
            candidate.data,
            b'{"effort": "low", "n": 1e3, "nested": {"x": [-2.5e-3]}}',
        )

    def test_duplicate_nested_key_is_refused(self):
        raw = b'{"effort": "high", "nested": {"x": 1, "x": 2}}'
        digest = hashlib.sha256(raw).hexdigest()
        with self.assertRaises(official.UnsupportedOfficialProfile):
            official.build_effort_candidate(raw, capability(source=digest), "low")

    def test_oversized_profile_is_refused_before_parsing(self):
        raw = b" " * (official.MAX_PROFILE_BYTES + 1)
        digest = hashlib.sha256(raw).hexdigest()
        with self.assertRaises(official.UnsupportedOfficialProfile):
            official.build_effort_candidate(raw, capability(source=digest), "low")


if __name__ == "__main__":
    unittest.main()
