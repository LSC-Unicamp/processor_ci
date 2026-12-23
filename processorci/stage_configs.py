"""Publish a source-pinned Perf view without changing the admitted core config."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile


_SHA1 = re.compile(r"[0-9a-f]{40}\Z")
_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_KEY = re.compile(r"[a-z0-9_.-]+/[a-z0-9_.-]+\Z")


@dataclass(frozen=True)
class PerfStageConfig:
    path: Path
    sha256: str
    admitted_config_sha256: str
    source_revision: str


def publish_perf_stage_config(
    state_root: Path, core_key: str, config_path: Path,
    config_sha256: str, source_revision: str,
) -> PerfStageConfig:
    """Write one immutable neutral view with the exact fetched source revision."""
    if (not _KEY.fullmatch(core_key) or not _SHA256.fullmatch(config_sha256)
            or not _SHA1.fullmatch(source_revision)):
        raise ValueError("Perf stage config identity is invalid")
    config = Path(config_path)
    if config.is_symlink() or not config.is_file():
        raise ValueError("admitted core config is unavailable")
    raw = config.read_bytes()
    if hashlib.sha256(raw).hexdigest() != config_sha256:
        raise ValueError("admitted core config changed before Perf")
    value = json.loads(raw)
    if not isinstance(value, dict) or value.get("kind") != "core-config":
        raise ValueError("admitted core config is not neutral")
    previous = value.get("source_revision")
    if previous is not None and previous != source_revision:
        raise ValueError("admitted source revision conflicts with Perf view")
    value["source_revision"] = source_revision
    encoded = (json.dumps(value, sort_keys=True, separators=(",", ":")) + "\n").encode()
    digest = hashlib.sha256(encoded).hexdigest()
    state = Path(state_root).resolve(strict=True)
    target = (state / "stage-configs" / core_key / config_sha256 /
              source_revision / "perf-core.json")
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.parent.resolve(strict=True).is_relative_to(state):
        raise ValueError("Perf stage config path escapes state")
    if target.exists() or target.is_symlink():
        if target.is_symlink() or not target.is_file() or target.read_bytes() != encoded:
            raise ValueError("published Perf stage config changed")
    else:
        fd, temporary = tempfile.mkstemp(prefix=".perf-core-", dir=target.parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(encoded)
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary, target)
        finally:
            Path(temporary).unlink(missing_ok=True)
    return PerfStageConfig(target, digest, config_sha256, source_revision)
