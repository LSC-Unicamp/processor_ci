"""A selected Perf plan runs only as the public, pinned job."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys
import pytest

from processorci.adapters.perf import inspect_perf_readiness
from processorci.adapters.perf_execution import execute_perf_job
from processorci.perf_measurements import normalize_selected_fpga_report
from processorci.contracts import infrastructure_contracts


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def test_selected_local_perf_job_retains_native_result_and_preflight(tmp_path):
    component = Path(__file__).resolve().parents[1] / "components" / "perf"
    component_revision = subprocess.check_output(
        ["git", "-C", str(component), "rev-parse", "HEAD"], text=True).strip()
    source = tmp_path / "source"
    source.mkdir()
    (source / "top.v").write_text("module top(input clk); endmodule\n")
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    subprocess.run(["git", "-C", str(source), "add", "top.v"], check=True)
    subprocess.run(["git", "-C", str(source), "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", "commit", "-qm", "pin"],
                   check=True)
    revision = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    repository_url = "https://example.invalid/top"
    config = tmp_path / "core.json"
    core = {"kind": "core-config", "schema_version": "1.1.0",
            "config_key": "top", "name": "top", "folder": "top",
            "repository": repository_url,
            "source_sets": {"files": ["top.v"], "stages": {
                "fpga_metrics": {"include": [], "exclude": []}}},
            "elaboration": {"top": "top"}}
    config.write_text(json.dumps(core))
    stage_config = tmp_path / "stage.json"
    stage_config.write_text(json.dumps(core | {"source_revision": revision}))
    target_root = component / "tests" / "fixtures" / "phase1"
    profile = target_root / "fpga_metrics_target.json"
    tool = str(Path(sys.executable).resolve())
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({
        "kind": "perf-phase1-catalog", "schema_version": "1.0.0",
        "state_root": str(tmp_path / "state"),
        "selections": {"fpga_metrics:fixture-fpga": {
            "config": str(stage_config), "target_profile": str(profile),
            "source_root": str(source), "target_root": str(target_root),
            "tool_path": tool, "argv": [tool, "-c", "print('selected')"],
            "environment": {}, "expected_outputs": [],
        }}}))
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps({
        "kind": "processorci-perf-selection", "schema_version": "1.0.0",
        "repository_url": repository_url, "source_revision": revision,
        "config_sha256": _sha(config), "component_revision": component_revision,
        "stage_config_sha256": _sha(stage_config),
        "catalog_path": str(catalog), "catalog_sha256": _sha(catalog),
        "stage": "fpga_metrics", "target_id": "fixture-fpga",
    }))
    paths = (infrastructure_contracts().root,)
    plan = inspect_perf_readiness(
        config_path=config, source_root=source, component_root=component,
        expected_config_sha256=_sha(config), expected_source_revision=revision,
        expected_component_revision=component_revision,
        expected_repository_url=repository_url, selection_path=selection,
        stage_config_path=stage_config, output_root=tmp_path / "plan",
        extra_python_paths=paths)
    assert plan.status == "planned"
    blocked = execute_perf_job(
        planned=plan, component_root=component, catalog_path=catalog,
        output_root=tmp_path / "blocked", extra_python_paths=paths,
        resource_probe=lambda _: (0, 0))
    assert blocked.status == "blocked"
    assert not (tmp_path / "state").exists()

    result = execute_perf_job(
        planned=plan, component_root=component, catalog_path=catalog,
        output_root=tmp_path / "execution", extra_python_paths=paths,
        resource_probe=lambda _: (32 * 1024 ** 3, 8 * 1024 ** 3),
        poll_seconds=0.05)
    native = json.loads(Path(result.native_receipt_path).read_text())
    assert result.job_id == native["job_id"]
    assert result.plan_digest == native["plan_digest"] == plan.plan_digest
    assert native["status"] == "succeeded"
    assert result.status == "partial"  # No measurement report was selected.
    assert "selected" in Path(result.stdout_path).read_text()
    assert Path(result.result_path).is_file()
    assert result.start_argv[-5:] == ("start", "--stage", "fpga_metrics",
                                      "--target", "fixture-fpga")


@pytest.mark.parametrize("frontend,platform,target,filename,csv_text,fmax", [
    ("yosys", "colorlight_i9", "colorlight-i9-ecp5", "colorlight_i9_report.csv",
     "Resource,Used,Available,Utilization %\n"
     "FMAX,25.00,79.69,31.37%\nTRELLIS_COMB,3,100,3%\n"
     "TRELLIS_FF,4,100,4%\nDP16KD,1,10,10%\n", 79.69),
    ("vivado", "digilent_nexys4_ddr", "nexys4-vivado",
     "digilent_nexys4_ddr_report.csv", "Type,Name,Value\n"
     "FMAX (MHz),clk,105.90\nResource,Total LUTs,1516\n"
     "Resource,Logic LUTs,1516\nResource,LUTRAMs,0\nResource,SRLs,0\n"
     "Resource,FFs,1139\nResource,RAMB36,1\nResource,RAMB18,8\n"
     "Resource,DSP Blocks,4\nPower,Dynamic (W),0.039\n"
     "Power,Device Static (W),0.084\n", 105.9),
])
def test_selected_fpga_report_is_typed_and_fails_closed(
        tmp_path, frontend, platform, target, filename, csv_text, fmax):
    profile_path = tmp_path / "profile.json"
    profile = {"target_id": target, "platform": platform, "stage": "fpga_metrics",
               "frontend": {"name": frontend},
               "clock": {"period_ns": 40 if frontend == "yosys" else 10,
                         "port": "clk"}}
    profile_path.write_text(json.dumps(profile))
    report = tmp_path / "job" / "results" / "reports" / filename
    report.parent.mkdir(parents=True)
    report.write_text(csv_text)
    sha = "a" * 64
    plan = {"stage": "fpga_metrics", "job_id": sha, "plan_digest": sha,
            "target_digest": sha, "frontend": {"name": frontend},
            "clock": profile["clock"],
            "expected_outputs": [f"reports/{filename}"],
            "input_receipt": {"target_profile": profile,
                              "profile_path": str(profile_path),
                              "profile_sha256": _sha(profile_path),
                              "source_snapshot": {"source_revision": "b" * 40},
                              "config_sha256": sha}}
    receipt = {"status": "succeeded", "exit_code": 0}
    artifacts = [(str(report), _sha(report))]

    def read(**changes):
        args = {"plan": plan, "receipt": receipt, "artifacts": artifacts,
                "target_id": target, "source_revision": "b" * 40,
                "stage_config_sha256": sha}
        return normalize_selected_fpga_report(**(args | changes))

    measured = read()
    assert measured["status"] == "measured"
    assert measured["timing"]["reported_fmax_mhz"] == fmax
    assert measured["timing"]["status"] == "report_only_not_board_qualified"
    assert measured["target_id"] == target
    assert measured["raw_report"] == {"path": str(report), "sha256": _sha(report)}
    assert measured["resources"]
    with pytest.raises(ValueError):
        read(target_id="wrong-target")
    with pytest.raises(ValueError):
        read(artifacts=[(str(report), "0" * 64)])
    with pytest.raises(ValueError):
        read(stage_config_sha256="0" * 64)
    report.write_text(csv_text.replace("MHz", "kHz") if frontend == "vivado"
                      else csv_text.replace("31.37%", "31.37"))
    with pytest.raises(ValueError):
        read(artifacts=[(str(report), _sha(report))])
    profile_path.write_text(profile_path.read_text() + "\n")
    with pytest.raises(ValueError):
        read(artifacts=[(str(report), _sha(report))])
    assert normalize_selected_fpga_report(
        plan=plan, receipt={"status": "failed", "exit_code": 1},
        artifacts=artifacts, target_id=target, source_revision="b" * 40,
        stage_config_sha256=sha) is None
