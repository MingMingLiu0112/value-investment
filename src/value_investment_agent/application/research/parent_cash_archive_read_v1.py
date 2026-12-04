"""Read a sealed V3 archive through the current implementation, without publishing it."""

from contextlib import nullcontext
import json
from pathlib import Path

from . import parent_cash_task_receipt_v3 as current
from .agent_review.parent_cash_task_v3 import (
    ParentCashTaskServiceV3, read_parent_cash_agent_facts_v2,
)
from .agent_review.operating_task_v2 import LiveOperatingTaskService
from .direct_owner_cash_agent_draft_v2 import assemble_parent_cash_drafts_v2
from .direct_owner_cash_research_v1 import _bytes, _read
from ..product.common import require_inside


_OLD_RECEIPT = "dcbab3f6aa849b4385916bb8788f37a4adea9e300f146255e47ea46a3a7d69b0"
_OLD_MODEL = "59a36f96b453dd5a6480c51cb4264bbb6cbcd911fc2464a26a0cc75f032e7524"


class _ArchiveService(ParentCashTaskServiceV3):
    def _lock(self, *args, **kwargs):
        return nullcontext()

    def _context(self, spec, now):
        context = read_parent_cash_agent_facts_v2(
            root=self.root, spec_binding=spec["spec_binding"], now=now)
        if context["input_fingerprint"] != spec["source_fingerprint"]:
            raise ValueError("PARENT_SOURCE_CHANGED")
        return context


def _budget_heads(service, state):
    heads = {}
    for charge in state["reservations"].values():
        day = charge["day"]
        directory = require_inside(service.daily.base,
            service.daily.base / "budget" / day, "parent cash shared budget")
        head = require_inside(directory, directory / "current.json", "parent budget head")
        heads[day] = _snapshot(head)
    return heads


def _snapshot(path):
    before = path.stat()
    payload = path.read_bytes()
    after = path.stat()
    if (before.st_mtime_ns, before.st_size) != (after.st_mtime_ns, after.st_size):
        raise ValueError("PARENT_ARCHIVE_FILE_CHANGED_DURING_READ")
    return payload, after.st_mtime_ns, after.st_size


def recompute_archive_with_current_implementation(*, root, receipt_binding, now,
                                                  expected_shared_budget_root):
    """Require pinned archive inputs, stable heads, and exact current-code cold result."""
    root = Path(root).resolve()
    receipt = _read(root, receipt_binding)
    expected = {**current._implementations(),
                current.IMPLEMENTATION_FILES[0]: _OLD_RECEIPT,
                "valuation_models/direct_owner_cash_v2.py": _OLD_MODEL}
    if (receipt.get("schema_version") != current.RECEIPT_SCHEMA
            or receipt.get("implementation_sha256") != expected
            or receipt.get("action") != "no_order"
            or receipt.get("formal_eligibility") is not False):
        raise ValueError("PARENT_ARCHIVE_RECEIPT_UNSUPPORTED")
    inputs = receipt["inputs"]
    task_id = inputs["task_id"]
    stored = _read(root, receipt["result_binding"])
    service = _ArchiveService(root)
    directory = service._directory(task_id)
    task_pointer = require_inside(directory, directory / "current.json", "parent task head")
    before_task = _snapshot(task_pointer)
    spec, state, head = service._load(task_id)
    task_head_path = require_inside(directory, root / head["path"], "parent task version")
    before_version = _snapshot(task_head_path)
    before_input = _snapshot(require_inside(directory, directory / "input.json", "parent task input"))
    completed = current._completion(spec, state, head, inputs["task_head"], now)
    expected_shared = Path(expected_shared_budget_root).resolve()
    pinned_shared = Path(spec["shared_budget_root"])
    if (not pinned_shared.is_absolute() or pinned_shared.resolve() != expected_shared
            or not expected_shared.is_dir()):
        raise ValueError("PARENT_ARCHIVE_SHARED_BUDGET_ROOT_MISMATCH")
    shared = expected_shared
    service.daily = LiveOperatingTaskService(shared)
    service.daily._lock = lambda *args, **kwargs: nullcontext()
    before_budget = _budget_heads(service, state)
    drafts = service._drafts(spec, state, completed)
    candidate = assemble_parent_cash_drafts_v2(
        root=root, spec_binding=spec["spec_binding"], drafts=drafts, generated_at=completed)
    provenance = dict(task_id=task_id, task_record_binding=head, task_input_sha256=state["input_sha256"],
        completed_at=completed.isoformat(), spec_binding=spec["spec_binding"],
        source_fingerprint=candidate["source_fingerprint"], task_implementation_sha256=spec["implementation_sha256"],
        case_package_binding=inputs["case_package_binding"], seed=spec.get("seed"),
        response_bindings=state["responses"], scenario_draft_sha256=candidate["scenario_draft_sha256"])
    package, compiled = current._package_for_candidate(
        root, candidate, inputs["case_package_binding"], task_id, head, completed, provenance)
    outcome, descriptor = current.adapter.run_direct_owner_cash_research(package, completed, root=root)
    if outcome.valuation is None or outcome.valuation.status != "conditional_research_only":
        raise ValueError("PARENT_ARCHIVE_CONDITIONAL_VALUATION_REQUIRED")
    valuation = json.loads(outcome.valuation.to_json())
    if valuation["assumptions"]["scenario_calculations"] != {
            name: scenario["calculation"] for name, scenario in compiled["scenarios"].items()}:
        raise ValueError("PARENT_ARCHIVE_SCENARIO_CONSUMPTION_MISMATCH")
    result = dict(symbol=package["symbol"], action="no_order", formal_eligibility=False,
        main_range_adopted=False, provenance=provenance, source_bindings=compiled["source_bindings"],
        input_descriptor_sha256=descriptor.input_sha256, descriptor=descriptor.as_policy(),
        valuation=valuation)
    if (_bytes(result) != _bytes(stored) or _snapshot(task_pointer) != before_task
            or _snapshot(task_head_path) != before_version
            or _snapshot(directory / "input.json") != before_input
            or _budget_heads(service, state) != before_budget):
        raise ValueError("PARENT_ARCHIVE_COLD_RECOMPUTE_OR_HEAD_CHANGED")
    return result
