"""Complete bounded holder-plan meeting and committee replacement notices."""

import re
from decimal import Decimal

from .operating_event_terms import _GUARANTEE, _Original, _PUBLICATION_DATE, _day, _match

VERSION = "holder-governance-terms-v1"
_PLAN = r"(?:20[0-9]{2}年持股计划\(第[一二三四五六七八九十]+期\)|第[一二三四五六七八九十]+期长期服务计划)"
_BASE = r"(?:20[0-9]{2}年持股计划|长期服务计划)"
_NUM = r"[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?"
_DATE = r"20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日"


def parse_holder_governance_terms(pages, *, symbol):
    """Classify only fully recognized holder governance prose, not issuer capital."""
    if not isinstance(symbol, str) or not re.fullmatch(r"[0-9]{6}", symbol):
        raise ValueError("HOLDER_GOVERNANCE_EXPECTED_SYMBOL_REQUIRED")
    original = _Original(pages, max_pages=2, max_chars=10000)
    text = original.text
    outer = _match(
        r"证券代码:(?P<code>[0-9]{6})证券简称:[^:]{1,30}公告编号:临"
        r"(?P<year>20[0-9]{2})-(?P<number>[0-9]{3})"
        r"(?P<issuer>[\u4e00-\u9fff]{2,70}股份有限公司)"
        r"(?P<title>" + _PLAN + r"第二次持有人会议决议公告|"
        r"关于补选" + _BASE + r"管理委员会委员的公告)"
        + re.escape(_GUARANTEE) + r"(?P<body>.+)特此公告(?P=issuer)"
        r"(?P<board>董事会)?" + _PUBLICATION_DATE.format(name="published"), text)
    if outer["code"] != symbol or text.count("证券代码:") != 1:
        raise ValueError("HOLDER_GOVERNANCE_ISSUER_MISMATCH")
    published = _day(outer["published"])
    if published[:4] != outer["year"]:
        raise ValueError("HOLDER_GOVERNANCE_DATE_INVALID")
    issuer, title = outer["issuer"], outer["title"]
    prefix = re.escape(issuer) + r"\(简称“公司”\)"
    if title.endswith("第二次持有人会议决议公告"):
        if outer["board"] is not None:
            raise ValueError("HOLDER_GOVERNANCE_FOOTER_LAYOUT_UNSUPPORTED")
        plan = title.removesuffix("第二次持有人会议决议公告")
        base = "长期服务计划" if "长期服务计划" in plan else plan.split("(", 1)[0]
        kind = "长期服务计划" if base == "长期服务计划" else "持股计划"
        body = _match(
            prefix + re.escape(plan) + r"第二次持有人会议依照《" + re.escape(issuer)
            + re.escape(base) + r"》《" + re.escape(issuer) + re.escape(base)
            + r"管理规则》的有关规定,于(?P<meeting>" + _DATE + r")以通讯方式召开。"
            r"会议应当出席的持有人共(?P<expected>[0-9]+)人,实际出席会议的持有人共"
            r"(?P<attended>[0-9]+)人,代表" + re.escape(plan) + r"份额(?P<represented>"
            + _NUM + r")份。本次" + re.escape(kind) + r"持有人会议由管理委员会负责召集,"
            r"会议符合《关于上市公司实施员工持股计划试点的指导意见》等有关规定,合法有效。"
            r"会议审议并通过了以下议案,形成如下决议:审议并通过了《公司"
            + re.escape(base) + r"持有人日常管理办法》。表决结果:同意份额(?P<for>"
            + _NUM + r")份,占出席会议所有持有人所持份额的(?P<percent>"
            + _NUM + r")%;反对份额(?P<against>" + _NUM
            + r")份;弃权份额(?P<abstain>" + _NUM + r")份。", outer["body"])
        represented = Decimal(body["represented"].replace(",", ""))
        for_votes = Decimal(body["for"].replace(",", ""))
        against = Decimal(body["against"].replace(",", ""))
        abstain = Decimal(body["abstain"].replace(",", ""))
        if (not 0 < int(body["attended"]) <= int(body["expected"]) or represented <= 0
                or for_votes + against + abstain != represented
                or Decimal(body["percent"].replace(",", "")) !=
                for_votes / represented * 100):
            raise ValueError("HOLDER_GOVERNANCE_VOTE_NOT_RECONCILED")
        meeting_date = _day(body["meeting"])
        terms = dict(expected_holders=int(body["expected"]), attended_holders=int(body["attended"]),
                     represented_plan_units=body["represented"], votes_for=body["for"],
                     votes_against=body["against"], votes_abstain=body["abstain"],
                     vote_percent=body["percent"], resolution="HOLDER_DAILY_MANAGEMENT_RULES_ADOPTED")
        event_type = "HOLDER_PLAN_MEETING_RESOLUTION"
    else:
        if outer["board"] != "董事会":
            raise ValueError("HOLDER_GOVERNANCE_FOOTER_LAYOUT_UNSUPPORTED")
        base = title.removeprefix("关于补选").removesuffix("管理委员会委员的公告")
        kind = "长期服务计划" if base == "长期服务计划" else "持股计划"
        body = _match(
            prefix + re.escape(base) + r"于(?P<meeting>" + _DATE
            + r")召开了持有人会议,审议并通过了关于补选公司" + re.escape(base)
            + r"管理委员会委员的议案。公司" + re.escape(base)
            + r"管理委员会委员(?P<retired>[\u4e00-\u9fff]{2,5})女士因到龄退休,辞去管理委员会委员职务。"
            r"为保障" + re.escape(kind) + r"后续工作的顺利开展,补选"
            r"(?P<appointed>[\u4e00-\u9fff]{2,5})先生为" + re.escape(kind)
            + r"管理委员会委员,任期与各期" + re.escape(kind)
            + r"存续期一致。其他管理委员会委员不变。本次补选符合"
            r"《关于上市公司实施员工持股计划试点的指导意见》"
            r"《上海证券交易所上市公司自律监管指引第1号——规范运作》及公司"
            + re.escape(kind) + r"相关文件等规定,审议程序合法合规。"
            r"公司将严格按照相关法律法规的要求持续履行信息披露义务。", outer["body"])
        meeting_date = _day(body["meeting"])
        terms = dict(retired_member=body["retired"], appointed_member=body["appointed"],
                     appointed_term="SAME_AS_PLAN_DURATION", other_members_unchanged=True,
                     resolution="HOLDER_COMMITTEE_REPLACEMENT_APPROVED")
        event_type = "HOLDER_PLAN_COMMITTEE_REPLACEMENT"
        plan = base
    if meeting_date > published:
        raise ValueError("HOLDER_GOVERNANCE_DATE_INVALID")
    return dict(parser_version=VERSION, parsing_scope="COMPLETE_SUPPORTED_ORIGINAL",
                all_originals_parsed=True, event_type=event_type, symbol=symbol,
                issuer_name=issuer, announcement_number=outer["year"] + "-" + outer["number"],
                plan_name=plan, meeting_date=meeting_date, published_date=published,
                terms=terms, rights_scope="HOLDER_PLAN_ONLY", issuer_financing_cny=None,
                issued_share_change=None, affected_model_fields=None,
                model_impact_assessed=False, action="no_order",
                limitations=["仅分类本公告的持有人计划治理事项；不推断整体模型无影响。"],
                evidence_excerpts=[dict(field="complete_original", physical_page=page,
                                        text=raw) for page, raw in enumerate(pages, 1)],
                physical_pages=list(range(1, len(pages) + 1)))
