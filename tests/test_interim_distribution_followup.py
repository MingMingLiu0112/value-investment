"""Direct lifecycle checks; real replay is opt-in to retained official originals."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path

import pytest

from value_investment_agent.application.research.interim_distribution_followup import (
    read_interim_distribution_followup,
)


def case():
    candidate = dict(path="TEST_ONLY/candidate.json", sha256="a" * 64)
    analysis = dict(action="no_order", symbol="600887", review_binding=dict(candidate_binding=candidate),
                    input_descriptor_sha256="b" * 64)
    def row(identity, title, day, kind, terms):
        url = f"https://static.cninfo.com.cn/finalpage/{day}/{identity}.PDF"
        return dict(announcement_id=identity, title=title, published_at=day + "T00:00:00+08:00",
            source_url=url, status="SOURCE_TERMS_VERIFIED_REQUIRES_CANDIDATE_REVIEW", unresolved=[],
            candidate_binding=deepcopy(candidate), input_descriptor_sha256="b" * 64,
            model_inputs_changed=False, materiality_approved=False, action="no_order",
            facts=[dict(binding=dict(path=f"TEST_ONLY/{identity}.pdf", sha256=identity[-1] * 64),
                source_url=url, source_available_at="2026-11-22T00:00:00+00:00",
                terms=dict(event_type=kind, published_date=day, action="no_order", terms=terms))])
    proposal = row("1225644527", "内蒙古伊利实业集团股份有限公司关于2026年中期利润分配预案的公告",
        "2026-10-30", "REPORTED_INTERIM_DIVIDEND_PROPOSAL",
        dict(symbol="600887", published_date="2026-10-30", kind="INTERIM_PROPOSAL_DATED_SHARES",
             proposal_only=True, proposed_cash_per_share_cny="0.42", period_end="2026-10-22"))
    approval = row("1225681447", "内蒙古伊利实业集团股份有限公司2026年第二次临时股东会决议公告",
        "2026-11-21", "REPORTED_INTERIM_DIVIDEND_SHAREHOLDER_APPROVAL",
        dict(symbol="600887", fiscal_year=2026, meeting_date="2026-11-20",
             published_date="2026-11-21", decision="APPROVED",
             implementation_verified=False, payment_verified=False))
    return analysis, [proposal, approval]


def test_agenda_approval_keeps_amount_and_original_link_unproven():
    analysis, events = case()
    result = read_interim_distribution_followup(analysis, events, "2026-11-26")
    assert result["status"] == "IMPLEMENTATION_MISSING"
    assert result["proposal"]["proposed_cash_per_share_cny"] == "0.42"
    assert result["approval"]["approved_cash_per_share_cny"] is None
    assert result["agenda_match"]["exact_proposal_original_cross_reference"] is False
    assert not result["implementation_verified"] and not result["actual_payment_verified"]
    assert not result["share_capital_verified"] and not result["formal_eligibility"]


@pytest.mark.parametrize("damage", ["candidate", "descriptor", "issuer", "hash", "url", "row_url", "partial",
                                    "year", "meeting", "amount", "duplicate", "late"])
def test_followup_fails_closed_on_identity_and_chronology(damage):
    analysis, events = case()
    if damage == "candidate":
        events[1]["candidate_binding"] = dict(path="TEST_ONLY/other", sha256="f" * 64)
    elif damage == "descriptor":
        events[1]["input_descriptor_sha256"] = "f" * 64
    elif damage == "issuer":
        events[1]["facts"][0]["terms"]["terms"]["symbol"] = "600888"
    elif damage == "hash":
        events[1]["facts"][0]["binding"]["sha256"] = "not-a-hash"
    elif damage == "url":
        events[1]["facts"][0]["source_url"] = "https://other.invalid/finalpage/2026-11-21/1225681447.PDF"
    elif damage == "row_url":
        events[1]["source_url"] = "https://static.cninfo.com.cn/finalpage/2026-11-21/other.PDF"
    elif damage == "partial":
        events[1]["status"] = "PARTIALLY_VERIFIED_SOURCE_TERMS"
        events[1]["unresolved"] = [dict(reason="TEST_ONLY")]
    elif damage == "year":
        events[1]["facts"][0]["terms"]["terms"]["fiscal_year"] = 2025
    elif damage == "meeting":
        events[1]["facts"][0]["terms"]["terms"]["meeting_date"] = "2026-11-22"
    elif damage == "amount":
        events[0]["facts"][0]["terms"]["terms"]["proposed_cash_per_share_cny"] = "NaN"
    elif damage == "duplicate":
        events.append(deepcopy(events[0]))
    elif damage == "late":
        with pytest.raises(ValueError):
            read_interim_distribution_followup(analysis, events, "2026-11-19")
        return
    if damage in {"duplicate"}:
        assert read_interim_distribution_followup(analysis, events, "2026-11-26")["status"] == "PROPOSAL_OR_APPROVAL_UNRESOLVED"
    else:
        with pytest.raises(ValueError):
            read_interim_distribution_followup(analysis, events, "2026-11-26")


def test_unrelated_year_implementation_does_not_fill_missing_schedule():
    analysis, events = case()
    schedule = deepcopy(events[1])
    schedule["announcement_id"] = "1225700001"
    schedule["title"] = "内蒙古伊利实业集团股份有限公司2025年中期权益分派实施公告"
    schedule["source_url"] = "https://static.cninfo.com.cn/finalpage/2026-11-21/1225700001.PDF"
    schedule["facts"][0]["source_url"] = schedule["source_url"]
    schedule["facts"][0]["terms"]["event_type"] = "REPORTED_INTERIM_DIVIDEND_IMPLEMENTATION_SCHEDULE"
    schedule["facts"][0]["terms"]["terms"] = dict(symbol="600887", published_date="2026-11-21",
                                                         dividend_fiscal_year="2025")
    events.append(schedule)
    result = read_interim_distribution_followup(analysis, events, "2026-11-26")
    assert result["status"] == "IMPLEMENTATION_MISSING"


def test_real_124_window_proposal_vote_and_missing_implementation():
    location = os.environ.get("F2_INTERIM_REAL_ROOT")
    if not location:
        pytest.skip("F2_INTERIM_REAL_ROOT required for official-original cold replay")
    from value_investment_agent.application.research import pending_candidate_alignment as service
    from value_investment_agent.application.research.value_research_analysis import _bound
    root = Path(location)
    path = "runtime/f2-yili-complete-window-20261204T011240/observation.json"
    ref = dict(path=path, sha256=sha256((root / path).read_bytes()).hexdigest())
    analysis = dict(action="no_order", symbol="600887", valuation_date="2025-12-31",
        review_binding=dict(candidate_binding=dict(path="TEST_ONLY/candidate", sha256="a" * 64)),
        input_descriptor_sha256="b" * 64, event_pdf_byte_limit=128 * 1024 * 1024)
    read = lambda binding: _bound(root, binding)
    now = datetime.now(timezone.utc)
    windows, _ = service._event_windows(root, analysis, [ref], now, read)
    assert len(windows[0]["announcements"]) == 124
    events = service._operating_events(analysis, windows, now, read, page_cache={},
                                       v3_financing_redemptions=True)
    result = read_interim_distribution_followup(analysis, events, "2026-12-03")
    assert result["status"] == "IMPLEMENTATION_MISSING"
    assert result["proposal"]["announcement_id"] == "1225644527"
    assert result["approval"]["announcement_id"] == "1225681447"
    assert result["proposal"]["proposed_cash_per_share_cny"] == "0.42"
    assert result["approval"]["approved_cash_per_share_cny"] is None
    assert result["reason_codes"][1] == "APPROVAL_DOES_NOT_IDENTIFY_PROPOSAL_ORIGINAL_OR_AMOUNT"
    assert result["candidate_binding"] == analysis["review_binding"]["candidate_binding"]
    assert result["action"] == "no_order" and not result["formal_eligibility"]
