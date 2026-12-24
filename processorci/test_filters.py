"""Choose a bounded subset from the already pinned ISA-compatible Tests inventory."""

from __future__ import annotations

from dataclasses import dataclass, replace
import hashlib
import json
import re

from processorci.adapters.tests import TestSelection, _isa_tokens


_FAMILIES = {"directed_basic", "directed_advanced", "act4", "riscv_dv"}


@dataclass(frozen=True)
class FilteredTests:
    selection: TestSelection
    digest: str
    scope: str
    eligible_ids: tuple[str, ...]
    selected_ids: tuple[str, ...]
    excluded_ids: tuple[str, ...]

    def as_dict(self) -> dict:
        return {"digest": self.digest, "scope": self.scope,
                "eligible_ids": list(self.eligible_ids),
                "selected_ids": list(self.selected_ids),
                "excluded_ids": list(self.excluded_ids)}


def filter_test_selection(
    selection: TestSelection, *, family: str | None = None,
    extension: str | None = None, case_id: str | None = None,
) -> FilteredTests:
    """Filter only checked inventory entries; unknown or empty requests fail."""
    if family is not None and family not in _FAMILIES:
        raise ValueError("unknown Tests family")
    token = None
    if extension is not None:
        if not re.fullmatch(r"(?:[A-Za-z]|Z[A-Za-z0-9]+)", extension):
            raise ValueError("invalid ISA extension selector")
        token = extension[0].upper() + extension[1:].lower()
        if selection.march is None or token not in _isa_tokens(selection.march)[1]:
            raise ValueError("requested extension is outside the selected ISA")
    if case_id is not None and (not case_id or len(case_id) > 256):
        raise ValueError("invalid Tests case ID")
    eligible = [*(case.case_id for case in selection.cases),
                *(case.case_id for case in selection.published_packages),
                *(case.case_id for case in selection.source_cases)]
    if len(eligible) != len(set(eligible)):
        raise ValueError("Tests inventory repeats a case ID")
    if case_id is not None and case_id not in eligible:
        raise ValueError("requested case is absent from the selected ISA inventory")

    def matches(item_family: str, item_id: str, item_isa: str | None) -> bool:
        if family is not None and item_family != family:
            return False
        if case_id is not None and item_id != case_id:
            return False
        if token is None:
            return True
        if item_family == "directed_basic":
            group = item_id.split("/", 1)[0]
            return bool(re.fullmatch(r"RV(?:32|64)" + re.escape(token), group))
        return item_isa is not None and token in _isa_tokens(item_isa)[1]

    cases = tuple(item for item in selection.cases
                  if matches("directed_basic", item.case_id, None))
    packages = tuple(item for item in selection.published_packages
                     if matches(item.family, item.case_id, item.isa))
    sources = tuple(item for item in selection.source_cases
                    if matches(item.family, item.case_id, item.isa))
    chosen = [*(item.case_id for item in cases),
              *(item.case_id for item in packages),
              *(item.case_id for item in sources)]
    focused = any(value is not None for value in (family, extension, case_id))
    if focused and not chosen:
        raise ValueError("requested Tests filter selects no ISA-compatible case")
    identity = {"component_revision": selection.component_revision,
                "catalog_sha256": selection.catalog_sha256,
                "march": selection.march,
                "family": family, "extension": token, "case_id": case_id,
                "selected": chosen}
    digest = hashlib.sha256(json.dumps(identity, sort_keys=True,
                                       separators=(",", ":")).encode()).hexdigest()
    return FilteredTests(
        replace(selection, cases=cases, published_packages=packages,
                source_cases=sources), digest,
        "focused" if focused else "full_compatible", tuple(eligible),
        tuple(chosen), tuple(item for item in eligible if item not in set(chosen)),
    )
