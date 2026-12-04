"""Retained real layouts; TEST_ONLY mutations do not extend supported formats."""
import os
import re
from pathlib import Path
from hashlib import sha256
import pytest
from value_investment_agent.infrastructure.filings.period_operating_breakdown_v2 import parse_period_operating_breakdown as parse

ORIGINALS = {'1225511470': {'ref': {'id': 'cninfo:1225511470', 'path': 'runtime/d2-full-event-window-20261011/600887-v1/600887-1225511470.pdf', 'sha256': 'c84f92a52e3018c17c8b20d49ca6a96d5e9d4b6e514f4b4bfdfb2aaf6a4f20e1', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-08-27/1225511470.PDF'}, 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-057\r\n内蒙古伊利实业集团股份有限公司\r\n关于 2026 年半年度经营数据的公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 根据上海证券交易所《上市公司行业信息披露指引第十四号——食\r\n品制造（2022 年修订）》的相关规定，现将内蒙古伊利实业集团股份有\r\n限公司 2026 年半年度主要经营数据（未经审计）公告如下：\r\n一、主营业务经营情况\r\n（一）主营业务收入按产品类别分类情况\r\n单位：元 币种：人民币\r\n产品类别 2026 年 1-6 月\r\n液体乳 36,590,165,256.23\r\n奶粉及奶制品 16,845,309,973.63\r\n冷饮产品 9,072,995,934.40\r\n其他 1,266,349,966.60\r\n合计 63,774,821,130.86\r\n（二）主营业务收入按销售模式分类情况\r\n单位：元 币种：人民币\r\n销售模式 2026 年 1-6 月\r\n经销 60,783,291,002.43\r\n直营 2,991,530,128.43\r\n合计 63,774,821,130.86\r\n（三）主营业务收入按地区分部分类情况\r\n单位：元 币种：人民币\r\n地区分部 2026 年 1-6 月\r\n华北 18,346,939,588.38\r\n华南 15,538,593,978.27', '2\r\n华中 11,694,556,094.42\r\n华东 9,284,747,908.62\r\n其他 8,909,983,561.17\r\n合计 63,774,821,130.86\r\n二、经销商总数变化情况\r\n单位：个\r\n地区分部 报告期末经销商数量 较上年同期变化情况\r\n华北 5,000 增加 112\r\n华南 5,282 减少 351\r\n华中 3,620 减少 42\r\n华东 2,841 减少 86\r\n其他 1,295 增加 306\r\n合计 18,038 减少 61\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二〇二六年八月二十七日'], 'published': '2026-08-27'}, '1225259503': {'ref': {'id': 'cninfo:1225259503', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225259503.pdf', 'sha256': '576214b2097a133ce7bc63bcd2137b4d018d01cace019d953db5d7768ca26c7b', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-04-30/1225259503.PDF'}, 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-031\r\n内蒙古伊利实业集团股份有限公司\r\n关于 2026 年第一季度经营数据的公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 根据上海证券交易所《上市公司行业信息披露指引第十四号——食\r\n品制造（2022 年修订）》的相关规定，现将内蒙古伊利实业集团股份有\r\n限公司 2026 年第一季度主要经营数据（未经审计）公告如下：\r\n一、主营业务经营情况\r\n（一）主营业务收入按产品类别分类情况\r\n单位：元 币种：人民币\r\n产品类别 2026 年 1-3 月\r\n液体乳 20,096,329,301.62\r\n奶粉及奶制品 9,352,788,616.86\r\n冷饮产品 4,396,800,578.59\r\n其他 627,068,032.61\r\n合计 34,472,986,529.68\r\n（二）主营业务收入按销售模式分类情况\r\n单位：元 币种：人民币\r\n销售模式 2026 年 1-3 月\r\n经销 33,059,207,328.02\r\n直营 1,413,779,201.66\r\n合计 34,472,986,529.68\r\n（三）主营业务收入按地区分部分类情况\r\n单位：元 币种：人民币\r\n地区分部 2026 年 1-3 月\r\n华北 9,898,668,295.92\r\n华南 8,142,952,278.74', '2\r\n华中 6,724,575,173.27\r\n华东 5,059,825,158.16\r\n其他 4,646,965,623.59\r\n合计 34,472,986,529.68\r\n二、经销商总数变化情况\r\n单位：个\r\n地区分部 报告期末经销商数量 较上年同期变化情况\r\n华北 4,968 增加 104\r\n华南 5,208 减少 425\r\n华中 3,624 减少 55\r\n华东 2,887 减少 33\r\n其他 1,345 增加 349\r\n合计 18,032 减少 60\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二〇二六年四月三十日'], 'published': '2026-04-30'}, '1225259352': {'ref': {'id': 'cninfo:1225259352', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225259352.pdf', 'sha256': 'd7d9a544e0574f8cf5baa87e2793da0336ec863117b6e2dc061adbc4e9f96026', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-04-30/1225259352.PDF'}, 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-030\r\n内蒙古伊利实业集团股份有限公司\r\n关于 2025 年年度经营数据的公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 根据上海证券交易所《上市公司行业信息披露指引第十四号——食\r\n品制造（2022 年修订）》的相关规定，现将内蒙古伊利实业集团股份有\r\n限公司 2025 年年度主要经营数据公告如下：\r\n一、主营业务经营情况\r\n（一）主营业务收入按产品类别分类情况\r\n单位：元 币种：人民币\r\n产品类别 2025 年 1-12 月\r\n液体乳 70,422,480,013.97\r\n奶粉及奶制品 32,768,634,710.63\r\n冷饮产品 9,822,498,669.85\r\n其他 1,531,679,442.94\r\n合计 114,545,292,837.39\r\n（二）主营业务收入按销售模式分类情况\r\n单位：元 币种：人民币\r\n销售模式 2025 年 1-12 月\r\n经销 110,308,414,722.79\r\n直营 4,236,878,114.60\r\n合计 114,545,292,837.39\r\n（三）主营业务收入按地区分部分类情况\r\n单位：元 币种：人民币\r\n地区分部 2025 年 1-12 月\r\n华北 32,466,185,606.83\r\n华南 28,022,574,295.56', '2\r\n华中 21,231,139,222.69\r\n华东 16,431,940,725.10\r\n其他 16,393,452,987.21\r\n合计 114,545,292,837.39\r\n二、经销商总数变化情况\r\n单位：个\r\n地区分部 报告期末经销商数量 较上年同期变化情况\r\n华北 4,647 增加 92\r\n华南 4,944 减少 473\r\n华中 3,441 减少 164\r\n华东 2,751 减少 59\r\n其他 1,280 增加 394\r\n合计 17,063 减少 210\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二〇二六年四月三十日'], 'published': '2026-04-30'}}

EXPECTED = {
    "1225511470": ("2026-06-30", "63774821130.86", 18038, -61, "UNAUDITED_STATED"),
    "1225259503": ("2026-03-31", "34472986529.68", 18032, -60, "UNAUDITED_STATED"),
    "1225259352": ("2025-12-31", "114545292837.39", 17063, -210, "NOT_STATED"),
}

@pytest.mark.parametrize("key", ORIGINALS)
def test_retained_full_original(key):
    r = parse(ORIGINALS[key]["pages"], symbol="600887")
    end, revenue, count, change, audit = EXPECTED[key]
    t = r["terms"]
    assert t["period_end"] == end
    assert t["period_start"] == end[:4] + "-01-01"
    assert {g["period_total_cny"] for g in t["groups"].values()} == {revenue}
    assert t["dealers"]["period_end_total"] == count
    assert t["dealers"]["change_yoy_total"] == change
    assert t["dealers"]["comparison_basis"] == "上年同期"
    assert t["audit_status"] == audit
    assert t["currency"] == "CNY" and t["revenue_unit"] == "元"
    assert r["event_type"] == "REPORTED_PERIOD_OPERATING_BREAKDOWN"
    assert r["published_date"] == ORIGINALS[key]["published"]
    assert r["affected_model_fields"] == ["revenue_cny"]
    assert r["effective_date"] is None and r["action"] == "no_order"
    assert "approved" not in r and "continuity_verified" not in r
    assert r["physical_pages"] == [1, 2]
    for e in r["evidence_excerpts"]:
        assert e["text"] in ORIGINALS[key]["pages"][e["physical_page"] - 1]


def compact(key):
    return [str(i) + "\n" + re.sub(r"\s+", "", re.sub(r"^\s*[0-9]+\s*[\r\n]+", "", p))
            for i, p in enumerate(ORIGINALS[key]["pages"], 1)]


def mutate(old, new, key="1225511470"):
    pages = compact(key)
    for i, p in enumerate(pages):
        if old in p:
            pages[i] = p.replace(old, new, 1)
            return pages
    raise AssertionError(old)


@pytest.mark.parametrize("old,new", [
    ("600887", "600888"),
    ("临2026-057", "临2025-057"),
    ("二〇二六年八月二十七日", "二〇二六年六月三十日"),
    ("（未经审计）", ""),
    ("2026年1-6月", "2026年1-3月"),
    ("单位：元", "单位：万元"),
    ("币种：人民币", "币种：美元"),
    ("36,590,165,256.23", "36,590,165,256.24"),
    ("63,774,821,130.86", "63,774,821,130.87"),
    ("液体乳", "新增股权转让条款液体乳"),
    ("（二）主营业务", "其他补充事项。（二）主营业务"),
    ("报告期末经销商数量", "本期新增经销商数量"),
    ("较上年同期变化情况", "较上年末变化情况"),
    ("5,000", "5,001"),
    ("增加112", "减少112"),
    ("减少61", "减少62"),
    ("特此公告", "另有资本变动。特此公告"),
    ("特此公告", "收入确认口径发生变更。特此公告"),
])
def test_fulltext_conflicts_and_extra_clauses_reject(old, new):
    with pytest.raises(ValueError):
        parse(mutate(old, new), symbol="600887")


def test_cross_dimensions_disagree_even_if_each_table_sums():
    pages = compact("1225511470")
    text = pages[0].replace("60,783,291,002.43", "60,783,291,003.43")
    pos = text.index("（二）")
    pages[0] = text[:pos] + text[pos:].replace("63,774,821,130.86", "63,774,821,131.86", 1)
    with pytest.raises(ValueError, match="DIMENSIONS_DISAGREE"):
        parse(pages, symbol="600887")


def test_consistent_changed_amounts_are_parsed_not_pinned_to_fixture():
    # TEST_ONLY: add one yuan to one row in each independent revenue dimension.
    changes = {
        "36,590,165,256.23": "36,590,165,257.23",
        "60,783,291,002.43": "60,783,291,003.43",
        "18,346,939,588.38": "18,346,939,589.38",
        "63,774,821,130.86": "63,774,821,131.86",
    }
    pages = list(ORIGINALS["1225511470"]["pages"])
    for old, new in changes.items():
        assert sum(p.count(old) for p in pages) == (3 if old.startswith("63,") else 1)
        pages = [p.replace(old, new) for p in pages]
    result = parse(pages, symbol="600887")
    groups = result["terms"]["groups"]
    assert {g["period_total_cny"] for g in groups.values()} == {"63774821131.86"}
    assert groups["product"]["rows"][0]["period_cny"] == "36590165257.23"
    assert groups["channel"]["rows"][0]["period_cny"] == "60783291003.43"
    assert groups["region"]["rows"][0]["period_cny"] == "18346939589.38"
    assert "63774821131.86" in result["summary"]
    assert result["terms"]["dealers"]["period_end_total"] == 18038
    for excerpt in result["evidence_excerpts"]:
        assert excerpt["text"] in pages[excerpt["physical_page"] - 1]


@pytest.mark.parametrize("variant", ["missing", "reverse", "duplicate", "title"])
def test_complete_pages_required(variant):
    p = ORIGINALS["1225511470"]["pages"]
    pages = {"missing": p[:1], "reverse": p[::-1], "duplicate": p + p[-1:],
             "title": ["关于2026年半年度经营数据的公告"]}[variant]
    with pytest.raises(ValueError):
        parse(pages, symbol="600887")


def test_no_security_identity_hardcoding():
    pages = [p.replace("600887", "600999").replace("内蒙古伊利实业集团股份有限公司", "测试食品股份有限公司")
             for p in compact("1225511470")]
    assert parse(pages, symbol="600999")["issuer_name"] == "测试食品股份有限公司"


@pytest.mark.parametrize("key", ORIGINALS)
def test_real_pdf_opt_in(key):
    root = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root:
        pytest.skip("Explicit F2_FINANCING_REAL_ROOT required for real archived PDFs")
    from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
    f = ORIGINALS[key]
    p = Path(root) / f["ref"]["path"]
    assert sha256(p.read_bytes()).hexdigest() == f["ref"]["sha256"]
    assert parse(extract_pages(p), symbol="600887") == parse(f["pages"], symbol="600887")
