"""Small durable registry for moving upstream core revisions."""

from __future__ import annotations

import copy
import fcntl
import json
import os
from pathlib import Path
import tempfile

from processorci.repository import RepositoryRevision


class RegistryError(RuntimeError):
    pass


class CoreRegistry:
    """One JSON index; all updates are serialized and atomically replaced."""

    def __init__(self, path: Path):
        self.path = Path(path)

    def _read(self) -> dict:
        if not self.path.exists():
            return {"schema_version": 1, "cores": {}}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, ValueError) as exc:
            raise RegistryError("registry cannot be read") from exc
        if (not isinstance(data, dict) or data.get("schema_version") != 1
                or not isinstance(data.get("cores"), dict)):
            raise RegistryError("unsupported registry schema")
        return data

    def _write(self, data: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=f".{self.path.name}.", dir=self.path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(data, stream, indent=2, sort_keys=True)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(name, self.path)
            directory_fd = os.open(self.path.parent, os.O_DIRECTORY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        finally:
            if os.path.exists(name):
                os.unlink(name)

    def _change(self, transform):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with (self.path.parent / f".{self.path.name}.lock").open("a+b") as handle:
            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            data = self._read()
            result = transform(data)
            self._write(data)
            return copy.deepcopy(result)

    def get(self, core_key: str) -> dict | None:
        """Read a snapshot of one core entry."""
        return copy.deepcopy(self._read()["cores"].get(core_key))

    def upsert_observed(self, revision: RepositoryRevision) -> dict:
        """Advance the observed branch tip while keeping every observed SHA."""
        def transform(data: dict) -> dict:
            entry = data["cores"].get(revision.core_key)
            if entry is None:
                entry = {
                    "url": revision.url,
                    "branch": revision.branch,
                    "observed_commit": revision.sha,
                    "tested_commit": None,
                    "last_qualified_commit": None,
                    "observed_history": [],
                    "config": None,
                }
                data["cores"][revision.core_key] = entry
            elif entry.get("url") != revision.url or entry.get("branch") != revision.branch:
                raise RegistryError("core identity or tracked branch changed")
            if revision.sha not in entry["observed_history"]:
                entry["observed_history"].append(revision.sha)
            entry["observed_commit"] = revision.sha
            return entry

        return self._change(transform)

    def attach_config(self, core_key: str, *, digest: str, path: str) -> dict:
        """Record the exact admitted config without rewriting it on a push."""
        if len(digest) != 64 or any(ch not in "0123456789abcdef" for ch in digest):
            raise RegistryError("invalid config digest")
        if not path:
            raise RegistryError("config path is missing")

        def transform(data: dict) -> dict:
            entry = data["cores"].get(core_key)
            if entry is None:
                raise RegistryError("unknown core")
            current = entry.get("config")
            if current is not None and current != {"digest": digest, "path": path}:
                raise RegistryError("config change needs a separate admitted version")
            entry["config"] = {"digest": digest, "path": path}
            return entry

        return self._change(transform)

    def admit_profile(self, core_key: str, profile: dict) -> dict:
        """Append one immutable validated profile without changing legacy config selection."""
        profile_id = profile.get("profile_id")
        if (not isinstance(profile_id, str) or len(profile_id) != 64
                or any(ch not in "0123456789abcdef" for ch in profile_id)):
            raise RegistryError("invalid profile ID")

        def transform(data: dict) -> dict:
            entry = data["cores"].get(core_key)
            if entry is None:
                raise RegistryError("profile core is not tracked")
            profiles = entry.setdefault("profiles", {})
            existing = profiles.get(profile_id)
            if existing is not None:
                if {key: value for key, value in existing.items() if key != "version"} != profile:
                    raise RegistryError("admitted profile identity differs")
                return existing
            admitted = {**profile, "version": len(profiles) + 1}
            profiles[profile_id] = admitted
            return admitted

        return self._change(transform)

    def mark_tested(self, core_key: str, sha: str, *, qualified: bool) -> dict:
        """Record completion without letting an older parallel job rewind state."""
        def transform(data: dict) -> dict:
            entry = data["cores"].get(core_key)
            if entry is None or sha not in entry.get("observed_history", []):
                raise RegistryError("revision was not observed")
            history = entry["observed_history"]
            tested = entry.get("tested_commit")
            if tested is None or history.index(sha) >= history.index(tested):
                entry["tested_commit"] = sha
            current = entry.get("last_qualified_commit")
            if qualified and (current is None or history.index(sha) >= history.index(current)):
                entry["last_qualified_commit"] = sha
            return entry

        return self._change(transform)
