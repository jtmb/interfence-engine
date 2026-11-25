"""Repository-owned artifact root.

Disposable build, benchmark and native-fixture output belongs under
``<repository>/artifacts``, next to the checkout, so no drive letter, WSL mount
or user profile is assumed. Set ``INTERFENCE_ARTIFACT_ROOT`` to relocate it; the
tests use that override to exercise the guards in a temporary directory.
"""

from __future__ import annotations

import os
from pathlib import Path

ENV_VAR = "INTERFENCE_ARTIFACT_ROOT"
REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_ROOT = REPO_ROOT / "artifacts"


def owned_root() -> Path:
    """Absolute path of the artifact root, override first, repository second."""
    override = os.environ.get(ENV_VAR, "").strip()
    root = Path(override).expanduser() if override else DEFAULT_ROOT
    return root.resolve()


def ensure_owned_root() -> Path:
    """Return the artifact root, creating it when it does not exist yet."""
    root = owned_root()
    root.mkdir(parents=True, exist_ok=True)
    return root


def is_owned(path) -> bool:
    """True when ``path`` resolves inside the artifact root."""
    try:
        Path(path).resolve().relative_to(owned_root())
    except (ValueError, OSError):
        return False
    return True


def require_owned(path, label="artifact path") -> Path:
    """Resolve ``path`` and refuse anything outside the artifact root."""
    candidate = Path(path).resolve()
    if not is_owned(candidate):
        raise ValueError(f"{label} must stay inside the artifact root: {owned_root()}")
    return candidate


def system_root() -> Path:
    """Root of the Windows system volume, without hard-coding a drive letter."""
    drive = os.environ.get("SystemDrive") or os.environ.get("HOMEDRIVE") or "C:"
    return Path(drive.rstrip("\\/") + "\\")
