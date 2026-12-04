"""V3 dispatch consumes complete originals; classification never approves F2."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from value_investment_agent.application.research import pending_candidate_alignment as service
from value_investment_agent.application.research.value_research_analysis import _bound
from test_pending_candidate_financing_v3 import analysis, native_case

NOW = datetime(2026, 12, 4, 6, tzinfo=timezone.utc)


@pytest.mark.parametrize("damage", [None, "year", "period", "publication"])
def test_annual_cash_schedule_dispatch_preserves_payment_boundary(native_case, monkeypatch, damage):
    (a, _), window, read, _ = native_case
    item = window["announcements"][0]
    item["title"] = "TEST_ONLY 2025年年度权益分派实施公告"
    schedule = dict(distribution_period="年度", distribution_year="2025",
        published_date="2026-06-30", cash_per_share="0.90", record_date="2026-07-02",
        ex_date="2026-07-03", cash_payment_date="2026-07-03",
        cash_payment_status="DECLARED_SCHEDULE_NOT_PROOF_OF_RECEIPT",
        action="no_order")
    if damage == "year": schedule["distribution_year"] = "2024"
    if damage == "period": schedule["distribution_period"] = "中期"
    if damage == "publication": schedule["published_date"] = "2026-06-29"
    original = deepcopy(schedule)
    monkeypatch.setattr(service, "_cash_terms", lambda pages, symbol: schedule)
    row, = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert schedule == original
    assert not row["materiality_approved"] and not row["model_inputs_changed"]
    if damage:
        assert not row["facts"] and row["unresolved"]
    else:
        parsed = row["facts"][0]["terms"]
        assert parsed["terms"]["dividend_per_10_shares_cny"] == "9.00"
        assert parsed["terms"]["agency_payment_date"] == "2026-07-03"
        assert parsed["terms"]["cash_payment_status"] == original["cash_payment_status"]
        assert parsed["effective_date"] is None and parsed["action"] == "no_order"


def test_real_common_families_reach_production_consumer():
    location = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not location:
        pytest.skip("Real official-original workspace must be explicitly supplied")
    root = Path(location)
    folder = root / "runtime/f2-yili-complete-window-20261204T011240"
    obs = json.loads((folder / "observation.json").read_bytes())
    raw = (folder / "event-scan.json").read_bytes()
    assert sha256(raw).hexdigest() == obs["scan_binding"]["sha256"]
    ids = {"1225679755", "1225422777", "1225010672", "1225006012", "1225002866",
           "1225496541", "1225259552", "1225412264", "1225078745", "1225335436",
           "1225511470", "1225259503", "1225259352"}
    window = dict(acquired_at=obs["acquired_at"], announcements=[r for r in json.loads(raw)["announcements"]
        if r["announcement_id"] in ids])
    assert len(window["announcements"]) == len(ids)
    a, _ = analysis()
    rows = service._operating_events(a, [window], NOW, lambda b: _bound(root, b), v3_financing_redemptions=True)
    valid = [r for r in rows if r["announcement_id"] != "1225679755"]
    assert all(r["facts"] and not r["unresolved"] for r in valid), [(r["announcement_id"], r["unresolved"]) for r in valid]
    rejected = next(r for r in rows if r["announcement_id"] == "1225679755")
    assert not rejected["facts"]
    assert rejected["unresolved"][0]["reason"] == "SHARE_PLEDGE_TOTAL_SHARE_PERCENT_CONFLICT"
    inventory = service._event_consumption_inventory(a, rows)
    assert inventory["parsed_announcements"] == 12
    assert inventory["evidence_conflict_announcements"] == 0
    assert inventory["source_or_layout_review_announcements"] == 1
    assert inventory["code_gap_announcements"] == 0
    assert all(not r["materiality_approved"] and not r["model_inputs_changed"] for r in rows)
    annual = next(r for r in rows if r["announcement_id"] == "1225335436")["facts"][0]["terms"]
    assert annual["terms"]["cash_per_share"] == "0.90"
    assert annual["terms"]["cash_payment_status"] == "DECLARED_SCHEDULE_NOT_PROOF_OF_RECEIPT"
    registrations = [r["facts"][0]["terms"]["terms"] for r in rows if r["announcement_id"] in {"1225496541", "1225259552"}]
    assert all(r["issued_amount_cny"] is None and r["cash_received_cny"] is None for r in registrations)
    pledge = [r["facts"][0]["terms"]["terms"] for r in valid if r["announcement_id"] in {"1225422777", "1225010672", "1225006012", "1225002866"}]
    assert all(not r["issuer_share_count_change_verified"] and not r["issuer_cash_received_verified"] for r in pledge)


def test_partial_registration_cannot_be_counted_as_complete(native_case, monkeypatch):
    from value_investment_agent.infrastructure.filings import financing_registration_terms_v1 as registration
    (a, _), window, read, _ = native_case
    window["announcements"][0]["title"] = "关于申请注册发行多品种债务融资工具（DFI）的公告"
    monkeypatch.setattr(registration, "parse_financing_registration_terms", lambda *args, **kwargs: dict(
        all_originals_parsed=False, parsing_scope="PARTIAL_RECOGNIZED_TERMS", action="no_order"))
    rows = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert not rows[0]["facts"]
    assert rows[0]["unresolved"][0]["reason"] == "FINANCING_REGISTRATION_PARTIAL_BODY_REQUIRES_REVIEW"
    inventory = service._event_consumption_inventory(a, rows)
    assert inventory["parsed_announcements"] == 0
    assert not inventory["current_comparison_granted"]


@pytest.mark.parametrize("kind, expected", [
    ("REPORTED_DFI_REGISTRATION_APPLICATION", "FINANCING_REGISTRATION_NOT_FUNDING"),
    ("REPORTED_DFI_REGISTRATION_ACCEPTANCE", "FINANCING_REGISTRATION_NOT_FUNDING"),
    ("REPORTED_SHAREHOLDER_PLEDGE_MOVEMENTS", "SHAREHOLDER_ENCUMBRANCE_REVIEW_REQUIRED"),
    ("REPORTED_ANNUAL_DIVIDEND_IMPLEMENTATION_SCHEDULE", "DISTRIBUTION_ENTITLEMENT_AND_MODEL_REVIEW_REQUIRED"),
    ("REPORTED_ANNUAL_DIVIDEND_SHAREHOLDER_APPROVAL", "APPROVED_ANNUAL_DISTRIBUTION_AWAITS_IMPLEMENTATION"),
    ("PLAN_SECONDARY_MARKET_SHARE_PURCHASE_COMPLETED", "HOLDER_PURCHASE_NOT_ISSUER_CAPITAL_ACTION"),
    ("BUYBACK_CAPITAL_REDUCTION_CREDITOR_NOTICE", "CREDITOR_NOTICE_NOT_COMPLETED_CANCELLATION"),
    ("REPORTED_FUND_INVESTMENT_PERIOD_AMENDMENT", "FUND_COMMITMENT_TIMING_REVIEW_REQUIRED"),
    ("REPORTED_FUND_AMENDMENT_REGISTRATION", "FUND_AMENDMENT_REGISTRATION_REVIEW_REQUIRED"),
])
def test_successor_event_semantics_bind_candidate_without_changing_cash(kind, expected):
    from value_investment_agent.application.research.candidate_event_impact_v2 import build_candidate_event_impact_v2
    from value_investment_agent.application.research.candidate_event_impact import build_candidate_event_impact
    a, _ = analysis()
    a["source_native_cash_review"] = dict(candidate_binding=a["review_binding"]["candidate_binding"],
        model_context=dict(input_descriptor_sha256=a["input_descriptor_sha256"]))
    event = dict(status="SOURCE_TERMS_VERIFIED_REQUIRES_CANDIDATE_REVIEW",
        candidate_binding=a["review_binding"]["candidate_binding"], input_descriptor_sha256=a["input_descriptor_sha256"],
        announcement_id="TEST_ONLY", title="TEST_ONLY", published_at="2026-06-30T00:00:00+08:00",
        facts=[dict(binding=dict(path="TEST_ONLY/original.pdf", sha256="f"*64), source_url="TEST_ONLY",
            source_available_at="2026-07-01T00:00:00+08:00", terms=dict(event_type=kind, affected_model_fields=[]))])
    before = deepcopy((a,event))
    old = build_candidate_event_impact(a,[event])
    new = build_candidate_event_impact_v2(a,[event])
    assert old["items"][0]["status"] == "UNSUPPORTED_EVENT_REVIEW"
    assert new["items"][0]["status"] == expected
    assert not new["items"][0]["model_inputs_changed"] and not new["model_validity_granted"]
    assert not new["materiality_approved"] and new["action"] == "no_order"
    assert (a,event) == before
    event["input_descriptor_sha256"]="0"*64
    assert build_candidate_event_impact_v2(a,[event])["items"] == []



def test_real_guarantee_verified_amounts_do_not_hide_narrative_gap():
    location = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not location:
        pytest.skip("Real official-original workspace must be explicitly supplied")
    root=Path(location); folder=root/"runtime/f2-yili-complete-window-20261204T011240"
    obs=json.loads((folder/"observation.json").read_bytes())
    raw=(folder/"event-scan.json").read_bytes()
    assert sha256(raw).hexdigest()==obs["scan_binding"]["sha256"]
    ids={"1225591147","1225337984","1224934038","1225608261","1225559652","1225388469","1225373317"}
    w=dict(acquired_at=obs["acquired_at"],announcements=[r for r in json.loads(raw)["announcements"] if r["announcement_id"] in ids])
    a,_=analysis()
    rows=service._operating_events(a,[w],NOW,lambda b:_bound(root,b),v3_financing_redemptions=True)
    assert len(rows)==7
    for row in rows:
        assert row["status"]=="PARTIALLY_VERIFIED_SOURCE_TERMS",row
        fact,=row["facts"]
        assert fact["terms"]["all_originals_parsed"] is False
        assert fact["terms"]["scope"]=="CONTINGENT_PRINCIPAL_LIMIT_NOT_CASH_OUTFLOW"
        assert row["unresolved"][0]["reason"]=="PARENT_GUARANTEE_NARRATIVE_COVERAGE_INCOMPLETE"
        assert row["unresolved"][0]["unparsed_sections"]
    inv=service._event_consumption_inventory(a,rows)
    assert inv["parsed_announcements"]==0 and inv["partially_parsed_announcements"]==7
    assert inv["code_gap_announcements"]==7
    assert not inv["current_comparison_granted"]
