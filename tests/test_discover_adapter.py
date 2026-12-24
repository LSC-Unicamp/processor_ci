"""The onboarding adapter must never promote stale or unpinned Discover output."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from processorci.adapters.discover import run_discover


def _source(tmp_path: Path) -> Path:
    source = tmp_path / "source"
    source.mkdir()
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    subprocess.run(["git", "-C", str(source), "config", "user.email", "test@example.invalid"], check=True)
    subprocess.run(["git", "-C", str(source), "config", "user.name", "Test"], check=True)
    (source / "top.v").write_text("module top(); endmodule\n")
    subprocess.run(["git", "-C", str(source), "add", "top.v"], check=True)
    subprocess.run(["git", "-C", str(source), "commit", "-qm", "source"], check=True)
    return source


def _fake_cli(tmp_path: Path) -> Path:
    script = tmp_path / "fake_discover.py"
    script.write_text('''
import argparse, hashlib, json, os, pathlib, subprocess, sys
p = argparse.ArgumentParser()
for flag in ("processor-url", "local-repo", "config-path", "core-name", "max-candidates", "run-timeout", "output-mode", "result-version"):
    p.add_argument("--" + flag, required=True)
p.add_argument("--generator-tools")
p.add_argument("--top-module")
a = p.parse_args()
out = pathlib.Path(a.config_path)
out.mkdir(parents=True)
revision = subprocess.check_output(["git", "-C", a.local_repo, "rev-parse", "HEAD"], text=True).strip()
mode = os.environ.get("FAKE_DISCOVER_MODE", "validated")
chosen_top = "top" if mode == "fallback" else (a.top_module or "top")
if mode == "blocked":
    report = {"source_revision": revision, "final_status": "blocked", "source_dirty": False}
    status, exit_code, config_path = "blocked", 11, None
else:
    config = {"kind": "core-config", "repository": a.processor_url, "source_revision": revision,
              "schema_version": "1.1.0", "config_key": a.core_name, "source_sets": {"files": ["top.v"]},
              "elaboration": {"top": chosen_top}}
    config_path = out / (a.core_name + ".json")
    config_path.write_text(json.dumps(config))
    digest = hashlib.sha256(config_path.read_bytes()).hexdigest()
    report = {"source_revision": revision, "final_status": "success", "source_dirty": False,
              "source_pin_reusable": True,
              "successful_candidate": {"candidate_id": "a" * 64, "top_module": chosen_top},
              "candidates": [{"top_module": "top"}, {"top_module": "other"}],
              "canonical_config_artifact": {"path": config_path.name, "sha256": digest}}
    status, exit_code = "validated", 0
if mode == "wrong_revision": report["source_revision"] = "0" * 40
report_path = out / "report.json"
report_path.write_text(json.dumps(report))
if mode == "outside_path":
    config_path = pathlib.Path(a.local_repo) / "top.v"
envelope = {"status": status, "validation_level": "compilation_success" if config_path else "none",
            "selected_candidate_id": "a" * 64 if config_path else None,
            "canonical_config_path": str(config_path) if config_path else None,
            "report_path": str(report_path), "stop_reason": "none", "diagnostic_count": 0,
            "result_schema_version": "1.0"}
print(json.dumps(envelope))
print("source checked", file=sys.stderr)
sys.exit(exit_code)
''')
    return script


def test_validated_result_is_bound_to_source_and_saved_artifacts(tmp_path):
    source = _source(tmp_path)
    result = run_discover(
        repository_url="https://github.com/example/core", source_root=source,
        output_root=tmp_path / "attempt", component_root=tmp_path,
        core_name="core", command=[sys.executable, str(_fake_cli(tmp_path))],
    )
    assert result.status == "validated", result.reason
    assert result.config_path and result.report_path
    assert result.config_sha256 and result.report_sha256
    assert result.source_revision == json.loads(Path(result.report_path).read_text())["source_revision"]
    assert "source checked" in Path(result.stderr_path).read_text()
    assert result.as_dict()["argv"][-2:] == ["--result-version", "1.0"]
    assert result.selected_top_module == "top"
    assert result.candidate_top_modules == ("top", "other")


@pytest.mark.parametrize("mode,expected", [
    ("blocked", "blocked"),
    ("wrong_revision", "invalid_result"),
    ("outside_path", "invalid_result"),
])
def test_no_unverified_config_is_promoted(tmp_path, monkeypatch, mode, expected):
    source = _source(tmp_path)
    monkeypatch.setenv("FAKE_DISCOVER_MODE", mode)
    result = run_discover(
        repository_url="https://github.com/example/core", source_root=source,
        output_root=tmp_path / "attempt", component_root=tmp_path,
        core_name="core", command=[sys.executable, str(_fake_cli(tmp_path))],
    )
    assert result.status == expected
    assert result.config_path is None
    assert Path(result.stdout_path).is_file()


def test_pinned_generator_profile_is_forwarded_from_private_snapshot(tmp_path):
    from processorci.generator_profiles import GeneratorProfile
    import hashlib

    source = _source(tmp_path)
    manifest = tmp_path / "tools.json"
    manifest.write_text('{"pinned": true}\n')
    digest = hashlib.sha256(manifest.read_bytes()).hexdigest()
    selected = GeneratorProfile(manifest, digest, "a" * 64, "top", 1)
    result = run_discover(
        repository_url="https://github.com/example/core", source_root=source,
        output_root=tmp_path / "attempt", component_root=tmp_path,
        core_name="core", command=[sys.executable, str(_fake_cli(tmp_path))],
        generator_profile=selected,
    )
    assert result.status == "validated", result.reason
    assert result.argv[-4:] == ("--generator-tools", str(tmp_path / "attempt" / "generator-tools.json"),
                                "--top-module", "top")
    assert (tmp_path / "attempt" / "generator-tools.json").read_bytes() == manifest.read_bytes()


def test_requested_top_cannot_fall_back_to_another_candidate(tmp_path, monkeypatch):
    source = _source(tmp_path)
    command = [sys.executable, str(_fake_cli(tmp_path))]
    requested = run_discover(
        repository_url="https://github.com/example/core", source_root=source,
        output_root=tmp_path / "requested", component_root=tmp_path,
        core_name="core", command=command, top_module="other",
    )
    assert requested.status == "validated"
    assert requested.selected_top_module == "other"
    assert requested.argv[-2:] == ("--top-module", "other")

    monkeypatch.setenv("FAKE_DISCOVER_MODE", "fallback")
    fallback = run_discover(
        repository_url="https://github.com/example/core", source_root=source,
        output_root=tmp_path / "fallback", component_root=tmp_path,
        core_name="core", command=command, top_module="other",
    )
    assert fallback.status == "blocked"
    assert fallback.config_path is None
    assert fallback.selected_top_module == "top"
    assert fallback.candidate_top_modules == ("top", "other")
    assert fallback.report_path is not None
