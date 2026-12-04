"""Direct bounded proposal tests; real original replay is explicitly opted in."""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path

import pytest

from value_investment_agent.infrastructure.filings.annual_distribution_proposal_v1 import (
    parse_annual_distribution_proposal,
)


def synthetic_pages():
    issuer = "甲乙公关股份有限公司"
    return [
        "1\n证券代码：123456 证券简称：公关 公告编号：临2026-020\n"
        f"{issuer}关于2025年度利润分配预案的公告\n"
        "A股每股派发现金红利人民币0.90元（含税）。"
        "具体日期将在权益分派实施公告中明确。"
        "公司拟向全体股东每股派发现金红利0.90元（含税），截至2026年3月31日，"
        "公司总股本100股，以此计算拟派发现金红利金额为90.00元，"
        "加之公司2025年中期利润分配已派发现金红利10.00元，"
        "本年度派发现金红利总额为100.00元。",
        "2\n本年度以现金为对价，采用集中竞价方式已实施的股份回购金额2.00元，"
        "现金分红和回购金额合计102.00元。"
        "回购注销总额（元）3.004.005.00归属于上市公司股东的净利润",
        "3\n本次利润分配预案尚需提交股东会审议。特此公告"
        f"{issuer}董事会二〇二六年四月三十日",
    ]


def parse(pages=None, *, symbol="123456", published="2026-04-30"):
    return parse_annual_distribution_proposal(
        synthetic_pages() if pages is None else pages,
        symbol=symbol, published_date=published,
    )


def test_synthetic_proposal_is_precise_partial_and_not_implementation():
    result = parse()
    assert result["published_date"] == "2026-04-30"
    assert result["event_type"] == "REPORTED_ANNUAL_DIVIDEND_PROPOSAL"
    assert result["all_originals_parsed"] is False
    assert result["terms"]["proposed_current_cash_cny"] == "90.00"
    assert result["terms"]["issuer_reported_annual_cash_total_cny"] == "100.00"
    assert result["terms"]["issuer_reported_cash_buyback_cny"] == "2.00"
    assert result["terms"]["issuer_reported_cancellation_table_current_year_cny"] is None
    assert len(result["unparsed_original_pages"]) == 3
    assert "回购注销总额" in result["unparsed_original_pages"][1]["text"]
    assert not result["terms"]["implementation_verified"]
    assert not result["terms"]["actual_payment_verified"]
    assert result["action"] == "no_order"
    assert {row["physical_page"] for row in result["evidence_excerpts"]} == {1, 2, 3}


@pytest.mark.parametrize("damage", ["symbol", "date", "page", "cash", "sum", "buyback", "pending", "duplicate"])
def test_synthetic_tampering_fails_closed(damage):
    pages = deepcopy(synthetic_pages())
    kwargs = {}
    if damage == "symbol":
        kwargs["symbol"] = "123457"
    elif damage == "date":
        kwargs["published"] = "2026-05-01"
    elif damage == "page":
        pages[1] = pages[1].replace("2\n", "4\n", 1)
    elif damage == "cash":
        pages[0] = pages[0].replace("金额为90.00", "金额为89.00")
    elif damage == "sum":
        pages[0] = pages[0].replace("总额为100.00", "总额为99.00")
    elif damage == "buyback":
        pages[1] = pages[1].replace("合计102.00", "合计101.00")
    elif damage == "pending":
        pages[2] = pages[2].replace("尚需提交股东会审议", "已经实施")
    elif damage == "duplicate":
        pages[0] += "A股每股派发现金红利人民币0.90元（含税）。"
    with pytest.raises(ValueError):
        parse(pages, **kwargs)


def test_real_original_bound_sha_and_three_page_replay():
    root = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root:
        pytest.skip("F2_FINANCING_REAL_ROOT required for official-original replay")
    import pymupdf

    path = Path(root) / ("runtime/direct-cash-600887-recovery-20261117T172437931869Z-"
                         "073bd450-full-window/600887-1225259343.pdf")
    data = path.read_bytes()
    assert sha256(data).hexdigest() == "475c0185b5927d00b628fab09bb4e0055a68ea70aa61caeb1d5955e910394b94"
    document = pymupdf.open(stream=data, filetype="pdf")
    assert len(document) == 3
    result = parse_annual_distribution_proposal(
        [page.get_text() for page in document], symbol="600887", published_date="2026-04-30")
    terms = result["terms"]
    assert result["all_originals_parsed"] is False
    assert result["unparsed_sections"]
    assert [row["physical_page"] for row in result["unparsed_original_pages"]] == [1, 2, 3]
    assert "回购注销总额" in result["unparsed_original_pages"][1]["text"]
    assert terms["share_basis_date"] == "2026-03-31"
    assert terms["proposed_share_basis_total_issued"] == "6325360667"
    assert terms["proposed_cash_per_share_cny"] == "0.90"
    assert terms["proposed_current_cash_cny"] == "5692824600.30"
    assert terms["issuer_reported_prior_interim_paid_cny"] == "3036173120.16"
    assert terms["issuer_reported_annual_cash_total_cny"] == "8728997720.46"
    assert terms["issuer_reported_cancellation_table_current_year_cny"] is None
    assert {row["physical_page"] for row in result["evidence_excerpts"]} == {1, 2, 3}
