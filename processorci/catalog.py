"""Read the sealed, versioned reference configurations by exact name."""

from __future__ import annotations

import csv
from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re
import subprocess
from typing import Any

from processorci.repository import RepositoryError, canonical_repository_url


DEFAULT_CATALOG = "rvbench-v1.0-correction5-8653260"
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]*\Z")
_SHA40 = re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class CatalogEntry:
    catalog_id: str
    config_key: str
    config_path: Path
    config_sha256: str
    repository: str
    core_key: str | None
    source_revision: str
    top_module: str
    wrapper_status: str
    patch_required: bool

    @property
    def ref(self) -> str:
        return f"{self.catalog_id}:{self.config_key}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "ref": self.ref, "config_key": self.config_key,
            "config_path": str(self.config_path), "config_sha256": self.config_sha256,
            "repository": self.repository, "core_key": self.core_key,
            "source_revision": self.source_revision, "top_module": self.top_module,
            "wrapper_status": self.wrapper_status,
            "patch_required": self.patch_required,
        }


class Catalog:
    def __init__(self, repository_root: Path, catalog_id: str = DEFAULT_CATALOG):
        if not _NAME.fullmatch(catalog_id):
            raise ValueError("invalid catalog ID")
        root = Path(repository_root).resolve(strict=True)
        directory = root / "configs" / catalog_id
        wrapper_root = root / "wrappers" / catalog_id
        if not directory.is_dir() or not wrapper_root.is_dir():
            raise ValueError("catalog is unavailable")
        # Catalog identity is the committed ProcessorCI reference, not a
        # mutable working-tree manifest. Byte pins below cover every entry.
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all",
             "--", str(directory.relative_to(root)), str(wrapper_root.relative_to(root))],
            capture_output=True, text=True, check=False, timeout=20,
        )
        if status.returncode or status.stdout.strip():
            raise ValueError("catalog differs from its selected Git revision")
        self.repository_root = root
        self.catalog_id = catalog_id
        self.directory = directory
        self.wrapper_root = wrapper_root
        manifest = json.loads((directory / "catalog.json").read_bytes())
        edition = json.loads((directory / "edition.json").read_bytes())
        selection = json.loads((directory / "selection.json").read_bytes())
        if (manifest.get("schema_version") != 1
                or manifest.get("source", {}).get("edition") != edition.get("edition")
                or manifest["source"].get("correction") != edition.get("correction")
                or manifest["source"].get("edition_identity") != edition.get("identity")
                or not isinstance(selection.get("config_keys"), list)
                or not isinstance(manifest.get("configs"), list)
                or [row.get("config_key") for row in manifest["configs"]]
                    != selection["config_keys"]):
            raise ValueError("catalog manifest and sealed selection disagree")
        keys = selection["config_keys"]
        if len(keys) != len(set(keys)) or any(
                not isinstance(key, str) or not _NAME.fullmatch(key) for key in keys):
            raise ValueError("catalog config keys are invalid or duplicated")

        def checked(record: dict, *, edition_input: bool = True) -> Path:
            if not isinstance(record, dict) or set(record) != {"path", "sha256", "source_path"}:
                raise ValueError("catalog file record is malformed")
            relative = Path(record["path"])
            if relative.is_absolute() or ".." in relative.parts:
                raise ValueError("catalog file path is unsafe")
            path = root / relative
            if path.is_symlink() or not path.is_file() or not path.resolve(strict=True).is_relative_to(root):
                raise ValueError("catalog file is missing or unsafe")
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            if digest != record["sha256"]:
                raise ValueError(f"catalog file changed: {relative}")
            if edition_input and edition["inputs"]["files"].get(record["source_path"]) != digest:
                raise ValueError(f"catalog file differs from sealed edition: {relative}")
            return path

        checked(manifest["source"]["edition_file"], edition_input=False)
        checked(manifest["source"]["selection"])
        lock_path = checked(manifest["source"]["core_lock"])
        lock: dict[str, dict[str, str]] = {}
        with lock_path.open(newline="", encoding="utf-8") as stream:
            for row in csv.DictReader(stream):
                for name in row["config_files"].split(";"):
                    if name in lock:
                        raise ValueError("catalog lock has duplicate config filename")
                    lock[name] = row

        entries = []
        for row in manifest["configs"]:
            key = row["config_key"]
            config_path = checked(row["config"])
            if (config_path != directory / "cores" / f"{key}.json"
                    or row["config"]["source_path"] != f"config/cores/{key}.json"):
                raise ValueError("catalog config path differs from selected key")
            raw = json.loads(config_path.read_bytes())
            if not isinstance(raw, dict) or not isinstance(raw.get("repository"), str):
                raise ValueError("catalog core config is malformed")
            top = raw.get("top_module")
            if not isinstance(top, str) or not top:
                raise ValueError("catalog core has no top module")
            for item in row["wrappers"] + row["review_metadata"]:
                checked(item)
            source_row = lock.get(f"{key}.json")
            if source_row is None or not _SHA40.fullmatch(source_row["commit_hash"]):
                raise ValueError("catalog core lacks a locked source revision")
            try:
                canonical, core_key = canonical_repository_url(raw["repository"])
                locked, _ = canonical_repository_url(source_row["repository_url"])
                if canonical != locked:
                    raise ValueError("catalog core and source lock disagree")
            except RepositoryError:
                canonical, core_key = raw["repository"], None
                if canonical != source_row["repository_url"]:
                    raise ValueError("unsupported repository differs from source lock")
            entries.append(CatalogEntry(
                catalog_id, key, config_path, row["config"]["sha256"],
                canonical, core_key, source_row["commit_hash"], top,
                row["rvbench_wrapper_validation"]["status"],
                bool(source_row["patch_file"]),
            ))
        for item in manifest["shared_wrapper_files"]:
            checked(item)
        if len(entries) != manifest["config_count"]:
            raise ValueError("catalog count differs from selected entries")
        self.entries = tuple(entries)
        self.by_key = {entry.config_key: entry for entry in entries}
        self.manifest_sha256 = hashlib.sha256((directory / "catalog.json").read_bytes()).hexdigest()

    def get(self, key: str) -> CatalogEntry:
        try:
            return self.by_key[key]
        except KeyError as exc:
            raise ValueError(f"unknown catalog config: {key}") from exc

    def select(self, *, config_key: str | None = None,
               core: str | None = None, all_configs: bool = False,
               all_profiles: bool = False) -> tuple[CatalogEntry, ...]:
        if sum((config_key is not None, core is not None, all_configs)) != 1:
            raise ValueError("select exactly one config, core or all")
        if all_profiles and core is None:
            raise ValueError("all-profiles requires core selection")
        if config_key is not None:
            return (self.get(config_key),)
        if all_configs:
            return self.entries
        assert core is not None
        try:
            canonical, selected_key = canonical_repository_url(core)
        except RepositoryError:
            canonical = None
            selected_key = core.lower()
        matches = tuple(entry for entry in self.entries if
                        entry.repository == canonical or entry.core_key == selected_key
                        or (entry.core_key and entry.core_key.split("/")[-1] == selected_key))
        if not matches:
            raise ValueError(f"no catalog config matches core: {core}")
        if len(matches) > 1 and not all_profiles:
            names = ", ".join(entry.config_key for entry in matches)
            raise ValueError(f"core has multiple configs; choose one or --all-profiles: {names}")
        return matches
