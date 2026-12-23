"""A core config alone cannot select a Perf target job."""

import hashlib
from pathlib import Path
import subprocess

import pytest

from processorci.adapters.perf import inspect_perf_readiness


def test_pinned_perf_main_requires_a_reviewed_stage_job(tmp_path):
    config = tmp_path / "core.json"
    config.write_text('{"kind":"core-config"}\n')
    digest = hashlib.sha256(config.read_bytes()).hexdigest()
    component = Path(__file__).resolve().parents[1] / "components" / "perf"
    revision = subprocess.check_output(
        ["git", "-C", str(component), "rev-parse", "HEAD"], text=True,
    ).strip()
    selected = dict(config_path=config, component_root=component,
                    expected_config_sha256=digest,
                    expected_component_revision=revision)
    missing = inspect_perf_readiness(**selected)
    assert missing.status == "blocked"
    assert "technology" in missing.required_facts
    complete = inspect_perf_readiness(**selected, selected_profile={
        "name": "example", "flow": "fpga", "technology": "ecp5",
        "target": "board", "constraints": "checked", "stage_sources": "checked",
    })
    assert complete.status == "unsupported"
    assert "no neutral selected-job receipt interface" in complete.reason
    config.write_text('{"kind":"changed"}\n')
    with pytest.raises(ValueError, match="selected config changed"):
        inspect_perf_readiness(**selected)
