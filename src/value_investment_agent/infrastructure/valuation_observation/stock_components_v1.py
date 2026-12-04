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


def parse_components(entity_id, market, income, refs, *, cashflow=None, balance=None,
                     listing=None, report_refs=None, source_errors=None):
    code = entity_id.split(":")[-1]
    exchange = {"SSE": "SH", "SZSE": "SZ", "BSE": "BJ"}[entity_id.split(":")[0]]
    context = financial_context(entity_id, income, cashflow or [], balance or [],
                                listing=listing, report_refs=report_refs or {"income": refs},
                                source_errors=source_errors)
    reports = {}
    for row in income:
        if row.get("SECURITY_CODE") != code or row.get("SECUCODE") != code + "." + exchange:
            raise ValueError("INCOME_ISSUER_MISMATCH")
        if row.get("REPORT_TYPE_CODE") != "001":
            raise ValueError("CUMULATIVE_REPORT_TYPE_REQUIRED")
        period = iso(row["REPORT_DATE"])
        if row.get("NOTICE_DATE") in (None, "", "-"):
            continue  # Never infer an announcement from the period or another statement.
        notice = iso(row["NOTICE_DATE"])
        if period[5:] not in ("03-31", "06-30", "09-30", "12-31") or notice < period:
            raise ValueError("INVALID_REPORT_PERIOD_OR_PUBLICATION")
        amount = optional_number(row.get("PARENT_NETPROFIT"))
        record = dict(report_period=period, notice_date=notice, parent_netprofit_cny=amount)
        if period in reports and reports[period] != record:
            raise ValueError("CONFLICTING_REPORT_REVISIONS")
        reports[period] = record
    points = {}
    for row in market:
        if row.get("SECURITY_CODE") != code or row.get("SECUCODE") != code + "." + exchange:
            raise ValueError("MARKET_ISSUER_MISMATCH")
        if (context["issuer_id"] is not None and row.get("ORG_CODE") is not None
                and str(row["ORG_CODE"]) != context["issuer_id"]):
            raise ValueError("MARKET_FINANCIAL_ISSUER_SCOPE_CONFLICT")
        day = iso(row["TRADE_DATE"])
        cap, price, shares = (number(row[k]) for k in ("TOTAL_MARKET_CAP", "CLOSE_PRICE", "TOTAL_SHARES"))
        if min(cap, price, shares) <= 0 or abs(cap - price * shares) > Decimal("0.01"):
            raise ValueError("MARKET_CAP_UNIT_OR_SHARE_BASIS_CONFLICT")
        provider_pe = optional_number(row.get("PE_TTM"))
        # Date-only announcements are not assumed available before that day's close.
        eligible = {p:r for p,r in reports.items() if r["notice_date"] < day and p <= day}
        end = max(eligible) if eligible else None
        keys = [] if not end else [end] if end.endswith("12-31") else [end, str(int(end[:4])-1)+"-12-31",str(int(end[:4])-1)+end[4:]]
        selected = [eligible[k] for k in keys if k in eligible]
        earnings = None
        if keys and len(selected) == len(keys) and all(r["parent_netprofit_cny"] is not None for r in selected):
            amounts = [number(r["parent_netprofit_cny"]) for r in selected]
            earnings = amounts[0] if len(amounts)==1 else amounts[0]+amounts[1]-amounts[2]
        pe = cap / earnings if earnings is not None and earnings > 0 else None
        reason = "PUBLISHED_TTM_BRIDGE_INCOMPLETE" if earnings is None else "NON_POSITIVE_PARENT_EARNINGS" if earnings <= 0 else None
        point = dict(date=day, pe=str(pe) if pe is not None else None,
            pe_reason=reason, provider_pe_ttm=provider_pe,
            provider_pe_difference=str(pe-number(provider_pe)) if pe is not None and provider_pe is not None else None,
            pe_scope_status="PARENT_EARNINGS_OTHER_EQUITY_DISTRIBUTIONS_UNADJUSTED",
            ordinary_share_earnings_verified=False,
            market_cap=str(cap), earnings_ttm=str(earnings) if earnings is not None else None,
            close_price=str(price), total_shares=str(shares), earnings_report_period=end,
            earnings_inputs=selected, earnings_reason=None if earnings is not None else "PUBLISHED_TTM_BRIDGE_INCOMPLETE",
            earnings_formula="FY" if len(keys)==1 else "CURRENT_YTD + PRIOR_FY - PRIOR_YTD",
            source_refs=refs)
        if day in points and points[day] != point:
            raise ValueError("CONFLICTING_MARKET_DATES")
        points[day] = point
    return dict(financial_context=context, listing_date=context["listing"]["listing_date"],
        entity_id=entity_id, entity_type="stock", name=market[0].get("SECURITY_NAME_ABBR",code) if market else code,
        points=[points[k] for k in sorted(points)], descriptor=dict(
            method_id="PROVIDER_CAP_REPORTED_EARNINGS_BRIDGE_V2", method="calculated_cap_over_current_revision_parent_ttm", pe_field="CALCULATED_PARENT_PE_TTM",
            provider_pe_field="PE_TTM", provider_pe_role="CROSS_CHECK_ONLY_UNVERIFIED_METHOD",
            pe_formula="TOTAL_MARKET_CAP / BRIDGED_PARENT_NETPROFIT_TTM",
            observation_basis="CURRENT_REVISION_RETROSPECTIVE_NOT_PIT",
            earnings_scope="CONSOLIDATED_PARENT_INCLUDING_UNADJUSTED_OTHER_EQUITY_DISTRIBUTIONS",
            ordinary_share_earnings_verified=False, other_equity_distribution_adjustment="NOT_VERIFIED",
            scope_warning="归母利润未核扣优先股/永续债等其他权益分配，不等于已验证普通股股东利润；银行等须核对专用权益口径。",
            historical_signal_eligible=False,
            pit=False, completeness="UNVERIFIED", currency="CNY", amount_unit="CNY",
            financial_context_schema=context["schema_version"], listing_date=context["listing"]["listing_date"],
            listing_status=context["listing"]["status"], listing_source_refs=context["listing"]["source_refs"],
            financial_context_status=context["status"], raw_unit_contract=MARKET_UNITS,
            capital_basis="A_PRICE_TIMES_ISSUER_TOTAL_SHARES_NOT_AH_COMBINED_MARKET_VALUE",
            earnings_measure="CONSOLIDATED_PARENT_NETPROFIT_TTM", earnings_time_basis="NOTICE_DATE_STRICTLY_BEFORE_OBSERVATION_DAY_CURRENT_REVISIONS",
            earnings_formula="上年全年归母利润＋本期累计归母利润－上年同期归母利润；年末取全年",
            component_explanation="市值为A股价格隐含全公司普通股估值，以股价×总股本核对元单位；默认PE由市值除以累计归母桥接TTM自算，供应商PE仅独立交叉核验。归母利润未核扣优先股及永续债等其他权益分配，普通股盈利范围待核。A+H不是两地市值加总。来源为当前修订版本，属于事后观察而非历史PIT。",
            source_refs=refs))


# Named source contracts, not magnitude-based unit inference. The API amounts are
# CNY even when an issuer's PDF prints yuan/ten-thousand-yuan/hundred-million-yuan.
MARKET_UNITS = {
    "TOTAL_MARKET_CAP": {"raw_unit": "CNY", "normalized_unit": "CNY", "factor": "1"},
    "CLOSE_PRICE": {"raw_unit": "CNY/share", "normalized_unit": "CNY/share", "factor": "1"},
    "TOTAL_SHARES": {"raw_unit": "share", "normalized_unit": "share", "factor": "1"},
}
REPORT_FIELDS = {
    "income": {
        "PARENT_NETPROFIT": ("parent_netprofit_cny", "CNY"),
        "DEDUCT_PARENT_NETPROFIT": ("deducted_parent_netprofit_cny", "CNY"),
        "TOTAL_OPERATE_INCOME": ("total_operating_revenue_cny", "CNY"),
        "OPERATE_COST": ("operating_cost_cny", "CNY"),
        "PARENT_NETPROFIT_RATIO": ("provider_parent_netprofit_yoy_percent", "percent"),
        "DPN_RATIO": ("provider_deducted_netprofit_yoy_percent", "percent"),
    },
    "cashflow": {
        "NETCASH_OPERATE": ("operating_cash_flow_cny", "CNY"),
        "CONSTRUCT_LONG_ASSET": ("long_asset_cash_payments_cny", "CNY"),
        "NETCASH_INVEST": ("investing_cash_flow_cny", "CNY"),
        "NETCASH_FINANCE": ("financing_cash_flow_cny", "CNY"),
    },
    "balance": {
        "ACCOUNTS_RECE": ("accounts_receivable_cny", "CNY"),
        "INVENTORY": ("inventory_cny", "CNY"),
        "TOTAL_ASSETS": ("total_assets_cny", "CNY"),
        "TOTAL_LIABILITIES": ("total_liabilities_cny", "CNY"),
        "TOTAL_EQUITY": ("total_equity_including_minority_cny", "CNY"),
        "MONETARYFUNDS": ("monetary_funds_cny", "CNY"),
        "ACCOUNTS_PAYABLE": ("accounts_payable_cny", "CNY"),
    },
}
REPORT_NAMES = {"income": "RPT_DMSK_FN_INCOME", "cashflow": "RPT_DMSK_FN_CASHFLOW",
                "balance": "RPT_DMSK_FN_BALANCE"}


def optional_number(value):
    if value is None or value in ("", "-", "--"):
        return None
    return str(number(value))


def parse_listing(entity_id, data, refs):
    """Eastmoney f189 is this A security's listing date, never its first chart point."""
    code = entity_id.split(":")[-1]
    if not isinstance(data, dict) or data.get("f57") != code:
        raise ValueError("LISTING_SECURITY_MISMATCH")
    raw = data.get("f189")
    value = str(raw)
    if len(value) != 8 or not value.isdigit():
        raise ValueError("LISTING_DATE_UNAVAILABLE")
    listed = iso(value[:4] + "-" + value[4:6] + "-" + value[6:])
    return dict(listing_date=listed, status="SOURCE_REPORTED", entity_id=entity_id,
                security_scope="A_SHARE_SECURITY_NOT_H_SHARE", source_field="f189",
                raw_value=raw, source_refs=refs, pit=False)


def financial_context(entity_id, income, cashflow, balance, *, listing=None,
                      report_refs=None, source_errors=None):
    """Source-bound inputs for application rules; no admission or quality verdict.

    Consumers must filter notice_date < observation_date separately for each table.
    All returned history is the provider's CURRENT revision, not a PIT reconstruction.
    Provider growth fields may use adjusted comparatives: don't silently replace them
    with growth calculated from an unmatched prior-year statement.
    """
    code = entity_id.split(":")[-1]
    exchange = {"SSE": "SH", "SZSE": "SZ", "BSE": "BJ"}[entity_id.split(":")[0]]
    refs = report_refs or {}
    gaps = list(source_errors or [])
    statements, org_ids = {}, set()
    for kind, rows in (("income", income), ("cashflow", cashflow), ("balance", balance)):
        normalized = {}
        for row in rows:
            if row.get("SECURITY_CODE") != code or row.get("SECUCODE") != code + "." + exchange:
                raise ValueError("FINANCIAL_ISSUER_MISMATCH")
            if row.get("REPORT_TYPE_CODE") != "001":
                raise ValueError("CUMULATIVE_REPORT_TYPE_REQUIRED")
            period = iso(row["REPORT_DATE"])
            if period[5:] not in ("03-31", "06-30", "09-30", "12-31"):
                raise ValueError("INVALID_REPORT_PERIOD")
            notice = iso(row["NOTICE_DATE"]) if row.get("NOTICE_DATE") not in (None, "", "-") else None
            if notice is not None and notice < period:
                raise ValueError("INVALID_REPORT_PERIOD_OR_PUBLICATION")
            if row.get("ORG_CODE") is not None:
                org_ids.add(str(row["ORG_CODE"]))
            values, fields, missing = {}, {}, []
            for source_field, (field, unit) in REPORT_FIELDS[kind].items():
                raw_value = row.get(source_field)
                value = optional_number(raw_value)
                values[field] = value
                fields[field] = dict(source_field=source_field, raw_value=str(raw_value) if raw_value is not None else None,
                                     raw_unit=unit, normalized_unit=unit, conversion_factor="1")
                if value is None:
                    missing.append(field)
            record = dict(report_period=period, notice_date=notice, raw_notice_date=row.get("NOTICE_DATE"),
                availability_rule="STRICTLY_AFTER_NOTICE_DATE" if notice else "UNAVAILABLE_NOTICE_DATE_MISSING",
                period_basis="PERIOD_END_STOCK" if kind == "balance" else "YTD_CUMULATIVE",
                report_type_code="001", scope="PROVIDER_CONSOLIDATED", issuer_id=row.get("ORG_CODE"),
                currency="CNY", issuer_original_report_unit="NOT_VERIFIED", pit=False,
                revision_basis="CURRENT_PROVIDER_REVISION", comparability_status="NOT_INDEPENDENTLY_VERIFIED",
                provider_industry_name=row.get("INDUSTRY_NAME"), source_report=REPORT_NAMES[kind],
                values=values, fields=fields, missing_fields=missing, source_refs=refs.get(kind, []))
            if period in normalized and normalized[period] != record:
                raise ValueError("CONFLICTING_REPORT_REVISIONS")
            normalized[period] = record
            if notice is None:
                gaps.append(dict(source=kind, report_period=period, reason="NOTICE_DATE_MISSING"))
        statements[kind] = [normalized[p] for p in sorted(normalized)]
        if not normalized:
            gaps.append(dict(source=kind, reason="SOURCE_UNAVAILABLE"))
    if len(org_ids) > 1:
        raise ValueError("FINANCIAL_ORG_SCOPE_CHANGED_REQUIRES_REVIEW")
    listed = listing or dict(listing_date=None, status="UNAVAILABLE", source_refs=[])
    if listed["listing_date"] is None:
        gaps.append(dict(source="listing", reason="LISTING_DATE_UNAVAILABLE"))
    return dict(schema_version="vo1.financial-context.v1", entity_id=entity_id,
        issuer_id=next(iter(org_ids), None), reports=statements, listing=listed,
        status="PARTIAL" if gaps or any(r["missing_fields"] for rows in statements.values() for r in rows) else "SOURCE_REPORTED",
        gaps=gaps, pit=False, historical_signal_eligible=False,
        financial_quality_status="NOT_EVALUATED", special_equity_adjustment_status="NOT_VERIFIED",
        financial_sector_metrics_status="NOT_ACQUIRED", restructuring_comparability_status="NOT_VERIFIED",
        action="no_order", formal_eligibility=False)



def parse_official_listing(entity_id, row, refs):
    """Consume the existing official parsers' explicit A-listing-date field only."""
    exchange, code = entity_id.split(":")
    if (exchange not in {"SSE", "SZSE"} or row.get("exchange") != exchange
            or row.get("symbol") != code or row.get("security_type") != "A股"):
        raise ValueError("OFFICIAL_LISTING_SECURITY_MISMATCH")
    listed = iso(row["listed_on"])
    if not refs or not refs[0].get("fetched_at"):
        raise ValueError("OFFICIAL_LISTING_ARCHIVE_TIME_MISSING")
    if listed > iso(refs[0]["fetched_at"]):
        raise ValueError("OFFICIAL_LISTING_AFTER_ARCHIVE_DATE")
    return dict(listing_date=listed, status="OFFICIAL_ARCHIVED", entity_id=entity_id,
        security_scope="A_SHARE_SECURITY_NOT_H_SHARE",
        source_field="LIST_DATE" if exchange=="SSE" else "A股上市日期",
        raw_value=row["listed_on"], source_refs=refs, pit=False,
        basis="EXCHANGE_A_SHARE_LISTING_DATE", archive_observed_at=refs[0]["fetched_at"],
        current_membership_verified=False)
