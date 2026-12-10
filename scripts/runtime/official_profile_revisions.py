"""One declared effort edit for an exact installed official-engine profile.

This is the pure validation layer for the official Qwen4 run config: it
builds candidate bytes and a reviewed digest. It never writes an installed
config, starts or stops the engine, or calls the managed-profile bridge.

Capability
----------
The caller declares :class:`EffortCapability` explicitly for one exact
profile digest and an enabled subset of the official effort levels. Nothing
is inferred from a model name, family or path, and there is no default
accept: this module is the only place that knows which field one capability
may edit, and that field is always ``effort``.

Evidence (installed official source, candidate 0.1.75.2)
--------------------------------------------------------
- ``serve/qwen4_kind.py:475-522``: ``_config_level`` reads ``effort`` and
  ``thinking``; a person's ``thinking: off`` wins over a non-off ``effort``.
  ``_thinking_is_the_persons`` is true only when ``ui_thinking_written`` is
  present and is not ``off``. ``effort_source`` and ``effort_default`` let a
  non-empty ``reasoning_effort`` win over all of them.
- ``strata_control/qwen4_family.py:415-445``: ``EFFORTS`` is
  ``off/low/high/xhigh``; the config key is ``effort``;
  ``EFFORT_TEMPLATE_VALUE`` maps each level to itself; ``thinking on`` means
  ``high`` and ``thinking off`` means ``off``; ``ui_thinking_written`` is the
  written switch; ``effort_of`` normalizes people's words.

Precedence is never reimplemented here. A candidate is accepted only when
every competing source is absent or in a state whose upstream result the
cited lines state directly: ``thinking`` is absent, ``on`` or ``off``;
``ui_thinking_written`` is absent, ``on`` or ``off``; and ``thinking: off``
is not the person's own choice (written absent or ``off``). A non-empty
``reasoning_effort`` is refused, and launch arguments may not carry an
effort or thinking flag. Anything ambiguous is refused, not interpreted.

Bytes
-----
The original is parsed strictly (UTF-8, unique keys, finite numbers) and its
full SHA-256 is checked first. Only the value span of the top-level
``effort`` member is replaced; every other byte is preserved. The original
bytes stay recoverable through the accepted immutable
``model_profile_versions.ProfileVersions`` store, which is consumed as-is
and is not changed here: ``candidate.data`` and ``candidate.validate`` are
exactly what its ``save`` takes, and ``candidate.sha256`` is the revision
name it returns.
"""

import hashlib
import json
import math
from dataclasses import dataclass
import re

# Copied from the cited official source; the installed module is not importable
# from this repository, so these are the reviewed values with their provenance.
EFFORT_FIELD = "effort"  # qwen4_family.EFFORT_CONFIG_KEY
EFFORT_VALUES = ("off", "low", "high", "xhigh")  # qwen4_family.EFFORTS
THINKING_FIELD = "thinking"  # qwen4_kind._config_level
THINKING_WRITTEN_FIELD = "ui_thinking_written"  # qwen4_family.THINKING_WRITTEN_KEY
REASONING_EFFORT_FIELD = "reasoning_effort"  # qwen4_kind.effort_default
THINKING_WORDS = ("on", "off")  # qwen4_family.EFFORT_FROM_THINKING keys

CAPABILITY_VERSION = 1
# Mirrors editable_model_profiles.MAX_PROFILE_BYTES; keeps a hostile document
# from turning strict parsing into unbounded work.
MAX_PROFILE_BYTES = 1024 * 1024
_REVISION = re.compile(r"[0-9a-f]{64}")
_ABSENT = object()


class OfficialProfileError(RuntimeError):
    """Base class for official profile candidate failures."""


class ProfileIdentityMismatch(OfficialProfileError):
    """The exact profile bytes do not match the declared full SHA-256."""


class UnsupportedOfficialProfile(OfficialProfileError):
    """The document is not an exact recognized official profile shape."""


class EffortOverrideConflict(OfficialProfileError):
    """Another effort source could override the edited field."""


class EffortValueRefused(OfficialProfileError):
    """The requested effort is unknown, disabled or not a typed level."""


def _digest(value, what):
    if type(value) is not str or _REVISION.fullmatch(value) is None:
        raise ValueError(what + " must be a lowercase SHA-256 hex digest")
    return value


@dataclass(frozen=True)
class EffortCapability:
    """An explicit declaration for one exact installed official profile.

    ``source_sha256`` is the full digest of the installed profile bytes this
    capability was reviewed for. ``enabled`` is the bounded subset of
    :data:`EFFORT_VALUES` the caller's UI may offer; every value must be one of
    the official levels. The capability is per profile: it carries no model
    name, family or path.
    """

    source_sha256: str
    enabled: tuple = EFFORT_VALUES
    version: int = CAPABILITY_VERSION

    def __post_init__(self):
        _digest(self.source_sha256, "Capability source")
        if type(self.version) is not int or self.version != CAPABILITY_VERSION:
            raise ValueError("Unsupported effort capability version")
        if type(self.enabled) is not tuple or not self.enabled:
            raise ValueError("Effort capability must enable at least one value")
        seen = set()
        for value in self.enabled:
            if type(value) is not str or value not in EFFORT_VALUES:
                raise ValueError("Unsupported effort capability value")
            if value in seen:
                raise ValueError("Duplicate effort capability value")
            seen.add(value)


@dataclass(frozen=True)
class EffortCandidate:
    """Validated candidate bytes and the digest the revision store will use."""

    source_sha256: str
    effort: str
    data: bytes
    sha256: str

    def validate(self, candidate):
        """The required backend validator for ``ProfileVersions.save``.

        It accepts only the exact reviewed bytes whose digest is
        :attr:`sha256`; everything else is refused with an exact ``False``.
        """
        if not isinstance(candidate, (bytes, bytearray, memoryview)):
            return False
        data = bytes(candidate)
        return data == self.data and hashlib.sha256(data).hexdigest() == self.sha256


def build_effort_candidate(original, capability, effort):
    """Validate one effort-only edit and return its candidate revision.

    ``original`` is the exact installed profile bytes, ``capability`` the
    explicit per-profile declaration and ``effort`` one typed level from the
    capability's enabled set. No file is read or written.
    """
    if not isinstance(capability, EffortCapability):
        raise TypeError("An explicit EffortCapability is required")
    if not isinstance(original, (bytes, bytearray, memoryview)):
        raise TypeError("Official profile content must be bytes")
    original = bytes(original)
    if len(original) > MAX_PROFILE_BYTES:
        raise UnsupportedOfficialProfile("Official profile exceeds the supported size")
    if hashlib.sha256(original).hexdigest() != capability.source_sha256:
        raise ProfileIdentityMismatch(
            "Official profile bytes do not match the declared full SHA-256"
        )
    if type(effort) is not str or effort not in capability.enabled:
        raise EffortValueRefused(
            "Effort must be one of the enabled official values: "
            + ", ".join(capability.enabled)
        )
    text, document = _parse(original)
    current = document.get(EFFORT_FIELD, _ABSENT)
    if current is _ABSENT or type(current) is not str:
        raise UnsupportedOfficialProfile("Official profile has no typed effort field")
    if current not in EFFORT_VALUES:
        raise UnsupportedOfficialProfile(
            "Official profile effort is not one of the recognized levels"
        )
    _refuse_overrides(document)
    start, end = _member_value_span(text, EFFORT_FIELD)
    data = (text[:start] + json.dumps(effort, ensure_ascii=False) + text[end:]).encode(
        "utf-8"
    )
    _, edited = _parse(data)
    if (
        set(edited) != set(document)
        or edited[EFFORT_FIELD] != effort
        or any(edited[key] != document[key] for key in document if key != EFFORT_FIELD)
    ):
        raise OfficialProfileError("Effort candidate changed another profile field")
    return EffortCandidate(
        source_sha256=capability.source_sha256,
        effort=effort,
        data=data,
        sha256=hashlib.sha256(data).hexdigest(),
    )


def _parse(raw):
    """Strictly parse one UTF-8 JSON object; return (text, document)."""
    try:
        text = raw.decode("utf-8")
    except UnicodeDecodeError as error:
        raise UnsupportedOfficialProfile("Official profile is not UTF-8") from error

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate key")
            result[key] = value
        return result

    def finite(_value):
        raise ValueError("Non-finite number")

    def finite_float(value):
        # 1e400 is valid JSON syntax but overflows to inf in Python; the
        # parse_constant hook never sees it, so check every float token.
        number = float(value)
        if not math.isfinite(number):
            raise ValueError("Non-finite number")
        return number

    try:
        document = json.loads(
            text,
            object_pairs_hook=unique,
            parse_constant=finite,
            parse_float=finite_float,
        )
    except RecursionError as error:
        raise UnsupportedOfficialProfile(
            "Official profile is nested too deeply"
        ) from error
    except ValueError as error:
        raise UnsupportedOfficialProfile(
            "Official profile is not valid UTF-8 JSON"
        ) from error
    if not isinstance(document, dict):
        raise UnsupportedOfficialProfile("Official profile must be one JSON object")
    return text, document


def _refuse_overrides(document):
    """Refuse every competing effort source that the cited lines do not settle."""
    reasoning = document.get(REASONING_EFFORT_FIELD)
    if reasoning not in (None, ""):
        raise EffortOverrideConflict(
            "reasoning_effort is set and wins over the effort field"
        )
    args = document.get("args")
    if args is not None:
        if type(args) is not list or any(type(arg) is not str for arg in args):
            raise UnsupportedOfficialProfile(
                "Official profile args must be a list of strings"
            )
        for arg in args:
            flag = arg.split("=", 1)[0]
            name = flag.lower()
            if flag.startswith("--") and ("effort" in name or "think" in name):
                raise EffortOverrideConflict(
                    "Launch arguments carry an effort or thinking flag: " + flag
                )
    thinking = document.get(THINKING_FIELD, _ABSENT)
    written = document.get(THINKING_WRITTEN_FIELD, _ABSENT)
    for name, value in (
        (THINKING_FIELD, thinking),
        (THINKING_WRITTEN_FIELD, written),
    ):
        if value is not _ABSENT and value not in THINKING_WORDS:
            raise EffortOverrideConflict(
                name + " is not one of the official on/off words"
            )
    if thinking == "off" and written == "on":
        raise EffortOverrideConflict(
            "thinking off is the person's own choice and overrides effort"
        )


def _member_value_span(text, name):
    """Return (start, end) of one top-level member's value in exact JSON text."""
    decoder = json.JSONDecoder()
    index = _skip(text, 0)
    if index >= len(text) or text[index] != "{":
        raise UnsupportedOfficialProfile("Official profile must be a JSON object")
    index = _skip(text, index + 1)
    spans = {}
    if index < len(text) and text[index] == "}":
        pass
    else:
        while True:
            index = _skip(text, index)
            key, index = decoder.raw_decode(text, index)
            if not isinstance(key, str):
                raise UnsupportedOfficialProfile(
                    "Official profile has a non-string key"
                )
            index = _skip(text, index)
            if index >= len(text) or text[index] != ":":
                raise UnsupportedOfficialProfile(
                    "Official profile member has no value separator"
                )
            index = _skip(text, index + 1)
            _, end = decoder.raw_decode(text, index)
            spans[key] = (index, end)
            index = _skip(text, end)
            if index >= len(text):
                raise UnsupportedOfficialProfile(
                    "Official profile ends before its closing brace"
                )
            if text[index] == ",":
                index += 1
                continue
            if text[index] == "}":
                break
            raise UnsupportedOfficialProfile(
                "Official profile has an unexpected member separator"
            )
    if name not in spans:
        raise UnsupportedOfficialProfile("Official profile has no typed effort field")
    return spans[name]


def _skip(text, index):
    while index < len(text) and text[index] in " \t\r\n":
        index += 1
    return index
