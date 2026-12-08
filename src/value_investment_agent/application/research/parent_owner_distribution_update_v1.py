"""E1 between exact distribution-inclusive receipts; no registration or adoption.

The revised spec and its rationale are explicit source-bound inputs. Never
rebase an old E1 update or infer new assumptions from public announcements.
"""
from datetime import datetime
from pathlib import Path
from copy import deepcopy

from .direct_owner_cash_research_v1 import _read, _write, _bytes
from .direct_owner_cash_update_v1 import _same_economics
from .parent_owner_distribution_successor_v2 import (
    RECEIPT_SCHEMA, build_parent_owner_distribution_successor,
    replay_parent_owner_distribution_successor, _recalculate,
)
from ..product.common import require_inside

SCHEMA = "parent-owner-distribution-update-v1"
RATIONALE_SCHEMA = "parent-owner-distribution-change-v1"
STATUS = "SUCCESSOR_CONDITIONAL_RESEARCH_PENDING_REVIEW"


def _validate_pair(old, new, old_spec, new_spec, predecessor, revised, rationale, now):
    if now.utcoffset() is None:
        raise ValueError("E1_AWARE_CLOCK_REQUIRED")
    if (old["symbol"] != new["symbol"]
            or any(old["research_case"].get(k) != new["research_case"].get(k)
                   for k in ("symbol", "financial_period"))
            or old["valuation"]["model_version"] != new["valuation"]["model_version"]):
        raise ValueError("E1_ISSUER_FINANCIAL_BASIS_OR_MODEL_CHANGED")
    for value in (old, new):
        if (value.get("action") != "no_order"
                or any(value.get(k) is not False for k in
                       ("formal_eligibility", "main_range_adopted", "successor_adopted"))):
            raise ValueError("E1_RESEARCH_BOUNDARY_CHANGED")
    old_time = datetime.fromisoformat(old_spec["computed_at"])
    new_time = datetime.fromisoformat(new_spec["computed_at"])
    if (old_time.utcoffset() is None or new_time.utcoffset() is None
            or not old_time <= new_time <= now
            or new_spec["research_as_of"] < old_spec["research_as_of"]):
        raise ValueError("E1_RESEARCH_TIME_MOVES_BACKWARD_OR_FUTURE")
    if (rationale.get("schema_version") != RATIONALE_SCHEMA
            or rationale.get("action") != "no_order"
            or rationale.get("symbol") != new["symbol"]
            or rationale.get("predecessor_binding") != predecessor
            or rationale.get("successor_spec_binding") != revised
            or not all(isinstance(rationale.get(k), str) and rationale[k].strip()
                       for k in ("change_rationale", "countercase"))
            or not isinstance(rationale.get("source_bindings"), list)
            or not rationale["source_bindings"]
            or any(ref not in new["source_bindings"] for ref in rationale["source_bindings"])):
        raise ValueError("E1_EXACT_REVISION_RATIONALE_REQUIRED")
    # Compare actual compiled policies/results, not run IDs or receipt timestamps.
    changed = []
    for key in ("opening", "ordinary_shares"):
        if not _same_economics(old["compiled"][key], new["compiled"][key]):
            changed.append(key)
    yearly = {}
    for name in ("bear", "base", "bull"):
        before = old["valuation"]["assumptions"]["scenario_calculations"][name]
        after = new["valuation"]["assumptions"]["scenario_calculations"][name]
        for key in ("cost_of_equity", "years", "terminal"):
            if not _same_economics(old["compiled"]["scenarios"][name][key],
                                   new["compiled"]["scenarios"][name][key]):
                changed.append("scenarios." + name + "." + key)
        if not _same_economics(before, after):
            changed.append("scenarios." + name + ".calculation")
        if not _same_economics(before["annual_rows"], after["annual_rows"]):
            yearly[name] = dict(predecessor=before["annual_rows"], successor=after["annual_rows"])
    if not changed:
        raise ValueError("E1_ECONOMIC_INPUT_UNCHANGED")
    return changed, yearly


def _current(root, symbol, predecessor):
    registry = _read_registry(root)
    if registry["cases"].get(symbol, {}).get("receipt") != predecessor:
        raise ValueError("E1_EXACT_CURRENT_PREDECESSOR_REQUIRED")


def _read_registry(root):
    import json
    from ..product.first_research_input_view_v1 import REGISTRY, SCHEMA as INPUT_SCHEMA
    value = json.loads((root / REGISTRY).read_bytes())
    if value.get("schema_version") != INPUT_SCHEMA or value.get("action") != "no_order":
        raise ValueError("E1_CURRENT_INPUT_REGISTRY_INVALID")
    return value


def _inputs(root, predecessor, revised, change, now):
    receipt = _read(root, predecessor)
    if receipt.get("schema_version") != RECEIPT_SCHEMA:
        raise ValueError("E1_DISTRIBUTION_INCLUSIVE_PREDECESSOR_REQUIRED")
    old = replay_parent_owner_distribution_successor(root=root, receipt_binding=predecessor, now=now)
    old_spec = _read(root, receipt["spec_binding"])
    new_spec = _read(root, revised)
    rationale = _read(root, change)
    new = _recalculate(root=root, spec_binding=revised, now=now)
    changed, yearly = _validate_pair(old, new, old_spec, new_spec, predecessor, revised, rationale, now)
    for ref in rationale["source_bindings"]:
        from .parent_direct_cash_research import _bound
        _bound(root, ref)
    return old, new, rationale, changed, yearly


def build_parent_owner_distribution_update(*, root, predecessor_binding,
        successor_spec_binding, change_binding, output_dir, now):
    root = Path(root).resolve()
    output = require_inside(root / "runtime", Path(output_dir).resolve(), "E1 successor output")
    if output.exists():
        raise FileExistsError("E1_NEW_OUTPUT_REQUIRED")
    old, _, _, _, _ = _inputs(root, predecessor_binding, successor_spec_binding, change_binding, now)
    _current(root, old["symbol"], predecessor_binding)
    compiled = build_parent_owner_distribution_successor(root=root,
        spec_binding=successor_spec_binding, output_dir=output / "compiled", now=now)
    result = _expected(root, predecessor_binding, compiled["receipt_binding"], change_binding, now)
    # Recheck after compilation; never publish against a moved current predecessor.
    _current(root, old["symbol"], predecessor_binding)
    binding = _write(root, output / "update.json", result)
    replay_parent_owner_distribution_update(root=root, update_binding=binding, now=now)
    return dict(update_binding=binding, update=result)


def _expected(root, predecessor, successor, change, now):
    receipt = _read(root, successor)
    if receipt.get("schema_version") != RECEIPT_SCHEMA or predecessor == successor:
        raise ValueError("E1_DISTINCT_DISTRIBUTION_RECEIPTS_REQUIRED")
    revised = receipt["spec_binding"]
    old, expected, rationale, changed, yearly = _inputs(root, predecessor, revised, change, now)
    new = replay_parent_owner_distribution_successor(root=root, receipt_binding=successor, now=now)
    if new["input_descriptor_sha256"] != expected["input_descriptor_sha256"]:
        raise ValueError("E1_SUCCESSOR_REPLAY_MISMATCH")
    return dict(schema_version=SCHEMA, status=STATUS, action="no_order", symbol=new["symbol"],
        predecessor_binding=deepcopy(predecessor), successor_binding=deepcopy(successor),
        change_binding=deepcopy(change), successor_spec_binding=deepcopy(revised),
        predecessor_input_fingerprint=old["input_descriptor_sha256"],
        successor_input_fingerprint=new["input_descriptor_sha256"],
        predecessor_valuation=old["valuation"], successor_valuation=new["valuation"],
        valuation_changed=not _same_economics(old["valuation"], new["valuation"]),
        changed_input_fields=changed, yearly_changes=yearly,
        change_rationale=rationale["change_rationale"], countercase=rationale["countercase"],
        source_bindings=new["source_bindings"],
        financial_basis=new["research_case"]["financial_period"],
        research_as_of=new["research_case"]["as_of"],
        formal_eligibility=False, main_range_adopted=False, price_admitted=False,
        successor_adopted=False, approvals_created=0, personal_quantity=None,
        scope="EXPLICIT_BOUND_REVISION_NOT_AUTOMATIC_ANNOUNCEMENT_ADOPTION")


def replay_parent_owner_distribution_update(*, root, update_binding, now):
    root = Path(root).resolve()
    stored = _read(root, update_binding)
    if stored.get("schema_version") != SCHEMA:
        raise ValueError("E1_DISTRIBUTION_UPDATE_SCHEMA_INVALID")
    expected = _expected(root, stored["predecessor_binding"], stored["successor_binding"],
                         stored["change_binding"], now)
    if _bytes(stored) != _bytes(expected):
        raise ValueError("E1_DISTRIBUTION_UPDATE_REPLAY_CHANGED")
    return expected
