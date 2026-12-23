"""Pin and plan one reviewed Perf stage without choosing a target for the user."""

from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import Sequence


_SHA256 = re.compile(r"[0-9a-f]{64}\Z")
_STAGES = {"asic", "fpga_metrics", "fpga_hardware"}
_REQUIRED = ("stage", "target_id", "target_profile", "stage source set")


@dataclass(frozen=True)
class PerfReadiness:
    status: str
    reason: str
    component_revision: str
    source_revision: str
    config_sha256: str
    stage_config_sha256: str | None
    selected_profile: str | None
    required_facts: tuple[str, ...]
    selection_sha256: str | None = None
    catalog_sha256: str | None = None
    stage: str | None = None
    target_id: str | None = None
    plan_digest: str | None = None
    plan_path: str | None = None
    argv: tuple[str, ...] = ()
    stdout_path: str | None = None
    stderr_path: str | None = None

    def as_dict(self) -> dict:
        data = asdict(self)
        data["argv"] = list(self.argv)
        return data


def _revision(root: Path) -> str:
    result = subprocess.run(
        ["git", "-C", str(root), "rev-parse", "--verify", "HEAD"],
        capture_output=True, text=True, timeout=10, check=False,
    )
    value = result.stdout.strip()
    if result.returncode or not re.fullmatch(r"[0-9a-f]{40}", value):
        raise ValueError("Perf source or component has no exact Git revision")
    return value


def _regular(path: Path, label: str) -> Path:
    if path.is_symlink() or not path.is_file():
        raise ValueError(f"{label} is not a regular file")
    return path.resolve(strict=True)


def _json(path: Path, label: str) -> tuple[dict, str]:
    raw = _regular(path, label).read_bytes()
    try:
        value = json.loads(raw)
    except (UnicodeError, ValueError) as exc:
        raise ValueError(f"{label} is not JSON") from exc
    if not isinstance(value, dict):
        raise ValueError(f"{label} is not a JSON object")
    return value, hashlib.sha256(raw).hexdigest()


def inspect_perf_readiness(
    *, config_path: Path, source_root: Path, component_root: Path,
    expected_config_sha256: str, expected_source_revision: str,
    expected_component_revision: str, expected_repository_url: str,
    selection_path: Path | None = None,
    stage_config_path: Path | None = None,
    output_root: Path | None = None,
    extra_python_paths: Sequence[Path] = (),
    timeout_seconds: int = 90,
) -> PerfReadiness:
    """Plan a cataloged Perf target; leave unselected URL jobs blocked.

    The admin selection is keyed to the admitted URL, source/config digests,
    and Perf gitlink. Perf's own catalog must reference those exact core paths.
    Only its public ``plan`` command is called here; no synthesis starts.
    """
    config = Path(config_path)
    config_data, config_sha = _json(config, "Perf config")
    source = Path(source_root).resolve(strict=True)
    component = Path(component_root).resolve(strict=True)
    source_revision, component_revision = _revision(source), _revision(component)
    if (config_sha != expected_config_sha256 or source_revision != expected_source_revision
            or component_revision != expected_component_revision):
        raise ValueError("Perf selected input identity changed")

    def finish(status: str, reason: str, **more) -> PerfReadiness:
        return PerfReadiness(
            status, reason, component_revision, source_revision, config_sha,
            more.get("stage_config_sha256"), more.get("target_id"),
            _REQUIRED if status == "blocked" else (),
            selection_sha256=more.get("selection_sha256"),
            catalog_sha256=more.get("catalog_sha256"), stage=more.get("stage"),
            target_id=more.get("target_id"), plan_digest=more.get("plan_digest"),
            plan_path=more.get("plan_path"),
            argv=more.get("argv", ()), stdout_path=more.get("stdout_path"),
            stderr_path=more.get("stderr_path"),
        )

    if selection_path is None:
        return finish("blocked", "no reviewed FPGA or ASIC stage profile is selected")
    selection, selection_sha = _json(Path(selection_path), "Perf selection")
    if (selection.get("kind") != "processorci-perf-selection"
            or selection.get("schema_version") != "1.0.0"):
        raise ValueError("Perf selection has an unsupported format")
    pins = {
        "repository_url": expected_repository_url,
        "source_revision": source_revision,
        "config_sha256": config_sha,
        "component_revision": component_revision,
    }
    if any(selection.get(key) != value for key, value in pins.items()):
        raise ValueError("Perf selection differs from selected URL job")
    stage_config = config
    stage_config_sha = config_sha
    if stage_config_path is not None:
        stage_config = Path(stage_config_path)
        stage_data, stage_config_sha = _json(stage_config, "Perf stage config")
        if stage_data != (config_data | {"source_revision": source_revision}):
            raise ValueError("Perf stage config differs from admitted core config")
    if selection.get("stage_config_sha256") != stage_config_sha:
        raise ValueError("Perf selection has a different stage config digest")
    stage, target_id = selection.get("stage"), selection.get("target_id")
    if stage not in _STAGES or not isinstance(target_id, str) or not target_id:
        raise ValueError("Perf selection has no supported stage and target")
    catalog_name, catalog_digest = selection.get("catalog_path"), selection.get("catalog_sha256")
    if (not isinstance(catalog_name, str) or not Path(catalog_name).is_absolute()
            or not isinstance(catalog_digest, str) or not _SHA256.fullmatch(catalog_digest)):
        raise ValueError("Perf selection has no byte-pinned catalog")
    catalog, actual_catalog_sha = _json(Path(catalog_name), "Perf catalog")
    if actual_catalog_sha != catalog_digest:
        raise ValueError("Perf catalog bytes changed")
    if (catalog.get("kind") != "perf-phase1-catalog"
            or catalog.get("schema_version") != "1.0.0"
            or not isinstance(catalog.get("selections"), dict)):
        raise ValueError("Perf catalog format is unsupported")
    entry = catalog["selections"].get(f"{stage}:{target_id}")
    if not isinstance(entry, dict):
        return finish("blocked", "selected Perf target is absent from reviewed catalog",
                      stage=stage, target_id=target_id,
                      selection_sha256=selection_sha, catalog_sha256=catalog_digest)
    if (entry.get("config") != str(stage_config.resolve(strict=True))
            or entry.get("source_root") != str(source)):
        raise ValueError("Perf catalog would use different core inputs")
    if (config_data.get("source_revision") != source_revision
            and stage_config_path is None):
        return finish("blocked", "admitted config lacks Perf's required source_revision",
                      stage=stage, target_id=target_id,
                      stage_config_sha256=stage_config_sha,
                      selection_sha256=selection_sha, catalog_sha256=catalog_digest)
    if output_root is None:
        raise ValueError("Perf plan output root is required for a selected target")
    output = Path(output_root)
    output.mkdir(mode=0o700, parents=True, exist_ok=False)
    argv = (sys.executable, "-m", "scripts.job_cli", "--catalog", catalog_name,
            "plan", "--stage", stage, "--target", target_id)
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        [*(str(Path(path).resolve(strict=True)) for path in extra_python_paths), str(component)]
    )
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    env["PYTHONPYCACHEPREFIX"] = str(output / "pycache")
    process = subprocess.Popen(
        argv, cwd=component, env=env, stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, start_new_session=True,
    )
    try:
        stdout, stderr = process.communicate(timeout=timeout_seconds)
        code = process.returncode
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        stdout, stderr = process.communicate()
        stderr += b"\nPerf plan timed out\n"
        code = None
    stdout_path, stderr_path = output / "stdout.log", output / "stderr.log"
    stdout_path.write_bytes(stdout)
    stderr_path.write_bytes(stderr)
    if len(stdout) > 2 * 1024 * 1024 or len(stderr) > 2 * 1024 * 1024:
        return finish("blocked", "Perf plan output exceeded bound", stage=stage,
                      target_id=target_id, selection_sha256=selection_sha,
                      catalog_sha256=catalog_digest, argv=argv,
                      stdout_path=str(stdout_path), stderr_path=str(stderr_path))
    try:
        plan = json.loads(stdout)
    except (UnicodeError, ValueError):
        plan = None
    if (code != 0 or not isinstance(plan, dict)
            or not isinstance(plan.get("plan_digest"), str)
            or not _SHA256.fullmatch(plan["plan_digest"])):
        return finish("blocked", "Perf rejected the selected plan", stage=stage,
                      target_id=target_id, selection_sha256=selection_sha,
                      catalog_sha256=catalog_digest, argv=argv,
                      stdout_path=str(stdout_path), stderr_path=str(stderr_path))
    inputs = plan.get("input_receipt")
    if (not isinstance(inputs, dict) or inputs.get("config_sha256") != stage_config_sha
            or inputs.get("source_root") != str(source)
            or inputs.get("stage") != stage):
        raise ValueError("Perf planned different core inputs")
    plan_path = output / "plan.json"
    plan_path.write_bytes(stdout)
    return finish("planned", "selected Perf job is planned but not executed",
                  stage=stage, target_id=target_id,
                  stage_config_sha256=stage_config_sha,
                  selection_sha256=selection_sha, catalog_sha256=catalog_digest,
                  plan_digest=plan["plan_digest"], plan_path=str(plan_path), argv=argv,
                  stdout_path=str(stdout_path), stderr_path=str(stderr_path))
