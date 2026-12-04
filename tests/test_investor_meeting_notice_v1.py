"""Offline TEST_ONLY notice mechanism; archived originals require opt-in."""

from pathlib import Path
import hashlib
import json
import os

import pytest

from value_investment_agent.infrastructure.filings.investor_meeting_notice_v1 import parse_investor_meeting_notice
from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
from value_investment_agent.infrastructure.filings.operating_event_terms import _Original


ISSUER = "测试实业集团股份有限公司"
TEST_ONLY = (
    f"证券代码:123456证券简称:测试公告编号:临2026-052{ISSUER}关于召开2026年半年度业绩说明会的公告"
    "本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或者重大遗漏,并对其内容的真实性、准确性和完整性承担法律责任。"
    "重要内容提示:会议召开方式:1、电话会议2、上证路演中心音频直播结合网络互动会议召开时间:2026年8月27日(星期四)8:30-10:00,其中,电话会议和上证路演中心音频直播时间为8:30-9:30,上证路演中心网络互动时间为9:30-10:00。"
    "投资者可于2026年8月20日(星期四)至8月26日(星期三)16:00前通过电话会议预报名系统或登录上证路演中心网站首页点击“提问预征集”栏目进行提问。"
    "公司将在说明会上对投资者普遍关注的问题进行回答。"
    f"{ISSUER}(简称“公司”)将于2026年8月27日发布公司2026年半年度报告。"
    "为便于广大投资者更全面、深入地了解公司2026年上半年度经营成果、财务状况,公司计划于2026年8月27日举行2026年半年度业绩说明会,就投资者普遍关注的问题进行交流。"
    "一、说明会类型本次业绩说明会将采取两种方式召开,分别为电话会议及上证路演中心音频直播结合网络互动,公司将针对2026年半年度经营成果及财务指标的具体情况与投资者进行互动交流和沟通,在信息披露允许的范围内就投资者普遍关注的问题进行回答。"
    "二、说明会召开的方式、时间(一)会议召开方式:1、电话会议2、上证路演中心音频直播结合网络互动(二)会议召开时间:2026年8月27日(星期四)8:30-10:00,其中,电话会议和上证路演中心音频直播时间为8:30-9:30,上证路演中心网络互动时间为9:30-10:00。"
    "三、参加人员参加本次会议的人员:公司董事会秘书甲乙先生、独立董事丙丁女士等。"
    "四、投资者参加方式本次投资者说明会将采取两种方式召开,分别为电话会议及上证路演中心音频直播结合网络互动,投资者参加方式如下:(一)电话会议路径1:登录https://s.comein.cn/testonly或扫描下方二维码进行预报名。"
    "路径2:登录公司官网(https://www.example.com/),通过“投资者关系”--“投资者服务”--“业绩会议邀请”,获取参会电话号码和会议密码。"
    "路径3:微信搜索“测试投资者关系”公众号,通过业绩会议邀请,获取参会电话号码和会议密码。"
    "投资者可于2026年8月20日至8月26日16:00前进行预报名。"
    "因会议当天拨入人数较多且集中,提前进行预报名有助于您快速拨入会议,减少等待时间。"
    "同时您也可以在预报名系统中填写您关注的问题,公司将在说明会上对投资者普遍关注的问题进行回答。"
    "(二)上证路演中心音频直播结合网络互动1、投资者可通过互联网登录上证路演中心(https://roadshow.sseinfo.com/),在线参与本次业绩说明会。"
    "2、投资者可于2026年8月20日(星期四)至8月26日(星期三)16:00前登录上证路演中心网站首页,点击“提问预征集”栏目(https://roadshow.sseinfo.com/preCallQa),根据活动时间,选中本次活动向公司提问,公司将在说明会上对投资者普遍关注的问题进行回答。"
    "五、联系电话及邮箱联系部门:公司董事会办公室联系电话:(010)12345678电子邮箱:test@example.com六、其他事项本次业绩说明会召开后,投资者可以通过上证路演中心(https://roadshow.sseinfo.com/)查看本次业绩说明会的召开情况及主要内容。"
    f"特此公告{ISSUER}董事会二〇二六年八月二十日"
)


def test_test_only_complete_notice_is_schedule_only():
    result = parse_investor_meeting_notice([TEST_ONLY], symbol="123456")
    assert result["scheduled_date"] == "2026-08-27"
    assert result["topic"] == "2026年半年度"
    assert result["published_date"] == "2026-08-20"
    assert result["effective_date"] is None
    assert result["summary"] and result["implication"]
    assert result["affected_model_fields"] == [] and result["limitations"]
    assert result["preregistration_deadline"] == "2026-08-26T16:00:00+08:00"
    assert result["all_originals_parsed"] is True
    assert result["actual_meeting_held"] is False
    assert result["actual_earnings_verified"] is False
    assert result["no_material_effect_proven"] is False
    assert result["share_capital_continuity_proven"] is False
    assert result["action"] == "no_order"


@pytest.mark.parametrize("damage", ["extra_financial", "extra_unlisted", "date", "deadline", "report_period", "fiscal_period", "audience_period", "weekday", "symbol", "reception"])
def test_test_only_unknown_or_conflicting_notice_rejected(damage):
    body = TEST_ONLY
    if damage == "extra_financial":
        body = body.replace("特此公告", "本期净利润增长80%。特此公告")
    elif damage == "extra_unlisted":
        body = body.replace("特此公告", "新增会议承诺。特此公告")
    elif damage == "date":
        body = body.replace("公司计划于2026年8月27日", "公司计划于2026年8月28日")
    elif damage == "deadline":
        body = body.replace("投资者可于2026年8月20日至8月26日", "投资者可于2026年8月20日至8月25日")
    elif damage == "report_period":
        body = body.replace("发布公司2026年半年度报告", "发布公司2025年半年度报告")
    elif damage == "fiscal_period":
        body = body.replace("针对2026年半年度经营成果", "针对2025年半年度经营成果")
    elif damage == "audience_period":
        body = body.replace("了解公司2026年上半年度经营成果", "了解公司2025年上半年度经营成果")
    elif damage == "weekday":
        body = body.replace("2026年8月27日(星期四)", "2026年8月27日(星期一)")
    elif damage == "symbol":
        with pytest.raises(ValueError, match="SYMBOL_MISMATCH"):
            parse_investor_meeting_notice([body], symbol="654321")
        return
    else:
        body = body.replace("关于召开2026年半年度业绩说明会", "关于投资者网上集体接待日活动")
    with pytest.raises(ValueError, match="INVESTOR_MEETING_NOTICE_"):
        parse_investor_meeting_notice([body], symbol="123456")


def test_real_notices_only_with_explicit_root():
    root_text = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_text:
        pytest.skip("F2_FINANCING_REAL_ROOT not set; archived originals not tested")
    root = Path(root_text).resolve(strict=True)
    observation = json.loads((root / "runtime/f2-yili-complete-window-20261204T011240/observation.json").read_text(encoding="utf-8"))
    cases = (
        ("1225615375", 3, "f6d2474b7c823287a19ae93e7c46c6f7717bbc97a44ce629d16b7e0b0374f837", "2026-10-30"),
        ("1225481292", 3, "720d4cc94202ff6eb76159e175542f47c63dfc0b721cfb299ec8fc9b21281518", "2026-08-27"),
        ("1225143595", 3, "83681b5cf1969d4e0a61b0fcef8645dd7890d91592891dad2f4001ec60fc7ce9", "2026-04-30"),
    )
    for ident, page_count, digest, scheduled in cases:
        source, = (item for item in observation["source_bindings"] if item["id"] == "cninfo:" + ident)
        path = root / source["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest == source["sha256"]
        pages = extract_pages(path)
        assert len(pages) == page_count
        result = parse_investor_meeting_notice(pages, symbol="600887")
        assert result["scheduled_date"] == scheduled
        assert result["published_date"] == source["source_url"].split("/")[4]
        assert result["effective_date"] is None
        assert result["affected_model_fields"] == []
        assert result["preregistration_deadline"].endswith("T16:00:00+08:00")
        assert result["physical_pages"] == [1, 2, 3]
        assert result["all_originals_parsed"] is True
        assert result["actual_earnings_verified"] is False
        assert result["share_capital_continuity_proven"] is False
        compact = _Original(pages).text
        with pytest.raises(ValueError, match="INVESTOR_MEETING_NOTICE_"):
            parse_investor_meeting_notice([compact.replace("特此公告", "新增财务披露。特此公告")], symbol="600887")
    reception, = (item for item in observation["source_bindings"] if item["id"] == "cninfo:1225322152")
    path = root / reception["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == "11e36746a0778f5dab2a957ded66d1662dd66daedd911d6c3981089eeb18eb8a" == reception["sha256"]
    assert len(extract_pages(path)) == 1
    with pytest.raises(ValueError, match="INVESTOR_MEETING_NOTICE_"):
        parse_investor_meeting_notice(extract_pages(path), symbol="600887")
