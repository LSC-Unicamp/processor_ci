"""Config lint and supplied Wrapper qualification have separate receipts."""

import hashlib
import json
from pathlib import Path
import pytest

from processorci.adapters.discover import ConfigValidationResult
from processorci.adapters.wrapper import WrapperHandoff
from processorci.config_validation import (validate_config_workflow,
                                           validate_wrapper_workflow)
from processorci.contracts import infrastructure_contracts
from processorci.profile_admission import admit_profile, load_admitted_profile
from processorci.profile_runs import select_profiles
from processorci.registry import CoreRegistry
from processorci.repository import RepositoryRevision
from processorci.workflow import onboard


def test_submitted_config_and_wrapper_validations_are_separate(tmp_path: Path):
    url = "https://github.com/example/cpu.git"
    revision = "a" * 40
    source = tmp_path / "source"
    source.mkdir()
    (source / "cpu.sv").write_text("module cpu; endmodule\n")
    config = tmp_path / "cpu.json"
    config.write_text(json.dumps({
        "kind": "core-config", "schema_version": "1.1.0", "config_key": "cpu",
        "name": "cpu", "folder": "cpu", "repository": url,
        "source_revision": revision,
        "source_sets": {"files": ["cpu.sv"], "include_dirs": []},
        "elaboration": {"top": "cpu"},
    }))
    calls = []

    def fetcher(_url, _root, *, selected_sha, **_kwargs):
        assert selected_sha == revision
        return RepositoryRevision("example/cpu", url, "main", revision, source)

    def lint_runner(*, config_path, frontend, output_root, **_kwargs):
        calls.append("lint")
        receipt = output_root / "lint" / "receipt.json"
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({"status": "validated", "source_unchanged": True,
                                       "config_sha256": hashlib.sha256(config_path.read_bytes()).hexdigest(),
                                       "source_revision": revision, "frontend": frontend}))
        return ConfigValidationResult(
            status="validated", reason="passed",
            config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),
            source_revision=revision, frontend=frontend, receipt_path=str(receipt),
            stdout_path="", stderr_path="", argv=(), return_code=0)

    def wrapper_runner(*, config_path, frontend, output_root, import_bundle_path, **_kwargs):
        calls.append("wrapper")
        output_root.mkdir(parents=True)
        candidate = output_root / "candidate.sv"
        candidate.write_bytes((import_bundle_path / "processorci_top.sv").read_bytes())
        return WrapperHandoff(
            status="qualified", qualification="fully_qualified", reason="passed",
            source_revision=revision,
            config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),
            component_revision="b" * 40, frontend=frontend,
            profile="wishbone-classic-master32", candidate_id=None,
            candidate_artifact=str(candidate),
            candidate_sha256=hashlib.sha256(candidate.read_bytes()).hexdigest(),
            state_dir="", steps=(),
            imported_bundle_sha256="e" * 64,
            required_suite=("adapter", "processor"),
            completed_suite=("adapter", "processor"))

    options = {"url": url, "config_path": config, "state_root": tmp_path / "state",
               "repository_root": Path(__file__).resolve().parents[1],
               "fetcher": fetcher,
               "pins": {"discover": "c" * 40, "wrapper": "b" * 40,
                        "configuration_contracts_origin": infrastructure_contracts().source_revision,
                        "configuration_contracts_manifest": infrastructure_contracts().manifest_sha256}}
    passed = validate_config_workflow(**{**options, "url": None}, lint_runner=lint_runner)
    assert passed["status"] == "passed" and calls == ["lint"]
    receipt = json.loads(Path(passed["receipt_path"]).read_text())
    assert receipt["mode"] == "config-validation"
    assert receipt["lint"]["status"] == "validated" and "wrapper" not in receipt
    assert receipt["branch"] == "main"
    # A receipt from before branch pinning still selects its default branch.
    legacy_receipt = dict(receipt)
    legacy_receipt.pop("branch")
    Path(passed["receipt_path"]).write_text(json.dumps(legacy_receipt))
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "processorci_top.sv").write_text("module processorci_top; endmodule\n")
    wrapper_result = validate_wrapper_workflow(
        config_validation_receipt=Path(passed["receipt_path"]),
        wrapper_bundle=bundle, state_root=options["state_root"],
        repository_root=options["repository_root"], fetcher=fetcher,
        wrapper_runner=wrapper_runner, pins=options["pins"])
    assert wrapper_result["status"] == "passed" and calls == ["lint", "wrapper"]
    wrapper_receipt = json.loads(Path(wrapper_result["receipt_path"]).read_text())
    assert wrapper_receipt["mode"] == "wrapper-validation"
    assert wrapper_receipt["wrapper"]["status"] == "qualified" and "lint" not in wrapper_receipt
    admitted = admit_profile(
        wrapper_validation_receipt=Path(wrapper_result["receipt_path"]),
        state_root=options["state_root"], repository_root=options["repository_root"],
        fetcher=fetcher, pins=options["pins"])
    assert admitted["status"] == "admitted" and admitted["version"] == 1
    assert admit_profile(
        wrapper_validation_receipt=Path(wrapper_result["receipt_path"]),
        state_root=options["state_root"], repository_root=options["repository_root"],
        fetcher=fetcher, pins=options["pins"])["profile_id"] == admitted["profile_id"]
    profile = load_admitted_profile(
        core_key="example/cpu", profile_id=admitted["profile_id"],
        state_root=options["state_root"], repository_root=options["repository_root"],
        pins=options["pins"])
    assert profile["config_sha256"] == receipt["config_sha256"]
    CoreRegistry(options["state_root"] / "registry.json").attach_config(
        "example/cpu", digest="d" * 64, path="configs/legacy.json")

    def incomplete_replay(**kwargs):
        calls.append("replay")
        return WrapperHandoff(
            status="behavior_only", qualification="fixed_fixture_behavior_only",
            reason="processor workload unavailable", source_revision=revision,
            config_sha256=profile["config_sha256"], component_revision="b" * 40,
            frontend="verilator", profile="wishbone-classic-master32",
            candidate_id=None, candidate_artifact=None, candidate_sha256=None,
            state_dir="", steps=())

    run = onboard(url, state_root=options["state_root"],
                  repository_root=options["repository_root"],
                  branch="main", source_sha=revision, allow_locked_initial=True,
                  fetcher=fetcher, wrapper_runner=incomplete_replay,
                  pins=options["pins"], admitted_profile=profile)
    assert run["status"] == "blocked"
    assert run["summary"]["profile_id"] == admitted["profile_id"]
    assert calls == ["lint", "wrapper", "replay"]

    def changed_replay(**_kwargs):
        return WrapperHandoff(
            status="qualified", qualification="fully_qualified", reason="passed",
            source_revision=revision, config_sha256=profile["config_sha256"],
            component_revision="b" * 40, frontend="verilator",
            profile="wishbone-classic-master32", candidate_id=None,
            candidate_artifact=None, candidate_sha256="f" * 64,
            state_dir="", steps=(), imported_bundle_sha256="e" * 64)

    mismatch = onboard(url, state_root=options["state_root"],
                       repository_root=options["repository_root"],
                       branch="main", source_sha=revision, allow_locked_initial=True,
                       fetcher=fetcher, wrapper_runner=changed_replay,
                       pins=options["pins"], admitted_profile=profile)
    assert mismatch["status"] == "crashed"
    assert "replay differs" in mismatch["summary"]["reason"]
    second_bundle = tmp_path / "second-bundle"
    second_bundle.mkdir()
    (second_bundle / "processorci_top.sv").write_text(
        "module processorci_top; wire changed; endmodule\n")
    second_wrapper = validate_wrapper_workflow(
        config_validation_receipt=Path(passed["receipt_path"]),
        wrapper_bundle=second_bundle, state_root=options["state_root"],
        repository_root=options["repository_root"], fetcher=fetcher,
        wrapper_runner=wrapper_runner, pins=options["pins"])
    second_admitted = admit_profile(
        wrapper_validation_receipt=Path(second_wrapper["receipt_path"]),
        state_root=options["state_root"], repository_root=options["repository_root"],
        fetcher=fetcher, pins=options["pins"])
    assert second_admitted["version"] == 2
    assert second_admitted["profile_id"] != admitted["profile_id"]
    assert len(select_profiles(
        state_root=options["state_root"],
        repository_root=options["repository_root"],
        component_pins=options["pins"], core_key="example/cpu")) == 2
    assert load_admitted_profile(
        core_key="example/cpu", profile_id=admitted["profile_id"],
        state_root=options["state_root"], repository_root=options["repository_root"],
        pins=options["pins"])["version"] == 1
    registry = CoreRegistry(options["state_root"] / "registry.json")
    newer = "f" * 40
    registry.upsert_observed(RepositoryRevision("example/cpu", url, "main", newer, source))
    admit_profile(
        wrapper_validation_receipt=Path(wrapper_result["receipt_path"]),
        state_root=options["state_root"], repository_root=options["repository_root"],
        fetcher=fetcher, pins=options["pins"])
    assert registry.get("example/cpu")["observed_commit"] == newer
    calls.clear()

    def failed_lint(**kwargs):
        return ConfigValidationResult(**{**lint_runner(**kwargs).as_dict(),
                                         "status": "failed", "reason": "HDL lint failed"})

    failed = validate_config_workflow(**options, lint_runner=failed_lint)
    assert failed["status"] == "failed" and calls == ["lint"]
    with pytest.raises(ValueError, match="not current and passing"):
        validate_wrapper_workflow(
            config_validation_receipt=Path(failed["receipt_path"]),
            wrapper_bundle=bundle, state_root=options["state_root"],
            repository_root=options["repository_root"], fetcher=fetcher,
            wrapper_runner=wrapper_runner, pins=options["pins"])
    Path(wrapper_receipt["wrapper"]["candidate_artifact"]).write_text("changed\n")
    with pytest.raises(ValueError, match="candidate changed"):
        load_admitted_profile(
            core_key="example/cpu", profile_id=admitted["profile_id"],
            state_root=options["state_root"], repository_root=options["repository_root"],
            pins=options["pins"])
