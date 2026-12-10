"""Status of an already managed official Strata profile, and an explicit stop refusal.

The installed official runtime keeps one owner process for each saved profile
and speaks to it over a private, token-authenticated local transport. Its
owner-local typed entry point is ``strata_control.management.dispatch``: a
versioned request that routes ``runtime.status`` to the owner.

Two boundaries are deliberately closed here:

* **No installed import.**  Python executes the pinned package initializer and
  resolves submodules through the module search path and an implicit bytecode
  cache, so proving that every executed byte comes from one trusted root needs
  an installed authority manifest that does not exist here.  Path checks alone
  are time-of-check races, so the loader refuses instead of weakening.  The
  control root is still validated first: every component, ancestors included,
  must be a real directory and the named control files real regular files,
  with no symlink or reparse point anywhere on the way.
* **No exact stop.**  The installed stop validates expected owner and instance
  IDs first, but can then fall back to unpinned leftover recovery when the
  owner host is gone.  No documented public route binds a stop to the
  already-attested owner and instance without that fallback, so stop is
  disabled with an explicit reason.  Status remains read-only.

A stop would retire the supervisor.  It is not a claim that RAM or VRAM was
released, and no model state after a stop is observed here.
"""

from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass, replace
from pathlib import Path
from typing import NoReturn, Protocol

PROFILE_ID = re.compile(r"[a-z][a-z0-9_-]{0,63}\Z")
IDENTITY_ID = re.compile(r"[0-9a-f]{32}\Z")

STATUS_REQUEST = "runtime.status"

#: supervisor states reported by the installed owner, plus the derived unknown
SUPERVISOR_STATES = ("ready", "starting", "failed", "stopped", "stale", "unknown")
_REPORTED_SUPERVISOR_STATES = ("ready", "starting", "failed", "stopped", "stale")
#: the owner's model-state words, kept separate from the supervisor state
MODEL_STATE_NAMES = {"ready": "loaded", "unloaded": "unloaded", "loading": "loading"}
CONTROL_FILES = (
    "strata_control/__init__.py",
    "strata_control/management.py",
    "strata_control/runtime.py",
)

#: why importing the installed package is refused (see the module docstring)
IMPORT_REFUSED = (
    "the strata_control import closure cannot be bound to one trusted root: its "
    "package initializer and submodule search execute code and may consult an "
    "implicit bytecode cache, and no installed authority manifest pins them"
)
#: why the exact stop is disabled (see the module docstring)
STOP_DISABLED_REASON = "stop_has_no_pinned_owner_route"
STOP_DISABLED_DETAIL = "the installed stop can fall back to unpinned leftover recovery"


class OwnerControlError(ValueError):
    """A pinned identity, a request or the trusted control root is not usable."""


def _require_profile(value: object) -> str:
    if not isinstance(value, str) or not PROFILE_ID.fullmatch(value):
        raise OwnerControlError("profile must be a saved profile name")
    return value


def _require_identity(value: object, label: str) -> str:
    if not isinstance(value, str) or not IDENTITY_ID.fullmatch(value):
        raise OwnerControlError(f"{label} must be 32 lowercase hex characters")
    return value


@dataclass(frozen=True)
class PinnedProfile:
    """The exact managed profile and the exact owner/instance it must be."""

    profile: str
    owner_id: str
    instance_id: str

    def __post_init__(self) -> None:
        _require_profile(self.profile)
        _require_identity(self.owner_id, "owner_id")
        _require_identity(self.instance_id, "instance_id")


@dataclass(frozen=True)
class ManagedState:
    """One observed record.

    ``supervisor`` and ``model`` are deliberately separate vocabularies: a
    ready supervisor with an unloaded model is not a loaded model, and a
    stopped supervisor says nothing about the model afterwards.  ``reason``
    names a refusal; ``absent_managed_record`` is a definite answer, while
    ``foreign_managed_record``, ``unpinned_managed_record``,
    ``stale_managed_record`` and ``unknown_managed_state`` are refusals.
    """

    profile: str
    supervisor: str = "unknown"
    model: str = "unknown"
    owner_id: str | None = None
    instance_id: str | None = None
    managed: bool = False
    pinned: bool = False
    reason: str | None = None


@dataclass(frozen=True)
class StopResult:
    """The outcome of one stop request.

    ``before`` is only a preflight observation when one was made.  No model or
    memory state after a stop is claimed.
    """

    profile: str
    stopped: bool
    reason: str | None
    detail: str | None
    before: ManagedState | None


class ManagedAdapter(Protocol):
    """The installed owner operation this policy may ask for."""

    def status(self, profile: str) -> object: ...


def status_request(profile: str) -> dict:
    """Build one exact versioned management request for status."""
    _require_profile(profile)
    return {
        "schema_version": 1,
        "action": STATUS_REQUEST,
        "profile": profile,
        "params": {},
    }


class InstalledOwnerAdapter:
    """The installed typed client reduced to its one ``dispatch`` callable.

    Only ``dispatch`` is retained, and only the status request is built, so
    this adapter cannot reach a start, a restart, a verification or a stop.
    """

    def __init__(self, management: object) -> None:
        dispatch = getattr(management, "dispatch", None)
        if not callable(dispatch):
            raise OwnerControlError(
                "the installed management module has no typed dispatch"
            )
        self._dispatch = dispatch

    def status(self, profile: str) -> object:
        return self._dispatch(status_request(profile))


def _is_redirect(details: os.stat_result) -> bool:
    """A symlink, or any Windows reparse point such as a junction."""
    if stat.S_ISLNK(details.st_mode):
        return True
    attributes = getattr(details, "st_file_attributes", 0)
    return bool(attributes & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def _walk_real(path: Path, *, final: str = "directory") -> None:
    """Every component from the anchor to ``path`` must be real and unredirected.

    Redirects are refused before any resolution, so a symlinked ancestor or
    package cannot be followed to code outside the trusted root.
    """
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current = current / part
        try:
            details = current.lstat()
        except OSError:
            raise OwnerControlError(
                f"control root entry is unavailable: {part}"
            ) from None
        if _is_redirect(details):
            raise OwnerControlError(
                f"control root entry is a symlink or reparse point: {part}"
            )
        if current == path:
            if final == "file" and not stat.S_ISREG(details.st_mode):
                raise OwnerControlError(
                    f"control root entry is not a regular file: {part}"
                )
            if final == "directory" and not stat.S_ISDIR(details.st_mode):
                raise OwnerControlError("control root is not a directory")
        elif not stat.S_ISDIR(details.st_mode):
            raise OwnerControlError(
                f"control root component is not a directory: {part}"
            )


def resolve_control_root(control_root: str | os.PathLike) -> Path:
    """Validate an absolute control root without following any redirect.

    This proves the named files are real and contained.  It does not make the
    import closure safe, which is why ``load_installed_owner`` still refuses.
    """
    try:
        root = Path(control_root)
    except TypeError:
        raise OwnerControlError("control root must be a filesystem path") from None
    if not root.is_absolute():
        raise OwnerControlError("control root must be an absolute path")
    _walk_real(root)
    for relative in CONTROL_FILES:
        _walk_real(root / relative, final="file")
    # Only now may the lexical form be normalized: no redirect was followed.
    return Path(os.path.normpath(root))


def load_installed_owner(control_root: str | os.PathLike) -> NoReturn:
    """Refuse the import: no installed authority binds its closure to the root."""
    resolve_control_root(control_root)
    raise OwnerControlError(IMPORT_REFUSED)


class OfficialOwnerControl:
    """Status over one pinned, already managed profile; stop is explicitly disabled."""

    def __init__(self, adapter: ManagedAdapter, pinned: PinnedProfile) -> None:
        self._adapter = adapter
        self._pinned = pinned

    def status(self) -> ManagedState:
        return self._classify(self._adapter.status(self._pinned.profile))

    def stop(self) -> StopResult:
        """Refuse: no documented owner route avoids the unpinned fallback."""
        return StopResult(
            self._pinned.profile,
            False,
            STOP_DISABLED_REASON,
            STOP_DISABLED_DETAIL,
            None,
        )

    def _classify(self, raw: object) -> ManagedState:
        pinned = self._pinned
        if not isinstance(raw, dict):
            return ManagedState(pinned.profile, reason="unknown_managed_state")
        state = raw.get("state")
        supervisor = state if state in _REPORTED_SUPERVISOR_STATES else "unknown"
        model = MODEL_STATE_NAMES.get(raw.get("model_state"), "unknown")
        owner = raw.get("owner_id") if isinstance(raw.get("owner_id"), str) else None
        instance = (
            raw.get("instance_id") if isinstance(raw.get("instance_id"), str) else None
        )
        managed = state != "stopped" or owner is not None
        base = ManagedState(
            pinned.profile,
            supervisor=supervisor,
            model=model,
            owner_id=owner,
            instance_id=instance,
            managed=managed,
        )
        reported_profile = raw.get("profile")
        if reported_profile != pinned.profile:
            reason = (
                "foreign_managed_record"
                if isinstance(reported_profile, str)
                else "unknown_managed_state"
            )
            return replace(base, reason=reason)
        if state == "stopped" and owner is None:
            return replace(base, managed=False, reason="absent_managed_record")
        if state == "stale":
            return replace(base, reason="stale_managed_record")
        if state not in ("ready", "starting", "failed", "stopped"):
            return replace(base, reason="unknown_managed_state")
        if owner is None or instance is None:
            if state == "stopped" and owner == pinned.owner_id:
                return replace(base, reason="supervisor_stopped")
            return replace(base, reason="unpinned_managed_record")
        if owner != pinned.owner_id or instance != pinned.instance_id:
            return replace(base, reason="foreign_managed_record")
        if state == "stopped":
            return replace(base, pinned=True, reason="supervisor_stopped")
        return replace(base, pinned=True)
