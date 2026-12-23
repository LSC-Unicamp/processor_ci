"""Pure, model-neutral repair-proposal/v1 contract.

Only ``load_repair_proposal`` accepts agent-authored input. A deterministic
runner constructs ``RepairResult`` after checking the pinned parent and gates.
This package validates syntax; it cannot establish provenance or inspect a repo.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from importlib.resources import files as resource_files
from pathlib import PurePosixPath
from typing import Any, Mapping

from jsonschema import Draft202012Validator

from .core import ContractError, _canonical_bytes, _snapshot_json

_SHA256_RE = re.compile(r"[0-9a-f]{64}\Z")
_ENV_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]{0,63}\Z")
_SCHEMA_DIR = resource_files("processor_ci_configuration_contracts") / "schemas"


def _validate(document: Any, schema_name: str) -> dict[str, Any]:
    if not isinstance(document, dict):
        raise ContractError("type", "$", "expected a JSON object")
    schema = json.loads((_SCHEMA_DIR / schema_name).read_text(encoding="utf-8"))
    error = next(Draft202012Validator(schema).iter_errors(document), None)
    if error is not None:
        path = "$" + "".join(f"[{part!r}]" for part in error.absolute_path)
        raise ContractError("schema", path, error.message)
    _snapshot_json(document)  # Reject NaN, infinity, non-JSON keys, and surrogates below.
    try:
        _canonical_bytes(document)
    except UnicodeEncodeError as exc:
        raise ContractError("invalid_json", "$", "invalid UTF-8 text") from exc
    return document


def _clean_path(value: str, path: str, *, root_ok: bool = False) -> None:
    if not isinstance(value, str):
        raise ContractError("unsafe_path", path, "expected clean relative path")
    if root_ok and value == ".":
        return
    if (not value or value.startswith("/") or "\\" in value or "\x00" in value
            or any(part in ("", ".", "..") for part in value.split("/"))
            or PurePosixPath(value).is_absolute()):
        raise ContractError("unsafe_path", path, "expected clean relative path")


def _check_patch(action: dict[str, Any]) -> None:
    allowed = set(action["allowed_paths"])
    for index, path in enumerate(action["allowed_paths"]):
        _clean_path(path, f"$.action.allowed_paths[{index}]")
    diff = action["diff"]
    if not (diff.startswith("diff --git ") or diff.startswith("--- ")):
        raise ContractError("diff", "$.action.diff", "expected unified diff")
    old, new, hunk = [], [], False
    for line in diff.splitlines():
        if line.startswith(("rename from ", "rename to ", "copy from ", "copy to ",
                            "GIT binary patch", "Binary files ")):
            raise ContractError("diff", "$.action.diff", "only textual unified hunks are accepted")
        if line.startswith("diff --git "):
            parts = line.split(" ")
            if len(parts) != 4 or not parts[2].startswith("a/") or not parts[3].startswith("b/"):
                raise ContractError("diff", "$.action.diff", "invalid git file header")
            for token in parts[2:]:
                path = token[2:]
                _clean_path(path, "$.action.diff")
                if path not in allowed:
                    raise ContractError("unsafe_path", "$.action.diff", "patch path outside allowed_paths")
        if line.startswith("--- ") or line.startswith("+++ "):
            token = line[4:].split("\t", 1)[0]
            if token != "/dev/null":
                if not token.startswith(("a/", "b/")):
                    raise ContractError("unsafe_path", "$.action.diff", "patch path needs a/ or b/ prefix")
                path = token[2:]
                _clean_path(path, "$.action.diff")
                if path not in allowed:
                    raise ContractError("unsafe_path", "$.action.diff", "patch path outside allowed_paths")
            (old if line.startswith("--- ") else new).append(token)
        elif line.startswith("@@ "):
            hunk = True
    if not old or len(old) != len(new) or not hunk or any(
        a == "/dev/null" and b == "/dev/null" or
        a != "/dev/null" and b != "/dev/null" and a[2:] != b[2:]
        for a, b in zip(old, new)
    ):
        raise ContractError("diff", "$.action.diff", "expected paired file headers and a hunk")


def _check_action(action: dict[str, Any]) -> None:
    kind = action["type"]
    if kind == "patch":
        _check_patch(action)
    elif kind == "preparation_recipe":
        _clean_path(action["workdir"], "$.action.workdir", root_ok=True)
        for name in action["env"]:
            if not _ENV_RE.fullmatch(name):
                raise ContractError("env", "$.action.env", "invalid environment name")
    elif kind == "tool_requirement":
        _clean_path(action["evidence_ref"], "$.action.evidence_ref")
    elif kind == "parameter_selection":
        for name, binding in action["parameters"].items():
            _clean_path(binding["provenance"]["ref"],
                        f"$.action.parameters.{name}.provenance.ref")
            value = binding["value"]
            if type(value) not in (bool, int, str):
                raise ContractError("type", f"$.action.parameters.{name}.value", "expected bool, int, or str")


@dataclass(frozen=True)
class RepairProposal:
    report_id: str
    candidate_id: str
    source_revision: str
    action_type: str
    _raw_json: str

    @property
    def raw(self) -> dict[str, Any]:
        return json.loads(self._raw_json)

    @property
    def proposal_digest(self) -> str:
        return hashlib.sha256(_canonical_bytes(self.raw)).hexdigest()

    @property
    def action(self) -> dict[str, Any]:
        return self.raw["action"]

    @property
    def evidence(self) -> dict[str, Any]:
        return self.raw["evidence"]

    @property
    def gate(self) -> dict[str, Any]:
        return self.raw["gate"]

    @property
    def input_digests(self) -> dict[str, str]:
        return self.raw["input_digests"]


def load_repair_proposal(document: Mapping[str, Any]) -> RepairProposal:
    raw = _validate(document, "repair-proposal-v1.json")
    for group in ("references", "unknown"):
        for index, ref in enumerate(raw["evidence"][group]):
            _clean_path(ref, f"$.evidence.{group}[{index}]")
    _check_action(raw["action"])
    return RepairProposal(raw["report_id"], raw["candidate_id"],
                          raw["source_revision"], raw["action"]["type"],
                          _snapshot_json(raw))


def validate_repair_proposal(document: Mapping[str, Any]) -> tuple[bool, list[str]]:
    try:
        load_repair_proposal(document)
    except ContractError as exc:
        return False, [str(exc)]
    return True, []


def is_valid_digest(digest: str) -> bool:
    return isinstance(digest, str) and bool(_SHA256_RE.fullmatch(digest))


def compute_input_digest(value: Any) -> str:
    return hashlib.sha256(_canonical_bytes(value)).hexdigest()


def make_repair_proposal(*, report_id: str, candidate_id: str,
                         source_revision: str, source_input_digest: str,
                         config_digest: str | None = None,
                         gate_stage: str, action: dict[str, Any],
                         evidence_refs: list[str] | None = None,
                         evidence_unknown: list[str] | None = None) -> RepairProposal:
    digests = {"source_input": source_input_digest}
    if config_digest is not None:
        digests["config"] = config_digest
    return load_repair_proposal({
        "kind": "repair-proposal", "schema_version": "1.0.0",
        "report_id": report_id, "candidate_id": candidate_id,
        "source_revision": source_revision, "input_digests": digests,
        "evidence": {"references": evidence_refs or [], "unknown": evidence_unknown or []},
        "gate": {"stage": gate_stage}, "action": action,
    })


@dataclass(frozen=True)
class RepairResult:
    """Runner-authored record. Do not parse this from agent output."""

    proposal_digest: str
    outcome: str
    risk_class: str
    validation_level: str
    _raw_json: str

    @property
    def raw(self) -> dict[str, Any]:
        return json.loads(self._raw_json)


def make_repair_result(proposal: RepairProposal, *, outcome: str,
                       risk_class: str, validation_level: str,
                       new_report_id: str | None = None,
                       new_candidate_id: str | None = None) -> RepairResult:
    """Called by a trusted deterministic runner after independent checks."""
    if not isinstance(proposal, RepairProposal):
        raise ContractError("type", "$.proposal", "expected validated RepairProposal")
    raw = {"kind": "repair-result", "schema_version": "1.0.0",
           "proposal_digest": proposal.proposal_digest,
           "report_id": proposal.report_id, "candidate_id": proposal.candidate_id,
           "outcome": outcome, "risk_class": risk_class,
           "validation_level": validation_level}
    if new_report_id is not None:
        raw["new_report_id"] = new_report_id
    if new_candidate_id is not None:
        raw["new_candidate_id"] = new_candidate_id
    _validate(raw, "repair-result-v1.json")
    return RepairResult(proposal.proposal_digest, outcome, risk_class,
                        validation_level, _snapshot_json(raw))
