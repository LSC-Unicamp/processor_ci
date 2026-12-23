"""A URL run must reject changed temporary contract package bytes."""

from pathlib import Path
import shutil

import pytest

from processorci import contracts


def test_vendored_contracts_fail_closed_on_package_drift(tmp_path, monkeypatch):
    original = contracts.vendored_contracts()
    package_parent = tmp_path / "processorci"
    copied = package_parent / "vendor" / "configuration_contracts"
    copied.parent.mkdir(parents=True)
    shutil.copytree(original.root, copied)
    monkeypatch.setattr(contracts, "__file__", str(package_parent / "contracts.py"))
    assert contracts.vendored_contracts().upstream_revision == original.upstream_revision
    cache = copied / "processor_ci_configuration_contracts" / "__pycache__"
    cache.mkdir(exist_ok=True)
    (cache / "job.cpython-313.pyc").write_bytes(b"local cache")
    assert contracts.vendored_contracts().manifest_sha256 == original.manifest_sha256

    selected = copied / "processor_ci_configuration_contracts" / "job.py"
    selected.write_bytes(selected.read_bytes() + b"\n")
    with pytest.raises(ValueError, match="bytes changed"):
        contracts.vendored_contracts()
