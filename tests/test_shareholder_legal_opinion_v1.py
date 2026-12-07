"""Procedure-text classification is partial and cannot grant an economic gate."""
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
import os
from pathlib import Path
import socket

import pytest
from pypdf import PdfWriter
from pypdf.generic import DictionaryObject, NameObject, NumberObject, DecodedStreamObject

from value_investment_agent.infrastructure.filings.shareholder_legal_opinion_v1 import (
    CONCLUSION, LIMIT, EVENT, parse_shareholder_legal_opinion as parse,
)
from value_investment_agent.application.research import pending_candidate_alignment as service
from value_investment_agent.application.research.value_research_analysis import _bound
from test_pending_candidate_financing_v3 import analysis

ISSUER = "测试工业股份有限公司"
MEETING = "2026年第二次临时股东会"
FIRM = "测试律师事务所"
DAY = "2026-11-21"
NOW = datetime(2026, 12, 7, 8, tzinfo=timezone.utc)


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs):
        raise AssertionError("Network forbidden in retained-original replay")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)


@pytest.fixture
def case(tmp_path):
    # TEST_ONLY document container; not asserted to be a real legal signature.
    path = tmp_path / "legal.pdf"
    writer = PdfWriter()
    for _ in range(6):
        writer.add_blank_page(width=100, height=100)
    image = DecodedStreamObject()
    image.set_data(b"\xff\x00\x00")
    image.update({NameObject("/Type"): NameObject("/XObject"),
                  NameObject("/Subtype"): NameObject("/Image"),
                  NameObject("/Width"): NumberObject(1), NameObject("/Height"): NumberObject(1),
                  NameObject("/ColorSpace"): NameObject("/DeviceRGB"),
                  NameObject("/BitsPerComponent"): NumberObject(8)})
    writer.pages[5][NameObject("/Resources")] = DictionaryObject({NameObject("/XObject"):
        DictionaryObject({NameObject("/Im0"): writer._add_object(image)})})
    with path.open("wb") as stream:
        writer.write(stream)
    heading = FIRM + "关于" + ISSUER + MEETING + "的法律意见书"
    pages = [heading, "1\n" + heading + "致：" + ISSUER + LIMIT,
             "2\n一、本次股东会的召集、召开程序本次股东会的现场会议于2026年11月20日",
             "3\n二、本次股东会出席会议人员的资格、召集人资格三、本次股东会的表决程序、表决结果",
             "4\n四、结论意见" + CONCLUSION + "本法律意见书正本一式贰份,经本所盖章并由经办律师签字后生效。", ""]
    anchor = dict(binding=dict(path="TEST_ONLY/resolution.pdf", sha256="a" * 64),
        title=ISSUER + MEETING + "决议公告", terms=dict(
            event_type="SHAREHOLDER_MEETING_RESOLUTION", symbol="600887", issuer_name=ISSUER,
            action="no_order", meeting_date="2026-11-20", published_date=DAY))
    return path, pages, anchor


def run(case, **kwargs):
    path, pages, anchor = case
    return parse(pages, original_path=path, symbol="600887", meeting_anchor=anchor,
                 published_date=kwargs.get("published_date", DAY))


def test_partial_classification_preserves_original_and_authority(case):
    before = deepcopy(case[1:])
    result = run(case)
    assert result["event_type"] == EVENT
    assert result["meeting_date"] == "2026-11-20"
    assert result["complete_original_retained"] and not result["all_originals_parsed"]
    assert result["physical_pages"] == [1, 2, 3, 4, 5, 6]
    assert result["affected_model_fields"] == [] and result["action"] == "no_order"
    for key in ["signature_authenticity_verified", "legal_effectiveness_verified",
                "economic_materiality_approved", "capital_change_verified",
                "distribution_approval_granted", "implementation_verified", "payment_verified"]:
        assert result[key] is False
    assert result["effective_date"] is None and result["document_signed_date"] is None
    assert case[1:] == before
    assert all(e["text"] == case[1][e["physical_page"] - 1] for e in result["evidence_excerpts"])


@pytest.mark.parametrize("damage", ["company", "symbol", "meeting", "date", "anchor_hash", "anchor_action",
    "cover_missing", "body_missing", "signature_missing", "reversed", "duplicated", "sequence",
    "scope", "conclusion", "extra_conclusion", "body_identity", "section", "text_signature", "publication"])
def test_identity_completeness_and_scope_fail_closed(case, damage):
    path, pages, anchor = case
    if damage == "company": anchor["terms"]["issuer_name"] = "别家公司股份有限公司"
    elif damage == "symbol": anchor["terms"]["symbol"] = "000568"
    elif damage == "meeting": anchor["title"] = anchor["title"].replace("第二次", "第三次")
    elif damage == "date": anchor["terms"]["meeting_date"] = "2026-11-19"
    elif damage == "anchor_hash": anchor["binding"]["sha256"] = "bad"
    elif damage == "anchor_action": anchor["terms"]["action"] = "approved"
    elif damage == "cover_missing": pages.pop(0)
    elif damage == "body_missing": pages.pop(2)
    elif damage == "signature_missing": pages.pop()
    elif damage == "reversed": pages.reverse()
    elif damage == "duplicated": pages.append(pages[1])
    elif damage == "sequence": pages[2] = pages[2].replace("2\n", "3\n")
    elif damage == "scope": pages[1] = pages[1].replace(LIMIT, "本所批准投资价值。")
    elif damage == "conclusion": pages[4] = pages[4].replace("合法有效", "不合法", 1)
    elif damage == "extra_conclusion": pages[4] += CONCLUSION
    elif damage == "body_identity": pages[1] = pages[1].replace(ISSUER, "其他股份有限公司")
    elif damage == "section": pages[3] = pages[3].replace("三、本次", "五、本次")
    elif damage == "text_signature": pages[5] = "附加内容不得忽略"
    elif damage == "publication": anchor["terms"]["published_date"] = "2026-11-22"
    with pytest.raises(ValueError, match="SHAREHOLDER_LEGAL_OPINION_"):
        run(case)


def test_physical_pdf_page_count_and_image_required(case):
    writer = PdfWriter()
    for _ in range(6): writer.add_blank_page(width=100, height=100)
    with case[0].open("wb") as stream: writer.write(stream)
    with pytest.raises(ValueError, match="RETAINED_SIGNATURE_IMAGE_REQUIRED"):
        run(case)


def test_partial_opinion_reaches_candidate_consumer_without_approval(case):
    from value_investment_agent.application.research.candidate_event_impact_v2 import build_candidate_event_impact_v2
    a, _ = analysis()
    a["source_native_cash_review"] = dict(candidate_binding=a["review_binding"]["candidate_binding"],
        model_context=dict(input_descriptor_sha256=a["input_descriptor_sha256"]))
    event = dict(status="PARTIALLY_VERIFIED_SOURCE_TERMS", announcement_id="TEST_ONLY", title="TEST_ONLY",
        published_at=DAY, candidate_binding=a["review_binding"]["candidate_binding"],
        input_descriptor_sha256=a["input_descriptor_sha256"],
        unresolved=[dict(reason="SHAREHOLDER_LEGAL_OPINION_SIGNATURE_AND_CLAUSES_REVIEW_REQUIRED")],
        facts=[dict(binding=dict(path="TEST_ONLY.pdf", sha256="b" * 64), source_url="TEST_ONLY",
                    source_available_at=DAY, terms=run(case))])
    result = build_candidate_event_impact_v2(a, [event])
    item, = result["items"]
    assert item["source_coverage"] == "PARTIAL"
    assert "扫描签署页及未消费条款" in item["unresolved_inputs"]
    assert item["consumed_model_values"] == [] and item["quantified_profit_effect"] is None
    assert not result["materiality_approved"] and not result["model_validity_granted"]
    event["candidate_binding"] = {}
    assert build_candidate_event_impact_v2(a, [event])["items"] == []


def real_window():
    location = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not location:
        pytest.skip("Explicit archived-original root required")
    root = Path(location)
    folder = root / "runtime/f2-yili-complete-window-20261204T011240"
    obs = json.loads((folder / "observation.json").read_bytes())
    raw = _bound(root, obs["scan_binding"]).read_bytes()
    events = [e for e in json.loads(raw)["announcements"] if e["announcement_id"] in {"1225681521", "1225681447"}]
    assert len(events) == 2
    return root, dict(acquired_at=obs["acquired_at"], announcements=events)


@pytest.mark.parametrize("damage", [None, "legacy", "missing_anchor", "anchor_hash", "legal_hash", "wrong_company", "wrong_date", "wrong_title", "anchor_meeting"])
def test_real_original_dispatch_and_bound_negative_cases(damage, monkeypatch):
    root, window = real_window()
    a, _ = analysis()
    if damage == "missing_anchor": window["announcements"] = window["announcements"][:1]
    if damage == "anchor_hash": window["announcements"][1]["evidence_refs"][0]["sha256"] = "0" * 64
    if damage == "legal_hash": window["announcements"][0]["evidence_refs"][0]["sha256"] = "0" * 64
    if damage == "wrong_company": a["symbol"] = "000568"
    if damage == "wrong_date": window["announcements"][0]["published_at"] = "2026-11-20T00:00:00+08:00"
    if damage == "wrong_title": window["announcements"][0]["title"] = window["announcements"][0]["title"].replace("第二次", "第三次")
    if damage == "anchor_meeting":
        from value_investment_agent.infrastructure.filings import pdf_text
        extract = pdf_text.extract_pages
        def wrong_meeting(path):
            pages = extract(path)
            if "1225681447" in str(path):
                return [p.replace("第二次", "第三次") for p in pages]
            return pages
        monkeypatch.setattr(pdf_text, "extract_pages", wrong_meeting)
    before = deepcopy(window)
    rows = service._operating_events(a, [window], NOW, lambda b: _bound(root, b),
                                    v3_financing_redemptions=damage != "legacy")
    row = next(r for r in rows if r["announcement_id"] == "1225681521")
    assert window == before
    assert not row["materiality_approved"] and not row["model_inputs_changed"]
    if damage:
        assert not row["facts"] and row["unresolved"]
    else:
        assert row["status"] == "PARTIALLY_VERIFIED_SOURCE_TERMS", row["unresolved"]
        terms = row["facts"][0]["terms"]
        assert terms["issuer_name"] == "内蒙古伊利实业集团股份有限公司"
        assert terms["meeting_date"] == "2026-11-20" and terms["published_date"] == DAY
        assert terms["physical_pages"] == [1, 2, 3, 4, 5, 6]
        assert terms["meeting_source_binding"]["sha256"] == window["announcements"][1]["evidence_refs"][0]["sha256"]
        assert row["unresolved"][0]["reason"] == "SHAREHOLDER_LEGAL_OPINION_SIGNATURE_AND_CLAUSES_REVIEW_REQUIRED"
        inventory = service._event_consumption_inventory(a, [row])
        assert inventory["partially_parsed_announcements"] == 1
        assert inventory["parsed_announcements"] == 0 and inventory["code_gap_announcements"] == 0
        assert not inventory["current_comparison_granted"]
