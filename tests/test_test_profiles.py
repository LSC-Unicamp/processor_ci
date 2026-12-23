"""A reviewed ISA pilot applies only to its exact source and config bytes."""

import hashlib
import json

import pytest

from processorci.test_profiles import select_test_isa_profile


def test_source_backed_assumption_rejects_stale_inputs(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    evidence = source / "generator.scala"
    evidence.write_text("new MulPlugin; new DivPlugin\n")
    digest = hashlib.sha256(evidence.read_bytes()).hexdigest()
    config_sha = "a" * 64
    admin = tmp_path / "admin"
    admin.mkdir()
    catalog = admin / "test-isa-profiles.json"
    row = {
        "repository": "https://github.com/example/core", "source_revision": "b" * 40,
        "config_sha256": config_sha, "march": "rv32im",
        "evidence_path": "generator.scala", "evidence_sha256": digest,
        "basis": "Reviewed generator selects the multiply and divide plugins.",
    }
    catalog.write_text(json.dumps({"schema_version": 1, "profiles": [row]}))
    choose = lambda: select_test_isa_profile(
        tmp_path, "https://github.com/example/core", "b" * 40,
        config_sha, source,
    )
    selected = choose()
    assert selected.march == "rv32im"
    assert selected.provenance == "source_backed_assumption"
    assert selected.evidence_sha256 == digest
    evidence.write_text("new MulPlugin\n")
    with pytest.raises(ValueError, match="evidence bytes changed"):
        choose()
    evidence.write_text("new MulPlugin; new DivPlugin\n")
    row["config_sha256"] = "c" * 64
    catalog.write_text(json.dumps({"schema_version": 1, "profiles": [row]}))
    with pytest.raises(ValueError, match="stale"):
        choose()
