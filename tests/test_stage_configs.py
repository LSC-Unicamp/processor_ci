"""Perf receives a pinned view without rewriting Discover's admitted bytes."""

import hashlib
import json

import pytest

from processorci.stage_configs import publish_perf_stage_config


def test_perf_view_is_derived_and_immutable(tmp_path):
    config = tmp_path / "admitted.json"
    original = b'{"kind":"core-config","schema_version":"1.1.0"}\n'
    config.write_bytes(original)
    digest = hashlib.sha256(original).hexdigest()
    args = (tmp_path, "example/core", config, digest, "a" * 40)
    first = publish_perf_stage_config(*args)
    assert config.read_bytes() == original
    assert json.loads(first.path.read_text())["source_revision"] == "a" * 40
    assert hashlib.sha256(first.path.read_bytes()).hexdigest() == first.sha256
    assert publish_perf_stage_config(*args) == first
    first.path.write_text("changed\n")
    with pytest.raises(ValueError, match="published Perf stage config changed"):
        publish_perf_stage_config(*args)
