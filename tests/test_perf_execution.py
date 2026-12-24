"""A selected Perf plan runs only as the public, pinned job."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

from processorci.adapters.perf import inspect_perf_readiness
from processorci.adapters.perf_execution import execute_perf_job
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
