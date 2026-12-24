"""Pinned evidence and conflict handling for one RTL execution target.

The Controller and Communication source pins describe available implementation
bytes. They do not by themselves establish the parameters or behavior of a
particular generated Wrapper instance. Callers supply fact claims only after
checking the selected instance or a bounded execution receipt.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from processorci.adapters.wrapper import WrapperHandoff


FACT_NAMES = (
    "reset_pc", "reset_sequence", "memory_map", "memory_size", "image_loading",
    "clocks", "cycle_limit", "wall_timeout", "completion_observer", "host_transport",
)
_SOURCE_PATHS = {
    "controller": ("rtl/controller.sv", "rtl/interpreter.sv", "rtl/memory.sv", "rtl/reset.sv"),
    "communication": ("core/serial.py",),
}
_SHA = re.compile(r"[0-9a-f]{64}\Z")
_REVISION = re.compile(r"[0-9a-f]{40}\Z")


@dataclass(frozen=True)
class EvidenceRef:
    """A checked file and exact nonempty excerpt within it.

    ``component`` is Controller, Communication, core source, the generated
    Wrapper candidate, or a selected execution artifact. Source paths are
    relative to their checkout; candidate and artifact paths are absolute.
    The excerpt must occur verbatim in the cited file; semantic interpretation
    remains a caller duty.
    """

    component: str
    path: str
    sha256: str
    locator: str


@dataclass(frozen=True)
class TargetFactClaim:
    name: str
    status: str  # verified or assumed
    value: Any
    evidence: tuple[EvidenceRef, ...]


@dataclass(frozen=True)
class TargetFactReceipt:
    schema_version: int
    status: str
    source_revision: str
    config_sha256: str
    discover_report_sha256: str | None
    wrapper_revision: str
    wrapper_candidate_sha256: str
    controller_revision: str
    communication_revision: str
    source_pins: dict[str, dict[str, str]]
    facts: dict[str, dict[str, Any]]
    conflicts: tuple[str, ...]
    unresolved: tuple[str, ...]
    identity_payload: dict[str, Any]
    identity_digest: str
    digest: str

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _git(root: Path, *args: str) -> bytes:
    result = subprocess.run(("git", "-C", str(root), *args), capture_output=True,
                            timeout=10, check=False)
    if result.returncode:
        raise ValueError(f"source revision or tracked file is unavailable: {root}")
    return result.stdout


def _revision(root: Path) -> str:
    value = _git(root, "rev-parse", "--verify", "HEAD").decode("ascii").strip()
    if not _REVISION.fullmatch(value):
        raise ValueError("component has no exact Git revision")
    return value


def _checked_source(root: Path, relative: str) -> str:
    if (Path(relative).is_absolute() or ".." in Path(relative).parts
            or not relative or relative == "."):
        raise ValueError(f"source path is not relative to component: {relative}")
    path = root / relative
    if path.is_symlink() or not path.is_file() or not path.resolve(strict=True).is_relative_to(root):
        raise ValueError(f"source file is missing or unsafe: {relative}")
    selected = path.read_bytes()
    if selected != _git(root, "show", f"HEAD:{relative}"):
        raise ValueError(f"source file differs from component revision: {relative}")
    return hashlib.sha256(selected).hexdigest()


def _prepared_source_hashes(
    report_path: Path, report_sha256: str, source_revision: str,
    config_sha256: str,
) -> dict[str, str]:
    if not _SHA.fullmatch(report_sha256) or report_path.is_symlink() or not report_path.is_file():
        raise ValueError("Discover report pin is missing or unsafe")
    raw = report_path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != report_sha256:
        raise ValueError("Discover report differs from selected digest")
    try:
        report = json.loads(raw)
    except ValueError as exc:
        raise ValueError("Discover report is not JSON") from exc
    canonical = report.get("canonical_config_artifact") if isinstance(report, dict) else None
    if (not isinstance(report, dict) or report.get("source_revision") != source_revision
            or report.get("source_dirty") is True
            or report.get("source_pin_reusable") is not True
            or report.get("final_status") != "success"
            or not isinstance(canonical, dict)
            or canonical.get("sha256") != config_sha256):
        raise ValueError("Discover report does not pin selected source and config")
    selected = report.get("successful_candidate") or {}
    paths = selected.get("files") if isinstance(selected, dict) else None
    refs = report.get("artifact_references")
    if not isinstance(paths, list) or not isinstance(refs, list):
        raise ValueError("Discover report has no selected generated source pins")
    hashes: dict[str, str] = {}
    for ref in refs:
        if not isinstance(ref, dict):
            raise ValueError("Discover generated source reference is malformed")
        name, sha = ref.get("path"), ref.get("sha256")
        if isinstance(name, str) and name in paths and isinstance(sha, str) and _SHA.fullmatch(sha):
            if name in hashes and hashes[name] != sha:
                raise ValueError("Discover generated source has conflicting hashes")
            hashes[name] = sha
    return hashes


def _checked_core_source(root: Path, relative: str, prepared_hashes: dict[str, str]) -> str:
    if (Path(relative).is_absolute() or ".." in Path(relative).parts
            or not relative or relative == "."):
        raise ValueError(f"core source path is not relative: {relative}")
    if relative not in prepared_hashes:
        return _checked_source(root, relative)
    path = root / relative
    if path.is_symlink() or not path.is_file() or not path.resolve(strict=True).is_relative_to(root):
        raise ValueError(f"prepared core source is missing or unsafe: {relative}")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != prepared_hashes[relative]:
        raise ValueError(f"prepared core source differs from Discover report: {relative}")
    return digest


def _checked_artifact(root: Path, relative: str) -> tuple[str, str]:
    if (Path(relative).is_absolute() or ".." in Path(relative).parts
            or not relative or relative == "."):
        raise ValueError(f"execution artifact path is not relative: {relative}")
    path = root / relative
    if path.is_symlink() or not path.is_file() or not path.resolve(strict=True).is_relative_to(root):
        raise ValueError(f"execution artifact is missing or unsafe: {relative}")
    return str(path), hashlib.sha256(path.read_bytes()).hexdigest()


def _candidate(handoff: WrapperHandoff) -> tuple[Path, str]:
    if (handoff.status != "qualified" or handoff.qualification != "fully_qualified"
            or not _REVISION.fullmatch(handoff.source_revision)
            or not _SHA.fullmatch(handoff.config_sha256)
            or not _REVISION.fullmatch(handoff.component_revision)
            or not isinstance(handoff.candidate_sha256, str)
            or not _SHA.fullmatch(handoff.candidate_sha256)
            or not handoff.candidate_artifact):
        raise ValueError("target needs one fully qualified, pinned Wrapper candidate")
    path = Path(handoff.candidate_artifact)
    if not path.is_absolute() or path.is_symlink() or not path.is_file():
        raise ValueError("Wrapper candidate artifact is missing or unsafe")
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != handoff.candidate_sha256:
        raise ValueError("Wrapper candidate artifact differs from qualified bytes")
    return path, digest


def _json_value(value: Any) -> str:
    try:
        return json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError("target fact value is not finite JSON") from exc


def _target_identity_content(content: dict[str, Any], *, candidate_path: Path,
                             evidence_root: Path | None,
                             retained_artifacts: Mapping[str, bytes] | None = None,
                             ) -> dict[str, Any]:
    """Project the checked receipt onto a comparable execution contract.

    Core source revision and bytes are deliberately outside this projection:
    comparing two core commits is the purpose of this identity. Their exact
    pins remain in the full receipt and in the run's source SHA. Generated
    Wrapper bytes remain inside the projection because changed binding is a
    different execution target.
    """
    def stable_path(component: str, path: str) -> str:
        if component == "wrapper_candidate":
            if path != str(candidate_path):
                raise ValueError("target identity has a different Wrapper candidate")
            return "generated_wrapper"
        if component == "execution_artifact":
            if evidence_root is None:
                raise ValueError("target identity has no execution artifact root")
            try:
                relative = Path(path).relative_to(evidence_root)
            except ValueError as exc:
                raise ValueError("target identity artifact escapes its run root") from exc
            if not relative.parts or ".." in relative.parts:
                raise ValueError("target identity artifact has no stable role")
            return relative.as_posix()
        return path

    def stable_sha(component: str, path: str, sha: str) -> str | None:
        if component == "core_source":
            return None
        if component != "execution_artifact":
            return sha
        role = stable_path(component, path)
        if role not in {"profile.json", "target_profile.json"}:
            return sha
        # The two finite target profiles embed core provenance. Retain every
        # other field, including image, config, Wrapper and limit settings.
        profile_path = Path(path)
        if retained_artifacts is not None and role in retained_artifacts:
            profile_bytes = retained_artifacts[role]
        else:
            try:
                profile_bytes = profile_path.read_bytes()
            except OSError as exc:
                raise ValueError("target identity profile bytes are unavailable") from exc
        if hashlib.sha256(profile_bytes).hexdigest() != sha:
            raise ValueError("target identity profile bytes changed")
        try:
            profile = json.loads(profile_bytes)
        except ValueError as exc:
            raise ValueError("target identity profile is not JSON") from exc
        if not isinstance(profile, dict):
            raise ValueError("target identity profile is not an object")
        profile.pop("source_revision", None)
        profile.pop("source_sha256", None)
        return hashlib.sha256(_json_value(profile).encode("utf-8")).hexdigest()

    pins = {
        component: ({"paths": sorted(paths)} if component == "core_source" else
                    {stable_path(component, path): stable_sha(component, path, sha)
                     for path, sha in sorted(paths.items())})
        for component, paths in sorted(content["source_pins"].items())
    }
    facts = {}
    for name, fact in sorted(content["facts"].items()):
        evidence = [
            {**ref, "path": stable_path(ref["component"], ref["path"]),
             "sha256": stable_sha(ref["component"], ref["path"], ref["sha256"])}
            for ref in fact["evidence"]
        ]
        evidence.sort(key=lambda ref: (ref["component"], ref["path"],
                                       ref["sha256"] or "", ref["locator"]))
        facts[name] = {**fact, "evidence": evidence}
    return {
        "schema_version": content["schema_version"],
        "status": content["status"],
        "config_sha256": content["config_sha256"],
        "wrapper_revision": content["wrapper_revision"],
        "wrapper_candidate_sha256": content["wrapper_candidate_sha256"],
        "controller_revision": content["controller_revision"],
        "communication_revision": content["communication_revision"],
        "source_pins": pins,
        "facts": facts,
        "conflicts": content["conflicts"],
        "unresolved": content["unresolved"],
    }


def target_identity_digest(receipt: TargetFactReceipt | Mapping[str, Any], *,
                           evidence_root: Path | None = None,
                           retained_artifacts: Mapping[str, bytes] | None = None) -> str:
    """Replay comparable identity from a full checked receipt without RTL work.

    The optional root disambiguates nested artifact roles. Existing finite
    receipts place all selected artifacts beside each other, so their common
    parent can be inferred when at least two artifacts are present.
    """
    content = receipt.as_dict() if isinstance(receipt, TargetFactReceipt) else dict(receipt)
    recorded = content.get("digest")
    body = {key: value for key, value in content.items() if key != "digest"}
    if not isinstance(recorded, str) or not _SHA.fullmatch(recorded):
        raise ValueError("target receipt has no full integrity digest")
    if hashlib.sha256(_json_value(body).encode("utf-8")).hexdigest() != recorded:
        raise ValueError("target receipt full integrity digest differs")
    pinned = content.get("identity_digest")
    payload = content.get("identity_payload")
    if payload is not None:
        calculated = hashlib.sha256(_json_value(payload).encode("utf-8")).hexdigest()
        if pinned != calculated:
            raise ValueError("target receipt identity digest differs")
        return calculated
    source_pins = content.get("source_pins")
    if not isinstance(source_pins, dict):
        raise ValueError("target receipt has no checked source pins")
    candidates = source_pins.get("wrapper_candidate")
    if not isinstance(candidates, dict) or len(candidates) != 1:
        raise ValueError("target receipt has no unique Wrapper candidate")
    candidate_path = Path(next(iter(candidates)))
    artifacts = source_pins.get("execution_artifact", {})
    if not isinstance(artifacts, dict):
        raise ValueError("target receipt execution artifacts are malformed")
    if evidence_root is None and artifacts:
        if len(artifacts) < 2:
            raise ValueError("target identity needs the execution artifact root")
        common = Path(os.path.commonpath(artifacts))
        evidence_root = common.parent if str(common) in artifacts else common
    if evidence_root is not None:
        evidence_root = Path(evidence_root).resolve(strict=False)
    identity = _target_identity_content(
        content, candidate_path=candidate_path, evidence_root=evidence_root,
        retained_artifacts=retained_artifacts,
    )
    calculated = hashlib.sha256(_json_value(identity).encode("utf-8")).hexdigest()
    if pinned is not None and pinned != calculated:
        raise ValueError("target receipt identity digest differs")
    return calculated


def build_target_fact_receipt(
    *, wrapper_handoff: WrapperHandoff, controller_root: Path,
    communication_root: Path, claims: Sequence[TargetFactClaim] = (),
    expected_controller_revision: str | None = None,
    expected_communication_revision: str | None = None,
    source_root: Path | None = None,
    source_paths: Sequence[str] = (),
    discover_report_path: Path | None = None,
    discover_report_sha256: str | None = None,
    evidence_root: Path | None = None,
    evidence_paths: Sequence[str] = (),
) -> TargetFactReceipt:
    """Check component bytes and combine exact, attributed target facts.

    A verified claim requires at least one checked file. The caller must still
    decide whether the cited source or runtime evidence proves the claimed
    semantics. Unproved facts remain unknown and contradictory claims block.
    """

    roots = {
        "controller": Path(controller_root).resolve(strict=True),
        "communication": Path(communication_root).resolve(strict=True),
    }
    revisions = {name: _revision(root) for name, root in roots.items()}
    if (expected_controller_revision is not None
            and revisions["controller"] != expected_controller_revision):
        raise ValueError("Controller differs from selected component pin")
    if (expected_communication_revision is not None
            and revisions["communication"] != expected_communication_revision):
        raise ValueError("Communication differs from selected component pin")
    candidate_path, candidate_sha = _candidate(wrapper_handoff)
    source_pins = {
        name: {relative: _checked_source(roots[name], relative)
               for relative in selected_paths}
        for name, selected_paths in _SOURCE_PATHS.items()
    }
    source_pins["wrapper_candidate"] = {str(candidate_path): candidate_sha}
    if (discover_report_path is None) != (discover_report_sha256 is None):
        raise ValueError("Discover report path and digest must be supplied together")
    prepared_hashes = (
        _prepared_source_hashes(Path(discover_report_path), discover_report_sha256,
                                wrapper_handoff.source_revision, wrapper_handoff.config_sha256)
        if discover_report_path is not None else {}
    )
    if source_paths:
        if source_root is None:
            raise ValueError("core source paths need an exact source checkout")
        source_root = Path(source_root).resolve(strict=True)
        if _revision(source_root) != wrapper_handoff.source_revision:
            raise ValueError("core source differs from Wrapper candidate revision")
        source_pins["core_source"] = {
            path: _checked_core_source(source_root, path, prepared_hashes)
            for path in source_paths
        }
    elif source_root is not None:
        raise ValueError("core source root needs selected source paths")
    if evidence_paths:
        if evidence_root is None:
            raise ValueError("execution artifacts need a bounded root")
        evidence_root = Path(evidence_root).resolve(strict=True)
        source_pins["execution_artifact"] = dict(
            _checked_artifact(evidence_root, path) for path in evidence_paths
        )
    elif evidence_root is not None:
        raise ValueError("execution root needs selected artifact paths")
    grouped: dict[str, list[TargetFactClaim]] = {name: [] for name in FACT_NAMES}
    for claim in claims:
        if claim.name not in grouped or claim.status not in {"verified", "assumed"}:
            raise ValueError("target fact name or status is invalid")
        _json_value(claim.value)
        if claim.value is None or not claim.evidence:
            raise ValueError("target claim needs a value and checked evidence")
        for evidence in claim.evidence:
            if not evidence.locator or not _SHA.fullmatch(evidence.sha256):
                raise ValueError("target evidence has no locator or digest")
            if (evidence.component not in source_pins
                    or source_pins[evidence.component].get(evidence.path) != evidence.sha256):
                raise ValueError("target evidence differs from selected source bytes")
            source_path = (
                candidate_path if evidence.component == "wrapper_candidate"
                else Path(evidence.path) if evidence.component == "execution_artifact"
                else source_root / evidence.path if evidence.component == "core_source"
                else roots[evidence.component] / evidence.path
            )
            cited_bytes = source_path.read_bytes()
            if hashlib.sha256(cited_bytes).hexdigest() != evidence.sha256:
                raise ValueError("target evidence changed during receipt construction")
            if evidence.locator.encode("utf-8") not in cited_bytes:
                raise ValueError("target evidence excerpt is absent from cited bytes")
        grouped[claim.name].append(claim)

    facts: dict[str, dict[str, Any]] = {}
    conflicts: list[str] = []
    unresolved: list[str] = []
    for name, selected in grouped.items():
        by_value = {_json_value(claim.value) for claim in selected}
        evidence = [asdict(ref) for claim in selected for ref in claim.evidence]
        evidence = sorted({json.dumps(item, sort_keys=True): item for item in evidence}.values(),
                          key=lambda item: (item["component"], item["path"], item["locator"]))
        if len(by_value) > 1:
            conflicts.append(name)
            facts[name] = {"status": "conflict", "value": None, "evidence": evidence}
        elif selected:
            status = "verified" if any(claim.status == "verified" for claim in selected) else "assumed"
            facts[name] = {"status": status, "value": selected[0].value, "evidence": evidence}
        else:
            facts[name] = {"status": "unknown", "value": None, "evidence": []}
        if facts[name]["status"] != "verified":
            unresolved.append(name)
    content = {
        "schema_version": 1, "status": "ready" if not unresolved else "blocked",
        "source_revision": wrapper_handoff.source_revision,
        "config_sha256": wrapper_handoff.config_sha256,
        "discover_report_sha256": discover_report_sha256,
        "wrapper_revision": wrapper_handoff.component_revision,
        "wrapper_candidate_sha256": candidate_sha,
        "controller_revision": revisions["controller"],
        "communication_revision": revisions["communication"],
        "source_pins": source_pins, "facts": facts,
        "conflicts": conflicts, "unresolved": unresolved,
    }
    identity_content = _target_identity_content(
        content, candidate_path=candidate_path, evidence_root=evidence_root,
    )
    identity_digest = hashlib.sha256(_json_value(identity_content).encode("utf-8")).hexdigest()
    content["identity_payload"] = identity_content
    content["identity_digest"] = identity_digest
    digest = hashlib.sha256(_json_value(content).encode("utf-8")).hexdigest()
    return TargetFactReceipt(
        schema_version=1, status=content["status"],
        source_revision=wrapper_handoff.source_revision,
        config_sha256=wrapper_handoff.config_sha256,
        discover_report_sha256=discover_report_sha256,
        wrapper_revision=content["wrapper_revision"],
        wrapper_candidate_sha256=candidate_sha,
        controller_revision=revisions["controller"],
        communication_revision=revisions["communication"],
        source_pins=source_pins, facts=facts,
        conflicts=tuple(conflicts), unresolved=tuple(unresolved),
        identity_payload=identity_content, identity_digest=identity_digest,
        digest=digest,
    )
