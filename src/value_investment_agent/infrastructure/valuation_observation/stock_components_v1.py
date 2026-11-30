"""Source-reported market cap and independently bridged cumulative earnings.

Reference: AKShare stock_value_em and existing public_financial_snapshot fields.
Current provider revisions are observations, never verified historical PIT facts.
"""
from datetime import date
from decimal import Decimal, InvalidOperation


def number(value):
    if value is None or isinstance(value, bool):
        raise ValueError("MISSING_OR_INVALID_FINANCIAL_NUMBER")
    try:
        result = Decimal(str(value))
    except InvalidOperation as exc:
        raise ValueError("INVALID_FINANCIAL_NUMBER") from exc
    if not result.is_finite():
        raise ValueError("NONFINITE_FINANCIAL_NUMBER")
    return result


def iso(value):
    result = str(value)[:10]
    date.fromisoformat(result)
    return result


def parse_components(entity_id, market, income, refs):
    code = entity_id.split(":")[-1]
    exchange = {"SSE": "SH", "SZSE": "SZ", "BSE": "BJ"}[entity_id.split(":")[0]]
    reports = {}
    for row in income:
        if row.get("SECURITY_CODE") != code or row.get("SECUCODE") != code + "." + exchange:
            raise ValueError("INCOME_ISSUER_MISMATCH")
        if row.get("REPORT_TYPE_CODE") != "001":
            raise ValueError("CUMULATIVE_REPORT_TYPE_REQUIRED")
        period, notice = iso(row["REPORT_DATE"]), iso(row["NOTICE_DATE"])
        if period[5:] not in ("03-31", "06-30", "09-30", "12-31") or notice < period:
            raise ValueError("INVALID_REPORT_PERIOD_OR_PUBLICATION")
        amount = number(row["PARENT_NETPROFIT"])
        record = dict(report_period=period, notice_date=notice, parent_netprofit_cny=str(amount))
        if period in reports and reports[period] != record:
            raise ValueError("CONFLICTING_REPORT_REVISIONS")
        reports[period] = record
    points = {}
    for row in market:
        if row.get("SECURITY_CODE") != code or row.get("SECUCODE") != code + "." + exchange:
            raise ValueError("MARKET_ISSUER_MISMATCH")
        day = iso(row["TRADE_DATE"])
        cap, price, shares = (number(row[k]) for k in ("TOTAL_MARKET_CAP", "CLOSE_PRICE", "TOTAL_SHARES"))
        if min(cap, price, shares) <= 0 or abs(cap - price * shares) > Decimal("0.01"):
            raise ValueError("MARKET_CAP_UNIT_OR_SHARE_BASIS_CONFLICT")
        pe = number(row["PE_TTM"]) if row.get("PE_TTM") is not None else None
        # Date-only announcements are not assumed available before that day's close.
        eligible = {p:r for p,r in reports.items() if r["notice_date"] < day and p <= day}
        end = max(eligible) if eligible else None
        keys = [] if not end else [end] if end.endswith("12-31") else [end, str(int(end[:4])-1)+"-12-31",str(int(end[:4])-1)+end[4:]]
        selected = [eligible[k] for k in keys if k in eligible]
        earnings = None
        if keys and len(selected) == len(keys):
            amounts = [number(r["parent_netprofit_cny"]) for r in selected]
            earnings = amounts[0] if len(amounts)==1 else amounts[0]+amounts[1]-amounts[2]
        point = dict(date=day, pe=str(pe) if pe is not None and pe>0 else None,
            market_cap=str(cap), earnings_ttm=str(earnings) if earnings is not None else None,
            close_price=str(price), total_shares=str(shares), earnings_report_period=end,
            earnings_inputs=selected, earnings_reason=None if earnings is not None else "PUBLISHED_TTM_BRIDGE_INCOMPLETE",
            earnings_formula="FY" if len(keys)==1 else "CURRENT_YTD + PRIOR_FY - PRIOR_YTD",
            source_refs=refs)
        if day in points and points[day] != point:
            raise ValueError("CONFLICTING_MARKET_DATES")
        points[day] = point
    return dict(entity_id=entity_id, entity_type="stock", name=market[0].get("SECURITY_NAME_ABBR",code) if market else code,
        points=[points[k] for k in sorted(points)], descriptor=dict(
            method_id="PROVIDER_CAP_REPORTED_EARNINGS_BRIDGE_V1", method="provider_reported_with_derived_ttm", pe_field="PE_TTM",
            pit=False, completeness="UNVERIFIED", currency="CNY", amount_unit="CNY",
            capital_basis="A_PRICE_TIMES_ISSUER_TOTAL_SHARES_NOT_AH_COMBINED_MARKET_VALUE",
            earnings_measure="CONSOLIDATED_PARENT_NETPROFIT_TTM", earnings_time_basis="NOTICE_DATE_STRICTLY_BEFORE_OBSERVATION_DAY_CURRENT_REVISIONS",
            earnings_formula="上年全年归母利润＋本期累计归母利润－上年同期归母利润；年末取全年",
            component_explanation="市值为供应商总市值，并以股价×总股本核对元单位；归母TTM由累计利润独立计算，未用PE反推。A+H公司不是两地市值之和。来源为当前版本，历史修订未获PIT核验。",
            source_refs=refs))
