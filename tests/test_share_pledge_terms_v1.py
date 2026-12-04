"""Actual retained disclosure layouts; mutations are TEST_ONLY contract tests."""
import os
import re
from hashlib import sha256
from pathlib import Path
import pytest
from value_investment_agent.infrastructure.filings.share_pledge_terms_v1 import parse_share_pledge_terms as parse

ORIGINALS = {'1225679755': {'ref': {'id': 'cninfo:1225679755', 'path': 'runtime/f2-600887-quote-day-complete-20261120T165118643408Z/600887-1225679755.pdf', 'sha256': 'f0931b8acb4bfb12b2fa0482f594028f4a46a6531e1094c942522955a60f1c4c', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-11-20/1225679755.PDF'}, 'published': '2026-11-20', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-089\r\n内蒙古伊利实业集团股份有限公司\r\n关于股东股份解除质押及再质押的公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 重要内容提示：\r\n\uf06c 呼和浩特投资有限责任公司持有内蒙古伊利实业集团股份有限公\r\n司（简称“公司”）股份538,535,826股，占公司总股本的8.51%。本次\r\n解除质押及再质押后，呼和浩特投资有限责任公司所持公司股份累计质\r\n押数量167,310,000股，占其持股总数的31.07%。\r\n公司于2026年11月19日接到股东呼和浩特投资有限责任公司函告，\r\n获悉其所持有本公司的部分股份解除质押及再质押，具体情况如下：\r\n一、股份解除质押情况\r\n股东名称 呼和浩特投资有限责任公司\r\n本次解质股份 33,330,000 股\r\n占其所持股份比例 6.19%\r\n占公司总股本比例 0.53%\r\n解质时间 2026 年 11 月 17 日\r\n持股数量 538,535,826 股\r\n持股比例 8.51%\r\n剩余被质押股份数量 156,940,000 股\r\n剩余被质押股份数量占其所持股份比例 29.14%\r\n剩余被质押股份数量占公司总股本比例 2.48%', '2\r\n二、股份质押情况\r\n1、本次股份质押基本情况\r\n股东名称\r\n是否为控\r\n股股东\r\n本次质押\r\n股数（股）\r\n是否为限\r\n售股（如\r\n是，注明限\r\n售类型）\r\n是否\r\n补充\r\n质押\r\n质押\r\n起始日\r\n质押\r\n到期日\r\n质权人\r\n占其所\r\n持股份\r\n比例（%）\r\n占公司\r\n总股本\r\n比例（%）\r\n质押\r\n融资\r\n资金\r\n用途\r\n呼和浩特\r\n投资有限\r\n责任公司\r\n否 5,480,000 否 否\r\n2026 年 11\r\n月 17 日\r\n2029 年 4\r\n月 15 日\r\n上海电气内\r\n蒙古青城实\r\n业有限公司\r\n1.02 0.09\r\n生产\r\n经营\r\n呼和浩特\r\n投资有限\r\n责任公司\r\n否 4,890,000 否 否\r\n2026 年 11\r\n月 17 日\r\n2026 年 12\r\n月 25 日\r\n上海电气内\r\n蒙古青城实\r\n业有限公司\r\n0.91 0.08\r\n生产\r\n经营\r\n合计 / 10,370,000 / / / / / 1.93 0.17 /\r\n2、本次质押股份不涉及用作重大资产重组业绩补偿等事项的担保或\r\n其他保障用途的情况。\r\n3、股东累计质押股份情况\r\n截至公告披露日，呼和浩特投资有限责任公司累计质押股份情况如下：\r\n股东名称\r\n持股数量\r\n（股）\r\n持股\r\n比例\r\n（%）\r\n本次解除质押\r\n及再质押前\r\n累计质押数量\r\n（股）\r\n本次解除质押\r\n及再质押后\r\n累计质押数量\r\n（股）\r\n占其所\r\n持股份\r\n比例\r\n（%）\r\n占公司\r\n总股本\r\n比例\r\n（%）\r\n已质押股份情况 未质押股份情况\r\n已质押股\r\n份中限售\r\n股份数量\r\n（股）\r\n已质押股\r\n份中冻结\r\n股份数量\r\n（股）\r\n未质押股\r\n份中限售\r\n股份数量\r\n（股）\r\n未质押股\r\n份中冻结\r\n股份数量\r\n（股）\r\n呼和浩特\r\n投资有限\r\n责任公司\r\n538,535,826 8.51 190,270,000 167,310,000 31.07 2.65 0 0 0 0\r\n合计 538,535,826 8.51 190,270,000 167,310,000 31.07 2.65 0 0 0 0\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年十一月二十日']}, '1225422777': {'ref': {'id': 'cninfo:1225422777', 'path': 'runtime/d2-full-event-window-20261011/600887-v1/600887-1225422777.pdf', 'sha256': '816bf7a70547c76f31c8c0d09fdfc70c0f1a1d9184a778d2239e37954ea162b2', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-07-15/1225422777.PDF'}, 'published': '2026-07-15', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-048\r\n内蒙古伊利实业集团股份有限公司\r\n关于股东股份质押公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 重要内容提示：\r\n\uf06c 呼和浩特投资有限责任公司持有内蒙古伊利实业集团股份有限公\r\n司（简称“公司”）股份538,535,826股，占公司总股本的8.51%，所持\r\n公司股份累计质押数量（含本次）190,270,000股，占其持股总数的\r\n35.33%。\r\n公司于2026年7月14日接到股东呼和浩特投资有限责任公司函告，获\r\n悉其所持有本公司的部分股份被质押，具体情况如下：\r\n一、本次股份质押基本情况\r\n股东名称\r\n是否为\r\n控股股东\r\n本次质押\r\n股数（股）\r\n是否为\r\n限售股\r\n（如是，\r\n注明限\r\n售类型）\r\n是否补\r\n充质押\r\n质押\r\n起始日\r\n质押\r\n到期日\r\n质权人\r\n占其所\r\n持股份\r\n比例\r\n（%）\r\n占公司\r\n总股本\r\n比例\r\n（%）\r\n质押\r\n融资\r\n资金\r\n用途\r\n呼和浩特\r\n投资有限\r\n责任公司\r\n否 23,360,000 否 否\r\n2026 年 4\r\n月 16 日\r\n2029 年 4\r\n月 15 日\r\n中 信 证 券\r\n股 份 有 限\r\n公司\r\n4.34 0.37 生产\r\n经营\r\n合计 / 23,360,000 / / / / / 4.34 0.37 /\r\n二、本次质押股份不涉及用作重大资产重组业绩补偿等事项的担保\r\n或其他保障用途的情况。\r\n三、股东累计质押股份情况\r\n截至2026年7月14日，呼和浩特投资有限责任公司累计质押股份情况\r\n如下：', '2\r\n股东名称\r\n持股数量\r\n（股）\r\n持股\r\n比例\r\n（%）\r\n本次质押前\r\n累计质押数\r\n量（股）\r\n本次质押后\r\n累计质押数\r\n量（股）\r\n占其\r\n所持\r\n股份\r\n比例\r\n（%）\r\n占公\r\n司总\r\n股本\r\n比例\r\n（%）\r\n已质押股份情况 未质押股份情况\r\n已质押\r\n股份中\r\n限售股\r\n份数量\r\n（股）\r\n已质押\r\n股份中\r\n冻结股\r\n份数量\r\n（股）\r\n未质押\r\n股份中\r\n限售股\r\n份数量\r\n（股）\r\n未质押\r\n股份中\r\n冻结股\r\n份数量\r\n（股）\r\n呼和浩特\r\n投资有限\r\n责任公司\r\n538,535,826 8.51 166,910,000 190,270,000 35.33 3.01 0 0 0 0\r\n合计 538,535,826 8.51 166,910,000 190,270,000 35.33 3.01 0 0 0 0\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年七月十五日']}, '1225010672': {'ref': {'id': 'cninfo:1225010672', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225010672.pdf', 'sha256': '0a7717a872162c359c776d83c5ce73ea3b42bae0c70ef79c1f8828115ac8d19f', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-03-17/1225010672.PDF'}, 'published': '2026-03-17', 'pages': ['证券代码：600887 证券简称：伊利股份 公告编号：临 2026-011\r\n内蒙古伊利实业集团股份有限公司\r\n关于股东股份解除质押公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 重要内容提示：\r\n\uf06c 呼和浩特投资有限责任公司持有内蒙古伊利实业集团股份有限公\r\n司（简称“公司”）股份538,535,826股，占公司总股本的8.51%。本次\r\n解除质押后，呼和浩特投资有限责任公司所持公司股份累计质押数量\r\n166,910,000股，占其持股总数的30.99%。\r\n公司于2026年3月16日接到股东呼和浩特投资有限责任公司函告，获\r\n悉其所持有本公司的部分股份解除质押，具体事项如下：\r\n股东名称 呼和浩特投资有限责任公司\r\n本次解质股份 11,500,000 股\r\n占其所持股份比例 2.14%\r\n占公司总股本比例 0.18%\r\n解质时间 2026 年 3 月 13 日\r\n持股数量 538,535,826 股\r\n持股比例 8.51%\r\n剩余被质押股份数量 166,910,000 股\r\n剩余被质押股份数量占其所持股份比例 30.99%\r\n剩余被质押股份数量占公司总股本比例 2.64%\r\n本次解除质押的股份暂无后续质押计划。未来如有变动，公司将按\r\n照相关要求及时履行信息披露义务。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年三月十七日']}, '1225006012': {'ref': {'id': 'cninfo:1225006012', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225006012.pdf', 'sha256': 'a75325365190e25e6de8c871c2d5f03ba9f97cc3bd9ef818d59893ff56997c93', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-03-13/1225006012.PDF'}, 'published': '2026-03-13', 'pages': ['证券代码：600887 证券简称：伊利股份 公告编号：临 2026-010\r\n内蒙古伊利实业集团股份有限公司\r\n关于股东股份解除质押公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 重要内容提示：\r\n\uf06c 呼和浩特投资有限责任公司持有内蒙古伊利实业集团股份有限公\r\n司（简称“公司”）股份538,535,826股，占公司总股本的8.51%。本次\r\n解除质押后，呼和浩特投资有限责任公司所持公司股份累计质押数量\r\n178,410,000股，占其持股总数的33.13%。\r\n公司于2026年3月12日接到股东呼和浩特投资有限责任公司函告，获\r\n悉其所持有本公司的部分股份解除质押，具体事项如下：\r\n股东名称 呼和浩特投资有限责任公司\r\n本次解质股份 3,050,000 股\r\n占其所持股份比例 0.57%\r\n占公司总股本比例 0.05%\r\n解质时间 2026 年 3 月 10 日\r\n持股数量 538,535,826 股\r\n持股比例 8.51%\r\n剩余被质押股份数量 178,410,000 股\r\n剩余被质押股份数量占其所持股份比例 33.13%\r\n剩余被质押股份数量占公司总股本比例 2.82%\r\n本次解除质押的股份暂无后续质押计划。未来如有变动，公司将按\r\n照相关要求及时履行信息披露义务。\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年三月十三日']}, '1225002866': {'ref': {'id': 'cninfo:1225002866', 'path': 'runtime/direct-cash-600887-recovery-20261117T172437931869Z-073bd450-full-window/600887-1225002866.pdf', 'sha256': '2e47a661876fa2da7a3f363fa32e2ff1b581db0c3ffe41c5960134119a0327c0', 'source_url': 'https://static.cninfo.com.cn/finalpage/2026-03-11/1225002866.PDF'}, 'published': '2026-03-11', 'pages': ['1\r\n证券代码：600887 证券简称：伊利股份 公告编号：临 2026-009\r\n内蒙古伊利实业集团股份有限公司\r\n关于股东股份质押及解除质押的公告\r\n本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或\r\n者重大遗漏，并对其内容的真实性、准确性和完整性承担法律责任。 重要内容提示：\r\n\uf06c 呼和浩特投资有限责任公司持有内蒙古伊利实业集团股份有限公\r\n司（简称“公司”）股份538,535,826股，占公司总股本的8.51%。本次\r\n股份质押及解除质押后，呼和浩特投资有限责任公司所持公司股份累计\r\n质押数量181,460,000股，占其持股总数的33.70%。\r\n公司于2026年3月9日接到股东呼和浩特投资有限责任公司函告，获\r\n悉其所持有本公司的部分股份质押及解除质押，具体情况如下：\r\n一、股份质押情况\r\n1、本次股份质押基本情况\r\n股东\r\n名称\r\n是否为\r\n控股股东\r\n本次质押\r\n股数（股）\r\n是否为\r\n限售股\r\n（如是，\r\n注明限\r\n售类型）\r\n是否\r\n补充\r\n质押\r\n质押\r\n起始日\r\n质押\r\n到期日\r\n质权人\r\n占其所\r\n持股份\r\n比例\r\n（%）\r\n占公司\r\n总股本\r\n比例\r\n（%）\r\n质押融\r\n资资金\r\n用途\r\n呼和浩特\r\n投资有限\r\n责任公司\r\n否 11,500,000 否 否\r\n2026 年 3\r\n月 2 日\r\n2027 年 3\r\n月 2 日\r\n渤海国际\r\n信托股份\r\n有限公司\r\n2.14 0.18 生产\r\n经营\r\n合计 / 11,500,000 / / / / / 2.14 0.18 /\r\n2、本次质押股份不涉及用作重大资产重组业绩补偿等事项的担保或\r\n其他保障用途的情况。\r\n二、股份解除质押情况\r\n股东名称 呼和浩特投资有限责任公司\r\n本次解质股份 35,420,000 股', '2\r\n占其所持股份比例 6.58%\r\n占公司总股本比例 0.56%\r\n解质时间 2026 年 3 月 6 日\r\n持股数量 538,535,826 股\r\n持股比例 8.51%\r\n剩余被质押股份数量 181,460,000 股\r\n剩余被质押股份数量占其所持股份比例 33.70%\r\n剩余被质押股份数量占公司总股本比例 2.87%\r\n本次解除质押的股份暂无后续质押计划。未来如有变动，公司将按\r\n照相关要求及时履行信息披露义务。\r\n三、股东累计质押股份情况\r\n截至2026年3月9日，呼和浩特投资有限责任公司累计质押股份情况如下：\r\n股东\r\n名称\r\n持股数量\r\n（股）\r\n持股\r\n比例\r\n（%）\r\n本次质押及\r\n解除质押前\r\n累计质押数\r\n量（股）\r\n本次质押及\r\n解除质押后\r\n累计质押数\r\n量（股）\r\n占其所\r\n持股份\r\n比例\r\n（%）\r\n占公司\r\n总股本\r\n比例\r\n（%）\r\n已质押股份情况 未质押股份情况\r\n已质押\r\n股份中\r\n限售股\r\n份数量\r\n（股）\r\n已质押\r\n股份中\r\n冻结股\r\n份数量\r\n（股）\r\n未质押\r\n股份中\r\n限售股\r\n份数量\r\n（股）\r\n未质押\r\n股份中\r\n冻结股\r\n份数量\r\n（股）\r\n呼和浩\r\n特投资\r\n有限责\r\n任公司\r\n538,535,826 8.51 205,380,000 181,460,000 33.70 2.87 0 0 0 0\r\n合计 538,535,826 8.51 205,380,000 181,460,000 33.70 2.87 0 0 0 0\r\n特此公告\r\n内蒙古伊利实业集团股份有限公司\r\n董 事 会\r\n二○二六年三月十一日']}}

EXPECTED = {
    "1225422777": ("166910000", "190270000", [("PLEDGE", "23360000", "2026-04-16")]),
    "1225010672": ("178410000", "166910000", [("RELEASE", "11500000", "2026-03-13")]),
    "1225006012": ("181460000", "178410000", [("RELEASE", "3050000", "2026-03-10")]),
    "1225002866": ("205380000", "181460000", [("PLEDGE", "11500000", "2026-03-02"), ("RELEASE", "35420000", "2026-03-06")]),
}

@pytest.mark.parametrize("key", EXPECTED)
def test_retained_original_exact_shareholder_facts(key):
    pages = ORIGINALS[key]["pages"]
    r = parse(pages, symbol="600887")
    t = r["terms"]
    before, after, moves = EXPECTED[key]
    assert (t["pledged_before"], t["pledged_after"]) == (before, after)
    assert [(a["kind"], a["shares"], a["effective_date"]) for a in t["movements"]] == moves
    assert t["held_shares"] == "538535826"
    assert t["opening_pledged_balance_derived"] == (len(moves) == 1 and moves[0][0] == "RELEASE")
    assert t["issuer_share_count_change_verified"] is False
    assert t["issuer_cash_received_verified"] is False
    assert t["transaction_scope"] == "SHAREHOLDER_ENCUMBRANCE_NOT_ISSUER_CAPITAL_ACTION"
    assert r["published_date"] == ORIGINALS[key]["published"]
    assert r["action"] == "no_order"
    assert "continuity_verified" not in r and "approved" not in r
    for e in r["evidence_excerpts"]:
        assert e["text"] in pages[e["physical_page"] - 1]
    assert r["physical_pages"] == list(range(1, len(pages) + 1))


def test_actual_repledge_percentages_conflict_remains_rejected():
    with pytest.raises(ValueError, match="TOTAL_SHARE_PERCENT_CONFLICT"):
        parse(ORIGINALS["1225679755"]["pages"], symbol="600887")


def mutate(key, old, new):
    pages = compact_pages(key)
    for i, p in enumerate(pages):
        if old in p:
            pages[i] = p.replace(old, new, 1)
            return pages
    raise AssertionError((key, old))


def compact_pages(key):
    return [str(i) + "\n" + re.sub(r"\s+", "", re.sub(r"^\s*[0-9]+\s*[\r\n]+", "", p))
            for i, p in enumerate(ORIGINALS[key]["pages"], 1)]


@pytest.mark.parametrize("old,new", [
    ("600887", "600888"),
    ("538,535,826", "538,535,827"),
    ("190,270,000", "190,270,001"),
    ("166,910,000", "166,910,001"),
    ("23,360,000", "23,360,001"),
    ("8.51%", "9.51%"),
    ("35.33%", "36.33%"),
    ("生产经营", "发行人增资"),
    ("特此公告", "新增股份发行安排。特此公告"),
    ("特此公告", "另行注销并转让股份。特此公告"),
    ("特此公告", "其他担保条款待核。特此公告"),
    ("不涉及", "涉及"),
])
def test_conflicts_and_unknown_terms_reject(old, new):
    with pytest.raises(ValueError):
        parse(mutate("1225422777", old, new), symbol="600887")


@pytest.mark.parametrize("key", EXPECTED)
def test_footer_identity_must_match(key):
    pages = list(ORIGINALS[key]["pages"])
    pages[-1] = pages[-1].replace("内蒙古伊利实业集团股份有限公司", "测试其他股份有限公司")
    with pytest.raises(ValueError):
        parse(pages, symbol="600887")


@pytest.mark.parametrize("variant", ["missing", "reverse", "duplicate", "title_only"])
def test_complete_pages_required(variant):
    pages = ORIGINALS["1225422777"]["pages"]
    changed = {"missing": pages[:1], "reverse": pages[::-1], "duplicate": pages + pages[-1:],
               "title_only": ["关于股东股份质押公告"]}[variant]
    with pytest.raises(ValueError):
        parse(changed, symbol="600887")


def test_no_symbol_or_holder_hardcoding():
    pages = [p.replace("600887", "600999").replace("伊利股份", "测试股份")
             .replace("内蒙古伊利实业集团股份有限公司", "测试工业股份有限公司")
             .replace("呼和浩特投资有限责任公司", "测试投资有限责任公司")
             for p in compact_pages("1225010672")]
    r = parse(pages, symbol="600999")
    assert r["issuer_name"] == "测试工业股份有限公司"
    assert r["terms"]["holder"] == "测试投资有限责任公司"


@pytest.mark.parametrize("old,new", [
    ("2026年4月16日", "2026年7月16日"),
    ("2029年4月15日", "2026年4月15日"),
    ("二○二六年七月十五日", "二○二六年七月十三日"),
    ("2026年7月14日", "2026年2月30日"),
    ("否23,360,000否否", "否23,360,000是否"),
    ("3.010000", "3.010001"),
])
def test_dates_restrictions_and_frozen_columns_reject(old, new):
    with pytest.raises(ValueError):
        parse(mutate("1225422777", old, new), symbol="600887")


def test_supplemental_column_retained_not_invented_standalone_layout():
    # TEST_ONLY mutation of an existing column; no real supplemental sample claimed.
    pages = mutate("1225422777", "否23,360,000否否", "否23,360,000否是")
    movement = parse(pages, symbol="600887")["terms"]["movements"][0]
    assert movement["kind"] == "SUPPLEMENTAL_PLEDGE"
    assert movement["supplemental_pledge"] is True


def test_combined_action_chronology_rejects():
    with pytest.raises(ValueError, match="ACTION_DATE_ORDER_CONFLICT"):
        parse(mutate("1225002866", "2026年3月2日", "2026年3月7日"), symbol="600887")


@pytest.mark.parametrize("key", ORIGINALS)
def test_real_archived_pdf_opt_in(key):
    root = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root:
        pytest.skip("Set F2_FINANCING_REAL_ROOT explicitly for archived-original replay")
    from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
    fixture = ORIGINALS[key]
    path = Path(root) / fixture["ref"]["path"]
    assert sha256(path.read_bytes()).hexdigest() == fixture["ref"]["sha256"]
    pages = extract_pages(path)
    if key == "1225679755":
        with pytest.raises(ValueError, match="TOTAL_SHARE_PERCENT_CONFLICT"):
            parse(pages, symbol="600887")
    else:
        assert parse(pages, symbol="600887") == parse(fixture["pages"], symbol="600887")
