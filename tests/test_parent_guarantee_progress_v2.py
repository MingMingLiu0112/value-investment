"""TEST_ONLY public layout; retained originals require explicit opt-in."""
import hashlib
import json
import os
from pathlib import Path
from decimal import Decimal

import pytest

from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
from value_investment_agent.infrastructure.filings.operating_event_terms import _GUARANTEE
from value_investment_agent.infrastructure.filings.parent_guarantee_progress_v2 import parse_parent_guarantee_progress_v2 as parse

ISSUER = "测试实业股份有限公司"
IDS = ("1225591147", "1225337984", "1224934038", "1225608261",
       "1225559652", "1225388469", "1225373317")


def fixture_pages():
    return [
        "1\n证券代码：123456 证券简称：测试 公告编号：临2026-041" + ISSUER
        + "关于为全资子公司提供担保的进展公告" + _GUARANTEE
        + "重要内容提示：本次担保8亿元人民币。"
        + "一、担保情况概述（一）担保的基本情况2026年5月27日，" + ISSUER
        + "（简称“公司”）与银行签署了保证合同，为全资子公司测试商贸有限公司"
        + "在银行授信项下的贷款业务提供连带责任保证担保，担保最高债务本金为8亿元人民币。"
        + "（二）内部决策程序授权额度可循环使用。",
        "2\n二、被担保人基本情况测试商贸有限公司为全资子公司。"
        + "三、担保协议的主要内容（一）协议相关方：保证人：" + ISSUER
        + "（二）担保最高债务本金：8亿元人民币（三）担保范围：主债务本金及利息。"
        + "（四）担保方式：连带责任保证担保。",
        "3\n四、担保的必要性和合理性为业务需求提供担保。"
        + "五、累计对外担保数量及逾期担保的数量截至2026年5月27日，"
        + "公司及控股子公司对外担保余额为94.14亿元人民币（不含本次担保），"
        + "占公司最近一期经审计净资产的比例为17.22%；"
        + "公司对控股子公司提供的担保余额为70.44亿元人民币（不含本次担保），"
        + "占公司最近一期经审计净资产的比例为12.89%。"
        + "下属担保公司测试融资担保有限公司对外担保逾期金额为0.43亿元人民币。"
        + "特此公告" + ISSUER + "董事会二〇二六年五月三十日",
    ]


def test_default_fixture_is_explicitly_partial():
    result = parse(fixture_pages(), symbol="123456")
    assert result["parsing_scope"] == "PARTIALLY_VERIFIED_SOURCE_TERMS"
    assert result["all_originals_parsed"] is False
    assert result["principal_limit_cny"] == "800000000"
    assert Decimal(result["cumulative_all_guarantees_excluding_this_cny"]) == 9414000000
    assert Decimal(result["cumulative_parent_to_subsidiaries_excluding_this_cny"]) == 7044000000
    assert result["action"] == "no_order"


@pytest.mark.parametrize("section,marker,phrase,page", [
    ("agreement_non_amount_terms", "（四）担保方式", "另行承担交叉担保义务。", 1),
    ("necessity_and_risk", "五、累计", "贷款资金限于指定账户。", 2),
    ("beneficiary_profile_and_financials", "三、担保协议", "另有新增偿付义务。", 1),
])
def test_unknown_obligation_remains_located_and_unparsed(section, marker, phrase, page):
    pages = fixture_pages()
    pages[page] = pages[page].replace(marker, phrase + marker)
    result = parse(pages, symbol="123456")
    row = next(x for x in result["unparsed_sections"] if x["section"] == section)
    assert phrase in row["text"]
    assert row["physical_pages"]
    assert row["normalized_end"] > row["normalized_start"]
    assert result["all_originals_parsed"] is False


@pytest.mark.parametrize("change", [
    lambda p: p[:2],
    lambda p: [p[0], p[2], p[1]],
    lambda p: [p[0].replace("123456", "654321"), *p[1:]],
    lambda p: [p[0].replace("担保最高债务本金为8亿元", "担保最高债务本金为9亿元"), *p[1:]],
    lambda p: [*p[:2], p[2].replace("不含本次担保", "含本次担保")],
])
def test_default_fixture_rejects_incomplete_or_conflicting_source(change):
    with pytest.raises(ValueError):
        parse(change(fixture_pages()), symbol="123456")


@pytest.mark.parametrize("announcement_id", IDS)
def test_optin_retained_pdf_cold_replay(announcement_id):
    root_name = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_name:
        pytest.skip("Set F2_FINANCING_REAL_ROOT for retained originals")
    root = Path(root_name)
    observation = json.loads((root / "runtime/f2-yili-complete-window-20261204T011240/observation.json")
                             .read_text(encoding="utf-8"))
    ref = next(x for x in observation["source_bindings"] if x["id"] == "cninfo:" + announcement_id)
    path = root / ref["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == ref["sha256"]
    pages = extract_pages(path)
    result = parse(pages, symbol=observation["symbol"])
    assert result["all_originals_parsed"] is False
    assert result["physical_pages"] == list(range(1, len(pages) + 1))
    assert result["unparsed_sections"]
