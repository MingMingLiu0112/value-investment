"""Offline complete-page issuance contract and archived-source cold checks."""

from copy import deepcopy
from pathlib import Path
import hashlib
import json
import os

import pytest

from value_investment_agent.infrastructure.filings.multi_issue_financing_v1 import (
    parse_multi_issue_financing_terms,
)
from value_investment_agent.infrastructure.filings.operating_event_terms import _GUARANTEE
from value_investment_agent.infrastructure.filings.pdf_text import extract_pages


def _pages():
    issuer = "测试实业集团股份有限公司"
    heading = ("证券代码：123456 证券简称：测试 公告编号：临2026-046\n" + issuer
               + "关于2026年度第十、十一期超短期融资券发行结果的公告\n" + _GUARANTEE)
    def row(code, amount):
        return (f"代码{code}期限89天起息日2026年7月2日兑付日2026年9月29日"
                f"计划发行总额{amount}亿元实际发行总额{amount}亿元"
                "发行利率1.29%发行价格100元/百元面值")
    return ["1\n" + heading + row("012681642", "10")[:38],
            "2\n" + row("012681642", "10")[38:] + row("012681643", "8")[:44],
            "3\n" + row("012681643", "8")[44:] + "特此公告\n" + issuer
            + "董事会二〇二六年七月七日"]


def test_split_physical_pages_keep_each_source_and_old_math():
    pages = _pages()
    before = deepcopy(pages)
    result = parse_multi_issue_financing_terms(pages, symbol="123456")
    assert pages == before
    assert result["parser_version"] == "multi-issue-financing-v1"
    assert [row["face_value_cny"] for row in result["financing_issues"]] == ["1000000000", "800000000"]
    assert result["physical_pages"] == [1, 2, 3]
    assert {e["physical_page"] for e in result["evidence_excerpts"]} == {1, 2, 3}
    assert result["cash_received_cny"] is None
    assert result["formal_eligibility"] is False
    assert result["model_inputs_changed"] is False
    assert result["action"] == "no_order"


def test_five_physical_pages_preserved():
    pages = _pages()
    tail = pages.pop()[2:]
    cut = len(tail) // 3
    pages.extend(["3\n" + tail[:cut], "4\n" + tail[cut:2 * cut],
                  "5\n" + tail[2 * cut:]])
    result = parse_multi_issue_financing_terms(pages, symbol="123456")
    assert result["physical_pages"] == [1, 2, 3, 4, 5]
    assert {e["physical_page"] for e in result["evidence_excerpts"]} == {1, 2, 3, 4, 5}


@pytest.mark.parametrize("position,extra", [
    ("before", "本期募集资金改用于关联方借款。"),
    ("between", "新增第三方连带责任担保。"),
    ("after", "到期后自动展期并另行偿付。"),
])
def test_unknown_material_prose_before_between_after_rows_rejected(position, extra):
    pages = _pages()
    if position == "before":
        pages[0] = pages[0].replace(_GUARANTEE, _GUARANTEE + extra)
    elif position == "between":
        pages[1] = pages[1].replace("面值代码", "面值" + extra + "代码")
    else:
        pages[2] += extra
    with pytest.raises(ValueError, match="MULTI_ISSUE_UNRECOGNIZED_"):
        parse_multi_issue_financing_terms(pages, symbol="123456")


@pytest.mark.parametrize("phrase", ["新增担保安排。", "募集资金用途变更。", "附加提前偿付安排。"])
def test_real_table_interleaved_material_prose_rejected(phrase):
    root_name = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_name:
        pytest.skip("Set F2_FINANCING_REAL_ROOT for retained originals")
    root = Path(root_name)
    source = root / "runtime/d2-full-event-window-20261011/600887-v1/600887-1225412264.pdf"
    pages = extract_pages(source)
    index = next(i for i, page in enumerate(pages) if "簿记管理人" in page)
    pages[index] = pages[index].replace("簿记管理人", phrase + "簿记管理人", 1)
    with pytest.raises(ValueError, match="MULTI_ISSUE_UNRECOGNIZED_REMAINING_TEXT"):
        parse_multi_issue_financing_terms(pages, symbol="600887")


@pytest.mark.parametrize("change", [
    lambda p: p[:2],
    lambda p: [p[0], p[2], p[1]],
    lambda p: [p[0].replace("123456", "654321"), *p[1:]],
    lambda p: [p[0].replace("发行结果", "注册申请"), *p[1:]],
    lambda p: [*p[:2], p[2].replace("董事会二〇二六年七月七日", "")],
    lambda p: [*p, "4\n额外页", "5\n额外页", "6\n额外页"],
])
def test_only_complete_supported_identity_and_layout(change):
    with pytest.raises(ValueError):
        parse_multi_issue_financing_terms(change(_pages()), symbol="123456")


@pytest.mark.parametrize("announcement_id", ["1225412264", "1225078745"])
def test_archived_pdf_cold_replay(announcement_id):
    root_name = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_name:
        pytest.skip("Set F2_FINANCING_REAL_ROOT for retained originals")
    root = Path(root_name)
    observation = json.loads((root / "runtime/f2-yili-complete-window-20261204T011240/observation.json")
                             .read_text(encoding="utf-8"))
    source = next(x for x in observation["source_bindings"]
                  if x["id"] == "cninfo:" + announcement_id)
    path = root / source["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == source["sha256"]
    pages = extract_pages(path)
    assert len(pages) <= 5
    result = parse_multi_issue_financing_terms(pages, symbol=observation["symbol"])
    assert result["physical_pages"] == list(range(1, len(pages) + 1))
    assert len(result["financing_issues"]) >= 2
