"""Selective write-set capture and restore for an authorized official Qwen4 trial.

This is an offline, stdlib-only tool. It does not discover or approve a write
set, start or stop an engine, import installed code, read log text, or perform
network access. A caller with separate live authorization supplies an explicit
allowed root, a private backup root outside both the allowed root and this
repository, and the exact target paths with their roles:

* ``--target PATH``: a regular file target; capture records presence/absence,
  exact bytes, size and SHA-256 in a verified private backup.
* ``--log PATH``: an append-only log target; capture records only presence and
  size, never content, and restore never truncates, rewrites or removes it.

Credential-looking filenames are refused before any read or write. Links,
reparse points, directories, duplicate targets and paths outside the allowed
root are refused. Restore preflights every target and every backup hash before
mutating anything, then restores each file target to its exact prior bytes or
absence and verifies it; logs are reported as untouched with before/after size
only.

Usage:
    python -B scripts/runtime/official_trial_writeset.py capture
        --allowed-root <owned-root> --backup-root <private-dir>
        (--target <path> | --log <path>)... --receipt <new-receipt.json>
    python -B scripts/runtime/official_trial_writeset.py restore
        --receipt <receipt.json> --allowed-root <owned-root>
        --backup-root <private-dir>

Exit codes: 0 succeeded, 1 unresolved/inconsistent state, 2 refused.
Output is one JSON object on stdout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import stat
import sys
from pathlib import Path

SCHEMA_VERSION = 1
REPO_ROOT = Path(__file__).resolve().parents[2]
DRIVE = re.compile(r"^[A-Za-z]:\\")
UNC = re.compile(r"^\\\\[^\\]+\\[^\\]+\\")
SAFE_BACKUP_NAME = re.compile(r"^[A-Za-z0-9._-]{1,128}\Z")
CREDENTIAL_PARTS = {
    "token",
    "secret",
    "secrets",
    "password",
    "passwd",
    "pass",
    "passphrase",
    "pwd",
    "credential",
    "credentials",
    "apikey",
    "api_key",
    "privatekey",
    "private_key",
    "key",
    "auth",
}
CREDENTIAL_SUFFIXES = {".env", ".pem", ".key", ".pfx", ".p12", ".kdbx"}
REPARSE_POINT = 0x400


class Refused(ValueError):
    """The requested path, root, receipt or state is unsafe or invalid."""


class Unresolved(ValueError):
    """An allowed read/write or consistency check failed."""


def _is_link_or_reparse(info: os.stat_result) -> bool:
    return bool(stat.S_ISLNK(info.st_mode)) or bool(
        getattr(info, "st_file_attributes", 0) & REPARSE_POINT
    )


def _plain_prefixes(path: Path) -> list[Path] | None:
    """Every prefix from the drive/share anchor down, or None if not plain."""
    text = str(path)
    match = DRIVE.match(text)
    anchor = text[:3] if match else None
    if anchor is None:
        match = UNC.match(text)
        anchor = match.group(0) if match else None
    if anchor is None:
        return None
    rest = text[len(anchor) :].replace("/", "\\").strip("\\")
    prefixes = [Path(anchor)]
    current = Path(anchor)
    for part in [piece for piece in rest.split("\\") if piece]:
        if part in (".", ".."):
            return None
        current = current / part
        prefixes.append(current)
    return prefixes


def _plain_ancestry(path: Path) -> bool:
    prefixes = _plain_prefixes(path)
    if prefixes is None:
        return False
    for prefix in prefixes:
        try:
            info = os.lstat(prefix)
        except OSError:
            return False
        if _is_link_or_reparse(info) or not stat.S_ISDIR(info.st_mode):
            return False
    return True


def _plain_file(path: Path) -> bool:
    prefixes = _plain_prefixes(path)
    if prefixes is None:
        return False
    for prefix in prefixes[:-1]:
        try:
            info = os.lstat(prefix)
        except OSError:
            return False
        if _is_link_or_reparse(info) or not stat.S_ISDIR(info.st_mode):
            return False
    try:
        info = os.lstat(path)
    except OSError:
        return False
    return stat.S_ISREG(info.st_mode) and not _is_link_or_reparse(info)


def _contained(path: Path, root: Path) -> bool:
    try:
        return path.resolve().is_relative_to(root.resolve())
    except (OSError, ValueError):
        return False


def _absolute(path: Path, label: str) -> Path:
    if not path.is_absolute():
        raise Refused(f"{label} must be an absolute path")
    prefixes = _plain_prefixes(path)
    if prefixes is None:
        raise Refused(f"{label} is not a plain absolute path")
    return path


def _sha256_file(path: Path) -> tuple[str, int]:
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def _check_credential_path(path: Path, allowed_root: Path) -> None:
    try:
        relative = path.resolve().relative_to(allowed_root)
    except (OSError, ValueError):
        raise Refused("target is outside the allowed root") from None
    lower_parts = [part.lower() for part in relative.parts]
    for part in lower_parts:
        if part in (".env",):
            raise Refused("credential-looking target path is refused")
        pieces = [piece for piece in re.split(r"[^a-z0-9]+", part) if piece]
        if any(piece in CREDENTIAL_PARTS for piece in pieces):
            raise Refused("credential-looking target path is refused")
        if any(part.endswith(suffix) for suffix in CREDENTIAL_SUFFIXES):
            raise Refused("credential-looking target path is refused")


def _require_allowed_root(raw: str | os.PathLike) -> Path:
    root = _absolute(Path(raw), "allowed root")
    if not _plain_ancestry(root):
        raise Refused("allowed root must be an existing plain directory")
    return root.resolve()


def _require_backup_root(raw: str | os.PathLike, allowed_root: Path) -> Path:
    root = _absolute(Path(raw), "backup root")
    if not _plain_ancestry(root):
        raise Refused("backup root must be an existing plain directory")
    resolved = root.resolve()
    if _contained(resolved, allowed_root):
        raise Refused("backup root must be outside the allowed root")
    if _contained(resolved, REPO_ROOT):
        raise Refused("backup root must be outside the repository")
    return resolved


def _require_target(path_raw: str, allowed_root: Path, label: str) -> Path:
    path = _absolute(Path(path_raw), label)
    if not _contained(path, allowed_root):
        raise Refused(f"{label} is outside the allowed root")
    _check_credential_path(path, allowed_root)
    # Validate every existing ancestor from the anchor down. Missing leaf is
    # allowed only for the announced target itself.
    prefixes = _plain_prefixes(path)
    if prefixes is None:
        raise Refused(f"{label} is not a plain absolute path")
    for prefix in prefixes[:-1]:
        try:
            info = os.lstat(prefix)
        except OSError as error:
            raise Refused(f"{label} has a missing ancestor") from error
        if _is_link_or_reparse(info) or not stat.S_ISDIR(info.st_mode):
            raise Refused(f"{label} has a non-plain ancestor")
    try:
        info = os.lstat(path)
    except FileNotFoundError:
        return path.resolve()
    except OSError as error:
        raise Refused(f"{label} cannot be inspected") from error
    if _is_link_or_reparse(info):
        raise Refused(f"{label} is a link or reparse point")
    if stat.S_ISDIR(info.st_mode):
        raise Refused(f"{label} is a directory")
    if not stat.S_ISREG(info.st_mode):
        raise Refused(f"{label} is not a regular file")
    return path.resolve()


def _parse_targets(
    file_paths: list[str], log_paths: list[str], allowed_root: Path
) -> list[tuple[Path, str]]:
    targets: list[tuple[Path, str]] = []
    seen: set[str] = set()
    for role, values in (("file", file_paths), ("log", log_paths)):
        for raw in values:
            path = _require_target(
                raw, allowed_root, "target" if role == "file" else "log target"
            )
            key = os.path.normcase(str(path))
            if key in seen:
                raise Refused("duplicate target path")
            seen.add(key)
            targets.append((path, role))
    if not targets:
        raise Refused("at least one --target or --log is required")
    return sorted(targets, key=lambda item: os.path.normcase(str(item[0])))


def _copy_to_new_backup(source: Path, backup_path: Path) -> tuple[str, int]:
    """Copy exact bytes into a new file, hashing as copied; never follow source links."""
    if not _plain_file(source):
        raise Refused("a file target is no longer a plain regular file")
    digest = hashlib.sha256()
    size = 0
    try:
        handle_out = backup_path.open("xb")
    except FileExistsError as error:
        raise Refused("backup file already exists") from error
    try:
        with handle_out, source.open("rb") as handle_in:
            for chunk in iter(lambda: handle_in.read(1 << 20), b""):
                digest.update(chunk)
                handle_out.write(chunk)
                size += len(chunk)
    except OSError as error:
        try:
            backup_path.unlink()
        except OSError:
            pass
        raise Unresolved(f"backup copy failed: {type(error).__name__}") from error
    return digest.hexdigest(), size


def capture(
    allowed_root_raw: str,
    backup_root_raw: str,
    file_paths: list[str],
    log_paths: list[str],
    receipt_raw: str,
) -> dict:
    allowed_root = _require_allowed_root(allowed_root_raw)
    backup_root = _require_backup_root(backup_root_raw, allowed_root)
    receipt = _absolute(Path(receipt_raw), "receipt")
    if _contained(receipt, allowed_root):
        raise Refused("receipt must be outside the allowed root")
    if not _plain_ancestry(receipt.parent):
        raise Refused("receipt parent must be an existing plain directory")
    if receipt.exists():
        raise Refused("receipt path already exists")
    targets = _parse_targets(file_paths, log_paths, allowed_root)

    plan: list[dict] = []
    for index, (path, role) in enumerate(targets):
        try:
            info = os.lstat(path)
            exists = True
        except FileNotFoundError:
            exists = False
            info = None
        if role == "log":
            if exists and (not stat.S_ISREG(info.st_mode) or _is_link_or_reparse(info)):
                raise Refused("log target is not a plain regular file")
            plan.append(
                {
                    "path": str(path),
                    "role": "log",
                    "prior_state": "present" if exists else "absent",
                    "size": info.st_size if exists else None,
                    "sha256": None,
                    "backup": None,
                }
            )
            continue
        if not exists:
            plan.append(
                {
                    "path": str(path),
                    "role": "file",
                    "prior_state": "absent",
                    "size": None,
                    "sha256": None,
                    "backup": None,
                }
            )
            continue
        sha, size = _sha256_file(path)
        backup_name = f"{index:03d}-{sha[:16]}.bin"
        plan.append(
            {
                "path": str(path),
                "role": "file",
                "prior_state": "present",
                "size": size,
                "sha256": sha,
                "backup": {
                    "name": backup_name,
                    "size": size,
                    "sha256": sha,
                },
            }
        )

    created: list[Path] = []
    try:
        for row in plan:
            if row["role"] != "file" or row["prior_state"] != "present":
                continue
            backup_path = backup_root / row["backup"]["name"]
            sha, size = _copy_to_new_backup(Path(row["path"]), backup_path)
            created.append(backup_path)
            if sha != row["sha256"] or size != row["size"]:
                raise Unresolved("a target changed while being backed up")
            backup_sha, backup_size = _sha256_file(backup_path)
            if backup_sha != row["sha256"] or backup_size != row["size"]:
                raise Unresolved("backup bytes do not match the captured target")
        report = {
            "schema_version": SCHEMA_VERSION,
            "tool": "official_trial_writeset.capture.v1",
            "allowed_root": str(allowed_root),
            "backup_root": str(backup_root),
            "targets": plan,
            "log_content_read": False,
        }
        try:
            with receipt.open("x", encoding="utf-8", newline="\n") as handle:
                json.dump(report, handle, indent=1, sort_keys=True)
                handle.write("\n")
        except FileExistsError as error:
            raise Refused("receipt path already exists") from error
        return {"status": "captured", **report}
    except Exception:
        for backup_path in created:
            try:
                backup_path.unlink()
            except OSError:
                pass
        raise


def _load_receipt(
    receipt_raw: str, allowed_root: Path, backup_root: Path
) -> list[dict]:
    receipt = _absolute(Path(receipt_raw), "receipt")
    if not _plain_file(receipt):
        raise Refused("receipt must be a plain regular file")
    try:
        data = json.loads(receipt.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise Unresolved("receipt cannot be read as JSON") from error
    if not isinstance(data, dict):
        raise Refused("receipt is not a JSON object")
    if data.get("schema_version") != SCHEMA_VERSION:
        raise Refused("receipt schema version is not supported")
    if data.get("tool") != "official_trial_writeset.capture.v1":
        raise Refused("receipt tool identity is not supported")
    if data.get("allowed_root") != str(allowed_root):
        raise Refused("receipt allowed root differs from the supplied allowed root")
    if data.get("backup_root") != str(backup_root):
        raise Refused("receipt backup root differs from the supplied backup root")
    if data.get("log_content_read") is not False:
        raise Refused("receipt does not declare log content unread")
    targets = data.get("targets")
    if not isinstance(targets, list) or not targets:
        raise Refused("receipt has no targets")
    verified: list[dict] = []
    seen: set[str] = set()
    for row in targets:
        if not isinstance(row, dict):
            raise Refused("receipt target is not an object")
        path_raw = row.get("path")
        role = row.get("role")
        prior = row.get("prior_state")
        if not isinstance(path_raw, str):
            raise Refused("receipt target path is not a string")
        if role not in ("file", "log"):
            raise Refused("receipt target role is invalid")
        if prior not in ("present", "absent"):
            raise Refused("receipt target prior state is invalid")
        path = _require_target(path_raw, allowed_root, "receipt target")
        key = os.path.normcase(str(path))
        if key in seen:
            raise Refused("receipt contains a duplicate target")
        seen.add(key)
        size = row.get("size")
        sha = row.get("sha256")
        if size is not None and (
            isinstance(size, bool) or not isinstance(size, int) or size < 0
        ):
            raise Refused("receipt target size is invalid")
        if sha is not None and (
            not isinstance(sha, str) or not re.fullmatch(r"[0-9a-f]{64}", sha)
        ):
            raise Refused("receipt target sha256 is invalid")
        backup = row.get("backup")
        if role == "log":
            if sha is not None or backup is not None:
                raise Refused("receipt log target must not carry content hashes")
        elif prior == "present":
            if not isinstance(backup, dict):
                raise Refused("receipt file target lacks a backup record")
            name = backup.get("name")
            if not isinstance(name, str) or not SAFE_BACKUP_NAME.fullmatch(name):
                raise Refused("receipt backup name is invalid")
            if sha is None or size is None:
                raise Refused("receipt present file lacks size or sha256")
            if backup.get("sha256") != sha or backup.get("size") != size:
                raise Refused("receipt backup metadata differs from the target pin")
            backup_path = backup_root / name
            if not _plain_file(backup_path):
                raise Refused("a backup file is missing or not plain")
            backup_sha, backup_size = _sha256_file(backup_path)
            if backup_sha != sha or backup_size != size:
                raise Refused("a backup file does not match its recorded bytes")
        else:
            if sha is not None or size is not None or backup is not None:
                raise Refused("receipt absent file target carries unexpected state")
        verified.append(row)
    return verified


def _restore_one_file(row: dict, allowed_root: Path, backup_root: Path) -> dict:
    path = _require_target(row["path"], allowed_root, "target")
    if row["prior_state"] == "absent":
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            return {
                "path": str(path),
                "role": "file",
                "prior_state": "absent",
                "status": "absent",
            }
        if _is_link_or_reparse(info) or not stat.S_ISREG(info.st_mode):
            raise Refused("a created target became a non-plain object")
        try:
            path.unlink()
        except OSError as error:
            raise Unresolved(
                f"could not remove a created target: {type(error).__name__}"
            ) from error
        if path.exists():
            raise Unresolved("created target still exists after removal")
        return {
            "path": str(path),
            "role": "file",
            "prior_state": "absent",
            "status": "removed_created_path",
        }

    backup_path = backup_root / row["backup"]["name"]
    sha, size = _sha256_file(backup_path)
    if sha != row["sha256"] or size != row["size"]:
        raise Refused("backup bytes changed before restore")
    temp = path.with_name(f".{path.name}.writeset-restore-{os.getpid()}")
    if temp.exists():
        raise Refused("restore temporary path already exists")
    try:
        digest = hashlib.sha256()
        total = 0
        with temp.open("xb") as handle_out, backup_path.open("rb") as handle_in:
            for chunk in iter(lambda: handle_in.read(1 << 20), b""):
                digest.update(chunk)
                handle_out.write(chunk)
                total += len(chunk)
        if digest.hexdigest() != row["sha256"] or total != row["size"]:
            raise Unresolved("copied restore bytes do not match the backup pin")
        if not _plain_ancestry(path.parent):
            raise Refused("target parent is no longer a plain directory")
        try:
            info = os.lstat(path)
        except FileNotFoundError:
            info = None
        if info is not None and (
            _is_link_or_reparse(info) or not stat.S_ISREG(info.st_mode)
        ):
            raise Refused("target became a non-plain object before restore")
        try:
            os.replace(temp, path)
        except OSError as error:
            raise Unresolved(
                f"restore replace failed: {type(error).__name__}"
            ) from error
        if not _plain_file(path):
            raise Unresolved("restored target is not a plain regular file")
        restored_sha, restored_size = _sha256_file(path)
        if restored_sha != row["sha256"] or restored_size != row["size"]:
            raise Unresolved("restored target does not match the captured bytes")
        return {
            "path": str(path),
            "role": "file",
            "prior_state": "present",
            "status": "restored",
            "size": row["size"],
            "sha256": row["sha256"],
        }
    finally:
        try:
            if temp.exists():
                temp.unlink()
        except OSError:
            pass


def _check_log_target(row: dict, allowed_root: Path, *, apply: bool) -> dict:
    path = _require_target(row["path"], allowed_root, "log target")
    try:
        info = os.lstat(path)
        exists = True
    except FileNotFoundError:
        exists = False
        info = None
    if exists and (not stat.S_ISREG(info.st_mode) or _is_link_or_reparse(info)):
        raise Refused("log target is not a plain regular file")
    current_size = info.st_size if exists else None
    prior_size = row.get("size")
    if prior_size is not None and (current_size is None or current_size < prior_size):
        raise Refused("log target shrank or disappeared; logs are never rewritten")
    if row["prior_state"] == "present" and prior_size is None:
        raise Refused("receipt present log lacks a prior size")
    if row["prior_state"] == "absent" and prior_size is not None:
        raise Refused("receipt absent log carries a size")
    return {
        "path": str(path),
        "role": "log",
        "prior_state": row["prior_state"],
        "status": "log_untouched" if apply else "log_checked",
        "prior_size": prior_size,
        "current_size": current_size,
        "content_read": False,
    }


def restore(
    receipt_raw: str,
    allowed_root_raw: str,
    backup_root_raw: str,
) -> dict:
    allowed_root = _require_allowed_root(allowed_root_raw)
    backup_root = _require_backup_root(backup_root_raw, allowed_root)
    targets = _load_receipt(receipt_raw, allowed_root, backup_root)

    # Full preflight before any mutation: every target path, backup hash and
    # log monotonicity check must pass first.
    for row in targets:
        if row["role"] == "log":
            _check_log_target(row, allowed_root, apply=False)
        else:
            _require_target(row["path"], allowed_root, "target")
            if row["prior_state"] == "present":
                backup_path = backup_root / row["backup"]["name"]
                sha, size = _sha256_file(backup_path)
                if sha != row["sha256"] or size != row["size"]:
                    raise Refused("backup bytes changed before restore")

    results: list[dict] = []
    for row in targets:
        if row["role"] == "log":
            results.append(_check_log_target(row, allowed_root, apply=True))
        else:
            results.append(_restore_one_file(row, allowed_root, backup_root))
    return {
        "status": "restored",
        "allowed_root": str(allowed_root),
        "backup_root": str(backup_root),
        "targets": results,
        "log_content_read": False,
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    subparsers = parser.add_subparsers(dest="command", required=True)
    capture_parser = subparsers.add_parser("capture")
    capture_parser.add_argument("--allowed-root", required=True)
    capture_parser.add_argument("--backup-root", required=True)
    capture_parser.add_argument("--target", action="append", default=[])
    capture_parser.add_argument("--log", action="append", default=[])
    capture_parser.add_argument("--receipt", required=True)
    restore_parser = subparsers.add_parser("restore")
    restore_parser.add_argument("--receipt", required=True)
    restore_parser.add_argument("--allowed-root", required=True)
    restore_parser.add_argument("--backup-root", required=True)
    arguments = parser.parse_args(argv)
    try:
        if arguments.command == "capture":
            report = capture(
                arguments.allowed_root,
                arguments.backup_root,
                arguments.target,
                arguments.log,
                arguments.receipt,
            )
        else:
            report = restore(
                arguments.receipt,
                arguments.allowed_root,
                arguments.backup_root,
            )
    except Refused as error:
        print(json.dumps({"status": "refused", "reason": str(error)}, indent=1))
        return 2
    except Unresolved as error:
        print(json.dumps({"status": "unresolved", "reason": str(error)}, indent=1))
        return 1
    except (OSError, ValueError) as error:
        print(
            json.dumps(
                {"status": "unresolved", "reason": f"{type(error).__name__}: {error}"},
                indent=1,
            )
        )
        return 1
    print(json.dumps(report, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
