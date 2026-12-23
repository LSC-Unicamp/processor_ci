"""Neutral configuration contracts; no ProcessorCI tool or RV-Bench imports."""

from .core import (
    ContractError,
    CoreDocument,
    LegacyCoreDocument,
    canonical_digest,
    load_core,
    load_legacy,
    resolve_core_sources,
)
from .parameters import project_selected_values
from .execution import resolve_execution_policy
from .job import EffectiveJob, resolve_job
from .consumer_projections import (
    inspector_inputs, ntv_inputs, perf_inputs, rvbench_diagnostic_inputs,
)
from .repair_proposal import (
    RepairProposal,
    RepairResult,
    compute_input_digest,
    is_valid_digest,
    load_repair_proposal,
    make_repair_proposal,
    make_repair_result,
    validate_repair_proposal,
)

__all__ = [
    "ContractError",
    "CoreDocument",
    "LegacyCoreDocument",
    "canonical_digest",
    "load_core",
    "load_legacy",
    "resolve_core_sources",
    "project_selected_values",
    "resolve_execution_policy",
    "EffectiveJob", "resolve_job",
    "inspector_inputs", "ntv_inputs", "perf_inputs", "rvbench_diagnostic_inputs",
    "RepairProposal",
    "RepairResult",
    "compute_input_digest",
    "is_valid_digest",
    "load_repair_proposal",
    "make_repair_proposal",
    "make_repair_result",
    "validate_repair_proposal",
]
