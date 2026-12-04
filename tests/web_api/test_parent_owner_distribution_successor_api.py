"""TEST_ONLY v2 successor projection and routing; no F2 or approval."""

from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
from hashlib import sha256
import json

import pytest

from test_direct_owner_cash_price_draft_v1 import inputs as price_inputs, valuation
from value_investment_agent.research_artifact_codecs import ValuationResultCodec
from value_investment_agent.application.research.pending_candidate_alignment import CHECK_IDS, CONFIG_DIRECTORY
from value_investment_agent.presentation.web_api import first_research_input_routes

from value_investment_agent.application.product import first_research_input_view_v1 as view
from value_investment_agent.application.product import parent_owner_distribution_successor_view_v2 as successor_view
from value_investment_agent.application.research import parent_owner_distribution_alignment_v2 as alignment
from value_investment_agent.application.research import owner_distribution_read_scope as read_scope
from web_api.test_held_continuity_api import client_for


NOW = datetime(2026, 11, 18, tzinfo=timezone.utc)


def bound(root, path, value):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(json.dumps(value, sort_keys=True).encode())
    return {"path": path, "sha256": sha256(target.read_bytes()).hexdigest()}


def files(root):
    return {p.relative_to(root).as_posix(): p.read_bytes()
            for p in root.rglob("*") if p.is_file()}


def case(root):
    predecessor = {"path": "runtime/TEST_ONLY-prior.json", "sha256": "a" * 64}
    spec = bound(root, "runtime/TEST_ONLY-owner-spec.json", dict(
        research_as_of="2026-11-18", computed_at=NOW.isoformat()))
    receipt = bound(root, "runtime/TEST_ONLY-owner-receipt.json", dict(
        schema_version="parent-owner-distribution-successor-receipt-v2",
        symbol="600887", action="no_order", spec_binding=spec,
        predecessor_binding=predecessor, input_descriptor_sha256="d" * 64))
    bound(root, view.REGISTRY, dict(schema_version=view.SCHEMA,
        action="no_order", cases={"600887": {"receipt": receipt}}))
    distribution = dict(period_year=2026, paid_date="2026-06-05",
        per_share_cny="0.9", eligible_shares="100", total_cny="90",
        scope="PARENT_STANDALONE_OWNER_DISTRIBUTION", currency="CNY",
        classification="FACT")
    evidence = {
        "original": {"path": "runtime/TEST_ONLY-original.pdf", "sha256": "b" * 64},
        "reconciliation": {"path": "runtime/TEST_ONLY-ledger.json", "sha256": "c" * 64},
    }
    calculations = {}
    scenarios = {}
    for name, value in (("bear", "1"), ("base", "2"), ("bull", "3")):
        rows = [{"year": 2026, "scheduled_owner_distribution_cny": "90",
                 "conditional_distribution_cny": "10",
                 "total_owner_distribution_cny": "100"}]
        calculations[name] = {"annual_rows": rows}
        scenarios[name] = {"years": [{"year": 2026}], "calculation": calculations[name]}
    result = dict(
        symbol="600887", action="no_order", formal_eligibility=False,
        successor_adopted=False, main_range_adopted=False,
        predecessor_binding=predecessor, input_descriptor_sha256="d" * 64,
        research_case={"symbol": "600887"},
        valuation={"valuation_date": "2026-09-30", "bear_value": "1",
                   "base_value": "2", "bull_value": "3",
                   "assumptions": {"scenario_calculations": calculations}},
        compiled={"scenarios": scenarios}, distribution=distribution,
        distribution_evidence=evidence,
        research_result={"blockers": ["ECONOMIC_RESEARCH_NOT_APPROVED"]},
        source_bindings=[*evidence.values()], package={"sources": []})
    return receipt, result


def test_v2_successor_api_exposes_distributions_and_calls_f2(tmp_path, monkeypatch):
    receipt, result = case(tmp_path)
    calls = []
    monkeypatch.setattr(read_scope, "_cold_replay",
        lambda **kwargs: (calls.append(kwargs), deepcopy(result))[1])
    monkeypatch.setattr(view, "replay_first_research_input", lambda **_:
        (_ for _ in ()).throw(AssertionError("legacy replay must not see v2 successor")))
    def read_alignment(**kwargs):
        replayed = alignment.replay_parent_owner_distribution_successor(**kwargs)
        assert replayed == result
        return dict(schema_version="parent-owner-distribution-alignment-v2",
            status="BLOCKED", reason_codes=["CURRENT_SHARE_COUNT_NOT_RECONCILED"],
            implemented_distribution_model_inclusion=dict(status="PASS"),
            receipt_binding=kwargs["receipt_binding"], currentpricecomparison=False,
            formal_eligibility=False, action="no_order")

    monkeypatch.setattr(alignment, "read_parent_owner_distribution_alignment", read_alignment)
    client, _ = client_for(tmp_path, tmp_path / "TEST_ONLY-private.jsonl", monkeypatch)
    before = files(tmp_path)
    response = client.get("/api/v1/first-research-inputs/600887")
    assert response.status_code == 200 and response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["receipt_schema_version"] == "parent-owner-distribution-successor-receipt-v2"
    assert body["scenario_valuations"] == {"bear": "1", "base": "2", "bull": "3"}
    row = body["owner_distributions"]["base"][0]
    assert row == {"year": 2026, "scheduled_owner_distribution_cny": "90",
                   "conditional_owner_distribution_cny": "10",
                   "total_owner_distribution_cny": "100"}
    assert body["implemented_distribution"] == result["distribution"]
    assert body["distribution_evidence"] == result["distribution_evidence"]
    assert body["direct_cash_alignment"]["implemented_distribution_model_inclusion"]["status"] == "PASS"
    assert body["direct_cash_alignment"]["reason_codes"] == ["CURRENT_SHARE_COUNT_NOT_RECONCILED"]
    assert body["e2_quote_alignment"]["reason"] == (
        "F2_USES_OWNER_DISTRIBUTION_DIRECT_CASH_ALIGNMENT")
    assert body["successor_update"]["reason"] == (
        "DISPLAYED_RECEIPT_IS_OWNER_DISTRIBUTION_SUCCESSOR_V2")
    assert body["condition_price"] is None and body["current_price"] is None
    assert body["main_range_adopted"] is False
    assert body["formal_eligibility"] is False and body["action"] == "no_order"
    assert len(calls) == 1 and calls[0]["receipt_binding"] == receipt
    assert client.get("/api/v1/first-research-inputs/600887").json() == body
    assert len(calls) == 2
    assert files(tmp_path) == before


def test_v2_successor_identity_fails_closed(tmp_path, monkeypatch):
    _, result = case(tmp_path)
    monkeypatch.setattr(successor_view, "replay_parent_owner_distribution_successor",
        lambda **_: deepcopy(result))
    result["symbol"] = "000333"
    before = files(tmp_path)
    rejected = view.read_first_research_input(root=tmp_path, symbol="600887", now=NOW)
    assert rejected["status"] == "UNASSESSABLE"
    assert rejected["reason"] == "OWNER_DISTRIBUTION_PUBLIC_IDENTITY_OR_ADOPTION_INVALID"
    assert rejected["formal_eligibility"] is False
    assert files(tmp_path) == before


@pytest.mark.parametrize("wrong_policy_candidate", [False, True], ids=["real-price", "wrong-policy-binding"])
def test_v2_api_real_bound_policy_calculation(
    tmp_path, monkeypatch, price_inputs, wrong_policy_candidate,
):
    """TEST_ONLY API contract: source/F2 validation stubbed, price calculation real.

    This does not establish real F2 evidence or economic acceptance.
    """
    receipt, result = case(tmp_path)
    calculations = result["valuation"]["assumptions"]["scenario_calculations"]
    result["valuation"] = ValuationResultCodec().to_payload(replace(
        valuation(), symbol="600887", assumptions={"scenario_calculations": calculations},
    ))
    result["research_case"]["research_version"] = price_inputs["plan"]["research_version"]
    descriptor = result["input_descriptor_sha256"]
    policy = bound(tmp_path, "runtime/TEST_ONLY-price-policy.json", dict(
        schema_version="owner-distribution-price-policy-input-v1", action="no_order",
        candidate_binding=({**receipt, "sha256": "f" * 64}
                           if wrong_policy_candidate else receipt),
        input_descriptor_sha256=descriptor,
        rule_config=deepcopy(price_inputs["rule_config"]),
    ))
    config = bound(tmp_path, f"{CONFIG_DIRECTORY}/{receipt['sha256']}.json",
                   dict(price_policy_binding=policy))
    calls = []

    def cold_replay(**kwargs):
        calls.append(kwargs)
        return deepcopy(result)

    def verified_alignment(**kwargs):
        assert kwargs["receipt_binding"] == receipt
        assert kwargs["now"] == NOW
        # Exercise request-local cold replay sharing, while stubbing original F2 validation.
        assert alignment.replay_parent_owner_distribution_successor(**kwargs) == result
        from decimal import Decimal
        from datetime import date
        from value_investment_agent.model_validity import ModelValidity
        from value_investment_agent.price_bridge import bridge_with_quote
        from value_investment_agent.quote_snapshot import QuoteSnapshot
        model = ValuationResultCodec().from_payload(result["valuation"])
        valid = ModelValidity(model_id=model.model_version, symbol="600887",
            model_as_of=model.valuation_date, valid_from=model.valuation_date,
            last_material_event_check=NOW.date(), financial_statement_changed=False,
            capital_structure_changed=False, material_event_found=False, status="VALID",
            blockers=[], evidence_refs=[{"id": "TEST_ONLY_validity"}])
        quoted = QuoteSnapshot("600887", NOW.date(), Decimal("15"), "verified_close",
            [{"id": "TEST_ONLY_quote", "sha256": "b" * 64}])
        bridge = bridge_with_quote(model, valid, quoted)
        return dict(
            schema_version="parent-owner-distribution-alignment-v2",
            research_artifact_kind="PARENT_OWNER_DISTRIBUTION_SUCCESSOR_RECEIPT",
            status="ALIGNED_FOR_RESEARCH_COMPARISON", action="no_order",
            formal_eligibility=False, currentpricecomparison=True,
            receipt_binding=receipt, candidate_binding=receipt,
            input_descriptor_sha256=descriptor, evaluated_at=NOW.isoformat(),
            valuation_date=result["valuation"]["valuation_date"], quote_date="2026-11-18",
            checks=[dict(id=key, status="PASS", reason_codes=[]) for key in CHECK_IDS],
            price_bridge=json.loads(bridge.to_json()), model_validity=json.loads(valid.to_json()),
            quote=dict(status="QUALIFIED", current_price="15", quote_date=NOW.date().isoformat(),
                       latest_completed_session=NOW.date().isoformat(), reason_codes=[]),
            evidence_bindings=[receipt, config],
            reason_codes=[],
        )

    class FixedDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return NOW.astimezone(tz) if tz is not None else NOW.replace(tzinfo=None)

    monkeypatch.setattr(first_research_input_routes, "datetime", FixedDatetime)
    monkeypatch.setattr(read_scope, "_cold_replay", cold_replay)
    monkeypatch.setattr(alignment, "read_parent_owner_distribution_alignment", verified_alignment)
    client, _ = client_for(tmp_path, tmp_path / "TEST_ONLY-private.jsonl", monkeypatch)
    before = files(tmp_path)
    response = client.get("/api/v1/first-research-inputs/600887")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    body = response.json()
    assert body["status"] == "SOURCE_BOUND_FIRST_INPUT_COMPILED"
    assert body["receipt_binding"] == receipt
    assert body["action"] == "no_order" and body["formal_eligibility"] is False
    assert body["main_range_adopted"] is False and body["main_valuation_range"] is None
    assert body["current_price"] is None and body["personal_quantity"] is None
    assert body["condition_price"] == body["direct_owner_cash"]["conditional_price"]
    if wrong_policy_candidate:
        assert body["condition_price"] is None
        assert body["condition_price_status"] == "BLOCKED"
        assert body["condition_price_blockers"] == [
            "PRICE_POLICY_REPLAY_REJECTED:EXACT_PRICE_POLICY_IDENTITY_MISMATCH",
        ]
    else:
        price = body["condition_price"]
        assert price["status"] == body["condition_price_status"] == "UNAPPROVED_ALIGNED_CONDITIONAL_DRAFT"
        assert price["scope"] == "CURRENT_ALIGNMENT_RESEARCH_DRAFT_NOT_FORMAL_ACTION"
        assert price["draft_prices"] == dict(entry="8.30", add=None, reduce=None, exit=None)
        assert price["candidate_binding"] == receipt
        assert price["policy_binding"] == policy
        assert price["input_descriptor_sha256"] == descriptor
        assert price["quote_date"] == body["direct_cash_alignment"]["quote_date"]
        assert price["expires_at"] == "2026-11-30"
        assert price["approved"] is False and price["registered"] is False
        assert price["currentpricecomparison"] is False and price["action"] == "no_order"
        assert price["draft"]["registered"] is False
    assert len(calls) == 1 and calls[0]["receipt_binding"] == receipt
    assert client.get("/api/v1/first-research-inputs/600887").json() == body
    assert len(calls) == 2
    assert files(tmp_path) == before
