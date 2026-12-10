"""Immutable revisions of editable backend profiles, keyed by exact bytes.

A backend profile becomes editable only when its backend declares the
capability and supplies a validator for candidate bytes. The controller owns
the catalog: which revision is active, its serialization and conflict handling.
This module only retains exact revisions, verifies the caller's current pin,
runs the required validator and stages a new revision atomically.

Every published revision is immutable: bytes are stored under their SHA-256
and are never rewritten or deleted, so restoring a previous revision returns
its original bytes exactly instead of reserializing them. File names are
derived only from a validated lowercase SHA-256 digest; no caller-supplied
path, profile name, model name or family reaches the filesystem.

Integration preconditions owned by the caller (not enforced here):

- ``root`` must be a trusted, controller-owned directory on one local volume
  with bounded ancestors. This store refuses a symbolic link at ``root`` or at
  a revision file, but it does not resolve or bound ancestor paths and does not
  inspect Windows junctions or other reparse points; the controller must pass
  an already-bounded path.
- Edits of one profile must be serialized by the caller, and the active pin
  must be applied to the catalog under that same serialization (or as a
  compare-and-swap). This module does not lock the active revision.
- Revision history is never pruned. The caller owns the retention and cleanup
  policy; unbounded history is a deliberate immutability choice.
- Only profiles whose backend declares the capability may be edited, and the
  caller chooses that backend's validator. This module has no default accept.
"""

import hashlib
import os
from pathlib import Path
import re
import uuid

_REVISION = re.compile(r"[0-9a-f]{64}")
_SUFFIX = ".profile"


class ProfileVersionError(RuntimeError):
    """Base class for profile revision failures."""


class ProfilePinMismatch(ProfileVersionError):
    """The caller's expected current revision is not retained."""


class ProfileRevisionMissing(ProfileVersionError):
    """No revision is stored under the requested digest."""


class ProfileCorruption(ProfileVersionError):
    """Stored bytes no longer match their revision digest."""


class ProfileValidationError(ProfileVersionError):
    """The backend validator refused the candidate; no revision was published."""


def revision(data):
    """Return the lowercase SHA-256 digest of exact bytes."""
    return hashlib.sha256(data).hexdigest()


def _bytes(value):
    if not isinstance(value, (bytes, bytearray, memoryview)):
        raise TypeError("Profile revision content must be bytes")
    return bytes(value)


def _digest(value):
    if not isinstance(value, str) or _REVISION.fullmatch(value) is None:
        raise ValueError("Profile revision must be a lowercase SHA-256 hex digest")
    return value


class ProfileVersions:
    """Content-addressed revision store under one controller-owned root."""

    def __init__(self, root):
        self.root = Path(root)

    def _path(self, value):
        return self.root / (_digest(value) + _SUFFIX)

    def read(self, revision_id):
        """Return exact stored bytes after verifying them against the digest."""
        path = self._path(revision_id)
        if path.is_symlink():
            raise ProfileCorruption(
                "Profile revision must not be a symbolic link: " + revision_id
            )
        try:
            data = path.read_bytes()
        except FileNotFoundError:
            raise ProfileRevisionMissing(
                "Profile revision is not stored: " + revision_id
            ) from None
        if revision(data) != revision_id:
            raise ProfileCorruption("Profile revision bytes changed: " + revision_id)
        return data

    def retain(self, data):
        """Retain exact installed bytes and return their digest.

        The caller must already have verified these bytes against its catalog
        pin. Retaining records an existing revision; it never derives or
        replaces one and does not run the backend validator.
        """
        data = _bytes(data)
        value = revision(data)
        self._publish(value, data)
        return value

    def save(self, current, candidate, validate):
        """Publish candidate only after the pin and validator both pass.

        ``current`` is the exact digest of the profile being replaced and must
        already be retained. ``validate`` is required and receives the exact
        candidate bytes; it must raise or return ``False`` to refuse (any other
        return is ignored). Nothing is staged before both checks succeed, and
        the original revision stays byte-identical.
        """
        if not callable(validate):
            raise TypeError("A backend validation callback is required")
        candidate = _bytes(candidate)
        try:
            self.read(current)
        except ProfileRevisionMissing as exc:
            raise ProfilePinMismatch(
                "Current profile revision is not retained; reload before saving"
            ) from exc
        try:
            accepted = validate(candidate)
        except Exception as exc:
            raise ProfileValidationError(
                "Backend validation refused the profile; nothing was saved"
            ) from exc
        if accepted is False:
            raise ProfileValidationError(
                "Backend validation refused the profile; nothing was saved"
            )
        value = revision(candidate)
        if value == current:
            return value
        self._publish(value, candidate)
        return value

    def restore(self, previous):
        """Select a previous revision and return its original exact bytes."""
        return self.read(previous)

    def _publish(self, value, data):
        if self.root.is_symlink():
            raise ProfileVersionError(
                "Profile revision root must not be a symbolic link"
            )
        self.root.mkdir(parents=True, exist_ok=True)
        target = self._path(value)
        if target.is_symlink() or target.exists():
            self.read(value)  # Existing immutable revision must still match exactly.
            return
        temporary = self.root / ("." + value + "." + uuid.uuid4().hex + ".tmp")
        try:
            with temporary.open("xb") as stream:
                stream.write(data)
                stream.flush()
                os.fsync(stream.fileno())
            if revision(temporary.read_bytes()) != value:
                raise ProfileCorruption(
                    "Staged profile revision changed before publication"
                )
            try:
                os.link(temporary, target)  # Atomic create-if-absent, same volume.
            except FileExistsError:
                # The first publisher wins. Accept only bytes that are the same
                # immutable revision; anything else fails closed.
                self.read(value)
            except OSError as exc:
                raise ProfileVersionError(
                    "Profile revision store cannot atomically create a revision; "
                    "hard links are required"
                ) from exc
        finally:
            if temporary.exists():
                temporary.unlink()  # Only our exclusive, never-published temporary.
