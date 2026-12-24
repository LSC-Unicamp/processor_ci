"""One URL intake keeps the first config and both revision receipts."""

import hashlib
import json
from pathlib import Path
import subprocess
import pytest

from processorci.adapters.discover import DiscoveryResult, RevalidationResult
from processorci.adapters.wrapper import WrapperHandoff
from processorci.registry import CoreRegistry
from processorci.workflow import onboard


def _git(*args: str, cwd: Path | None = None) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True,
                          text=True).stdout.strip()


def test_url_intake_saves_config_then_reuses_it_on_new_commit(tmp_path):
    source = tmp_path / "source"
    source.mkdir()
    _git("init", "-b", "main", cwd=source)
    _git("config", "user.name", "Test", cwd=source)
    _git("config", "user.email", "test@example.invalid", cwd=source)
    (source / "core.sv").write_text("module core; endmodule\n")
    _git("add", "core.sv", cwd=source)
    _git("commit", "-m", "first", cwd=source)
    remote = tmp_path / "remote.git"
    _git("clone", "--bare", str(source), str(remote))
    _git("remote", "add", "origin", str(remote), cwd=source)
    first_sha = _git("rev-parse", "HEAD", cwd=source)
    calls = []

    def fake_discover(**kwargs):
        calls.append(kwargs)
        output = kwargs["output_root"]
        output.mkdir(parents=True)
        config = output / "config.json"
        report = output / "report.json"
        stdout = output / "stdout.log"
        stderr = output / "stderr.log"
        config.write_text(json.dumps({"kind": "core-config", "name": "core",
                                      "source_sets": {"files": ["core.sv"]},
                                      "elaboration": {"top": "core"}}))
        report.write_text(json.dumps({"source_revision": first_sha,
                                      "final_status": "success"}))
        stdout.write_text("discovered\n")
        stderr.write_text("")
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
        return DiscoveryResult(
            status="validated", reason="frontend passed", source_revision=first_sha,
            repository_url=kwargs["repository_url"], validation_level="frontend",
            selected_candidate_id="candidate", diagnostic_count=0,
            config_path=str(config), config_sha256=digest(config),
            report_path=str(report), report_sha256=digest(report),
            stdout_path=str(stdout), stderr_path=str(stderr), argv=("fake",),
            return_code=0,
        )

    state = tmp_path / "state"
    wrapper_calls = []

    def fake_wrapper(**kwargs):
        wrapper_calls.append(kwargs)
        return WrapperHandoff(
            status="behavior_only", qualification="fixed_fixture_behavior_only",
            reason="full suite remains", source_revision=kwargs["expected_source_revision"],
            config_sha256=kwargs["expected_config_sha256"],
            component_revision="b" * 40, frontend="verilator", profile="wishbone",
            candidate_id=None, candidate_artifact=None, candidate_sha256=None,
            state_dir=str(kwargs["output_root"]), steps=(),
        )

    replay_calls = []

    def fake_revalidate(**kwargs):
        replay_calls.append(kwargs)
        output = kwargs["output_root"]
        output.mkdir(parents=True)
        stdout, stderr = output / "stdout.log", output / "stderr.log"
        receipt, log = output / "receipt.json", output / "frontend.log"
        stdout.write_text("revalidated\n")
        stderr.write_text("")
        receipt.write_text("{}\n")
        log.write_text("lint passed\n")
        return RevalidationResult(
            status="validated", reason="frontend revalidation passed",
            source_revision=_git("rev-parse", "HEAD", cwd=kwargs["source_root"]),
            config_sha256=hashlib.sha256(kwargs["config_path"].read_bytes()).hexdigest(),
            prior_report_sha256=hashlib.sha256(kwargs["prior_report_path"].read_bytes()).hexdigest(),
            receipt_path=str(receipt), log_path=str(log), stdout_path=str(stdout),
            stderr_path=str(stderr), argv=("fake-revalidate",), return_code=0,
        )

    options = dict(state_root=state, repository_root=tmp_path, allow_local=True,
                   discover_runner=fake_discover, wrapper_runner=fake_wrapper,
                   revalidation_runner=fake_revalidate,
                   pins={"discover": "a" * 40, "wrapper": "b" * 40})
    first = onboard(remote.as_uri(), **options)
    assert first["status"] == "blocked"
    assert first["source_sha"] == first_sha
    assert [a["status"] for a in first["attempts"]] == [
        "passed", "passed", "blocked", "blocked", "blocked", "blocked"
    ]
    assert Path(first["summary"]["config_path"]).is_file()
    assert len(calls) == 1
    assert len(wrapper_calls) == 1
    assert wrapper_calls[0]["frontend"] == "verilator"
    with pytest.raises(ValueError, match="admitted config"):
        onboard(remote.as_uri(), **options, top_module="another_core")

    (source / "core.sv").write_text("module core; wire changed; endmodule\n")
    _git("commit", "-am", "second", cwd=source)
    _git("push", "origin", "main", cwd=source)
    second_sha = _git("rev-parse", "HEAD", cwd=source)
    second = onboard(remote.as_uri(), **options)
    assert second["status"] == "blocked"
    assert second["source_sha"] == second_sha
    assert len(calls) == 1
    assert len(replay_calls) == 1
    assert len(wrapper_calls) == 2
    assert second["attempts"][1]["status"] == "passed"
    assert second["config_digest"] == first["config_digest"]
    assert second["summary"]["discover_validation_level"] == "frontend_revalidated"
    registry = CoreRegistry(state / "registry.json")
    entry = registry.get(first["core_key"])
    assert entry["observed_commit"] == second_sha
    assert entry["tested_commit"] == second_sha
    assert entry["config"]["digest"] == first["config_digest"]
