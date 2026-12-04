"""TEST_ONLY common vote layout; retained originals replay only by opt-in."""

import hashlib
import json
import os
from pathlib import Path

import pytest

from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
from value_investment_agent.infrastructure.filings.shareholder_resolution_terms_v1 import (
    parse_shareholder_resolution_terms as parse,
)

ISSUER = "测试实业股份有限公司"
IDS = ("1225568026", "1225681447")
COLUMNS = "表决情况:股东类型同意反对弃权票数比例(%)票数比例(%)票数比例(%)A股"


def fixture_pages(kind):
    row = COLUMNS + "1,000100.000000.000000.0000"
    title = ("2026年第一次临时股东会决议公告" if kind == "repurchase"
             else "2026年第二次临时股东会决议公告")
    vote = ("1.00《关于以集中竞价交易方式回购公司股份方案的议案》"
            + "1.01议案名称:回购股份的目的审议结果:通过" + row
            + "1.02议案名称:回购股份的方式审议结果:通过" + row
            if kind == "repurchase" else
            "1、议案名称:《公司2026年中期利润分配预案》审议结果:通过" + row)
    explanation = ("议案1为特别决议事项,已获得出席会议股东或股东代表所持有效表决权"
                   "股份总数的2/3以上通过。" if kind == "repurchase" else "无")
    return ["1\n证券代码:123456证券简称:测试公告编号:临2026-066" + ISSUER + title
            + "本公司及董事会全体成员保证公告内容不存在虚假记载、误导性陈述或者"
            "重大遗漏,并对其内容的真实性、准确性和完整性承担法律责任。"
            "重要内容提示:本次会议是否有否决议案:无"
            "一、会议召开和出席情况(一)股东会召开的时间:2026年9月16日"
            "(三)出席会议的股东所持有表决权的股份总数(股)1,0003、"
            "其他会议情况。二、议案审议情况(一)非累积投票议案" + vote
            + "(二)涉及重大事项,5%以下股东的表决情况表格未逐句分类。"
            "(三)关于议案表决的有关情况说明" + explanation
            + "三、律师见证情况法律意见未逐句分类。特此公告" + ISSUER
            + "董事会2026年9月17日"]


@pytest.mark.parametrize("kind,expected", [
    ("repurchase", "REPURCHASE_PLAN_APPROVED"),
    ("interim", "INTERIM_DISTRIBUTION_PROPOSAL_APPROVED"),
])
def test_default_test_only_vote_contract_is_partial(kind, expected):
    result = parse(fixture_pages(kind), symbol="123456")
    assert result["resolution_kind"] == expected
    assert result["all_originals_parsed"] is False
    assert result["unparsed_sections"]
    assert result["represented_votes"] == 1000
    assert result["implementation_verified"] is False
    assert result["payment_verified"] is False
    assert result["capital_change_verified"] is False
    assert result["action"] == "no_order"


@pytest.mark.parametrize("change", [
    lambda p: p[0].replace("1,000100.0000", "999100.0000", 1),
    lambda p: p[0].replace("审议结果:通过", "审议结果:未通过", 1),
    lambda p: p[0].replace("1.02议案名称", "另有新增付款安排。1.02议案名称", 1),
])
def test_vote_conflict_or_extra_vote_text_rejected(change):
    with pytest.raises(ValueError):
        parse([change(fixture_pages("repurchase"))], symbol="123456")


def test_incorrect_disclosed_ratio_is_unresolved_not_accepted_as_fact():
    pages = fixture_pages("repurchase")
    pages[0] = pages[0].replace("1,000100.0000", "1,00090.0000", 1)
    result = parse(pages, symbol="123456")
    assert result["ratio_verified"] is False
    row = result["unresolved_sections"][0]
    assert row["agenda_index"] == "1.01" and row["column"] == "yes"
    assert row["reported_percent"] == "90.0000"
    assert row["computed_percent"] == "100"
    assert result["agenda_items"][0]["reported_percentages"][0] == "90.0000"
    assert result["agenda_items"][0]["computed_percentages"][0] == "100"
    assert row["physical_pages"] == [1]


def test_interim_agenda_year_must_match_meeting_year():
    pages = fixture_pages("interim")
    pages[0] = pages[0].replace("《公司2026年中期利润分配预案》", "《公司2025年中期利润分配预案》")
    with pytest.raises(ValueError, match="SHAREHOLDER_RESOLUTION_AGENDA_YEAR_MISMATCH"):
        parse(pages, symbol="123456")


def test_unknown_legal_clause_remains_located_partial():
    pages = fixture_pages("interim")
    pages[0] = pages[0].replace("法律意见未逐句分类", "另有附加实质义务。法律意见未逐句分类")
    result = parse(pages, symbol="123456")
    row = next(x for x in result["unparsed_sections"] if x["section"] == "minority_vote_and_legal_opinion")
    assert "另有附加实质义务" in row["text"]
    assert row["physical_pages"] == [1]
    assert result["all_originals_parsed"] is False


@pytest.mark.parametrize("announcement_id", IDS)
def test_optin_archived_pdf_replay(announcement_id):
    root_name = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_name:
        pytest.skip("Set F2_FINANCING_REAL_ROOT for retained originals")
    root = Path(root_name)
    observation = json.loads((root / "runtime/f2-yili-complete-window-20261204T011240/observation.json")
                             .read_text(encoding="utf-8"))
    ref = next(x for x in observation["source_bindings"] if x["id"] == "cninfo:" + announcement_id)
    path = root / ref["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == ref["sha256"]
    result = parse(extract_pages(path), symbol=observation["symbol"])
    assert result["all_originals_parsed"] is False
    assert result["published_date"] == ref["source_url"].split("/finalpage/")[1][:10]
    assert len(result["agenda_items"]) == (8 if announcement_id == "1225568026" else 1)
    assert result["ratio_verified"] is False
    assert result["unresolved_sections"]
    assert all(row["physical_pages"] for row in result["unresolved_sections"])
