"""Host inventory selects every reviewed metrics and ASIC target."""

import hashlib
import json

import pytest

from processorci.perf_targets import REQUIRED_STAGES, select_perf_targets


def test_target_inventory_selects_all_and_rejects_changed_records(tmp_path):
    empty = select_perf_targets(tmp_path, "example/core")
    assert empty.targets == ()
    assert REQUIRED_STAGES == ("fpga_metrics", "asic")
    admin = tmp_path / "admin"
    selections = admin / "perf-selections" / "example" / "core"
    selections.mkdir(parents=True)
    rows = []
    for stage, target in (("fpga_metrics", "ecp5"), ("asic", "asap7")):
        path = selections / f"{stage}-{target}.json"
        path.write_text(json.dumps({"stage": stage, "target_id": target}) + "\n")
        rows.append({
            "core_key": "example/core", "stage": stage, "target_id": target,
            "selection_path": f"example/core/{path.name}",
            "selection_sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
        })
    (admin / "perf-targets.json").write_text(json.dumps({"schema_version": 1,
                                                       "targets": rows}) + "\n")
    found = select_perf_targets(tmp_path, "example/core")
    assert [(item.stage, item.target_id) for item in found.targets] == [
        ("fpga_metrics", "ecp5"), ("asic", "asap7"),
    ]
    (selections / "asic-asap7.json").write_text("changed\n")
    with pytest.raises(ValueError, match="changed"):
        select_perf_targets(tmp_path, "example/core")
