"""Package preflight decisions, separate from DUT execution evidence."""

import hashlib
import json
import tarfile
from dataclasses import replace

import pytest

from processorci.adapters.tests import DirectedCase, PublishedPackage, TestSelection as Selection
from processorci.custom_workloads import snapshot_custom_workload, select_custom_workload
from processorci.test_execution import archive_selected_assets, preflight_tests


@pytest.fixture(autouse=True)
def _pinned_revision(monkeypatch):
    monkeypatch.setattr("processorci.test_execution._current_revision", lambda root: "a" * 40)


def _selected(tmp_path):
    package = {
        "entry": 128,
        "segments": [{"address": 128, "memory_size": 16}],
        "oracle": {"type": "selfcheck_tohost", "address": 256, "pass_value": 1},
        "completion": {"type": "tohost_write", "max_cycles": 100},
        "generation": {"seed": 5000},
        "core_requirements": {"zicsr": True},
    }
    path = tmp_path / "package.json"
    path.write_text(json.dumps(package), encoding="utf-8")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    return Selection(
        status="partial", reason="selected", component_revision="a" * 40,
        catalog_sha256="b" * 64, march="rv32i", march_provenance="source_backed_assumption",
        march_evidence_sha256="c" * 64, cases=(),
        published_packages=(PublishedPackage("riscv_dv", "case", "rv32i",
                                             path.name, digest, ("reset_pc",)),),
        source_cases=(), unconfigured_source_groups=(), missing_packages=(),
        missing_target_facts=(),
    )


def _target():
    values = {
        "reset_pc": 128,
        "reset_sequence": {"assert_edges": 2},
        "memory_map": [{"start": 128, "end": 144}, {"start": 256, "end": 264}],
        "image_loading": "sparse_load_segments",
        "clocks": {"core_hz": 1000000},
        "cycle_limit": 100,
        "wall_timeout": 10,
        "completion_observer": {"type": "tohost_write", "address": 256, "pass_value": 1},
        "host_transport": "rtl_memory_monitor",
    }
    return {"schema_version": 1,
            "facts": {key: {"status": "verified", "value": value, "evidence": ["pin"]}
                      for key, value in values.items()}}


def test_package_requires_exact_verified_target_facts(tmp_path):
    selected = _selected(tmp_path)
    target = _target()
    good = preflight_tests(selection=selected, component_root=tmp_path, target_facts=target)
    assert len(good.cases) == 1
    assert good.cases[0].status == "runnable"
    assert good.cases[0].seed == 5000
    assert good.cases[0].oracle_sha256

    target["facts"]["memory_map"] = {"status": "assumed", "value": target["facts"]["memory_map"]["value"]}
    blocked = preflight_tests(selection=selected, component_root=tmp_path, target_facts=target)
    assert blocked.cases[0].status == "blocked"
    assert "memory_map:assumed" in blocked.cases[0].reasons

    target = _target()
    target["facts"]["completion_observer"]["value"]["address"] = 260
    blocked = preflight_tests(selection=selected, component_root=tmp_path, target_facts=target)
    assert "completion_observer:tohost_mismatch" in blocked.cases[0].reasons

    target["facts"]["completion_observer"]["value"]["programmable_address"] = True
    programmable = preflight_tests(selection=selected, component_root=tmp_path,
                                   target_facts=target)
    assert programmable.cases[0].status == "runnable"


def test_custom_package_snapshot_uses_pinned_bytes_and_target_facts(tmp_path):
    package = {
        "schema_version": 1, "test_source": "basic", "test_id": "user-addi",
        "isa": "rv32i", "entry": 0,
        "segments": [{"address": 0, "file_size": 16, "memory_size": 16,
                      "hex": "13000000" + "00" * 12}],
        "oracle": {"type": "selfcheck_tohost", "address": 8,
                   "pass_value": 1, "failure_rule": "odd value greater than 1"},
        "completion": {"type": "tohost_write", "max_cycles": 100},
    }
    submitted = tmp_path / "submitted.json"
    submitted.write_text(json.dumps(package))
    submitted_bytes = submitted.read_bytes()
    state = tmp_path / "state"
    custom = snapshot_custom_workload(submitted, state)
    selected = _selected(tmp_path)
    with pytest.raises(ValueError, match="outside the selected core ISA"):
        select_custom_workload(replace(selected, march="rv64i"), custom)
    chosen = select_custom_workload(selected, custom)
    assert chosen.scope == "custom" and chosen.selected_ids == ("custom/user-addi",)
    relative = chosen.selection.published_packages[0].manifest_path
    external = {relative: custom.path}
    target = _target()
    target["facts"]["reset_pc"]["value"] = 0
    target["facts"]["memory_map"]["value"] = [{"start": 0, "end": 16}]
    target["facts"]["image_loading"]["value"] = "sparse_load_segments"
    target["facts"]["completion_observer"]["value"] = {
        "type": "tohost_write", "address": 8, "pass_value": 1}
    preflight = preflight_tests(selection=chosen.selection, component_root=tmp_path,
                                target_facts=target, external_assets=external)
    assert preflight.cases[0].status == "runnable"
    archive = tmp_path / "selected.tar"
    archive_selected_assets(preflight=preflight, component_root=tmp_path,
                            output_path=archive, external_assets=external)
    with tarfile.open(archive) as retained:
        assert retained.getnames() == [relative]
        assert retained.extractfile(relative).read() == custom.path.read_bytes()
    submitted.write_text("{}")
    assert custom.path.read_bytes() == submitted_bytes
    custom.path.write_text("{}")
    with pytest.raises(ValueError, match="Tests asset changed"):
        preflight_tests(selection=chosen.selection, component_root=tmp_path,
                        target_facts=target, external_assets=external)


def test_package_drift_does_not_reuse_preflight(tmp_path):
    selected = _selected(tmp_path)
    (tmp_path / "package.json").write_text('{"changed":true}', encoding="utf-8")
    with pytest.raises(ValueError, match="Tests asset changed"):
        preflight_tests(selection=selected, component_root=tmp_path, target_facts=_target())


def test_selected_package_bytes_are_retained_even_when_blocked(tmp_path):
    selected = _selected(tmp_path)
    target = _target()
    target["facts"]["reset_pc"]["value"] = 0
    checked = preflight_tests(selection=selected, component_root=tmp_path,
                              target_facts=target)
    assert checked.cases[0].status == "blocked"
    archive = tmp_path / "retained" / "selected-assets.tar"
    digest = archive_selected_assets(preflight=checked, component_root=tmp_path,
                                     output_path=archive)
    assert digest == hashlib.sha256(archive.read_bytes()).hexdigest()
    with tarfile.open(archive) as retained:
        assert retained.getnames() == ["package.json"]
        assert retained.extractfile("package.json").read() == (tmp_path / "package.json").read_bytes()


def test_basic_relocation_is_exact_case_and_write_observer_only(tmp_path):
    assets = {"image.hex": b"00500593\n02b02e23\n",
              "reference.hex": b"00000005\n", "source.s": b"addi a1,zero,5\n"}
    for name, data in assets.items():
        (tmp_path / name).write_bytes(data)
    pins = {name: hashlib.sha256(data).hexdigest() for name, data in assets.items()}
    case = DirectedCase("RV32I/basic/000-addi", "image.hex", pins["image.hex"],
                        "reference.hex", pins["reference.hex"], "source.s",
                        pins["source.s"], 60)
    selected = Selection("partial", "selected", "a" * 40, "b" * 64, "rv32i",
                         "source_backed_assumption", "c" * 64, (case,), (), (), (), (), ())
    target = _target()
    target["facts"]["reset_pc"]["value"] = 0x80000000
    target["facts"]["memory_map"]["value"] = [
        {"start": 0, "end": 4096},
        {"start": 0x80000000, "end": 0x80001000},
    ]
    target["facts"]["image_loading"]["value"] = {
        "type": "flat_word_image", "relocations": [{
            "case_id": case.case_id, "memory_sha256": case.memory_sha256,
            "catalog_origin": 0, "load_base": 0x80000000,
        }],
    }
    target["facts"]["completion_observer"]["value"] = {
        "type": "wishbone_write", "address": 60, "expected_value": 5,
    }
    target["facts"]["host_transport"]["value"] = {
        "type": "simulation_direct_preload", "communication_used": False,
    }
    assert preflight_tests(selection=selected, component_root=tmp_path,
                           target_facts=target).cases[0].status == "runnable"
    target["facts"]["completion_observer"]["value"]["expected_value"] = 6
    reasons = preflight_tests(selection=selected, component_root=tmp_path,
                              target_facts=target).cases[0].reasons
    assert "completion_observer:reference_mismatch" in reasons
    target["facts"]["completion_observer"]["value"]["expected_value"] = 5
    target["facts"]["image_loading"]["value"]["relocations"][0]["memory_sha256"] = "0" * 64
    reasons = preflight_tests(selection=selected, component_root=tmp_path,
                              target_facts=target).cases[0].reasons
    assert "reset_pc:basic_image_starts_at_zero" in reasons

    target["facts"]["reset_pc"]["value"] = 0
    target["facts"]["image_loading"]["value"] = {
        "type": "flat_word_image",
        "cases": [{"case_id": case.case_id, "memory_sha256": case.memory_sha256}],
    }
    target["facts"]["completion_observer"]["value"] = {
        "type": "controller_until_end", "address": 60, "reference": 5,
    }
    assert preflight_tests(selection=selected, component_root=tmp_path,
                           target_facts=target).cases[0].status == "runnable"
