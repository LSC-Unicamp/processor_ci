"""Selected catalog profiles stay distinct and cannot bypass neutral admission."""

from pathlib import Path

import pytest

from processorci.catalog import Catalog
from processorci.catalog_runs import build_catalog_plan, execute_catalog_entry
from processorci.repository import RepositoryRevision, SourceAssets
from processorci.results import RunStore
from processorci.workflow import _catalog_source_parity


ROOT = Path(__file__).resolve().parents[1]


def test_named_core_selection_and_parallel_plan_keep_variants_distinct(tmp_path):
    catalog = Catalog(ROOT)
    pico = catalog.get("picorv32")
    assert catalog.select(config_key="picorv32") == (pico,)
    assert catalog.select(core="https://github.com/YosysHQ/picorv32") == (pico,)
    variants = catalog.select(core="https://github.com/SpinalHDL/VexRiscv",
                              all_profiles=True)
    assert len(variants) > 1
    with pytest.raises(ValueError, match="multiple configs"):
        catalog.select(core="https://github.com/SpinalHDL/VexRiscv")
    plan = build_catalog_plan(
        variants, state_root=tmp_path, component_pins={"wrapper": "a" * 40},
        processorci_revision="b" * 40)
    assert len(plan.jobs) == len(variants)
    assert len({job.job_id for job in plan.jobs}) == len(variants)
    assert len({job.config_digest for job in plan.jobs}) == len(variants)
    assert all(job.stage == "catalog_intake" for job in plan.jobs)
    assert all("catalog-execute" in job.argv for job in plan.jobs)


def test_exact_catalog_source_preflight_routes_to_fresh_neutral_workflow(tmp_path):
    entry = Catalog(ROOT).get("picorv32")
    source = tmp_path / "source"
    source.mkdir()
    (source / "picorv32.v").write_text("module picorv32; endmodule\n")

    def fetcher(url, work_root, *, selected_sha):
        assert url == entry.repository
        assert selected_sha == entry.source_revision
        return RepositoryRevision(entry.core_key, url, "main", selected_sha,
                                  source, SourceAssets())

    pins = {"wrapper": "a" * 40}
    with pytest.raises(ValueError, match="pinned config or source"):
        execute_catalog_entry(
            repository_root=ROOT, state_root=tmp_path / "state", ref=entry.ref,
            expected_config_sha256="0" * 64,
            expected_source_revision=entry.source_revision,
            component_pins=pins, fetcher=fetcher)
    calls = []

    def workflow_runner(url, **kwargs):
        calls.append((url, kwargs))
        return {"status": "blocked", "run_id": "1" * 32,
                "summary": {"reason": "source inputs differ"}}

    result = execute_catalog_entry(
        repository_root=ROOT, state_root=tmp_path / "state", ref=entry.ref,
        expected_config_sha256=entry.config_sha256,
        expected_source_revision=entry.source_revision,
        component_pins=pins, fetcher=fetcher, workflow_runner=workflow_runner)
    assert result["status"] == "blocked"
    assert result["reason"] == "source inputs differ"
    assert calls[0][1]["source_sha"] == entry.source_revision
    assert calls[0][1]["catalog_config_sha256"] == entry.config_sha256
    assert calls[0][1]["allow_locked_initial"] is True
    receipt = RunStore(tmp_path / "state" / "catalog-profiles" / entry.catalog_id /
                       entry.config_key).get_run(result["preflight_run_id"])
    assert receipt["config_digest"] == entry.config_sha256
    assert next(row for row in receipt["attempts"] if row["stage"] == "source")["status"] == "passed"
    assert next(row for row in receipt["attempts"] if row["stage"] == "workflow")["status"] == "blocked"


def test_catalog_alignment_requires_same_compiled_inputs(tmp_path):
    entry = Catalog(ROOT).get("picorv32")
    neutral = tmp_path / "neutral.json"
    report = tmp_path / "report.json"
    neutral.write_text(__import__("json").dumps({
        "repository": entry.repository, "elaboration": {"top": "picorv32"},
        "source_sets": {"files": ["picorv32.v"], "include_dirs": []},
        "tool_options": {"simulation": {"flags": {"verilator": []}}},
    }))
    report.write_text(__import__("json").dumps({
        "successful_candidate": {"compile_command": ["verilator", "--language", "1800-2017"]}}))
    assert _catalog_source_parity(entry.config_path, neutral, report)[0]
    neutral.write_text(neutral.read_text().replace("picorv32.v", "other.v"))
    assert not _catalog_source_parity(entry.config_path, neutral, report)[0]
