"""Year-named employee-plan purchases; event-local facts, never capital continuity."""
from datetime import date
from decimal import Decimal, localcontext
import re
import unicodedata

from .operating_event_terms import _Original, _day, _GUARANTEE, _PUBLICATION_DATE

VERSION = "plan-market-purchase-v2"
DAY = r"20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日"
NUMBER = r"(?:[1-9][0-9]{0,2}(?:,[0-9]{3})+|[1-9][0-9]*)"
MONEY = NUMBER + r"(?:\.[0-9]+)?"


def parse_plan_market_purchase_v2(pages, *, symbol):
    """Consume complete originals; caller binds hash, URL and publication date.

    Supports the retained 1225578520 layout, including its summary table and
    full operative prose. Unknown extra clauses are rejected, not discarded.
    """
    if not isinstance(symbol, str) or not re.fullmatch(r"[0-9]{6}", symbol):
        raise ValueError("PLAN_PURCHASE_V2_SYMBOL_REQUIRED")
    original = _Original(pages)
    guarantee = unicodedata.normalize("NFKC", _GUARANTEE)
    header = re.fullmatch(
        r"证券代码:(?P<symbol>[0-9]{6})证券简称:[^:]{1,30}公告编号:临"
        r"(?P<year>20[0-9]{2})-(?P<number>[0-9]{3})(?P<issuer>[\u4e00-\u9fff]{2,80}股份有限公司)"
        r"关于(?P<plan>(?P<plan_year>20[0-9]{2})年持股计划\(第[一二三四五六七八九十]+期\))完成股票购买的公告"
        + re.escape(guarantee) + r"(?P<body>.+)特此公告(?P=issuer)董事会"
        + _PUBLICATION_DATE.format(name="published"), original.text)
    if header is None or header["symbol"] != symbol:
        raise ValueError("PLAN_PURCHASE_V2_FULL_IDENTITY_REQUIRED")
    published = _day(header["published"])
    if published[:4] != header["year"] or int(header["plan_year"]) > int(header["year"]):
        raise ValueError("PLAN_PURCHASE_V2_YEAR_CONFLICT")
    issuer, plan, year = map(re.escape, (header["issuer"], header["plan"], header["plan_year"]))
    body = header["body"]
    # Exact body contract excludes issuance, subscription, transfer, cancellation
    # and arbitrary appended prose even if the purchase sentence itself matches.
    pattern = (
        r"重要内容提示:员工持股计划草案披露时间及公告名称时间:(?P<draft>" + DAY + r")"
        r"公告名称:《" + issuer + year + r"年持股计划\(草案\)》"
        r"购买完成时间(?P<summary_date>20[0-9]{2}-[0-9]{2}-[0-9]{2})"
        r"购买价格、数量及占总股本比例购买价格:(?P<summary_price>[0-9]+\.[0-9]+)元/股"
        r"购买数量:(?P<summary_shares>" + NUMBER + r")股,占总股本比例:(?P<summary_ratio>[0-9]+\.[0-9]+)%"
        r"一、本期员工持股计划基本情况" + issuer + r'\(简称“公司”\)分别于(?P<board>' + DAY + r")、"
        r"(?P<meeting>" + DAY + r")召开了第[一二三四五六七八九十]+届董事会临时会议及"
        + year + r"年第一次临时股东大会,审议通过了《关于<" + issuer + year
        + r"年持股计划\(草案\)>及其摘要的议案》\(简称“持股计划”\)和《" + issuer + year
        + r"年持股计划管理规则\(草案\)》等议案。公司于(?P<tranche>" + DAY + r")召开了"
        r"第[一二三四五六七八九十]+届董事会第[一二三四五六七八九十]+次会议,审议通过了《公司"
        + plan + r"》等议案。具体内容详见公司刊登于上海证券交易所网站的相关公告。"
        r"二、本期员工持股计划完成股票购买的情况根据《关于上市公司实施员工持股计划试点的指导意见》及"
        r"《上海证券交易所上市公司自律监管指引第1号——规范运作》等要求,现将公司" + plan
        + r"实施进展情况公告如下:公司" + plan + r"已开立股票账户和证券资金托管账户。"
        r"(?P<operative>截至(?P<completed>" + DAY + r"),公司通过上海证券交易所证券交易系统购买公司股票"
        r"(?P<shares>" + NUMBER + r")股,成交金额(?P<total>" + MONEY + r")元\(不含交易费用\),"
        r"占公司总股本的比例为(?P<ratio>[0-9]+\.[0-9]+)%,成交均价为(?P<average>[0-9]+\.[0-9]+)元/股,公司"
        + plan + r"标的股票的购买已全部完成。)"
        r"三、本期员工持股计划后续安排根据公司持股计划的相关规定,本期持股计划股票的锁定期为12个月。"
        r"公司将持续关注持股计划的实施进展情况,并按照相关法律法规的要求及时履行信息披露义务。"
    )
    row = re.fullmatch(pattern, body)
    if row is None:
        raise ValueError("PLAN_PURCHASE_V2_METHOD_OR_COMPLETE_TERMS_UNSUPPORTED")
    completed = _day(row["completed"])
    quantity = int(row["shares"].replace(",", ""))
    total = Decimal(row["total"].replace(",", ""))
    average, ratio = Decimal(row["average"]), Decimal(row["ratio"])
    timeline = [_day(row[k]) for k in ("board", "draft", "meeting", "tranche")]
    if (date.fromisoformat(row["summary_date"]).isoformat() != completed
            or not timeline[0] <= timeline[1] <= timeline[2] <= timeline[3] <= completed <= published
            or timeline[0][:4] != header["plan_year"]
            or quantity != int(row["summary_shares"].replace(",", ""))
            or average != Decimal(row["summary_price"]) or ratio != Decimal(row["summary_ratio"])
            or not 0 < ratio <= 100 or total <= 0 or average <= 0):
        raise ValueError("PLAN_PURCHASE_V2_SUMMARY_OR_DATE_CONFLICT")
    with localcontext() as context:
        context.prec = 60
        tolerance = Decimal(5).scaleb(average.as_tuple().exponent - 1)
        if abs(total / quantity - average) > tolerance:
            raise ValueError("PLAN_PURCHASE_V2_ARITHMETIC_CONFLICT")
    evidence = original.evidence(header[0].split(guarantee)[0], "issuer_code_and_heading")
    evidence += original.evidence(row["operative"], "plan_exchange_market_purchase_completion")
    evidence += original.evidence(header["issuer"] + "董事会" + header["published"], "issuer_and_publication_date")
    return dict(parser_version=VERSION, symbol=symbol, issuer_name=header["issuer"],
        announcement_number=header["year"] + "-" + header["number"],
        published_date=published, effective_date=completed,
        event_type="PLAN_SECONDARY_MARKET_SHARE_PURCHASE_COMPLETED",
        terms=dict(plan_name=header["plan"], completion_date=completed,
            purchase_method="EXCHANGE_SECURITIES_TRADING_SYSTEM_EXISTING_SHARES",
            exchange="上海证券交易所", purchased_shares=quantity, paid_cny=str(total),
            average_price_cny_per_share=str(average), disclosed_total_share_percent=str(ratio),
            issued_share_effect="NO_ISSUANCE_OR_CANCELLATION_IN_THIS_PURCHASE_EVENT"),
        summary=f"{header['plan']}已于{completed}通过交易所证券交易系统购买已有股票{quantity}股。",
        implication="本次购买不发行或注销股份；其他行动与资金影响须独立核验。",
        affected_model_fields=["cash", "ordinary_shares"],
        limitations=["只证明本次已有股份购买，不证明全窗口股本连续性、母公司实际资金来源或材料性通过。",
                     "公告日期、身份和原件hash须由调用方绑定；不得据此增减发行总股数。"],
        evidence_excerpts=evidence, physical_pages=sorted({e["physical_page"] for e in evidence}),
        action="no_order")
