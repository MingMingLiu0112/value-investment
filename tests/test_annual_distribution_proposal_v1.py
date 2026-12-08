"""Direct bounded proposal tests; real original replay is explicitly opted in."""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path

import pytest

from value_investment_agent.infrastructure.filings.annual_distribution_proposal_v1 import (
    _risk_table,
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
    assert result["terms"]["risk_warning_table"]["status"] == "UNVERIFIED_TABLE_LAYOUT_OR_ARITHMETIC"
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
    assert terms["issuer_reported_cancellation_table_current_year_cny"] == "1006823221.86"
    table = terms["risk_warning_table"]
    assert table["status"] == "VERIFIED_TABLE_CELLS_AND_ARITHMETIC"
    assert [row["fiscal_year"] for row in table["years"]] == [2025, 2024, 2023]
    assert table["years"][1]["cancellation_amount_cny"] == "0"
    assert table["three_year_cash_total_cny"] == "24085256180.20"
    assert table["three_year_cancellation_total_cny"] == "2006826176.66"
    assert table["three_year_cash_and_cancellation_total_cny"] == "26092082356.86"
    assert table["reported_cash_distribution_ratio_percent"] == "257.09"
    assert table["reported_other_risk_warning"] is False
    assert "OTHER_RISK_WARNING_TABLE_AND_THREE_YEAR_RATIOS" not in result["unparsed_sections"]
    assert {row["physical_page"] for row in result["evidence_excerpts"]} == {1, 2, 3}


def test_real_table_modified_prior_column_stays_generic_and_bad_sum_stays_partial():
    root = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root:
        pytest.skip("F2_FINANCING_REAL_ROOT required for official-original replay")
    import pymupdf

    path = Path(root) / ("runtime/direct-cash-600887-recovery-20261117T172437931869Z-"
                         "073bd450-full-window/600887-1225259343.pdf")
    pages = [page.get_text() for page in pymupdf.open(path)]
    changed = deepcopy(pages)
    changed[1] = changed[1].replace("1,006,823,221.86\n0\n1,000,002,954.80",
                                    "1,006,823,221.86\n100.00\n1,000,002,954.80")
    changed[1] = changed[1].replace("2,006,826,176.66", "2,006,826,276.66")
    changed[1] = changed[1].replace("26,092,082,356.86", "26,092,082,456.86")
    result = parse_annual_distribution_proposal(changed, symbol="600887", published_date="2026-04-30")
    assert result["terms"]["risk_warning_table"]["status"] == "VERIFIED_TABLE_CELLS_AND_ARITHMETIC"
    assert result["terms"]["risk_warning_table"]["years"][1]["cancellation_amount_cny"] == "100.00"
    damaged = deepcopy(pages)
    damaged[1] = damaged[1].replace("2,006,826,176.66", "2,006,826,176.67")
    result = parse_annual_distribution_proposal(damaged, symbol="600887", published_date="2026-04-30")
    assert result["terms"]["risk_warning_table"]["status"] == "UNVERIFIED_TABLE_LAYOUT_OR_ARITHMETIC"
    assert result["terms"]["issuer_reported_cancellation_table_current_year_cny"] is None
    assert "OTHER_RISK_WARNING_TABLE_AND_THREE_YEAR_RATIOS" in result["unparsed_sections"]
    damaged = deepcopy(pages)
    damaged[1] = damaged[1].replace("5,000万元\n否", "5,000万元\n是")
    result = parse_annual_distribution_proposal(damaged, symbol="600887", published_date="2026-04-30")
    assert result["terms"]["risk_warning_table"]["status"] == "UNVERIFIED_TABLE_LAYOUT_OR_ARITHMETIC"
    damaged = deepcopy(pages)
    damaged[1] = damaged[1].replace("本年度末母公司报表未分配利", "其他公司报表未分配利")
    result = parse_annual_distribution_proposal(damaged, symbol="600887", published_date="2026-04-30")
    assert result["terms"]["risk_warning_table"]["status"] == "UNVERIFIED_TABLE_LAYOUT_OR_ARITHMETIC"


def test_small_amount_table_requires_yes_for_both_thresholds_and_warning():
    page = "\n".join([
        "（二）是否可能触及其他风险警示情形", "项目", "2025年度", "2024年度", "2023年度",
        "现金分红总额（元）", "5,000,000.00", "5,000,000.00", "5,000,000.00",
        "回购注销总额（元）", "0", "0", "0",
        "归属于上市公司股东的净利润", "（元）", "100,000,000.00", "100,000,000.00", "100,000,000.00",
        "本年度末母公司报表未分配利", "润（元）", "20,000,000.00",
        "最近三个会计年度累计现金分", "红总额（元）", "15,000,000.00",
        "最近三个会计年度累计回购注", "销总额（元）", "0",
        "最近三个会计年度平均净利润", "（元）", "100,000,000.00",
        "最近三个会计年度累计现金分", "红及回购注销总额（元）", "15,000,000.00",
        "最近三个会计年度累计现金分", "红及回购注销总额是否低于", "5,000万元", "是",
        "现金分红比例（%）", "15.00", "现金分红比例是否低于30%", "是",
        "是否触及《上海证券交易所股", "票上市规则》第9.8.1条第一款",
        "第（八）项规定的可能被实施", "其他风险警示的情形", "是",
    ])
    verified = _risk_table(page, 2025, 5_000_000, 0)
    assert verified["status"] == "VERIFIED_TABLE_CELLS_AND_ARITHMETIC"
    assert verified["reported_other_risk_warning"] is True
    for old, new in [("5,000万元\n是", "5,000万元\n否"),
                     ("现金分红比例是否低于30%\n是", "现金分红比例是否低于30%\n否"),
                     ("其他风险警示的情形\n是", "其他风险警示的情形\n否")]:
        assert _risk_table(page.replace(old, new), 2025, 5_000_000, 0)["status"] == "UNVERIFIED_TABLE_LAYOUT_OR_ARITHMETIC"
