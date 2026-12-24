"""Pure, mode-independent job identity and dependency-graph validation."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Iterable, Mapping


_SHA40 = re.compile(r"[0-9a-f]{40}\Z")
_SHA64 = re.compile(r"[0-9a-f]{64}\Z")
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.:/-]{0,127}\Z")
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _canonical(value: object) -> bytes:
    return json.dumps(value, sort_keys=True, separators=(",", ":"),
                      ensure_ascii=True, allow_nan=False).encode()


def _hash(value: object) -> str:
    return hashlib.sha256(_canonical(value)).hexdigest()


def _valid_name(value: object) -> bool:
    return isinstance(value, str) and bool(_NAME.fullmatch(value)) and ".." not in value


@dataclass(frozen=True)
class ResourceNeed:
    cpu: int
    memory_bytes: int
    scratch_bytes: int
    timeout_seconds: int
    exclusive: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        if any(type(value) is not int or value <= 0 for value in (
                self.cpu, self.memory_bytes, self.scratch_bytes,
                self.timeout_seconds)):
            raise ValueError("job resources must be positive integers")
        if (not isinstance(self.exclusive, tuple)
                or len(set(self.exclusive)) != len(self.exclusive)
                or any(not _valid_name(name) for name in self.exclusive)):
            raise ValueError("exclusive resource names are invalid or duplicated")

    def as_dict(self) -> dict:
        return {"cpu": self.cpu, "memory_bytes": self.memory_bytes,
                "scratch_bytes": self.scratch_bytes,
                "timeout_seconds": self.timeout_seconds,
                "exclusive": list(self.exclusive)}


@dataclass(frozen=True)
class JobSpec:
    name: str
    core_key: str
    source_sha: str
    config_digest: str
    component_pins: tuple[tuple[str, str], ...]
    stage: str
    argv: tuple[str, ...]
    resources: ResourceNeed
    target_id: str | None = None
    selection_digest: str | None = None
    dependencies: tuple[str, ...] = ()
    environment: tuple[tuple[str, str], ...] = ()

    def __post_init__(self) -> None:
        if (not _valid_name(self.name) or not _valid_name(self.core_key)
                or not _valid_name(self.stage)
                or not isinstance(self.source_sha, str)
                or not _SHA40.fullmatch(self.source_sha)
                or not isinstance(self.config_digest, str)
                or not _SHA64.fullmatch(self.config_digest)
                or (self.selection_digest is not None
                    and (not isinstance(self.selection_digest, str)
                         or not _SHA64.fullmatch(self.selection_digest)))
                or (self.target_id is not None
                    and not _valid_name(self.target_id))):
            raise ValueError("job identity is invalid")
        if (not isinstance(self.component_pins, tuple) or not self.component_pins
                or tuple(sorted(self.component_pins)) != self.component_pins
                or len({name for name, _ in self.component_pins}) != len(self.component_pins)
                or any(not _valid_name(name) or not isinstance(pin, str)
                       or not (_SHA40.fullmatch(pin) or _SHA64.fullmatch(pin))
                       for name, pin in self.component_pins)):
            raise ValueError("component pins must be sorted, unique full digests")
        if (not isinstance(self.argv, tuple) or not self.argv
                or any(not isinstance(arg, str) or not arg or "\0" in arg
                                 for arg in self.argv)):
            raise ValueError("job argv is invalid")
        if (not isinstance(self.dependencies, tuple)
                or len(set(self.dependencies)) != len(self.dependencies)
                or any(not _valid_name(name) for name in self.dependencies)
                or self.name in self.dependencies):
            raise ValueError("job dependencies are invalid")
        if (not isinstance(self.environment, tuple)
                or tuple(sorted(self.environment)) != self.environment
                or len({name for name, _ in self.environment}) != len(self.environment)
                or any(not _ENV_NAME.fullmatch(name) or not isinstance(value, str)
                       or "\0" in value for name, value in self.environment)):
            raise ValueError("job environment must be sorted and valid")

    @classmethod
    def create(cls, *, name: str, core_key: str, source_sha: str,
               config_digest: str, component_pins: Mapping[str, str],
               stage: str, argv: Iterable[str], resources: ResourceNeed,
               target_id: str | None = None,
               selection_digest: str | None = None,
               dependencies: Iterable[str] = (),
               environment: Mapping[str, str] | None = None) -> JobSpec:
        return cls(name, core_key, source_sha, config_digest,
                   tuple(sorted(component_pins.items())), stage, tuple(argv),
                   resources, target_id, selection_digest,
                   tuple(dependencies), tuple(sorted((environment or {}).items())))

    def payload(self) -> dict:
        return {"name": self.name, "core_key": self.core_key,
                "source_sha": self.source_sha, "config_digest": self.config_digest,
                "component_pins": dict(self.component_pins), "stage": self.stage,
                "target_id": self.target_id, "selection_digest": self.selection_digest,
                "dependencies": list(self.dependencies), "argv": list(self.argv),
                "environment": dict(self.environment), "resources": self.resources.as_dict()}

    @property
    def job_id(self) -> str:
        return _hash({"schema_version": 1, **self.payload()})

    def as_dict(self) -> dict:
        return {"job_id": self.job_id, **self.payload()}

    @classmethod
    def from_dict(cls, value: Mapping) -> JobSpec:
        if not isinstance(value, Mapping) or set(value) != {
                "job_id", "name", "core_key", "source_sha", "config_digest",
                "component_pins", "stage", "target_id", "selection_digest",
                "dependencies", "argv", "environment", "resources"}:
            raise ValueError("job document has invalid fields")
        resources = value["resources"]
        if not isinstance(resources, Mapping) or set(resources) != {
                "cpu", "memory_bytes", "scratch_bytes", "timeout_seconds", "exclusive"}:
            raise ValueError("job resource document has invalid fields")
        if (not isinstance(value["component_pins"], Mapping)
                or not isinstance(value["environment"], Mapping)
                or any(not isinstance(value[key], list) for key in (
                    "dependencies", "argv"))
                or not isinstance(resources["exclusive"], list)):
            raise ValueError("job document has invalid collection fields")
        job = cls.create(
            name=value["name"], core_key=value["core_key"],
            source_sha=value["source_sha"], config_digest=value["config_digest"],
            component_pins=value["component_pins"], stage=value["stage"],
            argv=value["argv"], target_id=value["target_id"],
            selection_digest=value["selection_digest"],
            dependencies=value["dependencies"], environment=value["environment"],
            resources=ResourceNeed(resources["cpu"], resources["memory_bytes"],
                                   resources["scratch_bytes"], resources["timeout_seconds"],
                                   tuple(resources["exclusive"])))
        if job.job_id != value["job_id"]:
            raise ValueError("job content differs from its identity")
        return job


@dataclass(frozen=True)
class Plan:
    jobs: tuple[JobSpec, ...]
    plan_id: str

    def as_dict(self) -> dict:
        return {"schema_version": 1, "plan_id": self.plan_id,
                "jobs": [job.as_dict() for job in self.jobs]}

    @classmethod
    def from_dict(cls, value: Mapping) -> Plan:
        if (not isinstance(value, Mapping) or set(value) != {
                "schema_version", "plan_id", "jobs"}
                or value["schema_version"] != 1 or not isinstance(value["jobs"], list)):
            raise ValueError("plan document has invalid fields")
        plan = build_plan(JobSpec.from_dict(item) for item in value["jobs"])
        if plan.plan_id != value["plan_id"]:
            raise ValueError("plan content differs from its identity")
        return plan


def build_plan(jobs: Iterable[JobSpec]) -> Plan:
    """Freeze a complete DAG; execution mode and attempt ID do not enter keys."""
    ordered = tuple(sorted(jobs, key=lambda job: job.name))
    by_name = {job.name: job for job in ordered}
    if not ordered or len(by_name) != len(ordered):
        raise ValueError("plan needs unique named jobs")
    if len({job.job_id for job in ordered}) != len(ordered):
        raise ValueError("plan has duplicate job identities")
    for job in ordered:
        if any(name not in by_name for name in job.dependencies):
            raise ValueError("plan refers to a missing dependency")
    visiting: set[str] = set()
    done: set[str] = set()

    def visit(name: str) -> None:
        if name in visiting:
            raise ValueError("plan has a dependency cycle")
        if name in done:
            return
        visiting.add(name)
        for dep in by_name[name].dependencies:
            visit(dep)
        visiting.remove(name)
        done.add(name)

    for job in ordered:
        visit(job.name)
    payload = {"schema_version": 1, "jobs": [job.as_dict() for job in ordered]}
    return Plan(ordered, _hash(payload))
