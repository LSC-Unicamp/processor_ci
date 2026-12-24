"""Isolated, source-checked execution-target proposals and bounded probes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import shutil
from types import SimpleNamespace
from typing import Any

from processorci.coordination import (_checked_file, _component_pin, _digest,
                                      _git, _last)
from processorci.coordination_actions import CoordinationActions
from processorci.rtl_target import (PROFILE as VEX_PROFILE, REVIEWED_PINS,
                                    materialize_vex_basic_harness,
                                    probe_vex_basic_target, vex_basic_fact_claims)
from processorci.scheduler.storage import atomic_json, file_lock, read_json
from processorci.target_facts import (build_target_fact_receipt,
                                      target_identity_digest)


_SHA = re.compile(r"[0-9a-f]{64}\Z")
_MAX_REASON = 1024


class TargetProposals(CoordinationActions):
    """A proposal selects one checked profile and never changes the admitted run."""

    def _proposal_root(self, proposal_id: str) -> Path:
        if not _SHA.fullmatch(proposal_id):
            raise ValueError("target proposal ID is invalid")
        path = self.state / "coordination" / "target-proposals" / proposal_id
        if path.is_symlink() or not path.is_dir() or not path.resolve().is_relative_to(self.state):
            raise ValueError("target proposal is unavailable")
        return path

    def propose_target_profile(self, run_id: str, *, profile: str,
                               case_id: str, fact_name: str, fact_value: Any,
                               reason: str, attempt_number: int = 1) -> dict:
        """Stage one fact/profile claim; the fixed probe judges it later."""
        parent = self._run(run_id)
        if parent["status"] == "running":
            raise ValueError("parent run must be complete")
        if (profile != VEX_PROFILE or case_id != "RV32I/basic/000-addi"
                or fact_name not in {"reset_pc", "reset_sequence", "memory_map",
                                     "memory_size", "image_loading", "clocks",
                                     "cycle_limit", "wall_timeout",
                                     "completion_observer", "host_transport"}):
            raise ValueError("selected target profile or fact has no fixed probe")
        if (not isinstance(reason, str) or not reason.strip()
                or len(reason.encode()) > _MAX_REASON
                or type(attempt_number) is not int or not 1 <= attempt_number <= 3):
            raise ValueError("target proposal reason or attempt is invalid")
        wrapper = _last(parent, "wrapper")
        source = _last(parent, "source")
        tests = _last(parent, "tests")
        if (wrapper is None or wrapper["status"] != "passed"
                or source is None or source["status"] != "passed"
                or tests is None or parent.get("config_digest") is None):
            raise ValueError("parent has no selected Wrapper, source and Tests evidence")
        cases = tests.get("details", {}).get("case_outcomes", [])
        if len([case for case in cases if case.get("case_id") == case_id]) != 1:
            raise ValueError("target case is not uniquely selected")
        details = wrapper.get("details", {})
        if (details.get("candidate_sha256") != REVIEWED_PINS["wrapper"]
                or details.get("profile") != "vexriscv-wishbone-dual"
                or details.get("qualification") != "fully_qualified"
                or details.get("config_sha256") != parent["config_digest"]
                or details.get("source_revision") != parent["source_sha"]):
            raise ValueError("selected Wrapper lacks the fixed target profile")
        try:
            raw_value = json.dumps(fact_value, allow_nan=False).encode()
        except (TypeError, ValueError) as exc:
            raise ValueError("target fact value is not finite JSON") from exc
        if len(raw_value) > 64 * 1024:
            raise ValueError("target fact value exceeds byte limit")
        payload = {"schema_version": 1, "run_id": run_id,
                   "parent_receipt_sha256": _digest(parent),
                   "source_sha": parent["source_sha"],
                   "config_digest": parent["config_digest"],
                   "component_pins": parent["component_pins"],
                   "wrapper_candidate_sha256": details["candidate_sha256"],
                   "prior_target_digest": parent.get("target_digest"),
                   "profile": profile, "case_id": case_id,
                   "change": {"fact_name": fact_name, "fact_value": fact_value},
                   "probe": "pinned_vex_basic_rtl", "reason": reason.strip(),
                   "attempt_number": attempt_number}
        proposal_id = _digest(payload)
        root = self.state / "coordination" / "target-proposals" / proposal_id
        with file_lock(self.state / "coordination" / ".target-proposals.lock"):
            if root.exists():
                if read_json(root / "proposal.json") != {"proposal_id": proposal_id, **payload}:
                    raise ValueError("existing target proposal differs")
            else:
                if len(list(root.parent.glob("*/proposal.json"))) >= 32:
                    raise ValueError("target proposal budget exhausted")
                root.mkdir(mode=0o700, parents=True)
                atomic_json(root / "proposal.json", {"proposal_id": proposal_id, **payload})
        return {"proposal_id": proposal_id, "status": "proposed",
                "run_id": run_id, "profile": profile, "change": payload["change"],
                "probe": payload["probe"]}

    def _inputs(self, proposal: dict) -> tuple[dict, dict[str, Path], dict[str, str]]:
        parent = self._run(proposal["run_id"])
        if (_digest(parent) != proposal["parent_receipt_sha256"]
                or parent["source_sha"] != proposal["source_sha"]
                or parent["config_digest"] != proposal["config_digest"]
                or parent["component_pins"] != proposal["component_pins"]):
            raise ValueError("target parent identity changed")
        source = self._selected_source(parent)
        config = self._admitted_config(parent)
        if source is None or config is None:
            raise ValueError("target source or admitted config is unavailable")
        for provider in ("wrapper", "controller", "communication", "tests"):
            component = self.repository / "components" / provider
            pin = parent["component_pins"].get(provider)
            if (_component_pin(self.repository, provider) != pin
                    or _git(component, "rev-parse", "HEAD") != pin):
                raise ValueError(f"target component pin is unavailable: {provider}")
        wrapper = _last(parent, "wrapper")["details"]
        if wrapper["candidate_sha256"] != proposal["wrapper_candidate_sha256"]:
            raise ValueError("target Wrapper candidate changed")
        artifacts = parent["artifacts"]

        def artifact(stage: str, sha: str) -> Path:
            rows = [item for item in artifacts if item.get("stage") == stage
                    and item.get("sha256") == sha]
            path = self._artifact_path(proposal["run_id"], rows[0]) if len(rows) == 1 else None
            if path is None:
                raise ValueError(f"target retained {stage} artifact is unavailable")
            return path

        selected_case = next(case for case in _last(parent, "tests")["details"]["case_outcomes"]
                             if case["case_id"] == proposal["case_id"])
        pins = dict(REVIEWED_PINS)
        assets = selected_case["asset_sha256"]
        image = next(value for key, value in assets.items() if "/memory/" in key)
        reference = next(value for key, value in assets.items() if "/reference/" in key)
        if (image != pins["image"] or reference != pins["reference"]):
            raise ValueError("target package image or oracle differs from fixed profile")
        files = {"core": source / "VexRiscv.v",
                 "wrapper": artifact("wrapper", pins["wrapper"]),
                 "endpoint": self.repository / "components" / "wrapper" /
                             "internal/vexriscv_wb_word30_endpoint.sv",
                 "controller_memory": self.repository / "components" / "controller" /
                                      "rtl/memory.sv",
                 "image": artifact("tests_case", image),
                 "reference": artifact("tests_case", reference)}
        for name, path in files.items():
            if _checked_file(path, pins[name], maximum=16 * 1024 * 1024) is None:
                raise ValueError(f"target selected input changed: {name}")
        return parent, files, pins

    def validate_target_profile(self, proposal_id: str) -> dict:
        root = self._proposal_root(proposal_id)
        proposal = read_json(root / "proposal.json")
        if proposal.get("proposal_id") != proposal_id or _digest({
                key: value for key, value in proposal.items() if key != "proposal_id"
        }) != proposal_id:
            raise ValueError("target proposal digest changed")
        result_path = root / "result.json"
        with file_lock(root / ".validation.lock"):
            if result_path.exists():
                return self.target_candidate_result(proposal_id)
            marker = root / "started.json"
            if marker.exists():
                result = {"schema_version": 1, "proposal_id": proposal_id,
                          "status": "blocked", "reason": "prior_target_probe_interrupted"}
                return self._save_result(result_path, result)
            atomic_json(marker, {"proposal_id": proposal_id, "status": "started"})
            with file_lock(self.state / ".scheduler.lock"):
                result = self._validate_once(root, proposal)
            return self._save_result(result_path, result)

    @staticmethod
    def _save_result(path: Path, result: dict) -> dict:
        saved = {**result, "result_digest": _digest(result)}
        atomic_json(path, saved)
        return saved

    def _validate_once(self, root: Path, proposal: dict) -> dict:
        result = {"schema_version": 1, "proposal_id": proposal["proposal_id"],
                  "run_id": proposal["run_id"], "status": "blocked"}
        try:
            parent, files, pins = self._inputs(proposal)
            harness = root / "harness"
            materialize_vex_basic_harness(output_root=harness, image_sha256=pins["image"])
            wrapper = _last(parent, "wrapper")["details"]
            handoff = SimpleNamespace(**(wrapper | {
                "candidate_artifact": str(files["wrapper"])}))
            claims = vex_basic_fact_claims(
                harness_root=harness, core_sha256=pins["core"],
                controller_memory_sha256=pins["controller_memory"])
            discover = [item for item in parent["artifacts"]
                        if item.get("stage") == "discover" and item.get("name") == "report.json"]
            report = self._artifact_path(proposal["run_id"], discover[0]) if len(discover) == 1 else None
            if report is None:
                raise ValueError("target Discover report is unavailable")
            facts = build_target_fact_receipt(
                wrapper_handoff=handoff,
                controller_root=self.repository / "components" / "controller",
                communication_root=self.repository / "components" / "communication",
                claims=claims,
                expected_controller_revision=parent["component_pins"]["controller"],
                expected_communication_revision=parent["component_pins"]["communication"],
                source_root=self._selected_source(parent), source_paths=("VexRiscv.v",),
                discover_report_path=report,
                discover_report_sha256=discover[0]["sha256"],
                evidence_root=harness, evidence_paths=("tb.sv", "profile.json"))
            atomic_json(root / "target-facts.json", facts.as_dict())
            change = proposal["change"]
            if facts.facts[change["fact_name"]]["value"] != change["fact_value"]:
                result.update(status="rejected", reason="claimed_target_fact_conflicts_with_checked_profile",
                              checked_value=facts.facts[change["fact_name"]]["value"])
                return result
            prepared = root / "prepared"
            prepared.mkdir(mode=0o700)
            shutil.copyfile(files["image"], prepared / "000-addi.hex")
            files["image"] = prepared / "000-addi.hex"
            probe = probe_vex_basic_target(
                files=files, pins=pins,
                wrapper_profile="vexriscv-wishbone-dual",
                case_id=proposal["case_id"], output_root=root / "probe")
            report_path = root / "probe" / "report.json"
            if probe["status"] != "passed":
                result.update(status="rejected", reason="bounded_target_probe_failed",
                              probe_status=probe["status"])
            else:
                result.update(status="validated", reason=None,
                              validation_tier="pinned_direct_rtl_case",
                              target_fact_digest=facts.digest,
                              target_identity_digest=facts.identity_digest,
                              probe_status="passed", case_id=proposal["case_id"])
            result["probe_report_sha256"] = hashlib.sha256(report_path.read_bytes()).hexdigest()
            result["probe_report_path"] = str(report_path)
            return result
        except (OSError, RuntimeError, ValueError, KeyError, StopIteration) as exc:
            result["reason"] = str(exc)[:1024]
            return result

    def target_candidate_result(self, proposal_id: str) -> dict:
        root = self._proposal_root(proposal_id)
        path = root / "result.json"
        if path.is_symlink() or not path.is_file():
            return {"schema_version": 1, "proposal_id": proposal_id,
                    "status": "proposed" if not (root / "started.json").exists()
                    else "running_or_interrupted"}
        result = read_json(path)
        if (result.get("proposal_id") != proposal_id
                or result.get("result_digest") != _digest({
                    key: value for key, value in result.items() if key != "result_digest"})):
            raise ValueError("target result differs from proposal")
        if result.get("target_fact_digest"):
            facts = read_json(root / "target-facts.json")
            if (facts.get("digest") != result["target_fact_digest"]
                    or target_identity_digest(facts) != result.get("target_identity_digest")):
                raise ValueError("target fact receipt changed")
        if result.get("probe_report_path"):
            path = Path(result["probe_report_path"])
            if (not path.resolve(strict=False).is_relative_to(root / "probe")
                    or _checked_file(path, result["probe_report_sha256"],
                                     maximum=16 * 1024 * 1024) is None):
                raise ValueError("target probe report changed")
            report = read_json(path)
            for stage in ("compile", "run"):
                record = report.get(stage)
                if not isinstance(record, dict):
                    raise ValueError("target probe stage is missing")
                for stream in ("stdout", "stderr"):
                    name = record.get(f"{stream}_path")
                    digest = record.get(f"{stream}_sha256")
                    selected = Path(name) if isinstance(name, str) else Path()
                    if (not selected.resolve(strict=False).is_relative_to(root / "probe")
                            or not isinstance(digest, str)
                            or _checked_file(selected, digest,
                                             maximum=16 * 1024 * 1024) is None):
                        raise ValueError("target probe log changed")
        return result
