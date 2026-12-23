"""Admin generator profiles match one URL/revision and reject changed tool bytes."""

import hashlib
import json

import pytest

from processorci.generator_profiles import select_generator_profile


def test_exact_generator_profile_and_pin_drift(tmp_path):
    state = tmp_path / "state"
    admin = state / "admin"
    admin.mkdir(parents=True)
    java = tmp_path / "jdk" / "bin" / "java"
    java.parent.mkdir(parents=True)
    java.write_bytes(b"java")
    sbt = tmp_path / "sbt"
    sbt.write_bytes(b"sbt")
    mirror = tmp_path / "mirror"
    mirror.mkdir()
    repositories = tmp_path / "sbt.repositories"
    repositories.write_text("[repositories]\nlocal: file:/mirror\n")
    manifest = tmp_path / "tools.json"
    manifest.write_text(json.dumps({
        "executables": {
            "java": {"path": str(java), "sha256": hashlib.sha256(java.read_bytes()).hexdigest()},
            "sbt": {"path": str(sbt), "sha256": hashlib.sha256(sbt.read_bytes()).hexdigest()},
        },
        "java_home": str(java.parent.parent), "maven_repository": mirror.as_uri(),
        "sbt_repositories": str(repositories),
    }))
    revision = "1" * 40
    catalog = admin / "generator-profiles.json"
    catalog.write_text(json.dumps({"schema_version": 1, "profiles": [{
        "repository": "https://github.com/example/core",
        "source_revision": revision, "manifest": str(manifest),
        "sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "top_module": "core", "max_candidates": 1,
    }]}))
    selected = select_generator_profile(state, "https://github.com/Example/Core.git", revision)
    assert selected is not None and selected.top_module == "core"
    assert select_generator_profile(state, "https://github.com/example/core", "2" * 40) is None

    sbt.write_bytes(b"changed")
    with pytest.raises(ValueError, match="executable bytes changed"):
        select_generator_profile(state, "https://github.com/example/core", revision)
