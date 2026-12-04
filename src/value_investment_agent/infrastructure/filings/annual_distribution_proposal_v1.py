"""Bounded annual cash proposal terms; source binding belongs to the caller."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import re
import unicodedata

from .operating_event_terms import _Original, _day
from .sse_capital_checkpoint_v1 import _shares

SCHEMA = "annual-distribution-proposal-v1"
NUMBER = r"[0-9]+(?:,[0-9]{3})*(?:\.[0-9]+)?"


def _one(pattern, text, label):
    matches = list(re.finditer(pattern, text))
    if len(matches) != 1:
        raise ValueError("ANNUAL_PROPOSAL_MISSING_OR_AMBIGUOUS_" + label)
    return matches[0]


def _money(value, *, allow_zero=False):
    amount = Decimal(value.replace(",", ""))
    if not amount.is_finite() or (amount < 0 if allow_zero else amount <= 0) or amount.as_tuple().exponent < -2:
        raise ValueError("ANNUAL_PROPOSAL_AMOUNT_INVALID")
    return amount


def _risk_table(page, year, annual, buyback_cash):
    """Read physical table cells, never split concatenated numeric text."""
    lines = [re.sub(r"\s+", "", unicodedata.normalize("NFKC", line))
             for line in page.splitlines() if line.strip()]
    try:
        headers = [f"{year - offset}年度" for offset in range(3)]
        start = lines.index("项目")
        if lines[start + 1:start + 4] != headers:
            raise ValueError("YEAR_HEADERS")

        def cells(label_lines, count):
            label = tuple(label_lines)
            positions = [i for i in range(len(lines) - len(label) + 1)
                         if tuple(lines[i:i + len(label)]) == label]
            if len(positions) != 1:
                raise ValueError("TABLE_ROW_" + "".join(label))
            values = lines[positions[0] + len(label):positions[0] + len(label) + count]
            if len(values) != count:
                raise ValueError("TABLE_CELLS_" + "".join(label))
            return values

        cash = [_money(value) for value in cells(["现金分红总额(元)"], 3)]
        cancelled = [_money(value, allow_zero=True) for value in cells(["回购注销总额(元)"], 3)]
        profits = [_money(value) for value in cells(
            ["归属于上市公司股东的净利润", "(元)"], 3)]
        parent_retained = _money(cells(
            ["本年度末母公司报表未分配利", "润(元)"], 1)[0])
        sum_cash = _money(cells(
            ["最近三个会计年度累计现金分", "红总额(元)"], 1)[0])
        sum_cancelled = _money(cells(
            ["最近三个会计年度累计回购注", "销总额(元)"], 1)[0], allow_zero=True)
        mean_profit = _money(cells(
            ["最近三个会计年度平均净利润", "(元)"], 1)[0])
        combined = _money(cells(
            ["最近三个会计年度累计现金分", "红及回购注销总额(元)"], 1)[0])
        ratio = Decimal(cells(["现金分红比例(%)"], 1)[0])
        below = cells(["最近三个会计年度累计现金分", "红及回购注销总额是否低于",
                       "5,000万元"], 1)[0]
        under_30 = cells(["现金分红比例是否低于30%"], 1)[0]
        warning = cells(["是否触及《上海证券交易所股", "票上市规则》第9.8.1条第一款",
                         "第(八)项规定的可能被实施", "其他风险警示的情形"], 1)[0]
        if any(value not in {"是", "否"} for value in (below, under_30, warning)):
            raise ValueError("TABLE_BOOLEAN_INVALID")
        exact_ratio = combined / mean_profit * 100
        expected_below = combined < Decimal("50000000")
        expected_under_30 = exact_ratio < Decimal("30")
        expected_warning = (profits[0] > 0 and parent_retained > 0
                            and expected_below and expected_under_30)
        if (cash[0] != annual or sum(cash) != sum_cash
                or sum(cancelled) != sum_cancelled
                or sum_cash + sum_cancelled != combined
                or (sum(profits) / 3).quantize(Decimal("0.01")) != mean_profit
                or exact_ratio.quantize(Decimal("0.01")) != ratio
                or (below == "是") != expected_below
                or (under_30 == "是") != expected_under_30
                or (warning == "是") != expected_warning):
            raise ValueError("TABLE_ARITHMETIC_OR_DECLARATION_CONFLICT")
        return dict(status="VERIFIED_TABLE_CELLS_AND_ARITHMETIC",
            years=[dict(fiscal_year=year - i, cash_distribution_cny=str(cash[i]),
                        cancellation_amount_cny=str(cancelled[i]),
                        parent_profit_cny=str(profits[i])) for i in range(3)],
            parent_retained_profit_cny=str(parent_retained),
            three_year_cash_total_cny=str(sum_cash),
            three_year_cancellation_total_cny=str(sum_cancelled),
            three_year_average_profit_cny=str(mean_profit),
            three_year_cash_and_cancellation_total_cny=str(combined),
            reported_cash_distribution_ratio_percent=str(ratio),
            reported_other_risk_warning=expected_warning,
            buyback_cash_cny=str(buyback_cash),
            cancellation_is_distinct_from_buyback_cash=True)
    except (ValueError, IndexError, ArithmeticError):
        return dict(status="UNVERIFIED_TABLE_LAYOUT_OR_ARITHMETIC",
                    years=[], reported_other_risk_warning=None)


def parse_annual_distribution_proposal(pages, *, symbol: str, published_date: str) -> dict:
    """Parse audited-year proposal arithmetic, leaving unparsed sections explicit.

    This is a precise partial parser for the recognized three-page SSE layout.
    Neither risk-warning table nor governance/risk prose is certified by it.
    """
    original = _Original(pages, max_pages=3)
    if len(pages) != 3 or not re.fullmatch(r"[0-9]{6}", symbol):
        raise ValueError("ANNUAL_PROPOSAL_COMPLETE_THREE_PAGES_REQUIRED")
    text = original.text
    header = _one(r"证券代码:(?P<symbol>[0-9]{6})证券简称:(?P<short>[\u4e00-\u9fffA-Za-z0-9*]{1,20})公告编号:临?20[0-9]{2}-[0-9]{3}(?P<issuer>[\u4e00-\u9fff]{2,60}股份有限公司)关于(?P<year>20[0-9]{2})年度利润分配预案的公告", text, "HEADER")
    if header["symbol"] != symbol:
        raise ValueError("ANNUAL_PROPOSAL_ISSUER_MISMATCH")
    year = int(header["year"])
    published = date.fromisoformat(published_date)
    footer = _one(re.escape(header["issuer"]) + r"董事会(?P<signed>二[〇○零一二三四五六七八九]{3}年[一二三四五六七八九十]{1,3}月[一二三四五六七八九十]{1,3}日)$", text, "FOOTER")
    if _day(footer["signed"]) != published.isoformat() or published.year != year + 1:
        raise ValueError("ANNUAL_PROPOSAL_PUBLICATION_DATE_MISMATCH")
    headline = _one(r"A股每股派发现金红利人民币(?P<cash>" + NUMBER + r")元\(含税\)", text, "HEADLINE_CASH")
    basis = _one(r"公司拟向全体股东每股派发现金红利(?P<cash>" + NUMBER + r")元\(含税\),截至(?P<asof>20[0-9]{2}年[0-9]{1,2}月[0-9]{1,2}日),公司总股本(?P<shares>" + NUMBER + r")股,以此计算拟派发现金红利金额为(?P<current>" + NUMBER + r")元,加之公司(?P<interim_year>20[0-9]{2})年中期利润分配已派发现金红利(?P<interim>" + NUMBER + r")元,本年度派发现金红利总额为(?P<annual>" + NUMBER + r")元", text, "PROPOSAL_ARITHMETIC")
    shares = _shares(basis["shares"])
    per_share = _money(basis["cash"])
    current, interim, annual = (_money(basis[name], allow_zero=name == "interim") for name in ("current", "interim", "annual"))
    if (Decimal(headline["cash"]) != per_share or int(basis["interim_year"]) != year
            or not date(year + 1, 1, 1) <= date.fromisoformat(_day(basis["asof"])) <= published
            or shares * per_share != current or current + interim != annual):
        raise ValueError("ANNUAL_PROPOSAL_ARITHMETIC_OR_PERIOD_CONFLICT")
    buyback = _one(r"本年度以现金为对价,采用集中竞价方式已实施的股份回购金额(?P<amount>" + NUMBER + r")元,现金分红和回购金额合计(?P<combined>" + NUMBER + r")元", text, "BUYBACK_CASH")
    buyback_cash, combined = _money(buyback["amount"], allow_zero=True), _money(buyback["combined"])
    if annual + buyback_cash != combined:
        raise ValueError("ANNUAL_PROPOSAL_BUYBACK_SUM_CONFLICT")
    risk = _risk_table(pages[1], year, annual, buyback_cash)
    if "本次利润分配预案尚需提交股东会审议" not in text or "具体日期将在权益分派实施公告中明确" not in text:
        raise ValueError("ANNUAL_PROPOSAL_PENDING_APPROVAL_OR_SCHEDULE_MISSING")
    excerpts = []
    for field, span in (("identity", header[0]), ("proposal_cash", headline[0]),
                        ("dated_share_basis_and_annual_sum", basis[0]),
                        ("cash_buyback_distinct_scope", buyback[0]),
                        ("approval_pending", "本次利润分配预案尚需提交股东会审议"),
                        ("issuer_and_publication_date", footer[0])):
        excerpts.extend(original.evidence(span, field))
    if risk["status"] == "VERIFIED_TABLE_CELLS_AND_ARITHMETIC":
        table_start = text.index("(二)是否可能触及其他风险警示情形")
        table_end = text.index("二、公司履行的决策程序", table_start)
        excerpts.extend(original.evidence(text[table_start:table_end], "risk_warning_table"))
    return dict(schema_version=SCHEMA, published_date=published.isoformat(),
        event_type="REPORTED_ANNUAL_DIVIDEND_PROPOSAL",
        parsing_scope="PARTIALLY_VERIFIED_SOURCE_TERMS", all_originals_parsed=False,
        unparsed_sections=(["OTHER_RISK_WARNING_TABLE_AND_THREE_YEAR_RATIOS"]
                           if risk["status"] != "VERIFIED_TABLE_CELLS_AND_ARITHMETIC" else [])
                          + ["GOVERNANCE_REVIEW_AND_RELATED_RISK_PROSE"],
        unparsed_original_pages=[
            dict(physical_page=number, text=page, scope="RAW_PAGE_NOT_FULLY_CONSUMED")
            for number, page in enumerate(pages, 1)],
        terms=dict(symbol=symbol, issuer_name=header["issuer"], fiscal_year=year,
            share_basis_date=_day(basis["asof"]), proposed_share_basis_total_issued=str(shares),
            proposed_cash_per_share_cny=str(per_share), proposed_current_cash_cny=str(current),
            issuer_reported_prior_interim_paid_cny=str(interim),
            issuer_reported_annual_cash_total_cny=str(annual),
            issuer_reported_cash_buyback_cny=str(buyback_cash),
            issuer_reported_cash_plus_buyback_cny=str(combined),
            issuer_reported_cancellation_table_current_year_cny=(
                risk["years"][0]["cancellation_amount_cny"]
                if risk["status"] == "VERIFIED_TABLE_CELLS_AND_ARITHMETIC" else None),
            risk_warning_table=risk,
            proposal_only=True, shareholder_approval_verified=False,
            implementation_verified=False, actual_payment_verified=False,
            current_share_continuity_verified=False),
        limitations=["金额为年度分配预案；股东会批准、实施及实际付款另核。",
                     "回购现金与未消费的风险表回购注销统计口径不同，不能互代。",
                     "所列总股本仅为原件所述日期，不证明比较日普通股连续。",
                     "风险警示表仅在表格列和算术完整核验后消费；治理风险段落未作全文消费。"],
        evidence_excerpts=excerpts, action="no_order")
