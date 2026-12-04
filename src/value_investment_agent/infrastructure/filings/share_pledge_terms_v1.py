"""Bounded shareholder pledge tables; never issuer financing or share continuity."""
from decimal import Decimal, localcontext
import re
import unicodedata

from .operating_event_terms import _Original, _day, _GUARANTEE, _PUBLICATION_DATE

VERSION = "share-pledge-terms-v1"
N = r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[0-9]+)"
P = r"[0-9]+\.[0-9]{2}"
D = r"20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日"
NO_FOLLOWUP = "本次解除质押的股份暂无后续质押计划。未来如有变动,公司将按照相关要求及时履行信息披露义务。"
PURPOSE = "本次质押股份不涉及用作重大资产重组业绩补偿等事项的担保或其他保障用途的情况。"


def _fail(reason):
    raise ValueError("SHARE_PLEDGE_" + reason)


def parse_share_pledge_terms(pages, *, symbol):
    """Complete extracted pages; caller verifies original hash, URL and date.

    One named holder, ordinary unrestricted pledge rows, release tables and
    reconciled cumulative balances. Unknown additions or dispositions reject.
    """
    if not isinstance(symbol, str) or not re.fullmatch(r"[0-9]{6}", symbol):
        _fail("SYMBOL_REQUIRED")
    original = _Original(pages)
    guarantee = unicodedata.normalize("NFKC", _GUARANTEE)
    header = re.fullmatch(
        r"证券代码:(?P<code>[0-9]{6})证券简称:[^:]{1,30}公告编号:临"
        r"(?P<year>20[0-9]{2})-(?P<number>[0-9]{3})(?P<issuer>[\u4e00-\u9fff]{2,80}股份有限公司)"
        r"关于股东股份(?P<kind>解除质押及再质押的|质押及解除质押的|解除质押|质押)公告"
        + re.escape(guarantee) + r"(?P<body>.+)特此公告(?P=issuer)董事会"
        + _PUBLICATION_DATE.format(name="published"), original.text)
    if header is None or header["code"] != symbol:
        _fail("FULL_ISSUER_IDENTITY_REQUIRED")
    published = _day(header["published"])
    if published[:4] != header["year"]:
        _fail("ANNOUNCEMENT_YEAR_CONFLICT")
    kind = header["kind"]
    mode = {"质押": "PLEDGE", "解除质押": "RELEASE", "质押及解除质押的": "PLEDGE_THEN_RELEASE",
            "解除质押及再质押的": "RELEASE_THEN_REPLEDGE"}[kind]
    body = header["body"]
    summary = re.match(
        r"重要内容提示:[\uf06c•●]?"
        r"(?P<holder>[\u4e00-\u9fff]{2,60}(?:公司))持有" + re.escape(header["issuer"])
        + r"\(简称“公司”\)股份(?P<held>" + N + r")股,占公司总股本的(?P<holding_pct>" + P + r")%"
        + (r",所持公司股份累计质押数量\(含本次\)" if mode == "PLEDGE" else
           r"。本次" + {"RELEASE": "解除质押", "PLEDGE_THEN_RELEASE": "股份质押及解除质押",
                         "RELEASE_THEN_REPLEDGE": "解除质押及再质押"}[mode]
           + r"后,(?P=holder)所持公司股份累计质押数量")
        + r"(?P<after>" + N + r")股,占其持股总数的(?P<after_pct>" + P + r")%。"
        r"公司于(?P<notified>" + D + r")接到股东(?P=holder)函告,获悉其所持有本公司的部分股份"
        + {"PLEDGE": "被质押", "RELEASE": "解除质押", "PLEDGE_THEN_RELEASE": "质押及解除质押",
           "RELEASE_THEN_REPLEDGE": "解除质押及再质押"}[mode]
        + r",具体(?:情况|事项)如下:", body)
    if summary is None:
        _fail("SUMMARY_OR_HOLDER_REQUIRED")
    holder = summary["holder"]
    held = Decimal(summary["held"].replace(",", ""))
    after = Decimal(summary["after"].replace(",", ""))
    notified = _day(summary["notified"])
    if not 0 < held or not 0 <= after <= held or notified > published:
        _fail("SUMMARY_ARITHMETIC_OR_DATE_CONFLICT")
    rest = body[summary.end():]
    evidence = original.evidence(original.text.split(guarantee)[0], "issuer_code_and_heading")
    evidence += original.evidence(summary[0], "holder_summary_and_notification")
    denominator_constraints = [(held, Decimal(summary["holding_pct"]))]
    actions = []
    release_remaining = None

    def consume(pattern, label):
        nonlocal rest
        match = re.match(pattern, rest)
        if match is None:
            _fail(label + "_LAYOUT_UNSUPPORTED")
        evidence.extend(original.evidence(match[0], label))
        rest = rest[match.end():]
        return match

    def amount(text):
        return Decimal(text.replace(",", ""))

    def ratio(shares, percent):
        with localcontext() as ctx:
            ctx.prec = 60
            if abs(shares / held * 100 - Decimal(percent)) > Decimal("0.005"):
                _fail("HOLDER_PERCENT_CONFLICT")

    ratio(after, summary["after_pct"])

    def release(section):
        nonlocal release_remaining, rest
        row = consume(re.escape(section) + r"股东名称" + re.escape(holder)
            + r"本次解质股份(?P<shares>" + N + r")股占其所持股份比例(?P<pct>" + P + r")%"
            r"占公司总股本比例(?P<total_pct>" + P + r")%解质时间(?P<day>" + D + r")"
            r"持股数量(?P<held>" + N + r")股持股比例(?P<held_pct>" + P + r")%"
            r"剩余被质押股份数量(?P<remaining>" + N + r")股剩余被质押股份数量占其所持股份比例(?P<remaining_pct>" + P + r")%"
            r"剩余被质押股份数量占公司总股本比例(?P<remaining_total_pct>" + P + r")%", "release_table")
        shares, release_remaining = amount(row["shares"]), amount(row["remaining"])
        day = _day(row["day"])
        if (not 0 < shares <= held or not 0 <= release_remaining <= held or day > notified
                or amount(row["held"]) != held or row["held_pct"] != summary["holding_pct"]):
            _fail("RELEASE_TERMS_CONFLICT")
        ratio(shares, row["pct"]); ratio(release_remaining, row["remaining_pct"])
        denominator_constraints.extend([(shares, Decimal(row["total_pct"])),
                                       (release_remaining, Decimal(row["remaining_total_pct"]))])
        actions.append(dict(kind="RELEASE", shares=str(shares), effective_date=day))
        if mode != "RELEASE_THEN_REPLEDGE":
            consume(re.escape(NO_FOLLOWUP), "no_followup_plan_statement")

    def pledge(section):
        consume(re.escape(section) + r"股东名称是否为控股股东本次质押股数\(股\)"
            r"是否为限售股\(如是,注明限售类型\)是否补充质押质押起始日质押到期日质权人"
            r"占其所持股份比例\(%\)占公司总股本比例\(%\)质押融资资金用途", "pledge_header")
        quantities, holder_pcts, total_pcts = [], [], []
        while rest.startswith(holder):
            row = consume(re.escape(holder) + r"(?P<controller>否|是)(?P<shares>" + N + r")否(?P<supplement>否|是)"
                r"(?P<start>" + D + r")(?P<end>" + D + r")(?P<pledgee>[\u4e00-\u9fff]{2,80}公司)"
                r"(?P<pct>" + P + r")(?P<total_pct>" + P + r")生产经营", "pledge_row")
            shares = amount(row["shares"]); start, end = _day(row["start"]), _day(row["end"])
            if not 0 < shares <= held or not start <= notified or not start < end:
                _fail("PLEDGE_TERMS_CONFLICT")
            ratio(shares, row["pct"])
            quantities.append(shares); holder_pcts.append(Decimal(row["pct"])); total_pcts.append(Decimal(row["total_pct"]))
            denominator_constraints.append((shares, Decimal(row["total_pct"])))
            actions.append(dict(kind="SUPPLEMENTAL_PLEDGE" if row["supplement"] == "是" else "PLEDGE",
                shares=str(shares), effective_date=start, maturity=end, pledgee=row["pledgee"],
                controlling_holder=row["controller"] == "是", restricted_shares=False,
                supplemental_pledge=row["supplement"] == "是", stated_use="生产经营"))
        total = consume(r"合计/(?P<shares>" + N + r")/////(?P<pct>" + P + r")(?P<total_pct>" + P + r")/", "pledge_total")
        if not quantities or amount(total["shares"]) != sum(quantities):
            _fail("PLEDGE_TOTAL_CONFLICT")
        ratio(sum(quantities), total["pct"])
        denominator_constraints.append((sum(quantities), Decimal(total["total_pct"])))
        consume(r"(?:2、|二、)" + re.escape(PURPOSE), "stated_collateral_purpose")

    if mode == "RELEASE":
        release("")
    elif mode == "PLEDGE":
        pledge("一、本次股份质押基本情况")
    elif mode == "PLEDGE_THEN_RELEASE":
        pledge("一、股份质押情况1、本次股份质押基本情况")
        release("二、股份解除质押情况")
    else:
        release("一、股份解除质押情况")
        pledge("二、股份质押情况1、本次股份质押基本情况")
    pledged = sum(Decimal(a["shares"]) for a in actions if a["kind"] != "RELEASE")
    released = sum(Decimal(a["shares"]) for a in actions if a["kind"] == "RELEASE")
    pledge_dates = [a["effective_date"] for a in actions if a["kind"] != "RELEASE"]
    release_dates = [a["effective_date"] for a in actions if a["kind"] == "RELEASE"]
    if ((mode == "PLEDGE_THEN_RELEASE" and max(pledge_dates) > min(release_dates))
            or (mode == "RELEASE_THEN_REPLEDGE" and max(release_dates) > min(pledge_dates))):
        _fail("ACTION_DATE_ORDER_CONFLICT")
    if len({a["controlling_holder"] for a in actions if a["kind"] != "RELEASE"}) > 1:
        _fail("CONTROLLING_HOLDER_CONFLICT")
    before = after - pledged + released
    if mode != "RELEASE":
        cumulative = consume(r"(?:三、|3、)股东累计质押股份情况截至(?P<asof>公告披露日|" + D + r"),"
            + re.escape(holder) + r"累计质押股份情况如下:股东名称持股数量\(股\)持股比例\(%\)"
            r"本次(?:解除质押及再质押|质押及解除质押|质押)前累计质押数量\(股\)"
            r"本次(?:解除质押及再质押|质押及解除质押|质押)后累计质押数量\(股\)"
            r"占其所持股份比例\(%\)占公司总股本比例\(%\)已质押股份情况未质押股份情况"
            r"已质押股份中限售股份数量\(股\)已质押股份中冻结股份数量\(股\)"
            r"未质押股份中限售股份数量\(股\)未质押股份中冻结股份数量\(股\)"
            + re.escape(holder) + r"(?P<values>(?P<held>" + N + r")(?P<held_pct>" + P + r")"
            r"(?P<before>" + N + r")(?P<after>" + N + r")(?P<after_pct>" + P + r")(?P<total_pct>" + P + r")0000)合计(?P=values)", "cumulative_table")
        if (amount(cumulative["held"]) != held or cumulative["held_pct"] != summary["holding_pct"]
                or amount(cumulative["before"]) != before or amount(cumulative["after"]) != after
                or cumulative["after_pct"] != summary["after_pct"]
                or (cumulative["asof"] != "公告披露日" and _day(cumulative["asof"]) != notified)):
            _fail("CUMULATIVE_ROLLFORWARD_CONFLICT")
        denominator_constraints.append((after, Decimal(cumulative["total_pct"])))
    if (rest or not 0 <= before <= held or
            (release_remaining is not None and release_remaining != (before - released if mode == "RELEASE_THEN_REPLEDGE" else after))):
        _fail("REMAINING_TERMS_OR_ROLLFORWARD_CONFLICT")
    # Intersect rounded-percentage ranges only to detect contradiction. Never
    # publish the inferred denominator as an exact issuer share count.
    with localcontext() as ctx:
        ctx.prec = 60
        lower, upper = Decimal(0), Decimal("Infinity")
        for shares, pct in denominator_constraints:
            if not 0 < pct <= 100:
                _fail("TOTAL_SHARE_PERCENT_INVALID")
            lower = max(lower, shares * 100 / (pct + Decimal("0.005")))
            if pct > Decimal("0.005"):
                upper = min(upper, shares * 100 / (pct - Decimal("0.005")))
        if lower > upper:
            _fail("TOTAL_SHARE_PERCENT_CONFLICT")
    evidence += original.evidence(header["issuer"] + "董事会" + header["published"], "issuer_and_publication_date")
    return dict(parser_version=VERSION, event_type="REPORTED_SHAREHOLDER_PLEDGE_MOVEMENTS",
        symbol=symbol, issuer_name=header["issuer"], announcement_number=header["year"] + "-" + header["number"],
        published_date=published, effective_date=max(a["effective_date"] for a in actions),
        terms=dict(holder=holder, held_shares=str(held), holding_percent=summary["holding_pct"],
            notified_date=notified, pledged_before=str(before), pledged_after=str(after),
            opening_pledged_balance_derived=mode == "RELEASE", movements=actions,
            transaction_scope="SHAREHOLDER_ENCUMBRANCE_NOT_ISSUER_CAPITAL_ACTION",
            issuer_share_count_change_verified=False, issuer_cash_received_verified=False),
        summary=f"股东{holder}披露{len(actions)}笔股份质押或解质押变动。",
        implication="持有人权利负担变化；不证明发行人发行、注销、借款到账或全区间股本不变。",
        limitations=["仅支持本公告完整受支持条款；未知附加条款拒绝。",
                     "持有人融资用途不是发行人收现；百分比不得反推精确登记股数。",
                     "调用方须绑定原件hash、官方身份及披露日；材料性和连续性保持独立。"],
        affected_model_fields=[], evidence_excerpts=evidence,
        physical_pages=sorted({e["physical_page"] for e in evidence}), action="no_order")
