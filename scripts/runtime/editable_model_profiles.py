"""Controller-owned overlay for declared, typed model profile edits.

A profile is editable only when the guarded backend declares a typed
capability in the profile itself (``sampling_edit``). This module never
accepts arbitrary argv: the backend prepares one declared setting and
validates the exact candidate bytes against the full runtime plan and artifact
guards before anything is published.

The read document keeps capability version 1 and adds an explicit ``kind`` to
every declared setting: ``"number"`` is a finite real and ``"integer"`` is an
exact integer that is never rounded. ``kind`` is additive: a consumer that does
not know it ignores the key. A canonical integer profile token is serialized as
an exact JSON int; a fractional or non-canonical token is reported as parsed,
never converted or rounded, and the guarded validator remains the authority
that refuses it. Saving an integer setting accepts only an exact JSON int
(Python ``int``, never ``bool`` or a float), so ``20`` is accepted while
``20.0`` and ``20.5`` are refused; the legacy number setting (temperature)
still accepts any finite real, int or float.

The owner's catalog is never rewritten. The active revision is a per-model
pointer in a controller-owned overlay::

    <root>/overlay.json
    <root>/overlay.lock
    <root>/<sha256(model)>/<sha256>.profile

Revisions live in a namespace derived from the exact model id, so a digest
retained for one model is never accepted as another model's history. Every
pointer records the exact catalog pin it was derived from and the append-only
history of revisions ever active for that model. Before a managed revision is
substituted on load, the original profile bytes must still match the catalog
pin and the revision must differ from them only in declared sampling values.
A changed catalog pin, a corrupt baseline, a foreign or unretained history
digest, or a redirected store root fails closed.

Mutating operations take a bounded OS file lock (never a stale lock file that
is stolen) in addition to the controller's serialized maintenance gate. The
pointer is published by atomic replace only after the catalog revision the
caller read is confirmed unchanged. A resident engine is never touched: the
overlay is resolved for the next load only.
"""

import copy
from contextlib import contextmanager
import hashlib
import json
import math
import os
from pathlib import Path
import threading
import time
import uuid

import model_profile_versions as versions

OVERLAY_VERSION = 1
OVERLAY_NAME = "overlay.json"
LOCK_NAME = "overlay.lock"
# Mirrors the accepted store layout in model_profile_versions.ProfileVersions.
REVISION_SUFFIX = ".profile"
LOCK_TIMEOUT_SECONDS = 10.0
MAX_CATALOG_BYTES = 64 * 1024**2
MAX_OVERLAY_BYTES = 4 * 1024**2
MAX_PROFILE_BYTES = 1024**2
_REVISION = versions._REVISION

if os.name == "nt":
    import msvcrt

    def _lock_file(stream):
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)

    def _unlock_file(stream):
        stream.seek(0)
        msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)

else:
    import fcntl

    def _lock_file(stream):
        fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)

    def _unlock_file(stream):
        fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


class ProfileEditError(RuntimeError):
    """Base class for managed profile edit failures."""


class ProfileEditDenied(ProfileEditError):
    """The profile does not declare, or the guard refuses, this edit."""


class ProfileEditConflict(ProfileEditError):
    """Pinned bytes, catalog revision or managed history no longer agree."""


def _guarded():
    import guarded_qwen_backend

    return guarded_qwen_backend


def _digest(value, what="Profile revision"):
    if not isinstance(value, str) or _REVISION.fullmatch(value) is None:
        raise ValueError(what + " must be a lowercase SHA-256 hex digest")
    return value


def _reparse(path):
    path = Path(path)
    is_junction = getattr(path, "is_junction", None)  # Python 3.12+
    return path.is_symlink() or bool(is_junction and is_junction())


def _read_bounded(path, limit, what):
    try:
        with Path(path).open("rb") as stream:
            raw = stream.read(limit + 1)
    except OSError as error:
        raise ProfileEditConflict(what + " could not be read") from error
    if len(raw) > limit:
        raise ProfileEditConflict(what + " exceeds the supported size")
    return raw


def _json_object(raw, what):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError("Duplicate key")
            result[key] = value
        return result

    def finite(_value):
        raise ValueError("Non-finite number")

    try:
        text = raw.decode("utf-8-sig") if isinstance(raw, bytes) else raw
        value = json.loads(text, object_pairs_hook=unique, parse_constant=finite)
    except (UnicodeDecodeError, ValueError) as error:
        raise ProfileEditConflict(what + " is not valid UTF-8 JSON") from error
    if not isinstance(value, dict):
        raise ProfileEditConflict(what + " must be a JSON object")
    return value


def _setting_index(args, setting, what="Sampling setting"):
    if not isinstance(args, list):
        raise ProfileEditConflict("Model profile has no argument list")
    names = {setting.flag, *setting.aliases}
    matches = [
        index
        for index, arg in enumerate(args)
        if isinstance(arg, str) and arg.split("=", 1)[0] in names
    ]
    if (
        len(matches) != 1
        or args[matches[0]] != setting.flag
        or matches[0] + 1 >= len(args)
    ):
        raise ProfileEditConflict(what + " is not canonical: " + setting.name)
    return matches[0] + 1


def _sampling_value(args, setting):
    """Report one current value; only a canonical integer becomes a JSON int.

    Number settings keep the legacy temperature parser (any finite real token
    becomes a float). An integer setting is never rounded: a fractional or
    non-canonical token is returned exactly as parsed, and the guarded backend
    validator stays the authority that refuses it on save.
    """
    index = _setting_index(args, setting)
    token = args[index]
    try:
        value = float(token)
    except (TypeError, ValueError):
        raise ProfileEditConflict(
            "Sampling value is not numeric: " + setting.name
        ) from None
    if not math.isfinite(value) or not setting.minimum <= value <= setting.maximum:
        raise ProfileEditConflict(
            "Sampling value is outside the supported range: " + setting.name
        )
    if setting.kind == "integer":
        exact = int(value)
        if value == exact and token == str(exact):
            return exact
    return value


def _normalized(config, capability):
    """Replace every declared sampling value so only protected fields remain."""
    value = copy.deepcopy(config)
    args = value.get("args")
    for setting in capability.settings:
        args[_setting_index(args, setting)] = "<declared>"
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


class ProfileEditor:
    """Managed overlay over one controller catalog and its exact profile pins."""

    def __init__(self, catalog_path, root, *, anchor, port=19082):
        self.catalog_path = Path(catalog_path)
        self.root = Path(root)
        self.anchor = Path(anchor)
        self.port = port
        self.overlay = self.root / OVERLAY_NAME
        self.lock_path = self.root / LOCK_NAME
        self._lock = threading.Lock()
        self._trusted()

    def _trusted(self):
        anchor, root = self.anchor, self.root
        if not anchor.is_absolute() or not root.is_absolute():
            raise ProfileEditConflict("Profile store paths must be absolute")
        try:
            relative = root.relative_to(anchor)
            resolved_anchor = anchor.resolve(strict=True)
        except (ValueError, OSError):
            raise ProfileEditConflict(
                "Profile store root is outside the controller-owned runtime"
            ) from None
        if not relative.parts:
            raise ProfileEditConflict(
                "Profile store root must be below the controller-owned runtime"
            )
        if _reparse(anchor):
            raise ProfileEditConflict(
                "Profile store anchor must not be a reparse point"
            )
        resolved_root = root.resolve(strict=False)
        if resolved_root != resolved_anchor and not resolved_root.is_relative_to(
            resolved_anchor
        ):
            raise ProfileEditConflict(
                "Profile store root is redirected outside the controller-owned runtime"
            )
        current = anchor
        for part in relative.parts:
            current = current / part
            if current.exists() and _reparse(current):
                raise ProfileEditConflict(
                    "Profile store root must not be a reparse point"
                )
        for path in (self.overlay, self.lock_path):
            if path.exists() and _reparse(path):
                raise ProfileEditConflict(
                    "Profile store files must not be reparse points"
                )

    def _store(self, model):
        if not isinstance(model, str) or not model:
            raise ValueError("model must be a non-empty string")
        namespace = hashlib.sha256(model.encode("utf-8")).hexdigest()
        path = self.root / namespace
        if path.exists() and _reparse(path):
            raise ProfileEditConflict(
                "Profile revision store must not be a reparse point"
            )
        return versions.ProfileVersions(path)

    @contextmanager
    def _process_lock(self, timeout=LOCK_TIMEOUT_SECONDS):
        """Bounded OS lock; the file is never stolen or unlinked."""
        self._trusted()
        self.root.mkdir(parents=True, exist_ok=True)
        with self.lock_path.open("a+b") as stream:
            stream.seek(0, os.SEEK_END)
            if stream.tell() == 0:
                stream.write(b"\0")
                stream.flush()
            deadline = time.monotonic() + timeout
            while True:
                try:
                    _lock_file(stream)
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        raise ProfileEditConflict(
                            "Profile edit store is busy; nothing was changed"
                        ) from None
                    time.sleep(0.05)
            try:
                yield
            finally:
                _unlock_file(stream)

    def _catalog(self):
        raw = _read_bounded(self.catalog_path, MAX_CATALOG_BYTES, "Model catalog")
        value = _json_object(raw, "Model catalog")
        if not isinstance(value.get("models"), dict):
            raise ProfileEditConflict("Model catalog has no models object")
        return raw, hashlib.sha256(raw).hexdigest(), value

    @staticmethod
    def _entry(catalog, model):
        if not isinstance(model, str) or not model:
            raise ValueError("model must be a non-empty string")
        entry = catalog["models"].get(model)
        if entry is None or not isinstance(entry, dict):
            raise KeyError(model)
        return entry

    @staticmethod
    def _record(record):
        if not isinstance(record, dict) or set(record) != {
            "base_profile_sha256",
            "current",
            "history",
        }:
            raise ProfileEditConflict("Unsupported per-model profile history")
        base = _digest(record["base_profile_sha256"])
        current = _digest(record["current"])
        history = record["history"]
        if (
            not isinstance(history, list)
            or not history
            or any(
                not isinstance(digest, str) or _REVISION.fullmatch(digest) is None
                for digest in history
            )
            or len(set(history)) != len(history)
            or current not in history
        ):
            raise ProfileEditConflict(
                "Per-model profile history is not owned or is inconsistent"
            )
        return {
            "base_profile_sha256": base,
            "current": current,
            "history": list(history),
        }

    def _overlay(self):
        self._trusted()
        if not self.overlay.exists():
            return {"version": OVERLAY_VERSION, "models": {}}
        raw = _read_bounded(self.overlay, MAX_OVERLAY_BYTES, "Profile edit overlay")
        value = _json_object(raw, "Profile edit overlay")
        if (
            set(value) != {"version", "models"}
            or type(value["version"]) is not int
            or value["version"] != OVERLAY_VERSION
            or not isinstance(value["models"], dict)
        ):
            raise ProfileEditConflict("Unsupported profile edit overlay")
        return {
            "version": OVERLAY_VERSION,
            "models": {
                model: self._record(record) for model, record in value["models"].items()
            },
        }

    def _write_overlay(self, document):
        self._trusted()
        payload = (json.dumps(document, indent=2, sort_keys=True) + "\n").encode()
        if len(payload) > MAX_OVERLAY_BYTES:
            raise ProfileEditConflict(
                "Profile edit overlay would exceed the supported size"
            )
        self.root.mkdir(parents=True, exist_ok=True)
        if self.overlay.exists() and _reparse(self.overlay):
            raise ProfileEditConflict(
                "Profile edit overlay must not be a reparse point"
            )
        temporary = self.overlay.with_name(
            self.overlay.name + "." + uuid.uuid4().hex + ".tmp"
        )
        try:
            with temporary.open("xb") as stream:
                stream.write(payload)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, self.overlay)
            if self.overlay.read_bytes() != payload:
                raise ProfileEditConflict(
                    "Profile edit overlay did not persist exactly"
                )
        finally:
            if temporary.exists():
                temporary.unlink()  # Only our exclusive, never-published temporary.

    def _base(self, entry):
        pin = _digest(entry.get("profile_sha256"), "Catalog profile pin")
        path = entry.get("profile")
        if not isinstance(path, str) or not path:
            raise ProfileEditConflict("Catalog model has no profile path")
        raw = _read_bounded(Path(path), MAX_PROFILE_BYTES, "Model profile")
        if hashlib.sha256(raw).hexdigest() != pin:
            raise ProfileEditConflict("Model profile bytes differ from the catalog pin")
        return raw, pin, _json_object(raw, "Model profile")

    def _state(self, model, entry, overlay):
        """Verify baseline bytes, then bind any managed revision to them."""
        base_raw, base_pin, base_config = self._base(entry)
        store = self._store(model)
        record = overlay["models"].get(model)
        if record is None:
            return store, None, base_pin, base_raw, base_config
        if record["base_profile_sha256"] != base_pin:
            raise ProfileEditConflict(
                "Managed profile history is based on a different catalog pin"
            )
        # Every revision ever active for this model must still be retained in
        # this model's own namespace. A valid current revision does not excuse
        # an unretained or foreign older digest: reads, the effective entry and
        # the next load all fail closed on inconsistent history.
        self._owned_history(store, record)
        try:
            raw = store.read(record["current"])
        except versions.ProfileVersionError as error:
            raise ProfileEditConflict(
                "Managed profile revision is not retained for this model"
            ) from error
        config = _json_object(raw, "Managed profile revision")
        capability = self._capability(base_config)
        if capability is None:
            raise ProfileEditDenied(
                "Profile does not declare an editable sampling capability"
            )
        if _normalized(config, capability) != _normalized(base_config, capability):
            raise ProfileEditConflict(
                "Managed profile revision changes a protected profile field"
            )
        return store, record, record["current"], raw, config

    def _owned_history(self, store, record):
        try:
            for digest in record["history"]:
                store.read(digest)
        except versions.ProfileVersionError as error:
            raise ProfileEditConflict(
                "Managed profile history is not owned by this model"
            ) from error

    def _capability(self, config):
        guarded = _guarded()
        try:
            return guarded.sampling_edit_capability(config)
        except guarded.guard.GuardError as error:
            raise ProfileEditDenied(str(error)) from error

    def _validate(self, config, candidate, model):
        guarded = _guarded()
        try:
            return guarded.validate_sampling_edit(config, candidate, model, self.port)
        except guarded.guard.GuardError as error:
            raise ProfileEditDenied(str(error)) from error

    def document(self, model, *, resident=False):
        """Read the declaration, exact current value and model-owned history."""
        _, revision, catalog = self._catalog()
        entry = self._entry(catalog, model)
        overlay = self._overlay()
        _, record, current, _, config = self._state(model, entry, overlay)
        capability = self._capability(config)
        history = [] if record is None else list(record["history"])
        applies = "Next load; a resident model is never hot-modified."
        if capability is None:
            return {
                "model": model,
                "editable": False,
                "reason": "This profile does not declare an editable sampling capability.",
                "profile_sha256": current,
                "base_profile_sha256": entry["profile_sha256"],
                "catalog_sha256": revision,
                "history": history,
                "values": {},
                "resident": bool(resident),
                "applies": applies,
            }
        return {
            "model": model,
            "editable": True,
            "capability": {
                "version": capability.version,
                "settings": [
                    {
                        "name": setting.name,
                        "flag": setting.flag,
                        "minimum": setting.minimum,
                        "maximum": setting.maximum,
                        "kind": setting.kind,
                    }
                    for setting in capability.settings
                ],
            },
            "profile_sha256": current,
            "base_profile_sha256": entry["profile_sha256"],
            "catalog_sha256": revision,
            "history": history,
            "values": {
                setting.name: _sampling_value(config["args"], setting)
                for setting in capability.settings
            },
            "resident": bool(resident),
            "applies": applies,
        }

    def effective(self, model, entry):
        """Resolve one catalog entry to its managed revision, if any.

        The returned entry keeps the catalog pin as ``profile_base_sha256`` and
        points ``profile``/``profile_sha256`` at the active managed revision so
        the existing load path validates and pins exactly those bytes.
        """
        overlay = self._overlay()
        if model not in overlay["models"]:
            return entry
        store, record, current, _, _ = self._state(model, entry, overlay)
        return {
            **entry,
            "profile": str(store.root / (current + REVISION_SUFFIX)),
            "profile_sha256": current,
            "profile_base_sha256": record["base_profile_sha256"],
        }

    def _result(self, model, record, *, previous, setting):
        """Write the fixed eight-field receipt the native client parses.

        The set is exact: model, editable, current, previous,
        base_profile_sha256, history, setting and applies. Adding a field is a
        breaking DTO change, so ``kind`` lives only in the read document.
        """
        return {
            "model": model,
            "editable": True,
            "current": record["current"],
            "previous": previous,
            "base_profile_sha256": record["base_profile_sha256"],
            "history": list(record["history"]),
            "setting": setting,
            "applies": "Next load; a resident model is never hot-modified.",
        }

    def save(self, model, setting, value, profile_sha256, catalog_sha256):
        """Validate and publish one declared setting; the catalog is unchanged."""
        expected = _digest(profile_sha256)
        catalog_pin = _digest(catalog_sha256, "Catalog revision")
        with self._lock, self._process_lock():
            overlay = self._overlay()
            _, revision, catalog = self._catalog()
            if revision != catalog_pin:
                raise ProfileEditConflict("Model catalog changed; reload before saving")
            entry = self._entry(catalog, model)
            store, record, current, raw, config = self._state(model, entry, overlay)
            if record is not None:
                self._owned_history(store, record)
            if current != expected:
                raise ProfileEditConflict("Profile changed; reload before saving")
            capability = self._capability(config)
            if capability is None:
                raise ProfileEditDenied(
                    "Profile does not declare an editable sampling capability"
                )
            if not any(item.name == setting for item in capability.settings):
                raise ProfileEditDenied(
                    "Sampling setting is not declared: " + str(setting)
                )
            declared = next(
                item for item in capability.settings if item.name == setting
            )
            if declared.kind == "integer" and type(value) is not int:
                # The controller DTO forwards the decoded JSON value, so 20 is
                # an int while 20.0 and 20.5 are floats. Exact ints only: never
                # round or coerce. The guarded validator still proves range,
                # canonical argv and the full runtime plan for the accepted int.
                raise ValueError(
                    declared.name
                    + " requires an exact JSON integer; fractional values are "
                    "refused, never rounded"
                )
            guarded = _guarded()
            try:
                candidate_config = guarded.prepare_sampling_edit(config, setting, value)
            except guarded.guard.GuardError as error:
                raise ProfileEditDenied(str(error)) from error
            candidate = (
                json.dumps(candidate_config, indent=2, ensure_ascii=False) + "\n"
            ).encode()
            self._validate(config, candidate, model)
            try:
                retained = store.retain(raw)
            except versions.ProfileVersionError as error:
                raise ProfileEditConflict(
                    "Current profile revision could not be retained"
                ) from error
            if retained != current:
                raise ProfileEditConflict("Current profile revision identity differs")
            try:
                published = store.save(
                    current,
                    candidate,
                    lambda data: self._validate(config, data, model),
                )
            except versions.ProfileValidationError as error:
                raise ProfileEditDenied(str(error)) from error
            except versions.ProfileVersionError as error:
                raise ProfileEditConflict(str(error)) from error
            if published == current:
                return self.document(model)
            # The pointer is the commit: never publish it over a catalog that
            # changed after the caller read its revision.
            _, latest, _ = self._catalog()
            if latest != catalog_pin:
                raise ProfileEditConflict(
                    "Model catalog changed during save; nothing was activated"
                )
            history = list(record["history"]) if record else [current]
            if published not in history:
                history.append(published)
            updated = {
                **overlay,
                "models": {
                    **overlay["models"],
                    model: {
                        "base_profile_sha256": entry["profile_sha256"],
                        "current": published,
                        "history": history,
                    },
                },
            }
            self._write_overlay(updated)
            return self._result(
                model, updated["models"][model], previous=current, setting=setting
            )

    def revert(self, model, target, profile_sha256, catalog_sha256):
        """Reactivate one revision from this model's own history."""
        target = _digest(target, "Revert target")
        expected = _digest(profile_sha256)
        catalog_pin = _digest(catalog_sha256, "Catalog revision")
        with self._lock, self._process_lock():
            overlay = self._overlay()
            _, revision, catalog = self._catalog()
            if revision != catalog_pin:
                raise ProfileEditConflict(
                    "Model catalog changed; reload before reverting"
                )
            entry = self._entry(catalog, model)
            store, record, current, _, config = self._state(model, entry, overlay)
            if record is None:
                raise ProfileEditConflict(
                    "No managed profile history exists for this model"
                )
            self._owned_history(store, record)
            if current != expected:
                raise ProfileEditConflict("Profile changed; reload before reverting")
            if target not in record["history"]:
                raise ProfileEditConflict(
                    "Requested revision is not in this model's history"
                )
            if target == current:
                return self._result(model, record, previous=current, setting=None)
            try:
                target_raw = store.read(target)
            except versions.ProfileVersionError as error:
                raise ProfileEditConflict(
                    "Requested revision is not retained for this model"
                ) from error
            target_config = _json_object(target_raw, "Managed profile revision")
            capability = self._capability(config)
            if capability is None:
                raise ProfileEditDenied(
                    "Profile does not declare an editable sampling capability"
                )
            if _normalized(target_config, capability) != _normalized(
                config, capability
            ):
                raise ProfileEditConflict(
                    "Requested revision changes a protected profile field"
                )
            self._validate(config, target_raw, model)
            _, latest, _ = self._catalog()
            if latest != catalog_pin:
                raise ProfileEditConflict(
                    "Model catalog changed during revert; nothing was activated"
                )
            updated_record = {**record, "current": target}
            updated = {
                **overlay,
                "models": {**overlay["models"], model: updated_record},
            }
            self._write_overlay(updated)
            return self._result(model, updated_record, previous=current, setting=None)
