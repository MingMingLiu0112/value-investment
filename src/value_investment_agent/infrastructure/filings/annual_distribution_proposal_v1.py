"""Bounded annual cash proposal terms; source binding belongs to the caller."""
from __future__ import annotations

from datetime import date
from decimal import Decimal
import re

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
    if "本次利润分配预案尚需提交股东会审议" not in text or "具体日期将在权益分派实施公告中明确" not in text:
        raise ValueError("ANNUAL_PROPOSAL_PENDING_APPROVAL_OR_SCHEDULE_MISSING")
    excerpts = []
    for field, span in (("identity", header[0]), ("proposal_cash", headline[0]),
                        ("dated_share_basis_and_annual_sum", basis[0]),
                        ("cash_buyback_distinct_scope", buyback[0]),
                        ("approval_pending", "本次利润分配预案尚需提交股东会审议"),
                        ("issuer_and_publication_date", footer[0])):
        excerpts.extend(original.evidence(span, field))
    return dict(schema_version=SCHEMA, published_date=published.isoformat(),
        event_type="REPORTED_ANNUAL_DIVIDEND_PROPOSAL",
        parsing_scope="PARTIALLY_VERIFIED_SOURCE_TERMS", all_originals_parsed=False,
        unparsed_sections=["OTHER_RISK_WARNING_TABLE_AND_THREE_YEAR_RATIOS",
                           "GOVERNANCE_REVIEW_AND_RELATED_RISK_PROSE"],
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
            issuer_reported_cancellation_table_current_year_cny=None,
            proposal_only=True, shareholder_approval_verified=False,
            implementation_verified=False, actual_payment_verified=False,
            current_share_continuity_verified=False),
        limitations=["金额为年度分配预案；股东会批准、实施及实际付款另核。",
                     "回购现金与未消费的风险表回购注销统计口径不同，不能互代。",
                     "所列总股本仅为原件所述日期，不证明比较日普通股连续。",
                     "风险警示表、三年比率及治理风险段落未作全文消费。"],
        evidence_excerpts=excerpts, action="no_order")
