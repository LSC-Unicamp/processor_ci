"""Bounded, content-addressed snapshots for user-supplied ProcessorCI inputs."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import stat
import tempfile
from typing import Any

from processorci.contracts import contract_api
from processorci.repository import canonical_repository_url
from processorci.scheduler.storage import atomic_json


_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_CONFIG_LIMIT = 8 * 1024 * 1024
_BUNDLE_LIMIT = 64 * 1024 * 1024
_BUNDLE_FILES = 256
_HDL = {".v", ".sv", ".vh", ".svh", ".vhd", ".vhdl"}


def _no_symlink_chain(path: Path) -> None:
    absolute = path.absolute()
    for item in (absolute, *absolute.parents):
        if item.is_symlink():
            raise ValueError(f"input path contains a symlink: {path}")


def _read_regular(path: Path, limit: int) -> bytes:
    _no_symlink_chain(path)
    try:
        handle = os.open(path, os.O_RDONLY | os.O_NOFOLLOW)
    except OSError as exc:
        raise ValueError(f"input file is unavailable: {path}") from exc
    try:
        before = os.fstat(handle)
        if not stat.S_ISREG(before.st_mode) or before.st_size > limit:
            raise ValueError(f"input file is not bounded and regular: {path}")
        with os.fdopen(handle, "rb", closefd=False) as stream:
            data = stream.read(limit + 1)
        after = os.fstat(handle)
        current = path.stat(follow_symlinks=False)
        if (len(data) > limit or len(data) != before.st_size
                or (before.st_dev, before.st_ino, before.st_size, before.st_mtime_ns,
                    before.st_ctime_ns) !=
                   (after.st_dev, after.st_ino, after.st_size, after.st_mtime_ns,
                    after.st_ctime_ns)
                or (after.st_dev, after.st_ino) != (current.st_dev, current.st_ino)):
            raise ValueError(f"input file changed while being copied: {path}")
        return data
    finally:
        os.close(handle)


def _publish(path: Path, data: bytes) -> None:
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if path.exists() or path.is_symlink():
        if path.is_symlink() or not path.is_file() or path.read_bytes() != data:
            raise ValueError("stored input snapshot differs from selected bytes")
        return
    handle, name = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temporary = Path(name)
    try:
        with os.fdopen(handle, "wb") as stream:
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        if path.exists() or path.is_symlink():
            if path.is_symlink() or path.read_bytes() != data:
                raise ValueError("stored input snapshot differs from selected bytes")
        else:
            os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def prepare_inputs(
    *, url: str, state_root: Path, config_path: Path | None = None,
    wrapper_bundle: Path | None = None, source_revision: str | None = None,
    top_module: str | None = None,
) -> dict[str, Any]:
    """Snapshot selected bytes and validate structure without claiming HDL behavior."""
    if config_path is None and wrapper_bundle is None:
        raise ValueError("select --config or --wrapper-bundle")
    repository, core_key = canonical_repository_url(url)
    if source_revision is not None and not _SHA40.fullmatch(source_revision):
        raise ValueError("source revision must be an exact 40-digit SHA")
    if top_module is not None and not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_$]*", top_module):
        raise ValueError("requested top module is invalid")
    config_bytes = None
    config_record = None
    if config_path is not None:
        config_bytes = _read_regular(Path(config_path), _CONFIG_LIMIT)
        try:
            raw = json.loads(config_bytes)
        except (ValueError, UnicodeError) as exc:
            raise ValueError("supplied config is not valid JSON") from exc
        document = contract_api().load_core(raw)
        selected_repository, _ = canonical_repository_url(document.raw["repository"])
        if selected_repository != repository:
            raise ValueError("supplied config repository differs from selected URL")
        selected_top = document.raw["elaboration"]["top"]
        if top_module is not None and selected_top != top_module:
            raise ValueError("requested top differs from supplied config")
        if (source_revision is not None and document.raw.get("source_revision") is not None
                and document.raw["source_revision"] != source_revision):
            raise ValueError("supplied config source revision differs from selected revision")
        config_record = {"sha256": hashlib.sha256(config_bytes).hexdigest(),
                         "bytes": len(config_bytes), "config_key": document.config_key,
                         "top_module": selected_top}
    bundle_records: list[dict[str, Any]] = []
    bundle_bytes: dict[str, bytes] = {}
    if wrapper_bundle is not None:
        root = Path(wrapper_bundle)
        _no_symlink_chain(root)
        if not root.is_dir():
            raise ValueError("wrapper bundle must be a directory")
        for item in sorted(root.rglob("*")):
            _no_symlink_chain(item)
            relative = item.relative_to(root).as_posix()
            if ".git" in Path(relative).parts:
                raise ValueError("wrapper bundle cannot contain Git metadata")
            if item.is_dir():
                continue
            if len(bundle_records) >= _BUNDLE_FILES:
                raise ValueError("wrapper bundle has too many files")
            data = _read_regular(item, _BUNDLE_LIMIT)
            bundle_bytes[relative] = data
            bundle_records.append({"path": relative,
                                   "sha256": hashlib.sha256(data).hexdigest(),
                                   "bytes": len(data)})
        if not bundle_records or not any(Path(row["path"]).suffix.lower() in _HDL
                                         for row in bundle_records):
            raise ValueError("wrapper bundle has no HDL source")
        if sum(row["bytes"] for row in bundle_records) > _BUNDLE_LIMIT:
            raise ValueError("wrapper bundle exceeds the size limit")
    identity = {"repository": repository, "core_key": core_key,
                "source_revision": source_revision, "requested_top": top_module,
                "config": config_record, "wrapper_bundle": bundle_records}
    snapshot_id = hashlib.sha256(json.dumps(identity, sort_keys=True,
                                            separators=(",", ":")).encode()).hexdigest()
    directory = Path(state_root).resolve() / "input-snapshots" / snapshot_id
    if config_bytes is not None:
        _publish(directory / "config.json", config_bytes)
    for name, data in bundle_bytes.items():
        _publish(directory / "wrapper" / name, data)
    manifest = {"schema_version": 1, "snapshot_id": snapshot_id, **identity,
                "admission": {"config": "schema_validated" if config_record else "absent",
                              "wrapper": "snapshot_only_pending_qualification"
                                         if bundle_records else "absent"}}
    manifest_path = directory / "manifest.json"
    if manifest_path.exists():
        if json.loads(manifest_path.read_bytes()) != manifest:
            raise ValueError("stored input manifest differs from selected inputs")
    else:
        atomic_json(manifest_path, manifest)
    return {"status": "snapshotted", "snapshot_id": snapshot_id,
            "manifest_path": str(manifest_path),
            "config_path": str(directory / "config.json") if config_record else None,
            "config_sha256": config_record["sha256"] if config_record else None,
            "wrapper_bundle_path": str(directory / "wrapper") if bundle_records else None,
            "admission": manifest["admission"]}


def verify_input_snapshot(manifest_path: Path) -> dict[str, Any]:
    """Recheck every retained user byte before a later workflow stage."""
    path = Path(manifest_path)
    if path.is_symlink() or not path.is_file():
        raise ValueError("input snapshot manifest is unavailable")
    raw = json.loads(path.read_bytes())
    if not isinstance(raw, dict) or raw.get("schema_version") != 1:
        raise ValueError("input snapshot manifest is malformed")
    identity = {key: raw.get(key) for key in
                ("repository", "core_key", "source_revision", "requested_top",
                 "config", "wrapper_bundle")}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    if raw.get("snapshot_id") != digest or path.parent.name != digest:
        raise ValueError("input snapshot identity differs")
    config = raw.get("config")
    if config is not None and (not isinstance(config, dict)
                               or not isinstance(config.get("sha256"), str)):
        raise ValueError("input config manifest is malformed")
    if config is not None:
        selected = _read_regular(path.parent / "config.json", _CONFIG_LIMIT)
        if hashlib.sha256(selected).hexdigest() != config.get("sha256"):
            raise ValueError("input config snapshot changed")
    bundle = raw.get("wrapper_bundle")
    if (not isinstance(bundle, list) or any(
            not isinstance(item, dict) or
            not isinstance(item.get("path"), str) or
            not isinstance(item.get("sha256"), str) or
            type(item.get("bytes")) is not int for item in bundle)):
        raise ValueError("input wrapper manifest is malformed")
    root = path.parent / "wrapper"
    if root.is_symlink():
        raise ValueError("input wrapper bundle changed to a symlink")
    paths = list(root.rglob("*")) if root.exists() else []
    if any(item.is_symlink() for item in paths):
        raise ValueError("input wrapper bundle contains a symlink")
    found = sorted(item.relative_to(root).as_posix() for item in paths
                   if not item.is_dir())
    expected = sorted(item["path"] for item in bundle)
    if found != expected:
        raise ValueError("input wrapper bundle files changed")
    for item in bundle:
        selected = _read_regular(root / item["path"], _BUNDLE_LIMIT)
        if (len(selected) != item["bytes"] or
                hashlib.sha256(selected).hexdigest() != item["sha256"]):
            raise ValueError("input wrapper bundle bytes changed")
    return raw
