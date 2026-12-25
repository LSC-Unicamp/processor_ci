"""Config validation stops before Wrapper when the selected lint fails."""

import hashlib
import json
from pathlib import Path

from processorci.adapters.discover import ConfigValidationResult
from processorci.adapters.wrapper import WrapperHandoff
from processorci.config_validation import validate_config_workflow
from processorci.repository import RepositoryRevision


def test_submitted_config_lint_gates_wrapper_workloads(tmp_path: Path):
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

    def fetcher(_url, _root, *, selected_sha):
        assert selected_sha == revision
        return RepositoryRevision("example/cpu", url, "main", revision, source)

    def lint_runner(*, config_path, frontend, **_kwargs):
        calls.append("lint")
        return ConfigValidationResult(
            status="validated", reason="passed",
            config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),
            source_revision=revision, frontend=frontend, receipt_path=None,
            stdout_path="", stderr_path="", argv=(), return_code=0)

    def wrapper_runner(*, config_path, frontend, **_kwargs):
        calls.append("wrapper")
        return WrapperHandoff(
            status="qualified", qualification="fully_qualified", reason="passed",
            source_revision=revision,
            config_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),
            component_revision="b" * 40, frontend=frontend,
            profile="wishbone-classic-master32", candidate_id=None,
            candidate_artifact=None, candidate_sha256=None,
            state_dir="", steps=())

    options = {"url": url, "config_path": config, "state_root": tmp_path / "state",
               "repository_root": Path(__file__).resolve().parents[1],
               "fetcher": fetcher, "wrapper_runner": wrapper_runner,
               "pins": {"discover": "c" * 40, "wrapper": "b" * 40}}
    passed = validate_config_workflow(**{**options, "url": None}, lint_runner=lint_runner)
    assert passed["status"] == "passed" and calls == ["lint", "wrapper"]
    receipt = json.loads(Path(passed["receipt_path"]).read_text())
    assert receipt["lint"]["status"] == "validated"
    assert receipt["wrapper"]["status"] == "qualified"
    calls.clear()

    def failed_lint(**kwargs):
        return ConfigValidationResult(**{**lint_runner(**kwargs).as_dict(),
                                         "status": "failed", "reason": "HDL lint failed"})

    failed = validate_config_workflow(**options, lint_runner=failed_lint)
    assert failed["status"] == "failed" and calls == ["lint"]
    assert failed["wrapper_status"] == "not_run"
