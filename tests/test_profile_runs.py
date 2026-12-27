"""Admitted versions retain distinct batch identities and terminal results."""

import json
from pathlib import Path
from types import SimpleNamespace

from processorci import cli
from processorci.profile_runs import build_profile_plan, summarize_profile_sweep
from processorci.scheduler import Plan


def test_admitted_versions_plan_and_report_independently(tmp_path: Path):
    state = tmp_path / "state"
    pins = {"wrapper": "a" * 40}
    profiles = []
    for version, digit in ((1, "b"), (2, "c")):
        profiles.append(("example/cpu", {
            "core_key": "example/cpu", "profile_id": digit * 64,
            "version": version, "source_revision": "d" * 40,
            "config_sha256": "e" * 64,
            "wrapper_candidate_sha256": digit * 64,
        }))
    plan = build_profile_plan(
        profiles, state_root=state, component_pins=pins,
        processorci_revision="f" * 40)
    assert len(plan.jobs) == 2
    assert len({job.job_id for job in plan.jobs}) == 2
    assert Plan.from_dict(plan.as_dict()).as_dict() == plan.as_dict()
    scheduler_root = state / "scheduler"
    attempts = {}
    for index, job in enumerate(plan.jobs):
        attempt_id = f"{index + 1:032x}"
        output = (scheduler_root / "jobs" / job.job_id / "attempts" /
                  attempt_id / "stdout.log")
        output.parent.mkdir(parents=True)
        output.write_text(json.dumps({
            "core_key": "example/cpu", "profile_id": job.argv[-1],
            "source_sha": "d" * 40, "config_digest": "e" * 64,
            "status": "passed" if index == 0 else "blocked",
            "run_id": f"{index + 1:032x}",
            "summary": {"reason": "" if index == 0 else "target unavailable"},
        }))
        attempts[job.name] = {"status": "passed", "attempt_id": attempt_id}
    sweep = SimpleNamespace(sweep_id="1" * 32, jobs=attempts)
    summary = summarize_profile_sweep(sweep, plan, scheduler_root)
    assert summary["status"] == "blocked"
    assert summary["counts"]["passed"] == 1
    assert summary["counts"]["blocked"] == 1


def test_tracked_run_requires_explicit_selection_when_legacy_and_admitted_coexist(
        tmp_path: Path, monkeypatch, capsys):
    state = tmp_path / "state"
    state.mkdir()
    (state / "registry.json").write_text(json.dumps({
        "schema_version": 1,
        "cores": {"example/cpu": {
            "url": "https://github.com/example/cpu.git", "branch": "main",
            "config": {"digest": "a" * 64},
            "profiles": {"b" * 64: {"profile_id": "b" * 64}},
        }},
    }))
    assert cli.main(["--state-root", str(state), "run", "example/cpu"]) == 2
    assert "select --legacy or --profile-id" in capsys.readouterr().out

    selected = []
    monkeypatch.setattr(cli, "onboard", lambda *args, **kwargs: (
        selected.append(("legacy", kwargs)) or {"status": "passed"}))
    monkeypatch.setattr(cli, "_execute_profile", lambda *args, **kwargs: (
        selected.append(("profile", args, kwargs)) or {"status": "passed"}))
    assert cli.main(["--state-root", str(state), "run", "example/cpu",
                     "--legacy", "--extension", "M"]) == 0
    assert selected[-1][1]["test_extension"] == "M"
    assert cli.main(["--state-root", str(state), "run", "example/cpu",
                     "--profile-id", "b" * 64, "--case-id", "one"]) == 0
    assert selected[-1] == ("profile", (state, "example/cpu", "b" * 64),
                            {"family": None, "extension": None, "case_id": "one",
                             "workload_package": None})
