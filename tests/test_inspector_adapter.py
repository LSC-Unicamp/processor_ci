"""The pinned Inspector cannot supply an ISA for URL-only test selection."""

from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess

import pytest

from processorci.adapters.inspector import inspect_isa


def _revision(root: Path) -> str:
    return subprocess.check_output(["git", "-C", str(root), "rev-parse", "HEAD"], text=True).strip()


def test_current_inspector_isa_is_explicitly_unsupported_and_pinned(tmp_path: Path) -> None:
    source = tmp_path / "source"
    source.mkdir()
    subprocess.run(["git", "init", "-q", str(source)], check=True)
    (source / "source.v").write_text("module example; endmodule\n", encoding="utf-8")
    subprocess.run(["git", "-C", str(source), "add", "source.v"], check=True)
    subprocess.run([
        "git", "-C", str(source), "-c", "user.name=Test", "-c",
        "user.email=test@example.invalid", "commit", "-qm", "pin source",
    ], check=True)
    config = tmp_path / "rv32imc.json"
    config.write_text('{"config_key":"rv32imc"}\n', encoding="utf-8")
    wrapper = tmp_path / "wrapper.sv"
    wrapper.write_text("module wrapper; endmodule\n", encoding="utf-8")
    component = Path(__file__).resolve().parents[1] / "components" / "inspector"
    pins = {
        "expected_source_revision": _revision(source),
        "expected_config_sha256": hashlib.sha256(config.read_bytes()).hexdigest(),
        "expected_wrapper_sha256": hashlib.sha256(wrapper.read_bytes()).hexdigest(),
        "expected_component_revision": _revision(component),
    }
    selected = inspect_isa(config_path=config, source_root=source, wrapper_path=wrapper,
                           component_root=component, **pins)
    assert selected.status == "unsupported"
    assert selected.isa is None
    assert selected.as_dict()["component_revision"] == pins["expected_component_revision"]

    wrapper.write_text("module changed; endmodule\n", encoding="utf-8")
    with pytest.raises(ValueError, match="input identity changed"):
        inspect_isa(config_path=config, source_root=source, wrapper_path=wrapper,
                    component_root=component, **pins)
