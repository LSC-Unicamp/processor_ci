"""Host target selection follows checked top and clock evidence."""

import json
from pathlib import Path

from processorci import host_perf


def test_all_available_profiles_select_only_declared_clock(tmp_path, monkeypatch):
    source = tmp_path / "source"
    source.mkdir()
    (source / "core.v").write_text("module core(input wire clk, input wire reset); endmodule\n")
    perf = tmp_path / "perf"
    perf.mkdir()
    (perf / "core").mkdir()
    (perf / "main.py").write_text("# pinned driver\n")
    (perf / "core" / "fpga.py").write_text("# pinned backend\n")
    (perf / "tool").write_text("# pinned frontend\n")
    (perf / "clock.lpf").write_text('FREQUENCY PORT "clk" 25.0 MHz;\n')
    import hashlib
    profile = {
        "kind": "perf-target-profile", "schema_version": "1.0.0",
        "stage": "fpga_metrics", "target_id": "old-core-name",
        "platform": "colorlight_i9", "backend": "yosys",
        "frontend": {"name": "yosys", "version": "fixture"},
        "clock": {"port": "clk", "period_ns": 40},
        "execution_limits": {"wall_seconds": 180, "memory_bytes": 2**30, "workers": 1},
        "assets": [{"role": "constraint", "path": "clock.lpf",
                    "sha256": hashlib.sha256((perf / "clock.lpf").read_bytes()).hexdigest()}],
        "execution_defaults": {},
    }
    profile_path = perf / "target.json"
    profile_path.write_text(json.dumps(profile))
    monkeypatch.setattr(host_perf, "_platform_rows", lambda *_: [
        ("fpga_metrics", "board-a", profile_path),
        ("fpga_metrics", "board-b", profile_path),
    ])
    monkeypatch.setattr(host_perf, "_available", lambda _: None)
    monkeypatch.setattr(host_perf, "_yosys_version", lambda: "fixture-checked")
    monkeypatch.setattr(host_perf, "_frontend_pins", lambda _: [perf / "tool"])
    config = {"kind": "core-config", "schema_version": "1.1.0", "config_key": "core",
              "name": "core", "folder": "source", "repository": "https://example.org/core",
              "source_revision": "a" * 40,
              "source_sets": {"files": ["core.v"]}, "elaboration": {"top": "core"}}
    stage = tmp_path / "stage.json"
    stage.write_text(json.dumps(config))
    result = host_perf.discover_host_perf_targets(
        state_root=tmp_path, run_id="run", core_key="example/core",
        config_path=stage, stage_config_path=stage, source_root=source,
        discover_report_path=tmp_path / "unused.json", perf_root=perf,
        repository_url=config["repository"], source_revision="a" * 40,
        config_sha256=hashlib.sha256(stage.read_bytes()).hexdigest(),
        perf_revision="b" * 40)
    assert [row.target_id for row in result.selected.targets] == ["board-a", "board-b"]
    for row in result.selected.targets:
        selected = json.loads(row.selection_path.read_text())
        catalog = json.loads(Path(selected["catalog_path"]).read_text())
        entry = catalog["selections"][f"fpga_metrics:{row.target_id}"]
        assert entry["source_root"] == str(source)
        assert str(source / "core.v") in entry["argv"]
        assert json.loads(Path(entry["target_profile"]).read_text())["frontend"]["version"] == "fixture-checked"
    (source / "core.v").write_text("module core(input wire reset); endmodule\n")
    no_clock = host_perf.discover_host_perf_targets(
        state_root=tmp_path, run_id="different-run", core_key="example/core",
        config_path=stage, stage_config_path=stage, source_root=source,
        discover_report_path=tmp_path / "unused.json", perf_root=perf,
        repository_url=config["repository"], source_revision="a" * 40,
        config_sha256=hashlib.sha256(stage.read_bytes()).hexdigest(),
        perf_revision="b" * 40)
    assert no_clock.selected.targets == ()
    assert all("clock" in item["reason"] for item in no_clock.unavailable)
