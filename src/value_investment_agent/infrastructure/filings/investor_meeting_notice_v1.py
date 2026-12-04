"""Complete bounded issuer earnings-briefing notices; schedules are not results."""

from datetime import date
import re

from .operating_event_terms import _Original, _day

SCHEMA = "investor-meeting-notice-v1"
_ISSUER = r"[\u4e00-\u9fff]{4,50}股份有限公司"
_DATE = r"20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日"
_TIME = r"[0-9]{1,2}:[0-9]{2}"
_SPAN = rf"{_TIME}-{_TIME}"
_TOPIC = r"(?:20[0-9]{2}年第三季度|20[0-9]{2}年半年度|20[0-9]{2}年度暨20[0-9]{2}年第一季度)"
_REPORTS = (r"(?:20[0-9]{2}年第三季度报告|20[0-9]{2}年半年度报告|"
            r"20[0-9]{2}年年度报告及20[0-9]{2}年第一季度报告)")
_AUDIENCE = r"(?:公司20[0-9]{2}年第三季度|公司20[0-9]{2}年上半年度|公司)"
_FISCAL = r"(?:20[0-9]{2}年第三季度|20[0-9]{2}年半年度|20[0-9]{2}年度及20[0-9]{2}年第一季度的)"
_DAY_WEEK = rf"{_DATE}\(星期[一二三四五六日]\)"


def _match(pattern, value):
    result = re.fullmatch(pattern, value)
    if result is None:
        raise ValueError("INVESTOR_MEETING_NOTICE_FULL_BODY_UNSUPPORTED")
    return result


def parse_investor_meeting_notice(pages, *, symbol):
    """Consume the entire supported briefing notice and retain only proposed procedure."""
    original = _Original(pages, max_pages=3)
    text = original.text
    header = _match(
        rf"证券代码:(?P<symbol>[0-9]{{6}})证券简称:[\u4e00-\u9fff]{{1,12}}公告编号:临?20[0-9]{{2}}-[0-9]{{3}}"
        rf"(?P<issuer>{_ISSUER})关于召开(?P<topic>{_TOPIC})业绩说明会的公告"
        r"本公司董事会及全体董事保证本公告内容不存在任何虚假记载、误导性陈述或者重大遗漏,"
        r"并对其内容的真实性、准确性和完整性承担法律责任。",
        re.findall(r"[^。]*。", text)[0],
    )
    if header["symbol"] != symbol:
        raise ValueError("INVESTOR_MEETING_NOTICE_SYMBOL_MISMATCH")
    issuer, topic = header["issuer"], header["topic"]
    footer = re.search(re.escape("特此公告" + issuer + "董事会")
        + r"(?P<signed>二[〇○零一二三四五六七八九]{3}年[一二三四五六七八九十]{1,3}月[一二三四五六七八九十]{1,3}日)$", text)
    if footer is None:
        raise ValueError("INVESTOR_MEETING_NOTICE_FOOTER_UNSUPPORTED")
    body = text[:footer.start()]
    sentences = re.findall(r"[^。]*。", body)
    if len(sentences) != 18 or "".join(sentences) != body:
        raise ValueError("INVESTOR_MEETING_NOTICE_FULL_BODY_UNSUPPORTED")
    mode = "1、电话会议2、上证路演中心音频直播结合网络互动"
    common = "公司将在说明会上对投资者普遍关注的问题进行回答。"
    patterns = (
        re.escape(sentences[0]),
        rf"重要内容提示:会议召开方式:{re.escape(mode)}会议召开时间:(?P<scheduled>{_DAY_WEEK})(?P<meeting_span>{_SPAN}),其中,电话会议和上证路演中心音频直播时间为{_SPAN},上证路演中心网络互动时间为{_SPAN}。",
        rf"投资者可于{_DAY_WEEK}至[0-9]{{1,2}}月[0-9]{{1,2}}日\(星期[一二三四五六日]\)16:00前通过电话会议预报名系统或登录上证路演中心网站首页点击“提问预征集”栏目进行提问。",
        re.escape(common),
        rf"{re.escape(issuer)}\(简称“公司”\)将于{_DATE}发布公司{_REPORTS}。",
        rf"为便于广大投资者更全面、深入地了解{_AUDIENCE}经营成果、财务状况,公司计划于{_DATE}举行{re.escape(topic)}业绩说明会,就投资者普遍关注的问题进行交流。",
        rf"一、说明会类型本次业绩说明会将采取两种方式召开,分别为电话会议及上证路演中心音频直播结合网络互动,公司将针对{_FISCAL}经营成果及财务指标的具体情况与投资者进行互动交流和沟通,在信息披露允许的范围内就投资者普遍关注的问题进行回答。",
        rf"二、说明会召开的方式、时间\(一\)会议召开方式:{re.escape(mode)}\(二\)会议召开时间:{_DAY_WEEK}{_SPAN},其中,电话会议和上证路演中心音频直播时间为{_SPAN},上证路演中心网络互动时间为{_SPAN}。",
        r"三、参加人员参加本次会议的人员:(?:公司)?(?:董事长兼总裁|董事会秘书|独立董事|投资者关系部总经理|证券事务代表)[\u4e00-\u9fff]{2,4}(?:先生|女士)(?:、(?:独立董事|董事会秘书|投资者关系部总经理|证券事务代表)[\u4e00-\u9fff]{2,4}(?:先生|女士))*等。",
        r"四、投资者参加方式本次投资者说明会将采取两种方式召开,分别为电话会议及上证路演中心音频直播结合网络互动,投资者参加方式如下:\(一\)电话会议路径1:登录https://s\.comein\.cn/[a-z0-9]+或扫描下方二维码进行预报名。",
        r"路径2:登录公司官网\(https://www\.[a-z0-9.-]+/?\),通过“投资者关系”--“投资者服务”--“业绩会议邀请”,获取参会电话号码和会议密码。",
        r"路径3:微信搜索“[\u4e00-\u9fff]{2,20}投资者关系”公众号,通过业绩会议邀请,获取参会电话号码和会议密码。",
        rf"投资者可于{_DATE}至[0-9]{{1,2}}月[0-9]{{1,2}}日16:00前进行预报名。",
        r"因会议当天拨入人数较多且集中,提前进行预报名有助于您快速拨入会议,减少等待时间。",
        r"同时您也可以在预报名系统中填写您关注的问题,公司将在说明会上对投资者普遍关注的问题进行回答。",
        r"\(二\)上证路演中心音频直播结合网络互动1、投资者可通过互联网登录上证路演中心\(https://roadshow\.sseinfo\.com/\),在线参与本次业绩说明会。",
        rf"2、投资者可于{_DAY_WEEK}至[0-9]{{1,2}}月[0-9]{{1,2}}日\(星期[一二三四五六日]\)16:00前登录上证路演中心网站首页,点击“提问预征集”栏目\(https://roadshow\.sseinfo\.com/preCallQa\),根据活动时间,选中本次活动向公司提问,公司将在说明会上对投资者普遍关注的问题进行回答。",
        r"五、联系电话及邮箱联系部门:公司董事会办公室联系电话:\([0-9]{3,4}\)[0-9]{7,8}电子邮箱:[a-z0-9._%+-]+@[a-z0-9.-]+六、其他事项本次业绩说明会召开后,投资者可以通过上证路演中心\(https://roadshow\.sseinfo\.com/\)查看本次业绩说明会的召开情况及主要内容。",
    )
    matches = [_match(pattern, sentence) for pattern, sentence in zip(patterns, sentences)]
    year = int(topic[:4])
    if topic.endswith("第三季度"):
        expected_report = f"{year}年第三季度报告"
        expected_audience = f"公司{year}年第三季度"
        expected_fiscal = f"{year}年第三季度"
    elif topic.endswith("半年度"):
        expected_report = f"{year}年半年度报告"
        expected_audience = f"公司{year}年上半年度"
        expected_fiscal = f"{year}年半年度"
    else:
        current = int(re.search(r"暨(20[0-9]{2})年第一季度", topic)[1])
        if current != year + 1:
            raise ValueError("INVESTOR_MEETING_NOTICE_PERIOD_CONFLICT")
        expected_report = f"{year}年年度报告及{current}年第一季度报告"
        expected_audience = "公司"
        expected_fiscal = f"{year}年度及{current}年第一季度的"
    if (f"发布公司{expected_report}。" not in sentences[4]
            or f"了解{expected_audience}经营成果、财务状况" not in sentences[5]
            or f"针对{expected_fiscal}经营成果及财务指标" not in sentences[6]):
        raise ValueError("INVESTOR_MEETING_NOTICE_PERIOD_CONFLICT")
    weekday_names = "一二三四五六日"
    for day_text, weekday in re.findall(rf"({_DATE})\(星期([一二三四五六日])\)", body):
        if weekday_names[date.fromisoformat(_day(day_text)).weekday()] != weekday:
            raise ValueError("INVESTOR_MEETING_NOTICE_WEEKDAY_CONFLICT")
    scheduled = _day(matches[1]["scheduled"].split("(", 1)[0])
    repeated_schedule = re.search(rf"会议召开时间:({_DAY_WEEK})({_SPAN}),其中", sentences[7])
    if (repeated_schedule is None or _day(repeated_schedule[1].split("(", 1)[0]) != scheduled
            or repeated_schedule[2] != matches[1]["meeting_span"]):
        raise ValueError("INVESTOR_MEETING_NOTICE_DATE_CONFLICT")
    preregistration = []
    for index in (2, 12, 16):
        start = re.search(_DATE, sentences[index])
        end = re.search(r"至([0-9]{1,2})月([0-9]{1,2})日(?:\(星期[一二三四五六日]\))?16:00前", sentences[index])
        if start is None or end is None:
            raise ValueError("INVESTOR_MEETING_NOTICE_PROCEDURE_CONFLICT")
        start_day = date.fromisoformat(_day(start[0]))
        end_day = date(start_day.year, int(end[1]), int(end[2]))
        preregistration.append((start_day, end_day))
    if (len(set(preregistration)) != 1 or preregistration[0][0] > preregistration[0][1]
            or preregistration[0][1] > date.fromisoformat(scheduled)):
        raise ValueError("INVESTOR_MEETING_NOTICE_PROCEDURE_CONFLICT")
    if (scheduled != _day(re.search(_DATE, sentences[4])[0])
            or scheduled != _day(re.search(_DATE, sentences[5])[0])
            or scheduled != _day(re.search(_DATE, sentences[7])[0])
            or scheduled < _day(footer["signed"])):
        raise ValueError("INVESTOR_MEETING_NOTICE_DATE_CONFLICT")
    return dict(schema_version=SCHEMA, event_type="REPORTED_EARNINGS_BRIEFING_NOTICE",
        symbol=symbol, issuer_name=issuer, published_date=_day(footer["signed"]),
        effective_date=None, topic=topic, scheduled_date=scheduled,
        scheduled_time=matches[1]["meeting_span"], document_signed_date=_day(footer["signed"]),
        preregistration_start=preregistration[0][0].isoformat(),
        preregistration_deadline=preregistration[0][1].isoformat() + "T16:00:00+08:00",
        meeting_mode="PHONE_AND_SSE_AUDIO_NETWORK_INTERACTION",
        registration_procedure="PHONE_PREREGISTRATION_OR_SSE_QUESTION_PRECOLLECTION",
        summary=f"拟于{scheduled}召开{topic}业绩说明会，投资者可预报名或预征集提问。",
        implication="仅供核对会议安排和后续披露；不构成已召开或新业绩事实。",
        affected_model_fields=[],
        limitations=["会议通知不证明会议实际召开或财务结果。",
            "不证明无重大影响、股本连续性或模型输入变更。"],
        actual_meeting_held=False, actual_earnings_verified=False, no_material_effect_proven=False,
        share_capital_continuity_proven=False, model_inputs_changed=False,
        parsing_scope="FULL_RECOGNIZED_ORIGINAL", all_originals_parsed=True,
        physical_pages=list(range(1, len(pages) + 1)),
        evidence_excerpts=(original.evidence(sentences[0], "issuer_and_heading")
            + original.evidence(sentences[1], "scheduled_meeting")
            + original.evidence(sentences[5], "topic_and_purpose")
            + original.evidence(footer[0], "issuer_and_signed_date")),
        formal_eligibility=False, action="no_order")
