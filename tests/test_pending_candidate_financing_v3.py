"""Native redemption selection; TEST_ONLY closure is not candidate approval."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path

import pytest

from value_investment_agent.application.research import pending_candidate_alignment as service
from value_investment_agent.application.research.value_research_analysis import _bound


IDS = ("1225591152", "1225584526", "1225397623", "1225051454", "1225040205", "1224934041")
NOW = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)


def analysis(symbol="600887", cutoff="2025-12-31"):
    """Explicit TEST_ONLY closure to exercise subsequent-payment consumption."""
    candidate = {"path": "TEST_ONLY/candidate.json", "sha256": "a" * 64}
    source = {"path": "TEST_ONLY/report.pdf", "sha256": "b" * 64}
    result = dict(symbol=symbol, review_binding={"candidate_binding": candidate},
                  input_descriptor_sha256="c" * 64)
    result["consumed_financial_updates"] = [dict(
        status="EXACT_FINANCIAL_UPDATE_COLD_RECOMPUTED_IN_CANDIDATE",
        candidate_binding=candidate, input_descriptor_sha256="c" * 64,
        predecessor_receipt_binding={"path": "TEST_ONLY/predecessor.json", "sha256": "d" * 64},
        predecessor_input_descriptor_sha256="e" * 64, source_binding=source,
        period_end=cutoff, financing_comparison={"status": "GROSS_YTD_FLOOR_NOT_CONTRADICTED"},
        action="no_order")]
    financial = [{"facts": [{"binding": source, "terms": {"financial_update": {"period_end": cutoff}}}]}]
    return result, financial


def closure(a, financial, rows):
    return service._financial_update_closure_status(a, financial, operating_events=rows)


@pytest.fixture
def native_case(tmp_path, monkeypatch):
    # Same supported grouped layout as test_operating_event_terms, not a new parser format.
    from pypdf import PdfWriter
    from test_operating_event_terms import PRICE
    from value_investment_agent.infrastructure.filings import pdf_text
    header = PRICE[0].split(" 根据《", 1)[0].replace(
        "重大事项公告", "关于2026年度第五、六期超短期融资券兑付完成的公告")
    pages = [header
        + "公司2026年度第五期超短期融资券1亿元1.40%84天2026年4月2日2026年6月25日临2026-015"
        + "公司2026年度第六期超短期融资券1亿元1.40%85天2026年4月2日2026年6月26日临2026-015"
        + "2026年6月25日，公司完成了2026年度第五期超短期融资券的兑付工作，本息兑付总额为人民币100,100,000.00元；"
        + "2026年6月26日，公司完成了2026年度第六期超短期融资券的兑付工作，本息兑付总额为人民币100,200,000.00元，"
        + "均由银行间市场清算所股份有限公司代理划付至债券持有人指定的银行账户。"
        + "特此公告示例酒业股份有限公司董事会2026年6月30日"]
    path = tmp_path / "original.pdf"
    writer = PdfWriter(); writer.add_blank_page(width=100, height=100)
    with path.open("wb") as stream:
        writer.write(stream)
    monkeypatch.setattr(pdf_text, "extract_pages", lambda path: list(pages))
    url = "https://static.cninfo.com.cn/finalpage/2026-06-30/123.PDF"
    source = dict(path=path.name, sha256=sha256(path.read_bytes()).hexdigest(), source_url=url)
    window = dict(acquired_at="2026-07-01T00:00:00+00:00", announcements=[dict(
        announcement_id="123", title="关于2026年度第五、六期超短期融资券兑付完成的公告",
        published_at="2026-06-30T00:00:00+08:00", source_url=url, evidence_refs=[source])])
    return analysis("000777"), window, lambda binding: _bound(tmp_path, binding), pages


def test_v3_native_selection_reaches_existing_financing_closure(native_case):
    (a, financial), window, read, _ = native_case
    old = service._operating_events(a, [window], NOW, read)
    new = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert old[0]["facts"] == []
    assert closure(a, financial, old)["status"] == "PASS"
    result = closure(a, financial, new)
    assert result["status"] == "BLOCKED"
    assert result["reason_codes"] == ["ISSUER_REDEMPTION_AFTER_RECOMPUTED_PERIOD_REQUIRES_CASH_RECONCILIATION"]
    assert len(result["subsequent_financing_redemption"][0]["redemptions"]) == 2
    assert [r["paid_date"] for r in result["subsequent_financing_redemption"][0]["redemptions"]] == ["2026-06-25", "2026-06-26"]
    assert new == service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert not new[0]["materiality_approved"] and not new[0]["model_inputs_changed"]
    assert new[0]["action"] == "no_order"


@pytest.mark.parametrize("damage", ["hash", "publication", "issuer", "payment"])
def test_v3_native_selection_keeps_source_and_payment_rejections(native_case, damage):
    (a, financial), window, read, pages = native_case
    if damage == "hash":
        window["announcements"][0]["evidence_refs"][0]["sha256"] = "0" * 64
    elif damage == "publication":
        window["announcements"][0]["published_at"] = "2026-06-29T00:00:00+08:00"
    elif damage == "issuer":
        a["symbol"] = "600887"
    else:
        pages[0] = pages[0].replace("代理划付至债券持有人指定的银行账户", "计划未来支付")
    rows = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert not rows[0]["facts"] and rows[0]["unresolved"]
    assert rows[0]["status"] == "UNSUPPORTED_OR_UNRESOLVED"


def test_v3_preserves_custom_parser_contract(native_case):
    (a, _), window, read, _ = native_case
    def custom(pages, *, symbol):
        return dict(published_date="2026-06-30", event_type="TEST_ONLY_CUSTOM")
    assert service._operating_events(a, [window], NOW, read, parser=custom) == service._operating_events(
        a, [window], NOW, read, parser=custom, v3_financing_redemptions=True)


def test_v3_partial_sources_stay_out_of_financing_consumer(native_case):
    (a, financial), window, read, _ = native_case
    bad = deepcopy(window["announcements"][0]["evidence_refs"][0])
    bad["sha256"] = "0" * 64
    window["announcements"][0]["evidence_refs"].append(bad)
    rows = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert rows[0]["facts"] and rows[0]["unresolved"]
    assert rows[0]["status"] == "PARTIALLY_VERIFIED_SOURCE_TERMS"
    result = closure(a, financial, rows)
    assert result["status"] == "BLOCKED"
    assert result["reason_codes"] == ["OPERATING_EVENT_PARTIAL_SOURCE_VERIFICATION_REQUIRED"]
    assert not result["subsequent_financing_redemption"]
    assert result["partial_operating_event_sources"][0]["unresolved"] == rows[0]["unresolved"]


@pytest.fixture
def real_case():
    location = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not location:
        pytest.skip("Set F2_FINANCING_REAL_ROOT to retained official-original workspace")
    root = Path(location)
    folder = root / "runtime/f2-yili-complete-window-20261204T011240"
    observation = json.loads((folder / "observation.json").read_text(encoding="utf-8"))
    raw = (folder / "event-scan.json").read_bytes()
    assert sha256(raw).hexdigest() == observation["scan_binding"]["sha256"]
    scan = json.loads(raw)
    assert len(scan["announcements"]) == 124
    window = dict(acquired_at=observation["acquired_at"], announcements=[
        row for row in scan["announcements"] if row["announcement_id"] in IDS])
    assert len(window["announcements"]) == 6
    return root, window, lambda binding: _bound(root, binding)


def test_six_real_originals_cold_replay_reach_financing_consumer(real_case):
    from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
    from value_investment_agent.infrastructure.filings.operating_event_terms import parse_operating_event_terms

    _, window, read = real_case
    a, financial = analysis()
    old = service._operating_events(a, [window], NOW, read)
    new = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert sum(bool(row["facts"]) for row in old) == 2
    assert all(row["facts"] and not row["unresolved"] for row in new)
    assert len(closure(a, financial, old)["subsequent_financing_redemption"]) == 2
    result = closure(a, financial, new)
    assert len(result["subsequent_financing_redemption"]) == 6
    assert sum(len(row["redemptions"]) for row in result["subsequent_financing_redemption"]) == 16
    assert result["status"] == "BLOCKED"
    assert new == service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    for row in new:
        fact, = row["facts"]
        original = parse_operating_event_terms(extract_pages(read(fact["binding"])),
            symbol="600887", grouped_redemptions=True)
        assert fact["terms"] == original  # All exact amounts/dates survive the consumer unchanged.
    # Q3 cutoff excludes these earlier payments; no claim they were recomputed.
    q3, q3_financial = analysis(cutoff="2026-09-30")
    before = deepcopy((q3, new))
    q3_result = closure(q3, q3_financial, new)
    assert q3_result["status"] == "PASS"
    assert not q3_result.get("subsequent_financing_redemption")
    assert (q3, new) == before
    assert all(not row["materiality_approved"] and row["action"] == "no_order" for row in new)


def test_real_multiple_sources_partial_fact_not_complete_financing(real_case):
    _, window, read = real_case
    window = deepcopy(window)
    window["announcements"] = [next(row for row in window["announcements"] if row["announcement_id"] == IDS[0])]
    bad = deepcopy(window["announcements"][0]["evidence_refs"][0]); bad["sha256"] = "0" * 64
    window["announcements"][0]["evidence_refs"].append(bad)
    a, financial = analysis()
    old = service._operating_events(a, [window], NOW, read)
    new = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert old[0]["status"] == "SOURCE_TERMS_VERIFIED_REQUIRES_CANDIDATE_REVIEW"
    assert new[0]["facts"] == old[0]["facts"] and new[0]["unresolved"]
    assert new[0]["status"] == "PARTIALLY_VERIFIED_SOURCE_TERMS"
    assert len(closure(a, financial, old)["subsequent_financing_redemption"]) == 1
    result = closure(a, financial, new)
    assert result["status"] == "BLOCKED"
    assert result["reason_codes"] == ["OPERATING_EVENT_PARTIAL_SOURCE_VERIFICATION_REQUIRED"]
    assert not result["subsequent_financing_redemption"]
    assert result["partial_operating_event_sources"][0]["unresolved"] == new[0]["unresolved"]


def test_real_document_date_mismatch_not_relaxed(real_case):
    root, window, read = real_case
    scan = json.loads((root / "runtime/f2-yili-complete-window-20261204T011240/event-scan.json").read_text(encoding="utf-8"))
    window = dict(window, announcements=[row for row in scan["announcements"]
        if row["announcement_id"] in {"1224925375", "1224919681"}])
    a, _ = analysis()
    rows = service._operating_events(a, [window], NOW, read)
    assert len(rows) == 2
    assert all(not row["facts"] and row["unresolved"][0]["reason"] == "OPERATING_EVENT_DOCUMENT_DATE_MISMATCH" for row in rows)
    bound = service._operating_events(a, [window], NOW, read, v3_financing_redemptions=True)
    assert all(row["facts"] and not row["unresolved"] for row in bound)
    for row in bound:
        terms = row["facts"][0]["terms"]
        assert terms["document_signed_date"] < terms["published_date"]
        assert terms["contract_version"] == "operating-event-dates-v2"
        assert not row["materiality_approved"] and row["action"] == "no_order"
    # The original URL identity cannot be moved to a fabricated later date.
    bad = deepcopy(window)
    for row in bad["announcements"]:
        row["published_at"] = "2026-01-10T00:00:00+08:00"
    rejected = service._operating_events(a, [bad], NOW, read, v3_financing_redemptions=True)
    assert all(not row["facts"] and row["unresolved"] for row in rejected)


@pytest.mark.parametrize("days,expected", [
    (["2026-09-29", "2026-09-30"], []),
    (["2026-09-30", "2026-10-01"], [1]),
    (["2026-10-01", "2026-10-02"], [0, 1]),
    ([None], [0]),
])
def test_closure_filters_each_payment_at_q3_boundary(days, expected):
    """TEST_ONLY financial consumer records, not invented native PDF support."""
    a, financial = analysis(cutoff="2026-09-30")
    redemptions = [dict(issue=f"TEST_ONLY-{i}", principal_cny="100000000",
        paid_cny="100100000.00", inferred_interest_cny="100000.00",
        **({"paid_date": day} if day else {})) for i, day in enumerate(days)]
    effective = max(day for day in days if day) if any(days) else "2026-10-01"
    events = [dict(announcement_id="TEST_ONLY", status="SOURCE_TERMS_VERIFIED_REQUIRES_CANDIDATE_REVIEW",
        facts=[dict(binding={"path": "TEST_ONLY/payment.pdf", "sha256": "f" * 64}, terms=dict(
            event_type="REPORTED_ISSUER_FINANCING_REDEMPTION", effective_date=effective,
            financing_redemptions=redemptions))])]
    before = deepcopy(events)
    result = closure(a, financial, events)
    assert events == before
    if not expected:
        assert result["status"] == "PASS"
        assert not result.get("subsequent_financing_redemption")
    else:
        assert result["status"] == "BLOCKED"
        group, = result["subsequent_financing_redemption"]
        assert group["redemptions"] == [redemptions[i] for i in expected]
        assert group["effective_date"] == max(redemptions[i].get("paid_date", effective) for i in expected)


@pytest.mark.parametrize("known_type", ["REPORTED_ISSUER_FINANCING_REDEMPTION", "REPORTED_QUARTERLY_FINANCIAL_UPDATE", "TEST_ONLY_OTHER"])
def test_partial_unknown_source_cannot_imply_no_financial_effect(known_type):
    a, financial = analysis(cutoff="2026-09-30")
    event = dict(announcement_id="TEST_ONLY_PARTIAL", status="PARTIALLY_VERIFIED_SOURCE_TERMS",
        facts=[dict(binding={"path": "TEST_ONLY/read.pdf", "sha256": "a" * 64},
                    terms={"event_type": known_type})],
        unresolved=[dict(binding={"path": "TEST_ONLY/unread.pdf", "sha256": "b" * 64},
                         reason="SOURCE_HASH_MISMATCH")])
    result = closure(a, financial, [event])
    assert result["status"] == "BLOCKED"
    assert result["reason_codes"] == ["OPERATING_EVENT_PARTIAL_SOURCE_VERIFICATION_REQUIRED"]
    item, = result["partial_operating_event_sources"]
    assert item["announcement_id"] == event["announcement_id"]
    assert item["verified_source_bindings"] == [event["facts"][0]["binding"]]
    assert item["unresolved"] == event["unresolved"]


@pytest.mark.parametrize("kind", ["purchase", "unlock", "planned", "partial", "multi", "wrong_hash", "wrong_title", "row_title", "row_date", "cash_overlap"])
def test_v3_capital_classification_requires_exact_single_native_original(monkeypatch, kind):
    """TEST_ONLY adapter boundary; existing parsers have separate native tests."""
    source = dict(path="runtime/notice.pdf", sha256="a" * 64,
                  source_url="https://static.cninfo.com.cn/finalpage/2026-10-01/123.PDF")
    event = dict(announcement_id="123", title="TEST_ONLY notice",
                 published_at="2026-10-01T00:00:00+08:00",
                 source_url=source["source_url"], evidence_refs=[source])
    if kind == "multi":
        event["evidence_refs"] = [source, dict(source, path="runtime/other.pdf")]
    terms = (dict(event_type="REPORTED_SHARE_UNLOCK_NOTICE") if kind == "unlock" else
             dict(event_type="PLAN_SECONDARY_MARKET_SHARE_PURCHASE_COMPLETED",
                  terms=dict(issued_share_effect="NO_ISSUANCE_OR_CANCELLATION_IN_THIS_PURCHASE_EVENT")))
    row = dict(announcement_id="123", title=event["title"], published_at=event["published_at"],
               source_url=event["source_url"], status=("PARTIALLY_VERIFIED_SOURCE_TERMS" if kind == "partial" else
               "SOURCE_TERMS_VERIFIED_REQUIRES_CANDIDATE_REVIEW"),
               facts=[dict(binding={"path": source["path"], "sha256": source["sha256"]},
                           source_url=source["source_url"], terms=terms)],
               unresolved=[dict(reason="TEST_ONLY unresolved")] if kind == "partial" else [])
    classification = ("ISSUER_CONFIRMED_RESTRICTED_SHARE_UNLOCK" if kind == "unlock" else
                      "PLANNED_CANCELLATION_NO_EFFECTIVE_DATE" if kind == "planned" else
                      "EXISTING_SHARE_TRANSACTION_NO_ISSUED_SHARE_CHANGE")
    capital = dict(announcement_id="123", title=event["title"], published_at=event["published_at"],
                   source_binding={"path": source["path"], "sha256": source["sha256"]},
                   classification=classification)
    if kind == "unlock":
        capital.update(net_share_change="0", issued_share_effect="NO_ISSUED_SHARE_CHANGE_IN_THIS_EVENT",
                       issuer_reported_listing_confirmation=dict(listing_date="2026-10-01"))
    if kind == "wrong_hash":
        capital["source_binding"]["sha256"] = "b" * 64
    if kind == "wrong_title":
        capital["title"] = "TEST_ONLY different notice"
    if kind == "row_title":
        row["title"] = "TEST_ONLY different notice"
    if kind == "row_date":
        row["published_at"] = "2026-09-30T00:00:00+08:00"
    monkeypatch.setattr(service, "_operating_events", lambda *args, **kwargs: [row])
    monkeypatch.setattr(service, "_basis_followup", lambda *args, **kwargs:
                        dict(capital_event_classifications=[capital]))
    result = service._v3_native_capital_event_classes(
        dict(symbol="600887"), [dict(announcements=[event])], NOW, lambda ref: None, {},
        datetime(2026, 10, 2, tzinfo=timezone.utc).date(), {"123"} if kind == "cash_overlap" else set())
    assert bool(result["classified"]) is (kind in {"purchase", "unlock"})
    assert bool(result["unresolved"]) is (kind not in {"purchase", "unlock"})


def test_v3_financing_originals_never_classified_as_capital(real_case):
    _, window, read = real_case
    a, _ = analysis()
    a["valuation_date"] = "2025-12-31"
    window.update(scan_from="2025-12-31", scan_to="2026-12-04",
                  announcement_count=len(window["announcements"]), coverage_status="COMPLETE",
                  source_integrity_verified=True,
                  observation_binding={"path": "TEST_ONLY/window.json", "sha256": "f" * 64})
    result = service._v3_native_capital_event_classes(
        a, [window], NOW, read, {}, datetime(2026, 12, 4, tzinfo=timezone.utc).date(), set())
    assert result["classified"] == []
    assert {row["announcement_id"] for row in result["unresolved"]} == set(IDS)


def test_real_complete_window_capital_classes_only_confirmed_purchase(real_case):
    root, _, read = real_case
    observation_path = "runtime/f2-yili-complete-window-20261204T011240/observation.json"
    observation = {"path": observation_path,
                   "sha256": sha256((root / observation_path).read_bytes()).hexdigest()}
    a, _ = analysis()
    a.update(valuation_date="2025-12-31", event_pdf_byte_limit=128 * 1024 * 1024)
    windows, _ = service._event_windows(root, a, [observation], NOW, read)
    assert windows[0]["coverage_status"] == "COMPLETE"
    assert len(windows[0]["announcements"]) == 124
    result = service._v3_native_capital_event_classes(
        a, windows, NOW, read, {}, datetime(2026, 12, 3, tzinfo=timezone.utc).date(), set())
    assert [(row["announcement_id"], row["classification"]) for row in result["classified"]] == [
        ("1225670362", "EXISTING_SHARE_TRANSACTION_NO_ISSUED_SHARE_CHANGE"),
        ("1225578520", "EXISTING_SHARE_TRANSACTION_NO_ISSUED_SHARE_CHANGE")]
    assert len(result["unresolved"]) == 122
    assert set(IDS).issubset({row["announcement_id"] for row in result["unresolved"]})


@pytest.mark.parametrize("kind", ["matching", "conflict", "monetary", "later"])
def test_continuity_points_never_fill_gaps_and_conflicts_invalidate_interval(monkeypatch, kind):
    from datetime import date
    a, _ = analysis()
    ref = dict(path="TEST_ONLY/opening.pdf", sha256="a"*64)
    a.update(consumed_operating_inputs=dict(ordinary_shares="100"),
        source_bindings=[ref], source_catalog=[dict(id="cninfo:123",kind="official_issuer_filing",
        issuer_identity=dict(security_code="600887"),location="https://static.cninfo.com.cn/finalpage/2026-03-01/123.PDF",
        local_path=ref["path"],sha256=ref["sha256"])],
        official_fact_anchors=[dict(field="ordinary_shares",period_end="2025-12-31",unit="shares",source_value="100",source_id="cninfo:123")])
    base = dict(status="NATIVE_CAPITAL_CHECKPOINT_VERIFIED",binding=ref,
        source_url="https://static.cninfo.com.cn/finalpage/2026-08-01/124.PDF",
        published_date="2026-08-01",source_available_at="2026-08-01T00:00:00+00:00")
    h1 = dict(base,terms=dict(kind="H1_REPORT_UNCHANGED",unchanged_report_period=True,
        inherited_opening_class_scope=True,period_start="2026-01-01",period_end="2026-06-30",
        symbol="600887",share_scope="TOTAL_ISSUED_SHARES",ordinary_shares="100",term_pages={"unchanged":[42]}))
    point = dict(base, terms=dict(kind="INTERIM_PROPOSAL_DATED_SHARES",period_end="2026-05-01",
        share_scope="TOTAL_ISSUED_SHARES",issued_shares="101" if kind=="conflict" else "100"))
    if kind == "monetary": point['terms'].update(share_scope="PAID_IN_CAPITAL_AMOUNT_NOT_SHARE_COUNT",issued_shares=None,share_capital_cny="999")
    if kind == "later": point['terms'].update(period_end="2026-10-22",issued_shares="101")
    monkeypatch.setattr(service, '_native_basis_fields', lambda *a,**k: dict(reports=[h1,point],unresolved_sources=[]))
    result = service._cash_only_native_continuity(a,date(2025,12,31),date(2026,12,3),NOW,{},lambda ref: None,{})
    assert result['status'] == ('CONFLICT' if kind=='conflict' else 'UNVERIFIED')
    assert result['uncovered_intervals'][0]['after'] == ('2025-12-31' if kind=='conflict' else '2026-06-30')
    assert result['uncovered_intervals'][0]['through']=='2026-12-03'
    assert not result['current_price_basis_compatible'] and not result['historical_availability_proven']
    assert all(not point['interval_proof'] for point in result['dated_checkpoints'])


def test_event_inventory_keeps_code_conflict_and_review_separate():
    a,_=analysis(); rows=[]
    for i,reason in enumerate(['OPERATING_EVENT_BOUNDED_COMPLETE_PAGES_REQUIRED','OPERATING_EVENT_DOCUMENT_DATE_MISMATCH','PARENT_GUARANTEE_TERM_MISSING_OR_AMBIGUOUS']):
        rows.append(dict(announcement_id=str(i),title='TEST_ONLY',published_at='2026-01-01T00:00:00+08:00',source_url='https://example.invalid',
          candidate_binding=a['review_binding']['candidate_binding'],input_descriptor_sha256=a['input_descriptor_sha256'],status='UNSUPPORTED_OR_UNRESOLVED',facts=[],unresolved=[dict(reason=reason)]))
    r=service._event_consumption_inventory(a,rows)
    assert r['code_gap_announcements']==r['evidence_conflict_announcements']==r['source_or_layout_review_announcements']==1
    assert r['parsed_announcements']==0 and not r['current_comparison_granted']
    rows[0]['candidate_binding']={'path':'other','sha256':'f'*64}
    with pytest.raises(ValueError,match='EXACT_CANDIDATE'):
        service._event_consumption_inventory(a,rows)
