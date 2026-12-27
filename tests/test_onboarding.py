"""One URL intake keeps the first config and both revision receipts."""

import hashlib
import json
from pathlib import Path
import subprocess
from types import SimpleNamespace
import pytest

from processorci.adapters.discover import DiscoveryResult, RevalidationResult
from processorci.adapters.tests import DirectedCase, TestSelection as Selection
from processorci.adapters.wrapper import WrapperHandoff
from processorci.perf_targets import PerfTarget, PerfTargetSet
from processorci.registry import CoreRegistry
from processorci.results import RunStore
from processorci.repository import RepositoryRevision
from processorci.test_execution import CasePreflight, TestPreflight as Preflight
from processorci.workflow import _case_package_digests, onboard


def test_cli_accepts_exact_url_revision_with_custom_package(tmp_path, monkeypatch, capsys):
    from processorci import cli

    calls = []
    monkeypatch.setattr(cli, "onboard", lambda *args, **kwargs: (
        calls.append((args, kwargs)) or {"status": "passed", "run_id": "pinned"}))
    package = tmp_path / "package.json"
    package.write_text("{}\n")
    revision = "a" * 40
    assert cli.main(["--state-root", str(tmp_path / "state"), "add",
                     "https://github.com/SpinalHDL/VexRiscv",
                     "--source-revision", revision,
                     "--workload-package", str(package)]) == 0
    assert calls[0][1]["source_sha"] == revision
    assert calls[0][1]["allow_locked_initial"] is True
    assert calls[0][1]["custom_workload_path"] == package
    assert '"run_id": "pinned"' in capsys.readouterr().out


def test_case_identity_uses_inputs_not_execution_outcome():
    case = SimpleNamespace(
        family="directed_basic", case_id="RV32I/basic/000-addi",
        asset_sha256={"image.hex": "a" * 64}, seed=None,
        oracle_sha256="b" * 64, requirements_sha256="c" * 64,
        status="blocked", reasons=("target:missing",),
    )
    first = _case_package_digests(SimpleNamespace(cases=(case,)))
    case.status = "passed"
    case.reasons = ()
    assert _case_package_digests(SimpleNamespace(cases=(case,))) == first
    case.asset_sha256["image.hex"] = "d" * 64
    assert _case_package_digests(SimpleNamespace(cases=(case,))) != first
    with pytest.raises(ValueError, match="repeats case ID"):
        _case_package_digests(SimpleNamespace(cases=(case, case)))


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
    queued = onboard(remote.as_uri(), **options, branch="main", source_sha=first_sha)
    assert queued["source_sha"] == first_sha
    assert queued["config_digest"] == first["config_digest"]
    assert registry.get(first["core_key"])["observed_commit"] == second_sha
    assert registry.get(first["core_key"])["tested_commit"] == second_sha


def test_public_updates_keep_prior_qualified_logs_and_compact_fourth_oldest(
    tmp_path, monkeypatch,
):
    """Run four URL updates through public orchestration with bounded adapters."""
    source = tmp_path / "core"
    source.mkdir()
    _git("init", "-b", "main", cwd=source)
    _git("config", "user.name", "Test", cwd=source)
    _git("config", "user.email", "test@example.invalid", cwd=source)
    (source / "VexRiscv.v").write_text("module VexRiscv; endmodule\n")
    _git("add", "VexRiscv.v", cwd=source)
    _git("commit", "-m", "first", cwd=source)
    state = tmp_path / "state"
    repository_root = tmp_path / "parent"
    tests_root = repository_root / "components" / "tests"
    tests_root.mkdir(parents=True)
    (tests_root / "image.hex").write_text("00500593\n")
    (tests_root / "reference.hex").write_text("00000005\n")
    (tests_root / "source.s").write_text("addi a1,zero,5\n")
    (state / "admin").mkdir(parents=True)
    (state / "admin" / "test-isa-profiles.json").write_text("{}\n")
    def digest(path):
        return hashlib.sha256(Path(path).read_bytes()).hexdigest()

    def fetched(_url, _root, **_kwargs):
        return RepositoryRevision("spinalhdl/vexriscv",
                                  "https://github.com/spinalhdl/vexriscv.git", "main",
                                  _git("rev-parse", "HEAD", cwd=source), source)

    def discovered(**kwargs):
        output = kwargs["output_root"]
        output.mkdir(parents=True)
        config = output / "config.json"
        config.write_text(json.dumps({"kind": "core-config", "name": "VexRiscv",
                                      "source_sets": {"files": ["VexRiscv.v"]},
                                      "elaboration": {"top": "VexRiscv"}}))
        report, stdout, stderr = (output / name for name in
                                  ("report.json", "stdout.log", "stderr.log"))
        report.write_text(json.dumps({"source_revision": kwargs["source_root"].name}))
        stdout.write_text("frontend passed\n")
        stderr.write_text("")
        return DiscoveryResult(
            "validated", "frontend passed", _git("rev-parse", "HEAD", cwd=source),
            kwargs["repository_url"], "frontend", "candidate", 0,
            str(config), digest(config), str(report), digest(report),
            str(stdout), str(stderr), ("fake-discover",), 0,
        )

    def revalidated(**kwargs):
        output = kwargs["output_root"]
        output.mkdir(parents=True)
        stdout, stderr, receipt, log = (output / name for name in
                                        ("stdout.log", "stderr.log", "receipt.json", "frontend.log"))
        stdout.write_text("frontend revalidated\n")
        stderr.write_text("")
        receipt.write_text("{}\n")
        log.write_text("frontend passed\n")
        return RevalidationResult(
            "validated", "frontend revalidation passed",
            _git("rev-parse", "HEAD", cwd=source), digest(kwargs["config_path"]),
            digest(kwargs["prior_report_path"]), str(receipt), str(log),
            str(stdout), str(stderr), ("fake-revalidate",), 0,
        )

    def wrapped(**kwargs):
        output = kwargs["output_root"]
        output.mkdir(parents=True)
        candidate = output / "wrapper.sv"
        candidate.write_text("module processorci_top; endmodule\n")
        return WrapperHandoff(
            "qualified", "fully_qualified", "suite passed",
            kwargs["expected_source_revision"], kwargs["expected_config_sha256"],
            "b" * 40, "verilator", "vexriscv-wishbone-dual", "candidate",
            str(candidate), digest(candidate), str(output), (),
        )

    image = tests_root / "image.hex"
    reference = tests_root / "reference.hex"
    assembly = tests_root / "source.s"
    selected_case = DirectedCase("RV32I/basic/000-addi", "image.hex", digest(image),
                                 "reference.hex", digest(reference), "source.s",
                                 digest(assembly), 60)
    selected = Selection(
        "partial", "selected", "d" * 40, "e" * 64, "rv32i",
        "source_backed_assumption", "f" * 64, (selected_case,), (), (), (), (), (),
    )
    profile = SimpleNamespace(march="rv32i", provenance="source_backed_assumption",
                              evidence_path="VexRiscv.v", evidence_sha256="a" * 64,
                              as_dict=lambda: {"march": "rv32i"})
    facts = SimpleNamespace(status="ready", digest="1" * 64,
                            identity_digest="2" * 64,
                            as_dict=lambda: {"status": "ready", "digest": "1" * 64,
                                             "identity_digest": "2" * 64})
    checked_case = CasePreflight("directed_basic", selected_case.case_id, "runnable", (),
                                  {"image.hex": digest(image),
                                   "reference.hex": digest(reference),
                                   "source.s": digest(assembly)}, None,
                                  digest(reference), "3" * 64)
    checked = Preflight(1, "d" * 40, "e" * 64, "1" * 64, (checked_case,))
    monkeypatch.setattr("processorci.workflow.select_test_isa_profile",
                        lambda *_args: profile)
    monkeypatch.setattr("processorci.workflow.select_tests", lambda **_kwargs: selected)
    monkeypatch.setattr("processorci.workflow.vex_basic_applicability",
                        lambda **_kwargs: True)
    monkeypatch.setattr("processorci.workflow._checked_component_digest",
                        lambda *_args: "4" * 64)
    monkeypatch.setattr("processorci.workflow.materialize_vex_basic_harness",
                        lambda *, output_root, **_kwargs: (
                            output_root.mkdir(parents=True),
                            (output_root / "tb.sv").write_text("module tb; endmodule\n"),
                            (output_root / "profile.json").write_text("{}\n")))
    monkeypatch.setattr("processorci.workflow.vex_basic_fact_claims",
                        lambda **_kwargs: ())
    monkeypatch.setattr("processorci.workflow.build_target_fact_receipt",
                        lambda **_kwargs: facts)
    monkeypatch.setattr("processorci.workflow.preflight_tests",
                        lambda **_kwargs: checked)
    def archived(*, output_path, **_kwargs):
        output_path.write_bytes(b"selected package bytes")
        return digest(output_path)
    monkeypatch.setattr("processorci.workflow.archive_selected_assets", archived)

    observed = []
    def probed(*, output_root, **_kwargs):
        output_root.mkdir(parents=True)
        passed = len(observed) == 1
        observed.append(passed)
        (output_root / "run.stdout.log").write_text(
            "PROCESSORCI_BASIC_PASS\n" if passed else "FIRST_ERROR core mismatch\n")
        (output_root / "run.stderr.log").write_text("")
        (output_root / "report.json").write_text("{}\n")
        return {"status": "passed" if passed else "failed",
                "run": {"argv": ["mock-rtl"], "pass_cycle": 7 if passed else None}}
    monkeypatch.setattr("processorci.workflow.probe_vex_basic_target", probed)

    def stage_config(*_args):
        path = state / "derived-stage.json"
        path.write_text("{}\n")
        return SimpleNamespace(path=path, sha256=digest(path))
    monkeypatch.setattr("processorci.workflow.publish_perf_stage_config", stage_config)
    def host_targets(*, state_root, run_id, **_kwargs):
        output = state_root / "work" / run_id / "mock-perf"
        output.mkdir(parents=True)
        catalog = output / "inventory.json"
        catalog.write_text("{}\n")
        targets = []
        for stage, target_id in (("fpga_metrics", "board-a"),
                                 ("fpga_metrics", "board-b"),
                                 ("asic", "target-asic")):
            backing = output / f"{stage}-{target_id}-catalog.json"
            backing.write_text("{}\n")
            selection = output / f"{stage}-{target_id}-selection.json"
            selection.write_text(json.dumps({"catalog_path": str(backing),
                                             "stage": stage, "target_id": target_id}))
            targets.append(PerfTarget(stage, target_id, selection,
                                      digest(selection)))
        return SimpleNamespace(selected=PerfTargetSet(catalog, digest(catalog),
                                                       tuple(targets)), unavailable=())
    monkeypatch.setattr("processorci.workflow.discover_host_perf_targets", host_targets)
    monkeypatch.setattr("processorci.workflow.select_perf_targets",
                        lambda *_args: PerfTargetSet(None, None, ()))
    def planned(*, selection_path, **_kwargs):
        selected = json.loads(selection_path.read_text())
        stage, target_id = selected["stage"], selected["target_id"]
        row = {"status": "planned", "stage": stage, "target_id": target_id,
               "stdout_path": None, "stderr_path": None, "plan_path": None}
        return SimpleNamespace(**row, as_dict=lambda: row.copy())
    monkeypatch.setattr("processorci.workflow.inspect_perf_readiness", planned)
    def measured(*, planned, **_kwargs):
        row = {"status": "measured", "reason": "measured", "stage": planned.stage,
               "target_id": planned.target_id}
        return SimpleNamespace(**row, stdout_path=None, stderr_path=None,
                               native_receipt_path=None, result_path=None, artifacts=(),
                               as_dict=lambda: row.copy())
    monkeypatch.setattr("processorci.workflow.execute_perf_job", measured)

    pins = {name: str(index) * 40 for index, name in enumerate((
        "discover", "wrapper", "controller", "communication", "tests",
        "perf", "inspector"), 1)}
    pins["wrapper"] = "b" * 40
    pins["tests"] = "d" * 40
    runs = []
    for index in range(4):
        if index:
            (source / "VexRiscv.v").write_text(
                f"module VexRiscv; localparam int REV={index}; endmodule\n")
            _git("commit", "-am", f"revision-{index}", cwd=source)
        result = onboard("https://github.com/spinalhdl/VexRiscv.git",
                         state_root=state, repository_root=repository_root,
                         fetcher=fetched, discover_runner=discovered,
                         revalidation_runner=revalidated, wrapper_runner=wrapped,
                         pins=pins)
        runs.append(result)
    assert [row["status"] for row in runs] == ["failed", "passed", "failed", "failed"]
    assert [row["raw_logs_available"] for row in runs] == [True] * 4
    receipts = [json.loads((state / "runs" / row["run_id"] / "receipt.json").read_text())
                for row in runs]
    assert [row["raw_logs_available"] for row in receipts] == [False, True, True, True]
    assert receipts[1]["target_digest"] == receipts[3]["target_digest"] == "2" * 64
    assert receipts[1]["package_digests"] == receipts[3]["package_digests"]
    assert receipts[1]["summary"]["cases"][selected_case.case_id]["status"] == "passed"
    assert receipts[3]["summary"]["cases"][selected_case.case_id]["status"] == "failed"
    failed_case = next(row for row in receipts[3]["attempts"]
                       if row["stage"] == "tests_case")
    assert failed_case["details"]["first_diagnostic"] == "FIRST_ERROR core mismatch"
    assert set(receipts[3]["summary"]["perf_targets"]) == {
        "fpga_metrics:board-a", "fpga_metrics:board-b", "asic:target-asic"}
    assert (state / "runs" / runs[1]["run_id"] / "logs").is_dir()
    assert CoreRegistry(state / "registry.json").get("spinalhdl/vexriscv")[
        "last_qualified_commit"] == runs[1]["source_sha"]
    compared = RunStore(state).compare_runs(runs[1]["run_id"], runs[3]["run_id"])
    assert compared["status"] == "comparable"
    case = next(row for row in compared["cases"] if row["case"] == selected_case.case_id)
    assert case["change"] == "new_failure"
    assert set(case["logs"]) == {"old", "new"}
    assert not case["isa_regression"]
    board_rows = [row for row in compared["stages"]
                  if row["stage"] == "perf_fpga_metrics"]
    assert {row["target_id"] for row in board_rows} == {"board-a", "board-b"}
