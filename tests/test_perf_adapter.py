"""Selected Perf planning is pinned and does not launch synthesis."""

import hashlib
import json
from pathlib import Path
import subprocess
import sys

import pytest

from processorci.adapters.perf import inspect_perf_readiness
from processorci.contracts import infrastructure_contracts


def _sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _source(tmp_path: Path) -> tuple[Path, str]:
    source = tmp_path / "source"
    source.mkdir()
    (source / "top.v").write_text("module top(input clk); endmodule\n")
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    subprocess.run(["git", "-C", str(source), "add", "top.v"], check=True)
    subprocess.run(["git", "-C", str(source), "-c", "user.name=Test",
                    "-c", "user.email=test@example.invalid", "commit", "-qm", "pin"], check=True)
    revision = subprocess.check_output(
        ["git", "-C", str(source), "rev-parse", "HEAD"], text=True,
    ).strip()
    return source, revision


def test_perf_requires_reviewed_selection_then_plans_exact_public_job(tmp_path):
    component = Path(__file__).resolve().parents[1] / "components" / "perf"
    component_revision = subprocess.check_output(
        ["git", "-C", str(component), "rev-parse", "HEAD"], text=True,
    ).strip()
    source, revision = _source(tmp_path)
    repository_url = "https://example.invalid/top"
    config = tmp_path / "core.json"
    core_data = {
        "kind": "core-config", "schema_version": "1.1.0", "config_key": "top",
        "name": "top", "folder": "top", "repository": repository_url,
        "source_sets": {"files": ["top.v"], "stages": {
            "fpga_metrics": {"include": [], "exclude": []}}},
        "elaboration": {"top": "top"},
    }
    config.write_text(json.dumps(core_data))
    stage_config = tmp_path / "perf-stage-config.json"
    stage_config.write_text(json.dumps(core_data | {"source_revision": revision}))
    selected = dict(config_path=config, source_root=source,
                    component_root=component, expected_config_sha256=_sha(config),
                    expected_source_revision=revision,
                    expected_component_revision=component_revision,
                    expected_repository_url=repository_url)
    assert inspect_perf_readiness(**selected).status == "blocked"

    target_root = component / "tests" / "fixtures" / "phase1"
    profile = target_root / "fpga_metrics_target.json"
    tool = str(Path(sys.executable).resolve())
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps({
        "kind": "perf-phase1-catalog", "schema_version": "1.0.0",
        "state_root": str(tmp_path / "perf-state"),
        "selections": {"fpga_metrics:fixture-fpga": {
            "config": str(stage_config), "target_profile": str(profile),
            "source_root": str(source), "target_root": str(target_root),
            "tool_path": tool, "argv": [tool, "-c", "print('selected')"],
            "environment": {}, "expected_outputs": [],
        }},
    }))
    selection = tmp_path / "selection.json"
    selection.write_text(json.dumps({
        "kind": "processorci-perf-selection", "schema_version": "1.0.0",
        "repository_url": repository_url, "source_revision": revision,
        "config_sha256": _sha(config), "component_revision": component_revision,
        "stage_config_sha256": _sha(stage_config),
        "catalog_path": str(catalog), "catalog_sha256": _sha(catalog),
        "stage": "fpga_metrics", "target_id": "fixture-fpga",
    }))
    plan = inspect_perf_readiness(
        **selected, selection_path=selection, stage_config_path=stage_config,
        output_root=tmp_path / "plan-output",
        extra_python_paths=(infrastructure_contracts().root,),
    )
    assert plan.status == "planned"
    assert plan.plan_digest == json.loads(Path(plan.plan_path).read_text())["plan_digest"]
    assert json.loads(Path(plan.stdout_path).read_text())["input_receipt"]["config_sha256"] == _sha(stage_config)
    assert not (tmp_path / "perf-state").exists()

    stage_config.write_text(json.dumps(core_data | {
        "source_revision": revision, "elaboration": {"top": "wrong"},
    }))
    with pytest.raises(ValueError, match="differs from admitted core config"):
        inspect_perf_readiness(**selected, selection_path=selection,
                               stage_config_path=stage_config,
                               output_root=tmp_path / "unused-stage")
    stage_config.write_text(json.dumps(core_data | {"source_revision": revision}))

    catalog.write_text(catalog.read_text() + "\n")
    with pytest.raises(ValueError, match="catalog bytes changed"):
        inspect_perf_readiness(**selected, selection_path=selection,
                               stage_config_path=stage_config,
                               output_root=tmp_path / "unused")
