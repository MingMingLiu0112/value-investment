"""TEST_ONLY E1 through the existing distribution compiler and task store."""
from copy import deepcopy
from datetime import timedelta
import json
from pathlib import Path

import pytest

from test_parent_owner_distribution_successor_v2 import case as distribution_case, NOW, write_bound
from value_investment_agent.application.research import parent_owner_distribution_successor_v2 as compiler
from value_investment_agent.application.research import parent_owner_distribution_update_v1 as e1


@pytest.fixture
def case(tmp_path, monkeypatch):
    root, spec, _, _ = distribution_case.__wrapped__(tmp_path, monkeypatch)
    ref = write_bound(root, "runtime/TEST_ONLY-old-distribution-spec.json", spec)
    old = compiler.build_parent_owner_distribution_successor(root=root, spec_binding=ref,
        output_dir=root / "runtime/TEST_ONLY-old-distribution", now=NOW)
    config = root / "config"
    config.mkdir(exist_ok=True)
    registry = dict(schema_version="current-first-research-inputs-v1", action="no_order",
        cases={"600887": {"receipt": old["receipt_binding"]}})
    (config / "current-first-research-inputs-v1.json").write_text(json.dumps(registry))
    revised = deepcopy(spec)
    revised["computed_at"] = (NOW + timedelta(hours=1)).isoformat()
    revised["run_id"] = "TEST_ONLY-explicit-correction"
    revised["distribution"]["per_share_cny"] = "0.80"
    revised["distribution"]["total_cny"] = "8.00"
    revised["distribution_evidence"]["reconciliation"] = write_bound(root,
        "runtime/TEST_ONLY-corrected-distribution.json",
        dict(per_share_cny="0.80", eligible_shares="10", total_cny="8.00", currency="CNY"))
    return root, old["receipt_binding"], revised, spec


def inputs(case):
    root, old, spec, _ = case
    revised = write_bound(root, "runtime/TEST_ONLY-revised-spec.json", spec)
    reason = dict(schema_version=e1.RATIONALE_SCHEMA, action="no_order", symbol="600887",
        predecessor_binding=old, successor_spec_binding=revised,
        change_rationale="TEST_ONLY explicitly corrected distribution evidence",
        countercase="TEST_ONLY correction may be rejected by subsequent evidence",
        source_bindings=[spec["distribution_evidence"]["reconciliation"]])
    change = write_bound(root, "runtime/TEST_ONLY-change.json", reason)
    return dict(root=root, predecessor_binding=old, successor_spec_binding=revised,
        change_binding=change, output_dir=root / "runtime/TEST_ONLY-e1", now=NOW + timedelta(hours=2))


def test_real_three_scenarios_exact_current_predecessor_and_cold_replay(case):
    args = inputs(case)
    root = args["root"]
    before = {str(p): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}
    built = e1.build_parent_owner_distribution_update(**args)
    result = e1.replay_parent_owner_distribution_update(root=root,
        update_binding=built["update_binding"], now=args["now"])
    assert result == built["update"]
    assert result["predecessor_binding"] == args["predecessor_binding"]
    assert set(result["yearly_changes"]) == {"bear", "base", "bull"}
    assert result["predecessor_input_fingerprint"] != result["successor_input_fingerprint"]
    assert result["changed_input_fields"]
    assert result["formal_eligibility"] is result["price_admitted"] is result["main_range_adopted"] is False
    assert all((Path(p).read_bytes(),
                Path(p).stat().st_mtime_ns) == v for p, v in before.items())


@pytest.mark.parametrize("damage", ["current", "reason_predecessor", "issuer", "no_change", "hash", "backward"])
def test_reject_before_new_output(case, damage):
    root, old, revised, original = case
    if damage == "no_change":
        revised.clear(); revised.update(deepcopy(original))
        revised["computed_at"] = (NOW + timedelta(hours=1)).isoformat()
        revised["run_id"] = "TEST_ONLY-metadata-only"
        revised["reasons"] = "TEST_ONLY-new prose is not an economic change"
    if damage == "backward":
        revised["computed_at"] = (NOW - timedelta(hours=1)).isoformat()
    args = inputs(case)
    if damage == "current":
        path = root / "config/current-first-research-inputs-v1.json"
        value = json.loads(path.read_bytes())
        value["cases"]["600887"]["receipt"] = dict(old, path="runtime/TEST_ONLY-other.json")
        path.write_text(json.dumps(value))
    if damage in {"reason_predecessor", "issuer"}:
        reason = e1._read(root, args["change_binding"])
        if damage == "issuer": reason["symbol"] = "000568"
        else: reason["predecessor_binding"] = dict(old, sha256="0"*64)
        args["change_binding"] = write_bound(root, "runtime/TEST_ONLY-bad-reason.json", reason)
    if damage == "hash":
        (root / args["successor_spec_binding"]["path"]).write_text("{}")
    with pytest.raises((ValueError, KeyError)):
        e1.build_parent_owner_distribution_update(**args)
    assert not args["output_dir"].exists()


def test_existing_e1_view_and_task_worker(case, monkeypatch):
    from value_investment_agent.application.product.first_research_update_view_v1 import read_first_research_update
    from value_investment_agent.application.research.long_term_public_task_v1 import PublicUpdateTaskService, _worker
    from value_investment_agent.application.research.long_term_review_v1 import LongTermReview
    args = inputs(case); root = args["root"]
    built = e1.build_parent_owner_distribution_update(**args)
    registry = root / "config/current-first-research-updates-v1.json"
    registry.write_text(json.dumps(dict(schema_version="current-first-research-updates-v1",
        action="no_order", cases={"600887": built["update_binding"]})))
    view = read_first_research_update(root=root, symbol="600887", now=args["now"],
        displayed_binding=args["predecessor_binding"])
    assert view["status"] == "SOURCE_BOUND_CONDITIONAL_SUCCESSOR"
    assert read_first_research_update(root=root, symbol="600887", now=args["now"],
        displayed_binding=dict(args["predecessor_binding"], sha256="0"*64))["status"] == "UNASSESSABLE"
    (root / "config/long-term-research-v1.json").write_bytes(
        (Path(__file__).resolve().parents[1] / "config/long-term-research-v1.json").read_bytes())
    from value_investment_agent.application.research.long_term_e1_handoff_v1 import LongTermE1Handoff
    service = PublicUpdateTaskService(root)
    native = dict(symbol="600887", status="SOURCE_BOUND_FIRST_INPUT_COMPILED",
        action="no_order", formal_eligibility=False, receipt_binding=args["predecessor_binding"],
        valuation=built["update"]["predecessor_valuation"], successor_update=view)
    handoff = LongTermE1Handoff(root, lambda _: deepcopy(native), service)
    handoff.membership("600887", dict(status="ACTIVE", reason="TEST_ONLY", priority=1, expected_revision=0))
    check = handoff.review_update("600887")
    assert check["update_plan"]["status"] == "E1_READY"
    task = handoff.apply_update("600887", check["check_id"])["task"]
    def in_process_worker(spec, attempt):
        # Only the process boundary is replaced so TEST_ONLY native source seams
        # remain installed; task state, worker, compiler and manifest stay real.
        _worker(root, service._directory(spec["task_id"]) / "input.json", attempt)
        return json.loads((attempt / "native-result.json").read_bytes())
    monkeypatch.setattr(service, "_execute", in_process_worker)
    finished = service.run(task["task_id"])
    assert finished["status"] == "SUCCESS" and finished["currently_consumable"]
    envelope = finished["result"]
    assert envelope["outcome"] == "SUCCESS" and envelope["new_llm_calls"] == 0
    assert envelope["result"]["predecessor_binding"] == args["predecessor_binding"]
    assert envelope["result"]["successor_binding"] != built["update"]["successor_binding"]
    assert envelope["current_published"] is envelope["approval_changed"] is False
    again = handoff.review_update("600887")
    assert again["update_plan"]["status"] == "NO_RECALCULATION"
    assert again["e1_execution"]["task_id"] == task["task_id"]
    assert handoff.history("600887")["items"][-1]["e1_execution"]["currently_consumable"]
