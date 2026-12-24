"""Supplied bytes remain separate from freshly validated workflow evidence."""

import hashlib
import json
from pathlib import Path

import pytest

from processorci.adapters.discover import DiscoveryResult
from processorci.adapters.wrapper import WrapperHandoff
from processorci.input_intake import prepare_inputs, verify_input_snapshot
from processorci.repository import RepositoryRevision, SourceAssets
from processorci.workflow import onboard


ROOT = Path(__file__).resolve().parents[1]
URL = "https://github.com/acme/core.git"
SHA = "a" * 40


def _config() -> dict:
    return {"kind": "core-config", "schema_version": "1.1.0",
            "config_key": "core", "name": "core", "folder": "core",
            "repository": URL, "source_sets": {"files": ["core.v"]},
            "elaboration": {"top": "core"}}


def test_dry_input_snapshot_checks_config_and_wrapper_bytes(tmp_path):
    config = tmp_path / "config.json"
    config.write_text(json.dumps(_config()))
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "wrapper.sv").write_text("module wrapper; endmodule\n")
    result = prepare_inputs(url=URL, state_root=tmp_path / "state",
                            config_path=config, wrapper_bundle=bundle)
    assert Path(result["config_path"]).read_bytes() == config.read_bytes()
    assert (Path(result["wrapper_bundle_path"]) / "wrapper.sv").read_bytes() == (
        bundle / "wrapper.sv").read_bytes()
    assert result["admission"]["wrapper"] == "snapshot_only_pending_qualification"
    assert verify_input_snapshot(Path(result["manifest_path"]))["snapshot_id"] == result["snapshot_id"]
    (bundle / "unsafe.v").symlink_to(bundle / "wrapper.sv")
    with pytest.raises(ValueError, match="symlink"):
        prepare_inputs(url=URL, state_root=tmp_path / "state",
                       config_path=config, wrapper_bundle=bundle)
    (Path(result["wrapper_bundle_path"]) / "wrapper.sv").write_text("changed\n")
    with pytest.raises(ValueError, match="bytes changed"):
        verify_input_snapshot(Path(result["manifest_path"]))


@pytest.mark.parametrize("published_same", [True, False])
def test_supplied_neutral_config_requires_exact_fresh_discover_publication(
        tmp_path, published_same):
    config = tmp_path / "config.json"
    config.write_text(json.dumps(_config()))
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "supplied.sv").write_text("module processorci_top; endmodule\n")
    snapshot = prepare_inputs(url=URL, state_root=tmp_path / "state",
                              config_path=config, wrapper_bundle=bundle)
    source = tmp_path / "source"
    source.mkdir()
    (source / "core.v").write_text("module core; endmodule\n")
    wrapper_calls = []

    def fetcher(url, work_root, **kwargs):
        assert url == URL
        return RepositoryRevision("acme/core", URL, "main", SHA, source, SourceAssets())

    def discover_runner(**kwargs):
        output = kwargs["output_root"]
        output.mkdir(parents=True)
        published = output / "core.json"
        value = _config()
        if not published_same:
            value["elaboration"]["top"] = "other_core"
        published.write_text(json.dumps(value))
        report = output / "report.json"
        report.write_text("{}")
        stdout, stderr = output / "stdout.log", output / "stderr.log"
        stdout.write_text("validated\n")
        stderr.write_text("")
        digest = lambda path: hashlib.sha256(path.read_bytes()).hexdigest()
        return DiscoveryResult("validated", "frontend passed", SHA, URL,
                               "frontend", "candidate", 0,
                               str(published), digest(published),
                               str(report), digest(report), str(stdout),
                               str(stderr), ("fake",), 0)

    def wrapper_runner(**kwargs):
        wrapper_calls.append(kwargs)
        return WrapperHandoff(
            "behavior_only", "fixed_fixture_behavior_only", "partial", SHA,
            kwargs["expected_config_sha256"], "b" * 40, "verilator",
            "wishbone", None, None, None, str(kwargs["output_root"]), ())

    result = onboard(
        URL, state_root=tmp_path / ("run-ok" if published_same else "run-drift"),
        repository_root=ROOT, fetcher=fetcher, discover_runner=discover_runner,
        wrapper_runner=wrapper_runner, pins={},
        submitted_config_path=Path(snapshot["config_path"]),
        submitted_config_sha256=snapshot["config_sha256"],
        submitted_input_manifest_path=Path(snapshot["manifest_path"]))
    alignment = next(row for row in result["attempts"]
                     if row["stage"] == "config_alignment")
    assert alignment["status"] == ("passed" if published_same else "blocked")
    assert len(wrapper_calls) == (1 if published_same else 0)
    if published_same:
        assert wrapper_calls[0]["import_bundle_path"] == Path(snapshot["wrapper_bundle_path"])
