"""Bounded parent guarantee progress: signed limits, never financing cash."""

from decimal import Decimal
import re

from .operating_event_terms import _Original
from .parent_guarantee_event import _publication

VERSION = "parent-guarantee-progress-v2"
_AMOUNT = r"(?P<amount>[0-9]+(?:\.[0-9]+)?)亿(?P<currency>元人民币|美元|港元|欧元|澳大利亚元)"
_CAP = (r"(?:担保最高债务本金|担保债务最高本金余额|担保债务金额|担保债务本金|"
        r"担保债务最高本金|担保授信额度|担保授信总额|担保最高本金限额)"
        r":(?:合计不超过|不超过)?" + _AMOUNT)
_OVERVIEW_CAP = (r"提供连带责任保证担保,"
                 r"(?:担保最高债务本金|担保债务最高本金余额|担保金额|担保授信总额|"
                 r"担保最高本金限额|担保债务本金余额)"
                 r"(?:为|合计不超过|不超过)" + _AMOUNT)
_DATE = r"(?:20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日|二[〇○零一二三四五六七八九]{3}年[一二三四五六七八九十]{1,3}月[一二三四五六七八九十]{1,3}日)"


def _one(pattern, text, error="PARENT_GUARANTEE_TERM_MISSING_OR_AMBIGUOUS"):
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise ValueError(error)
    return matches[0]


def _money(match):
    amount = Decimal(match["amount"])
    if amount <= 0:
        raise ValueError("PARENT_GUARANTEE_NONPOSITIVE_LIMIT")
    return dict(amount_cny=str(amount * 100000000) if match["currency"] == "元人民币" else None,
                amount_100m=str(amount), currency=match["currency"])


def _evidence(original, start, end, field):
    points = original.positions[start:end]
    if not points:
        raise ValueError("PARENT_GUARANTEE_EMPTY_EVIDENCE")
    result = []
    for page_no in sorted({number for number, _ in points}):
        offsets = [offset for number, offset in points if number == page_no]
        result.append(dict(field=field, physical_page=page_no,
                           text=original.pages[page_no - 1][min(offsets):max(offsets) + 1]))
    return result


def _unparsed_sections(original, spans):
    """Expose every unclassified chapter verbatim with normalized offsets and pages."""
    result = []
    for name, start, end in spans:
        if end <= start:
            raise ValueError("PARENT_GUARANTEE_UNPARSED_SECTION_BOUNDS_INVALID")
        excerpts = _evidence(original, start, end, "unparsed_section")
        result.append(dict(section=name, normalized_start=start, normalized_end=end,
                           text=original.text[start:end],
                           physical_pages=[row["physical_page"] for row in excerpts],
                           page_excerpts=excerpts))
    return result


def parse_parent_guarantee_progress_v2(pages, *, symbol):
    """Parse complete supported progress originals with physical-page evidence."""
    if not isinstance(symbol, str) or not re.fullmatch(r"[0-9]{6}", symbol):
        raise ValueError("PARENT_GUARANTEE_EXPECTED_SYMBOL_REQUIRED")
    original = _Original(pages, max_pages=8, max_chars=50000)
    text = original.text
    heading = _one(
        r"^证券代码:(?P<symbol>[0-9]{6})证券简称:[^:]{1,30}公告编号:临"
        r"(?P<year>20[0-9]{2})-[0-9]{3}"
        r"(?P<issuer>[\u4e00-\u9fff]{2,70}股份有限公司)"
        r"关于为(?P<class>全资|控股)子公司提供担保的进展公告", text)
    if heading["symbol"] != symbol or text.count("证券代码:") != 1:
        raise ValueError("PARENT_GUARANTEE_ISSUER_MISMATCH")
    issuer = heading["issuer"]
    footer = _one(r"特此公告。?" + re.escape(issuer) + r"董事会(?P<date>" + _DATE + r")$", text)
    published = _publication(footer["date"])
    if published[:4] != heading["year"]:
        raise ValueError("PARENT_GUARANTEE_DATE_INVALID")
    if "担保" not in text or "连带责任保证担保" not in text:
        raise ValueError("PARENT_GUARANTEE_LAYOUT_UNSUPPORTED")
    if any(claim in text for claim in ("已提款", "实际提款", "已获融资", "融资款已到账", "已代偿")):
        raise ValueError("PARENT_GUARANTEE_FINANCING_OR_PAYMENT_CLAIM_UNSUPPORTED")
    section_names = ("重要内容提示", "一、担保情况概述", "二、被担保人基本情况",
                     "四、担保的必要性和合理性", "五、累计对外担保数量及逾期担保的数量")
    sections = [_one(re.escape(name), text) for name in section_names]
    agreement = _one(r"三、(?:担保|保证)协议的主要内容", text)
    bounds = [heading.end(), *[section.start() for section in sections[:3]],
              agreement.start(), *[section.start() for section in sections[3:]], footer.start()]
    if bounds != sorted(bounds) or len(set(bounds)) != len(bounds):
        raise ValueError("PARENT_GUARANTEE_SECTION_ORDER_INVALID")
    overview = text[sections[1].end():sections[2].start()]
    contracts = text[agreement.end():sections[3].start()]
    cumulative = text[sections[4].end():footer.start()]
    signed_rows = list(re.finditer(r"(?P<date>20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日),"
                  r"(?:" + re.escape(issuer) + r"\(简称“公司”\)|公司).*?签署了"
                  r"(?:最高额保证合同|保证合同|保证协议|保证书)", overview))
    if not signed_rows or len({_publication(row["date"]) for row in signed_rows}) != 1:
        raise ValueError("PARENT_GUARANTEE_SIGNED_DATE_AMBIGUOUS")
    signed_on = _publication(signed_rows[0]["date"])
    if signed_on > published:
        raise ValueError("PARENT_GUARANTEE_DATE_INVALID")
    if ("为" + heading["class"] + "子公司") not in overview:
        raise ValueError("PARENT_GUARANTEE_SUBSIDIARY_CLASS_MISMATCH")
    if ("保证人:" + issuer) not in contracts or contracts.count("连带责任保证担保") < 1:
        raise ValueError("PARENT_GUARANTEE_PARENT_SCOPE_UNPROVEN")
    caps = list(re.finditer(_CAP, contracts))
    if not caps or len(caps) != contracts.count("2、担保") + contracts.count("(二)担保"):
        raise ValueError("PARENT_GUARANTEE_CONTRACT_CAPS_INCOMPLETE")
    limits = [_money(item) for item in caps]
    overview_caps = list(re.finditer(_OVERVIEW_CAP, overview.split("内部决策程序", 1)[0]))
    if not overview_caps:
        raise ValueError("PARENT_GUARANTEE_OVERVIEW_LIMIT_MISSING")
    # The table's limit is an announcement claim; verify against the signed
    # agreement limits, never add a recycled authorization to it.
    def totals(rows):
        result = {}
        for row in rows:
            money = _money(row)
            result[money["currency"]] = result.get(money["currency"], Decimal(0)) + Decimal(money["amount_100m"])
        return result
    overview_totals, contract_totals = totals(overview_caps), totals(caps)
    if overview_totals != contract_totals:
        # A mixed-currency announcement may state one approximate CNY total.
        # Use only each agreement's adjacent disclosed translation, never a
        # synthetic exchange rate or an approval ceiling.
        if set(overview_totals) != {"元人民币"} or len(overview_caps) != 1:
            raise ValueError("PARENT_GUARANTEE_LIMIT_NOT_RECONCILED")
        translated = Decimal(0)
        for cap in caps:
            if cap["currency"] == "元人民币":
                translated += Decimal(cap["amount"])
            else:
                nearby = contracts[cap.end():cap.end() + 55]
                amount = _one(r"^.*?\(折合人民币约(?P<amount>[0-9]+(?:\.[0-9]+)?)亿元\)", nearby)
                translated += Decimal(amount["amount"])
        if translated != overview_totals["元人民币"]:
            raise ValueError("PARENT_GUARANTEE_LIMIT_NOT_RECONCILED")
    aggregate = _one(r"截至(?P<date>20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日),"
                     r"公司及控股子公司对外担保余额为(?P<amount>[0-9]+(?:\.[0-9]+)?)亿元人民币"
                     r"\(不含本次担保\)", cumulative)
    parent = _one(r"公司对控股子公司提供的担保余额为(?P<amount>[0-9]+(?:\.[0-9]+)?)亿元人民币"
                  r"\(不含本次担保\)", cumulative)
    if not re.fullmatch(
        r"截至20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日,"
        r"公司及控股子公司对外担保余额为[0-9]+(?:\.[0-9]+)?亿元人民币\(不含本次担保\),"
        r"占公司最近一期经审计净资产的比例为[0-9]+(?:\.[0-9]+)?%;"
        r"公司对控股子公司提供的担保余额为[0-9]+(?:\.[0-9]+)?亿元人民币\(不含本次担保\),"
        r"占公司最近一期经审计净资产的比例为[0-9]+(?:\.[0-9]+)?%。"
        r"下属担保公司[\u4e00-\u9fff]{2,50}有限公司对外担保逾期金额为"
        r"[0-9]+(?:\.[0-9]+)?亿元人民币。", cumulative):
        raise ValueError("PARENT_GUARANTEE_CUMULATIVE_LAYOUT_UNSUPPORTED")
    as_of = _publication(aggregate["date"])
    if as_of != signed_on or Decimal(parent["amount"]) > Decimal(aggregate["amount"]):
        raise ValueError("PARENT_GUARANTEE_CUMULATIVE_SCOPE_INVALID")
    evidence = _evidence(original, 0, len(text), "complete_original_page")
    evidence.extend(_evidence(original, heading.start(), heading.end(), "issuer"))
    for row in signed_rows:
        evidence.extend(_evidence(original, sections[1].end() + row.start(),
                                  sections[1].end() + row.end(), "signed_on"))
    for row in overview_caps:
        evidence.extend(_evidence(original, sections[1].end() + row.start(),
                                  sections[1].end() + row.end(), "overview_limit"))
    for field, row in (("cumulative_all", aggregate), ("cumulative_parent", parent)):
        evidence.extend(_evidence(original, sections[4].end() + row.start(),
                                  sections[4].end() + row.end(), field))
    evidence.extend(_evidence(original, footer.start(), footer.end(), "publication"))
    for cap in caps:
        evidence.extend(_evidence(original, agreement.end() + cap.start(),
                                  agreement.end() + cap.end(), "agreement_limit"))
    unparsed = _unparsed_sections(original, [
        ("standard_notice_and_intro", heading.end(), sections[0].start()),
        ("important_highlights", sections[0].start(), sections[1].start()),
        ("guarantee_overview_and_approval", sections[1].start(), sections[2].start()),
        ("beneficiary_profile_and_financials", sections[2].start(), agreement.start()),
        ("agreement_non_amount_terms", agreement.start(), sections[3].start()),
        ("necessity_and_risk", sections[3].start(), sections[4].start()),
        ("cumulative_context", sections[4].start(), footer.start()),
    ])
    return dict(parser_version=VERSION, event_type="PARENT_SUBSIDIARY_GUARANTEE",
                parsing_scope="PARTIALLY_VERIFIED_SOURCE_TERMS", all_originals_parsed=False,
                unparsed_sections=unparsed,
                symbol=symbol, issuer_name=issuer, subsidiary_class=heading["class"],
                published_date=published, signed_on=signed_on, effective_date=None,
                principal_limit_nzd=None, principal_limit_cny=(
                    str(sum(Decimal(row["amount_cny"]) for row in limits))
                    if all(row["amount_cny"] is not None for row in limits) else None),
                agreement_limits=limits, reported_new_limits=[_money(row) for row in overview_caps],
                reported_new_approx_cny=(str(overview_totals["元人民币"] * 100000000)
                    if set(overview_totals) == {"元人民币"} and
                    any(row["currency"] != "元人民币" for row in limits) else None),
                cumulative_as_of=as_of,
                cumulative_all_guarantees_excluding_this_cny=str(Decimal(aggregate["amount"]) * 100000000),
                cumulative_parent_to_subsidiaries_excluding_this_cny=str(Decimal(parent["amount"]) * 100000000),
                scope="CONTINGENT_PRINCIPAL_LIMIT_NOT_CASH_OUTFLOW",
                summary="母公司签署子公司连带责任保证协议；担保上限不代表已经提款。",
                implication="核对实际提款、担保履行及与合并负债的重叠。",
                evidence_excerpts=evidence, physical_pages=list(range(1, len(pages) + 1)),
                affected_model_fields=[], limitations=["担保上限不等于已获融资、提款或代偿。"],
                action="no_order")
