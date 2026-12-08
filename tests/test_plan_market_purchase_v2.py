"""Retained actual disclosure text; mutations are TEST_ONLY, never new supported layouts."""
from hashlib import sha256
import os
from pathlib import Path
import pytest
from value_investment_agent.infrastructure.filings.plan_market_purchase_v2 import parse_plan_market_purchase_v2 as parse
from value_investment_agent.infrastructure.filings.operating_event_terms import parse_operating_event_terms

PAGES = ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-069\r\n内蒙古伊利实业集团股份有限公司\r\n关于 2023 年持股计划（第三期）完成股票购买的公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 重要内容提示：\r\n员工持股计划草案披露时间及公告名称\r\n时间：2023 年 7 月 27 日\r\n公告名称：《内蒙古伊利实业集团股份有\r\n限公司 2023 年持股计划（草案）》\r\n购买完成时间 2026-09-22\r\n购买价格、数量及占总股本比例\r\n购买价格：26.5441 元/股\r\n购买数量：8,476,357 股，占总股本比例：\r\n0.13% 一、本期员工持股计划基本情况\r\n内蒙古伊利实业集团股份有限公司（简称“公司”）分别于 2023 年\r\n7 月 26 日、2023 年 8 月 15 日召开了第十一届董事会临时会议及 2023 年\r\n第一次临时股东大会，审议通过了《关于<内蒙古伊利实业集团股份有限\r\n公司 2023 年持股计划（草案）>及其摘要的议案》（简称“持股计划”）\r\n和《内蒙古伊利实业集团股份有限公司 2023 年持股计划管理规则（草\r\n案）》等议案。公司于 2026 年 4 月 28 日召开了第十一届董事会第九次\r\n会议，审议通过了《公司 2023 年持股计划（第三期）》等议案。具体内\r\n容详见公司刊登于上海证券交易所网站的相关公告。\r\n二、本期员工持股计划完成股票购买的情况\r\n根据《关于上市公司实施员工持股计划试点的指导意见》及《上海\r\n证券交易所上市公司自律监管指引第 1 号——规范运作》等要求，现将\r\n公司 2023 年持股计划（第三期）实施进展情况公告如下：\r\n公司 2023 年持股计划（第三期）已开立股票账户和证券资金托管账', '2\r\n户。截至 2026 年 9 月 22 日，公司通过上海证券交易所证券交易系统购\r\n买公司股票 8,476,357 股，成交金额 224,997,098.71 元（不含交易费\r\n用），占公司总股本的比例为 0.13%，成交均价为 26.5441 元/股，公司\r\n2023 年持股计划（第三期）标的股票的购买已全部完成。\r\n三、本期员工持股计划后续安排\r\n根据公司持股计划的相关规定，本期持股计划股票的锁定期为 12 个\r\n月。公司将持续关注持股计划的实施进展情况，并按照相关法律法规的\r\n要求及时履行信息披露义务。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二〇二六年九月二十四日']


def test_retained_layout_exact_event_local_terms():
    result = parse(PAGES, symbol="600887")
    assert result["effective_date"] == "2026-09-22"
    assert result["published_date"] == "2026-09-24"
    assert result["terms"]["purchased_shares"] == 8476357
    assert result["terms"]["paid_cny"] == "224997098.71"
    assert result["terms"]["average_price_cny_per_share"] == "26.5441"
    assert result["terms"]["disclosed_total_share_percent"] == "0.13"
    assert result["terms"]["issued_share_effect"] == "NO_ISSUANCE_OR_CANCELLATION_IN_THIS_PURCHASE_EVENT"
    assert result["event_type"] == "PLAN_SECONDARY_MARKET_SHARE_PURCHASE_COMPLETED"
    assert result["action"] == "no_order" and result["physical_pages"] == [1, 2]
    for e in result["evidence_excerpts"]:
        assert e["text"] in PAGES[e["physical_page"] - 1]
    with pytest.raises(ValueError):
        parse_operating_event_terms(PAGES, symbol="600887")


@pytest.mark.parametrize("old,new", [
    ("600887", "600888"),
    ("二〇二六年九月二十四日", "二〇二六年九月二十一日"),
    ("2026-09-22", "2026-09-21"),
    ("购买数量：8,476,357", "购买数量：8,476,358"),
    ("购买价格：26.5441", "购买价格：26.5442"),
    ("0.13%", "0.14%"),
    ("224,997,098.71", "225,997,098.71"),
    ("上海证券交易所证券交易系统购", "协议转让系统购"),
    ("标的股票的购买已全部完成", "标的股票拟购买"),
    ("特此公告", "另行发行新股。特此公告"),
    ("特此公告", "另行注销股份。特此公告"),
    ("特此公告", "另行非交易过户。特此公告"),
    ("特此公告", "另行认购新股。特此公告"),
    ("特此公告", "另行转让股份。特此公告"),
    ("特此公告", "其他尚待核实事项。特此公告"),
    ("锁定期为 12 个", "锁定期为 10 个"),
])
def test_conflicting_or_extra_terms_fail_closed(old, new):
    pages = list(PAGES)
    found = False
    for i, page in enumerate(pages):
        if old in page:
            pages[i] = page.replace(old, new, 1)
            found = True
            break
    assert found, old
    with pytest.raises(ValueError):
        parse(pages, symbol="600887")


@pytest.mark.parametrize("pages", [PAGES[:1], PAGES[1:], PAGES[::-1], [PAGES[0], PAGES[1], PAGES[1]], ["关于2023年持股计划（第三期）完成股票购买的公告"]])
def test_complete_original_required(pages):
    with pytest.raises(ValueError):
        parse(pages, symbol="600887")


def test_actual_retained_pdf_without_extractor_mock():
    root = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root:
        pytest.skip("Set F2_FINANCING_REAL_ROOT for retained official PDF")
    from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
    path = Path(root) / "runtime/d2-real-admission-20261011/600887-raw-events-v1/600887-1225578520.pdf"
    expected = "7c669db8bb3b5a362ecad92c6a96745a3b5039a3288f5e13b498e9e72971111c"
    assert sha256(path.read_bytes()).hexdigest() == expected
    assert parse(extract_pages(path), symbol="600887") == parse(PAGES, symbol="600887")
    assert sha256(path.read_bytes()).hexdigest() == expected
