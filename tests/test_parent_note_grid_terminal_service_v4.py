"""Direct contract tests for source-safe terminal shape continuation."""
from dataclasses import dataclass
from contextlib import nullcontext
from datetime import datetime, timezone
import json

import pytest

from value_investment_agent.application.research import parent_note_grid_terminal_service_v4 as mod


@dataclass
class Wire:
    user: str
    output_schema: dict
    transport_output_contract: str


def test_v4_wire_requires_provenance_for_every_policy_field(monkeypatch):
    request = Wire(json.dumps({"scenario": "bear"}), {}, "")
    fields = {"parent_profit": {"type": "object"}, "payout_ratio": {"type": "object"}}
    flat = Wire(json.dumps({"scenario": "bear"}),
                {"properties": {"policy": {"required": list(fields), "properties": fields}}}, "")
    monkeypatch.setattr(mod.v3.ParentCashService, "_wire", lambda *args, **kwargs: flat)
    service = object.__new__(mod.ParentCashService)
    result = service._wire({"terminal_response_wire": mod.WIRE,
                            "rejected_shape_observation": {"response_binding": {"sha256": "a" * 64},
                                                           "classification": "REJECTED_MODEL_SHAPE_ONLY"}},
                           "terminal", request)
    assert "never a bare number" in result.transport_output_contract
    assert set(json.loads(result.user)["rejected_shape_observation"]) == {
        "response_binding", "classification"}
    assert json.loads(result.user)["rejected_shape_observation"]["classification"] == "REJECTED_MODEL_SHAPE_ONLY"
    assert '"parent_profit"' in result.transport_output_contract
    assert '"payout_ratio"' in result.transport_output_contract


def test_v4_rejects_non_failed_predecessor_before_any_write(monkeypatch):
    service = object.__new__(mod.ParentCashService)
    service.test_provider = None
    monkeypatch.setattr(service, "_load", lambda task: ({"terminal_response_wire": mod.v3.WIRE},
                                                        {"status": "SUCCEEDED"}, {"sha256": "a" * 64}))
    with pytest.raises(ValueError, match="PREDECESSOR_INELIGIBLE"):
        service.continue_bear_terminal_v4("rt-" + "a" * 32, {"sha256": "b" * 64})


def test_v4_rejects_old_predecessor_when_implementation_changed(monkeypatch):
    service = object.__new__(mod.ParentCashService)
    service.test_provider = None
    spec = {mod.v3.frozen.grid.MARKER: mod.v3.frozen.grid.VERSION,
            "terminal_response_wire": mod.v3.WIRE, "seed": {"task_id": "old"},
            "mode": "LIVE_PARENT_CASH_V3"}
    monkeypatch.setattr(service, "_load", lambda task: (spec, {"status": "FAILED"}, "head"))
    monkeypatch.setattr(service, "_implementation_matches", lambda _: False)
    with pytest.raises(ValueError, match="PREDECESSOR_INELIGIBLE"):
        service.continue_bear_terminal_v4("rt-" + "a" * 32, {"sha256": "b" * 64})


def test_v4_creates_new_version_only_from_exact_sealed_failure(tmp_path, monkeypatch):
    from value_investment_agent.application.research import parent_cash_task_completion_v1 as completion

    service = object.__new__(mod.ParentCashService)
    service.root = tmp_path
    service.test_provider = None
    predecessor = "rt-" + "1" * 32
    source = {"path": "runtime/spec.json", "sha256": "2" * 64}
    case, paid = {"sha256": "3" * 64}, {"sha256": "4" * 64}
    accepted = {stage: {"sha256": "5" * 64} for stage in mod.v3.frozen.PREFIX}
    head = {"sha256": "6" * 64}
    response_ref = {"sha256": "7" * 64}
    parent = {"task_id": predecessor, mod.v3.frozen.grid.MARKER: mod.v3.frozen.grid.VERSION,
              "terminal_response_wire": mod.v3.WIRE, "seed": {"task_id": "ancestor"},
              "mode": "LIVE_PARENT_CASH_V3", "spec_binding": source,
              "case_package_binding": case, "implemented_distribution_receipt_binding": paid,
              "created_at": datetime(2026, 11, 30, tzinfo=timezone.utc).isoformat(),
              "config": {"max_completion_tokens_cap": 8192, "max_run_cost": "10"}}
    state = {"status": "FAILED", "error_code": mod.ERROR, "responses": accepted,
             "reserved_cost": "0", "settled_cost": "0.03",
             "reservations": {"r": {"scenario": "bear.terminal", "status": "SETTLED"}},
             "returned_responses": [response_ref]}
    request = Wire(json.dumps({"scenario": "bear"}),
                   {"properties": {"policy": {"required": ["parent_profit", "payout_ratio"]}}}, "")
    raw = {"cost_of_equity": {"values": ["0.10"]},
           "policy": {"parent_profit": "100", "payout_ratio": "0.5"},
           "financing": {"mode": "CONSTANT_DEBT_REFINANCING"}}
    packet = {"scenario": "bear.terminal", "action": "no_order", "source_fingerprint": "source",
              "request_sha256": mod._hash(mod._bytes(request.__dict__)),
              "response": {"text": json.dumps(raw), "tool_calls": []}}
    stored = {}
    monkeypatch.setattr(service, "_load", lambda task: (parent, state, head) if task == predecessor else stored[task])
    monkeypatch.setattr(service, "_implementation_matches", lambda _: True)
    monkeypatch.setattr(service, "_context", lambda *args: {"symbol": "600809", "input_fingerprint": "source"})
    monkeypatch.setattr(service, "_stage_outputs", lambda *args, **kwargs: {"bear": {}})
    monkeypatch.setattr(service, "_wire", lambda *args, **kwargs: request)
    monkeypatch.setattr(service, "_bound", lambda ref: packet)
    monkeypatch.setattr(service, "_chain_spend", lambda *args: mod.Decimal("0.10"))
    monkeypatch.setattr(service, "_directory", lambda task: tmp_path / "runtime" / task)
    monkeypatch.setattr(service, "_lock", lambda *args: nullcontext())
    monkeypatch.setattr(service, "_save", lambda spec, next_state, *args: (
        stored.setdefault(spec["task_id"], (spec, next_state, {"sha256": "8" * 64}))[1],
        {"sha256": "8" * 64}))
    monkeypatch.setattr(service, "_view", lambda spec, next_state, *args: next_state)
    monkeypatch.setattr(mod.v3.frozen.grid, "staged_parent_cash_request_v3", lambda **kwargs: request)
    monkeypatch.setattr(completion, "preflight_parent_cash_task", lambda *args, **kwargs: (case, paid))

    first = service.continue_bear_terminal_v4(predecessor, source)
    assert first["status"] == "QUEUED" and first["provider_requests"] == 0
    task_id, = stored
    assert stored[task_id][0]["seed"]["responses"] == accepted
    assert stored[task_id][0]["rejected_shape_observation"]["classification"] == "REJECTED_MODEL_SHAPE_ONLY"
    assert service.continue_bear_terminal_v4(predecessor, source) == first


def test_v4_stops_at_unverified_base_financing_without_another_model_call(monkeypatch):
    service = object.__new__(mod.ParentCashService)
    spec = {"terminal_response_wire": mod.WIRE,
            "policy_capital_basis": {"scope": "ALL_PARENT_LIABILITIES_UPPER_BOUND_NOT_FINANCING_FACT"}}
    state = {"status": "RUNNING", "responses": dict.fromkeys(
        mod.v3.frozen.PREFIX | {"bear.terminal"}, {"sha256": "a" * 64}),
        "reserved_cost": "0", "reservations": {"r": {"scenario": "bear.terminal", "status": "SETTLED"}}}
    monkeypatch.setattr(mod.v3.v2.ParentCashService, "run", lambda *args, **kwargs:
                        (_ for _ in ()).throw(mod.v3.v2._BaseFinancingBlocked(mod.v3.BASE_BLOCKER)))
    monkeypatch.setattr(service, "_directory", lambda task: None)
    monkeypatch.setattr(service, "_lock", lambda *args: nullcontext())
    monkeypatch.setattr(service, "_load", lambda task: (spec, state, "head"))
    monkeypatch.setattr(service, "_verify_charges", lambda saved: None)
    monkeypatch.setattr(service, "_save", lambda *args, **changes: (dict(state, **changes), "new-head"))
    monkeypatch.setattr(service, "_view", lambda spec, saved, *args: saved)
    result = service.run("rt-" + "a" * 32)
    assert result["status"] == "FAILED" and result["error_code"] == mod.v3.BASE_BLOCKER
