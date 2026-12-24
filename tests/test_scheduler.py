"""Bounded process checks for I4 plan identity, admission and attempt safety."""

from __future__ import annotations

import json
from pathlib import Path
import sys
import uuid

import pytest

from processorci.scheduler import JobSpec, ResourceNeed, build_plan, run_plan


_MEM = 256 * 1024 * 1024
_SCRATCH = 1024 * 1024
_SCRIPT = (
    "import json,os,time; "
    "start=time.time_ns(); time.sleep(0.30); "
    "print(json.dumps({'start':start,'end':time.time_ns(),"
    "'cpus':len(os.sched_getaffinity(0))}))"
)


def _job(name: str, *, core: str = "core/a", deps: tuple[str, ...] = (),
         script: str = _SCRIPT, exclusive: tuple[str, ...] = (),
         memory: int = _MEM, scratch: int = _SCRATCH,
         selection: str | None = None) -> JobSpec:
    return JobSpec.create(
        name=name, core_key=core, source_sha=("a" if core == "core/a" else "d") * 40,
        config_digest="b" * 64, component_pins={"wrapper": "c" * 40},
        stage="source", target_id="target", selection_digest=selection,
        dependencies=deps, argv=(sys.executable, "-c", script),
        resources=ResourceNeed(1, memory, scratch, 5, exclusive))


def _windows(result) -> dict[str, tuple[int, int]]:
    rows = {}
    for name, receipt in result.jobs.items():
        if receipt["status"] == "passed":
            value = json.loads(Path(receipt["stdout"]["path"]).read_text())
            rows[name] = value["start"], value["end"]
            assert value["cpus"] == 1
    return rows


def test_one_plan_has_same_ids_serial_and_parallel_with_dependent_wait(tmp_path):
    first = _job("a/source", core="core/a")
    other = _job("b/source", core="core/b")
    dependent = _job("a/wrapper", core="core/a", deps=(first.name,))
    plan = build_plan((other, dependent, first))
    assert plan.plan_id == build_plan((first, other, dependent)).plan_id
    parallel = run_plan(plan, tmp_path / "parallel", mode="parallel", max_jobs=2,
                        cpu_budget=2, memory_budget_bytes=2 * _MEM,
                        scratch_budget_bytes=2 * _SCRATCH,
                        resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    serial = run_plan(plan, tmp_path / "serial", mode="serial", max_jobs=2,
                      cpu_budget=2, memory_budget_bytes=2 * _MEM,
                      scratch_budget_bytes=2 * _SCRATCH,
                      resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    assert parallel.status == serial.status == "passed"
    assert {row["job_id"] for row in parallel.jobs.values()} == {
        first.job_id, other.job_id, dependent.job_id}
    assert {row["job_id"] for row in parallel.jobs.values()} == {
        row["job_id"] for row in serial.jobs.values()}
    p = _windows(parallel)
    s = _windows(serial)
    assert max(p[first.name][0], p[other.name][0]) < min(
        p[first.name][1], p[other.name][1])
    assert p[dependent.name][0] >= p[first.name][1]
    ordered = sorted(s.values())
    assert all(before[1] <= after[0] for before, after in zip(ordered, ordered[1:]))
    assert Path(parallel.receipt_path).is_file()


def test_resource_and_exclusive_admission_block_only_matching_jobs(tmp_path):
    board_a = _job("a/board", exclusive=("board:one",))
    board_b = _job("b/board", core="core/b", exclusive=("board:one",))
    independent = _job("a/other")
    plan = build_plan((board_a, board_b, independent))
    result = run_plan(plan, tmp_path / "run", mode="parallel", max_jobs=3,
                      cpu_budget=2, memory_budget_bytes=2 * _MEM,
                      scratch_budget_bytes=2 * _SCRATCH,
                      resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    assert result.status == "passed"
    times = _windows(result)
    assert (times[board_a.name][1] <= times[board_b.name][0]
            or times[board_b.name][1] <= times[board_a.name][0])
    impossible = _job("a/too-large", memory=3 * _MEM)
    blocked = run_plan(build_plan([impossible]), tmp_path / "blocked",
                       cpu_budget=1, memory_budget_bytes=2 * _MEM,
                       scratch_budget_bytes=2 * _SCRATCH,
                       resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    assert blocked.jobs[impossible.name]["reason"] == "resource_request_exceeds_budget"
    assert blocked.jobs[impossible.name]["status"] == "blocked"


def test_failed_dependency_preserves_independent_job_and_retry_logs(tmp_path):
    bad = _job("a/bad", script="import sys; print('failed'); sys.exit(7)")
    dependent = _job("a/after", deps=(bad.name,))
    good = _job("b/good", core="core/b", script="print('independent')")
    plan = build_plan((bad, dependent, good))
    first = run_plan(plan, tmp_path / "state", mode="parallel", max_jobs=2,
                     cpu_budget=2, memory_budget_bytes=2 * _MEM,
                     scratch_budget_bytes=2 * _SCRATCH,
                     resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    assert first.status == "failed"
    assert [first.jobs[name]["status"] for name in (bad.name, dependent.name, good.name)] == [
        "failed", "blocked", "passed"]
    saved = Path(first.jobs[bad.name]["stdout"]["path"])
    original = saved.read_bytes()
    second = run_plan(plan, tmp_path / "state", mode="serial",
                      cpu_budget=1, memory_budget_bytes=2 * _MEM,
                      scratch_budget_bytes=2 * _SCRATCH,
                      resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    assert second.jobs[bad.name]["attempt_id"] != first.jobs[bad.name]["attempt_id"]
    assert saved.read_bytes() == original == b"failed\n"


def test_missing_worker_receipt_is_interrupted_and_next_attempt_can_pass(tmp_path):
    flag = tmp_path / "allow"
    script = ("import os,signal,pathlib; "
              f"f=pathlib.Path({str(flag)!r}); "
              "os.kill(os.getppid(),signal.SIGKILL) if not f.exists() else print('recovered')")
    job = _job("a/retry", script=script)
    plan = build_plan([job])
    first = run_plan(plan, tmp_path / "state", cpu_budget=1,
                     memory_budget_bytes=2 * _MEM, scratch_budget_bytes=2 * _SCRATCH,
                     resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    assert first.jobs[job.name]["status"] == "interrupted"
    prior = Path(first.jobs[job.name]["stdout"]["path"])
    prior_bytes = prior.read_bytes()
    flag.touch()
    second = run_plan(plan, tmp_path / "state", cpu_budget=1,
                      memory_budget_bytes=2 * _MEM, scratch_budget_bytes=2 * _SCRATCH,
                      resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    assert second.status == "passed"
    assert second.jobs[job.name]["attempt_id"] != first.jobs[job.name]["attempt_id"]
    assert prior.read_bytes() == prior_bytes


def test_plan_identity_rejects_pin_drift_and_invalid_dependency():
    first = _job("a/source", selection="1" * 64)
    with_contract_manifest = JobSpec.create(
        name="a/contracts", core_key="core/a", source_sha="a" * 40,
        config_digest="b" * 64,
        component_pins={"wrapper": "c" * 40,
                        "configuration_contracts_manifest": "e" * 64},
        stage="source", argv=(sys.executable, "-c", "pass"),
        resources=ResourceNeed(1, _MEM, _SCRATCH, 5))
    assert with_contract_manifest.job_id != first.job_id
    changed = _job("a/source", selection="2" * 64)
    assert first.job_id != changed.job_id
    assert build_plan([first]).plan_id != build_plan([changed]).plan_id
    with pytest.raises(ValueError, match="missing dependency"):
        build_plan([_job("a/dependent", deps=("a/missing",))])
    with pytest.raises(ValueError, match="cycle"):
        build_plan([_job("a/one", deps=("a/two",)),
                    _job("a/two", deps=("a/one",))])


def test_live_resource_probe_prevents_launch(tmp_path):
    job = _job("a/source")
    result = run_plan(build_plan([job]), tmp_path / "state", cpu_budget=1,
                      memory_budget_bytes=2 * _MEM,
                      scratch_budget_bytes=2 * _SCRATCH,
                      admission_timeout_seconds=0.1,
                      resource_probe=lambda _: (0, 0))
    assert result.jobs[job.name]["status"] == "blocked"
    assert result.jobs[job.name]["reason"] == "host_resources_unavailable"
    assert not (tmp_path / "state" / "jobs" / job.job_id / "attempts" /
                result.jobs[job.name]["attempt_id"] / "command.json").exists()


def test_recovery_marks_abandoned_attempt_without_replacing_its_logs(tmp_path):
    job = _job("a/source", script="print('new attempt')")
    plan = build_plan([job])
    state = tmp_path / "state"
    old = state / "jobs" / job.job_id / "attempts" / uuid.uuid4().hex
    (old / "work").mkdir(parents=True)
    (old / "stdout.log").write_bytes(b"partial old output\n")
    (old / "stderr.log").write_bytes(b"")
    (old / "launch.json").write_text(json.dumps({"pid": 99999999,
                                                   "start_ticks": None,
                                                   "started_at_ns": 1}))
    result = run_plan(plan, state, cpu_budget=1,
                      memory_budget_bytes=2 * _MEM,
                      scratch_budget_bytes=2 * _SCRATCH,
                      resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    prior = json.loads((old / "attempt.json").read_text())
    assert prior["status"] == "interrupted"
    assert prior["reason"] == "missing_attempt_receipt"
    assert (old / "stdout.log").read_bytes() == b"partial old output\n"
    assert result.status == "passed"
    assert result.jobs[job.name]["attempt_id"] != old.name


def test_fair_admission_starts_two_cores_before_second_job_of_one(tmp_path):
    jobs = (_job("a/one"), _job("a/two"),
            _job("b/one", core="core/b"))
    result = run_plan(build_plan(jobs), tmp_path / "state",
                      mode="parallel", max_jobs=2, cpu_budget=2,
                      memory_budget_bytes=2 * _MEM,
                      scratch_budget_bytes=2 * _SCRATCH,
                      resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    times = _windows(result)
    assert max(times["a/one"][0], times["b/one"][0]) < min(
        times["a/one"][1], times["b/one"][1])
    assert times["a/two"][0] >= min(times["a/one"][1], times["b/one"][1])


def test_worker_enforces_scratch_cap_with_retained_failure_receipt(tmp_path):
    script = ("import pathlib,time; "
              "pathlib.Path('overflow.bin').write_bytes(b'x' * 2048); "
              "time.sleep(1)")
    job = _job("a/overflow", script=script, scratch=1024)
    result = run_plan(build_plan([job]), tmp_path / "state", cpu_budget=1,
                      memory_budget_bytes=2 * _MEM,
                      scratch_budget_bytes=2 * _SCRATCH,
                      resource_probe=lambda _: (4 * _MEM, 4 * _SCRATCH))
    receipt = result.jobs[job.name]
    assert receipt["status"] == "failed"
    assert receipt["reason"] == "scratch_limit"
    assert receipt["scratch_bytes"] == 2048
    assert Path(result.receipt_path).is_file()
