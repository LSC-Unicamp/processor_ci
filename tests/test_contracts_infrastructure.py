"""A URL run must reject changed Infrastructure contract package bytes."""

from pathlib import Path
import shutil

import pytest

from processorci import contracts


def test_infrastructure_contracts_fail_closed_on_package_drift(tmp_path, monkeypatch):
    original = contracts.infrastructure_contracts()
    package_parent = tmp_path / "processorci"
    component = tmp_path / "components" / "infrastructure"
    copied = component / "src"
    copied.parent.mkdir(parents=True)
    shutil.copytree(original.root, copied)
    manifest = component / "configuration_contracts" / "manifest.json"
    manifest.parent.mkdir(parents=True)
    shutil.copy2(original.root.parent / "configuration_contracts" / "manifest.json", manifest)
    monkeypatch.setattr(contracts, "__file__", str(package_parent / "contracts.py"))
    assert contracts.infrastructure_contracts().source_revision == original.source_revision
    cache = copied / "processor_ci_configuration_contracts" / "__pycache__"
    cache.mkdir(exist_ok=True)
    (cache / "job.cpython-313.pyc").write_bytes(b"local cache")
    assert contracts.infrastructure_contracts().manifest_sha256 == original.manifest_sha256

    selected = copied / "processor_ci_configuration_contracts" / "job.py"
    selected.write_bytes(selected.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="bytes changed"):
        contracts.infrastructure_contracts()
