"""A resource-stopped generated job retries from clean source and immutable config."""

import hashlib
import json
from pathlib import Path
import subprocess

from processorci.adapters.discover import DiscoveryResult
from processorci.adapters.wrapper import WrapperHandoff
from processorci.workflow import onboard


def _git(*args, cwd):
    return subprocess.run(["git", *args], cwd=cwd, check=True,
                          capture_output=True, text=True).stdout.strip()


def test_same_revision_generated_retry_preserves_config_and_rechecks_output(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    _git("init", "-b", "main", cwd=source)
    _git("config", "user.name", "Test", cwd=source)
    _git("config", "user.email", "test@example.invalid", cwd=source)
    (source / "generator.txt").write_text("pinned generator source\n")
    _git("add", "generator.txt", cwd=source)
    _git("commit", "-m", "source", cwd=source)
    remote = tmp_path / "remote.git"
    _git("clone", "--bare", str(source), str(remote), cwd=tmp_path)
    source_sha = _git("rev-parse", "HEAD", cwd=source)
    checkouts = []
    drift = [False]

    def discover(**kwargs):
        root = kwargs["source_root"]
        checkouts.append(root)
        output = kwargs["output_root"]
        output.mkdir(parents=True)
        generated = root / "generated.sv"
        generated.write_text("module changed; endmodule\n" if drift[0] else
                             "module generated; endmodule\n")
        output_hash = hashlib.sha256(generated.read_bytes()).hexdigest()
        config = output / "selected.json"
        config.write_text(json.dumps({
            "kind": "core-config", "source_sets": {"files": ["generated.sv"]},
            "preparation": {"generator": {"command": "local generator"}},
        }))
        config_hash = hashlib.sha256(config.read_bytes()).hexdigest()
        report = output / "report.json"
        report.write_text(json.dumps({
            "source_revision": source_sha, "repository_url": kwargs["repository_url"],
            "final_status": "success", "source_dirty": False,
            "source_pin_reusable": True,
            "canonical_config_artifact": {"sha256": config_hash},
            "generated_lineage": {"lineage_id": "same lineage", "generated_files": [
                {"path": "generated.sv", "sha256": output_hash}]},
        }))
        stdout, stderr = output / "stdout.log", output / "stderr.log"
        stdout.write_text("validated\n")
        stderr.write_text("")
        return DiscoveryResult(
            "validated", "frontend passed", source_sha, kwargs["repository_url"],
            "verilator_lint", "candidate", 0, str(config), config_hash,
            str(report), hashlib.sha256(report.read_bytes()).hexdigest(),
            str(stdout), str(stderr), ("fake-discover",), 0,
        )

    wrapper_reports = []

    def wrapper(**kwargs):
        wrapper_reports.append(kwargs["discover_report_path"])
        failed = len(wrapper_reports) == 1
        return WrapperHandoff(
            status="failed" if failed else "behavior_only",
            qualification="none" if failed else "fixed_fixture_behavior_only",
            reason="resource preflight" if failed else "fixture only",
            source_revision=kwargs["expected_source_revision"],
            config_sha256=kwargs["expected_config_sha256"],
            component_revision="b" * 40, frontend="verilator", profile="direct",
            candidate_id=None, candidate_artifact=None, candidate_sha256=None,
            state_dir=str(kwargs["output_root"]), steps=(),
        )

    options = dict(state_root=tmp_path / "state", repository_root=tmp_path,
                   allow_local=True, discover_runner=discover, wrapper_runner=wrapper,
                   pins={"discover": "a" * 40, "wrapper": "b" * 40})
    first = onboard(remote.as_uri(), **options)
    second = onboard(remote.as_uri(), **options)
    assert first["status"] == "failed"
    assert second["status"] == "blocked"
    assert second["config_digest"] == first["config_digest"]
    assert second["summary"]["discover_validation_level"] == "frontend_republished_same_revision"
    assert len(checkouts) == 2 and checkouts[0] != checkouts[1]
    assert (checkouts[0] / "generated.sv").is_file()
    assert (checkouts[1] / "generated.sv").is_file()
    assert wrapper_reports[0] != wrapper_reports[1]
    assert all(path.is_file() for path in wrapper_reports)

    drift[0] = True
    rejected = onboard(remote.as_uri(), **options)
    assert rejected["status"] == "blocked"
    assert rejected["config_digest"] == first["config_digest"]
    assert len(wrapper_reports) == 2
