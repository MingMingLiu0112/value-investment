"""Shared fixed-window and rolling-as-of statistics for valuation observation.

No IO. Calendar endpoints, not acquired rows, define missing weeks. Source
method and historical availability remain independent of numerical statistics.
"""
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from .contracts_v1 import months_before

CONTRACT = "industry-board-statistics-v2-shared-120w-3y-prior"
TTM_MEASURES = {"TTM", "CONSOLIDATED_PARENT_NETPROFIT_TTM"}


def number(value):
    if value is None or isinstance(value, bool):
        return None
    try:
        value = Decimal(str(value))
        return value if value.is_finite() else None
    except (InvalidOperation, ValueError, TypeError):
        return None


def normalized_point(point):
    """Preserve raw PE and explain invalid numerators and nonpositive earnings."""
    out = dict(point)
    pe = number(point.get("pe"))
    earnings = number(point.get("earnings_ttm"))
    invalid = any(k in point and point[k] is not None and
                  (number(point[k]) is None or number(point[k]) <= 0)
                  for k in ("close_price", "market_cap", "total_shares"))
    if invalid:
        reason = "INVALID_CAPITAL_INPUT"
    elif point.get("earnings_ttm") is not None and earnings is None:
        reason = "INVALID_EARNINGS_INPUT"
    elif earnings is not None and earnings <= 0:
        reason = "NON_POSITIVE_EARNINGS"
    elif pe is None or pe <= 0:
        reason = point.get("reason") or point.get("earnings_reason") or "MISSING_OR_INVALID_PE"
    else:
        reason = None
    out.update(pe=pe if reason is None else None, raw_pe=point.get("pe"), reason=reason)
    return out


def fixed_statistics(points, *, as_of, calendar, legal_start=None, years=8,
                     method=None, min_weeks=120, min_years=3, min_coverage="0.8"):
    if years not in (3, 5, 8, 10):
        raise ValueError("INVALID_WINDOW")
    if min_weeks < 2 or min_years < 0 or not Decimal(0) <= Decimal(min_coverage) <= 1:
        raise ValueError("INVALID_STATISTICS_THRESHOLDS")
    method = method or {}
    end = date.fromisoformat(as_of)
    start = months_before(end, years*12)
    legal = date.fromisoformat(legal_start) if legal_start else None
    if legal and legal > end:
        raise ValueError("LEGAL_START_AFTER_POINT")
    effective = max(start, legal) if legal else start
    rows = {}
    for point in points:
        d = date.fromisoformat(point["date"])
        if d > end:
            continue
        if d in rows:
            raise ValueError("DUPLICATE_SERIES_DATE")
        normalized = normalized_point(point)
        if method.get('entity_type') == 'stock':
            try:
                period = date.fromisoformat(point.get('earnings_report_period') or '')
                if period > d or number(point.get('earnings_ttm')) is None:
                    raise ValueError('invalid historical TTM basis')
            except (ValueError, TypeError):
                normalized.update(pe=None,reason='CURRENT_TTM_PERIOD_OR_VALUE_MISSING')
        rows[d] = normalized
    latest = rows[max(rows)] if rows else None
    dates = sorted({date.fromisoformat(d) for d in calendar.get("dates", [])})
    calendar_ok = (calendar.get("status") in {"VERIFIED", "SOURCE_REPORTED_VALIDATED"}
                   and calendar.get("coverage_start", "9999") <= effective.isoformat()
                   and calendar.get("coverage_end", "") >= as_of and end in dates)
    endpoints = {}
    if calendar_ok:
        # Group including D first, then exclude its endpoint. A midweek D must
        # not turn yesterday into an extra complete historical weekly sample.
        for d in dates:
            if effective <= d <= end:
                endpoints[d.isocalendar()[:2]] = d
    expected = sorted(d for d in endpoints.values() if d < end)
    display_dates = sorted(endpoints.values()) if calendar_ok else sorted(
        {d.isocalendar()[:2]: d for d in sorted(rows) if d >= effective}.values())
    weekly = [dict(rows.get(d, {"date": d.isoformat(), "pe": None,
                    "reason": "MISSING_WEEK_ENDPOINT"})) for d in display_dates]
    samples = [rows[d]["pe"] for d in expected if d in rows and rows[d]["pe"] is not None]
    n = len(samples)
    coverage = Decimal(n)/len(expected) if expected else None
    span_ok = legal is not None and effective <= months_before(end, min_years*12)+timedelta(days=7)
    measure_ok = method.get("earnings_measure") in TTM_MEASURES
    reasons = []
    if not calendar_ok:
        reasons.append("CALENDAR_COVERAGE_UNVERIFIED")
    if legal is None:
        reasons.append("LEGAL_HISTORY_START_UNKNOWN")
    elif not span_ok:
        reasons.append("HISTORY_LESS_THAN_THREE_YEARS")
    if n < min_weeks:
        reasons.append("INSUFFICIENT_VALID_WEEKS")
    if coverage is None or coverage < Decimal(min_coverage):
        reasons.append("INSUFFICIENT_TIME_COVERAGE")
    if not measure_ok:
        reasons.append("EARNINGS_MEASURE_UNVERIFIED")
    mean = sum(samples)/n if n else None
    std = (sum((v-mean)**2 for v in samples)/(n-1)).sqrt() if n > 1 else None
    x = latest.get("pe") if latest else None
    percentile = ((Decimal(sum(v<x for v in samples))+Decimal("0.5")*sum(v==x for v in samples))*100/n
                  if x is not None and n and measure_ok else None)
    valid = not reasons
    lower = mean-std if valid else None
    upper = mean+std if valid else None
    lag = sum(d > date.fromisoformat(latest["date"]) and d <= end for d in dates) if latest and calendar_ok else None
    fresh = bool(latest and latest["date"] == as_of and calendar_ok)
    quality = []
    if method.get('entity_type') == 'stock':
        try:
            period = date.fromisoformat((latest or {}).get('earnings_report_period') or '')
            if period > date.fromisoformat(latest['date']) or number(latest.get('earnings_ttm')) is None:
                raise ValueError('future period')
        except (ValueError, TypeError):
            quality.append('CURRENT_TTM_PERIOD_OR_VALUE_MISSING')
    if any(method.get(k) not in (None, '', 'UNKNOWN', 'CNY') for k in ('currency','amount_unit')):
        quality.append('CURRENCY_OR_UNIT_CONFLICT')
    elif any(method.get(k) != 'CNY' for k in ('currency','amount_unit')):
        quality.append('CURRENCY_OR_UNIT_UNVERIFIED')
    if method.get('scope_conflict') is True:
        quality.append('CAPITAL_OR_EARNINGS_SCOPE_CONFLICT')
    if method.get('ordinary_share_earnings_verified') is False:
        quality.append('ORDINARY_SHARE_EARNINGS_UNVERIFIED')
    if method.get("pit") is not True:
        quality.append("PIT_UNVERIFIED")
    if method.get("pit") is True and method.get("earnings_time_basis") != "ASOF_DISCLOSED":
        quality.append("EARNINGS_TIME_BASIS_UNVERIFIED")
    if not fresh:
        quality.append("CURRENT_POINT_STALE_OR_UNVERIFIED")
    if method.get("reference_distorted") is True or any(p.get("reference_distorted") is True for p in rows.values()):
        quality.append("REFERENCE_DISTORTED")
    if method.get("quality_status") in {"INVALID", "UNVERIFIED", "FAILED"}:
        quality.append("DATA_QUALITY_UNVERIFIED")
    if method.get("entity_type") == "industry" and (method.get("coverage_basis") != "COMPLETE"
            or method.get("membership_basis") != "HISTORICAL_EFFECTIVE_MEMBERS"
            or method.get("taxonomy") != "SW2021"):
        quality.append("FULL_HISTORICAL_INDUSTRY_UNVERIFIED")
    state = "NOT_APPLICABLE"
    if valid and std and std>0 and x is not None and not quality:
        state = "BELOW_REFERENCE" if lower>0 and x<lower else "ABOVE_REFERENCE" if x>upper else "WITHIN_REFERENCE"
    retrospective_reasons = [r for r in quality if r not in {
        "PIT_UNVERIFIED", "EARNINGS_TIME_BASIS_UNVERIFIED", "FULL_HISTORICAL_INDUSTRY_UNVERIFIED", "ORDINARY_SHARE_EARNINGS_UNVERIFIED"}]
    if method.get("entity_type") == "industry" and (method.get("coverage_basis") != "COMPLETE"
            or method.get("taxonomy") != "SW2021" or method.get("membership_basis") not in {
                "HISTORICAL_EFFECTIVE_MEMBERS", "FIXED_AS_OF_RETROSPECTIVE"}):
        retrospective_reasons.append("FULL_INDUSTRY_COVERAGE_UNVERIFIED")
    if not std or std <= 0:
        retrospective_reasons.append("ZERO_OR_MISSING_STANDARD_DEVIATION")
    if lower is not None and lower <= 0:
        retrospective_reasons.append("NON_POSITIVE_LOWER_REFERENCE")
    if latest is None or latest.get("reason"):
        retrospective_reasons.append((latest or {}).get("reason") or "MISSING_CURRENT_PE")
    retrospective_reasons = list(dict.fromkeys(reasons + retrospective_reasons))
    retrospective_valid = valid and x is not None and not retrospective_reasons
    retrospective_state = ("BELOW_REFERENCE" if x < lower else "ABOVE_REFERENCE" if x > upper else "WITHIN_REFERENCE") if retrospective_valid else "NOT_APPLICABLE"
    historical_eligible = valid and x is not None and not quality and not retrospective_reasons
    if not historical_eligible:
        state = "NOT_APPLICABLE"
    actual = sorted(d for d in rows if effective <= d <= end)
    return dict(contract_version=CONTRACT, mean=mean if valid else None, stddev=std if valid else None,
        lower=lower, upper=upper, z=(x-mean)/std if valid and std and x is not None else None,
        percentile=percentile, percentile_scale="0_100", percentile_descriptive_only=not valid or bool(quality),
        valid_weeks=n, expected_weeks=len(expected) if calendar_ok else None, coverage=coverage,
        observed_weeks=sum(d in rows for d in expected), span_eligible=span_ok,
        reference_valid=valid, lower_bound_usable=bool(valid and lower>0 and std>0),
        observed_band_coverage=Decimal(sum(lower<=v<=upper for v in samples))/n if valid else None,
        requested_window={"start":start.isoformat(),"end":as_of,"years":years},
        effective_window={"start":effective.isoformat(),"end":as_of,"end_exclusive":True},
        actual_start=actual[0].isoformat() if actual else None, actual_end=actual[-1].isoformat() if actual else None,
        legal_start=legal_start, reasons=reasons, eligibility_reasons=quality,
        observation_state=state, historical_signal_eligible=historical_eligible,
        retrospective_observation=dict(eligible=retrospective_valid,state=retrospective_state,
            basis="CURRENT_REVISION_RETROSPECTIVE" if method.get("pit") is not True else "ASOF_SOURCE_REFERENCE",
            attention_level="UNASSESSED",reason_codes=retrospective_reasons),
        current=latest, points=weekly,
        freshness_status="CURRENT" if fresh else "HISTORICAL_OR_UNVERIFIED", lag_trading_sessions=lag,
        min_valid_weeks=min_weeks,min_history_years=min_years,min_time_coverage=Decimal(min_coverage),ddof=1)


def legal_history_start(entity, descriptor, raw=None):
    """Never substitute the first downloaded date for a legal existence date."""
    for source in (entity, descriptor, raw or {}):
        for key in ("listed_date", "listing_date", "legal_start_date", "legal_history_start"):
            if source.get(key):
                date.fromisoformat(source[key])
                return source[key]
    return None


def tag(code, category, label, reason, *, rule=None, values=None, period=None,
        comparison_period=None, source_refs=None, updated_at=None):
    return dict(code=code,category=category,label=label,reason=reason,rule=rule or code,
                values=values or {},period=period,comparison_period=comparison_period,
                source_refs=source_refs or [],updated_at=updated_at)


def fundamental_tags(facts, *, as_of, financial=False):
    """Only structured, sourced, comparable facts. Never parse seed prose.

    Input periods use period_end/comparison_period_end, available_at/source_refs,
    comparable=true and CNY unit; profit/adjusted profit/CFO are same YTD scope.
    """
    if not facts:
        return []
    from .contracts_v1 import instant, close_at
    if (facts.get("comparable") is not True or not facts.get("source_refs")
            or facts.get("amount_unit") != "CNY" or not facts.get("available_at")):
        return []
    if instant(facts["available_at"]) > close_at(as_of):
        return []
    period, prior = facts.get("period_end"), facts.get("comparison_period_end")
    if not period or not prior:
        return []
    d,p = date.fromisoformat(period), date.fromisoformat(prior)
    if d>date.fromisoformat(as_of) or d.year-p.year!=1 or (d.month,d.day)!=(p.month,p.day):
        return []
    common=dict(period=period,comparison_period=prior,source_refs=facts["source_refs"],updated_at=facts["available_at"])
    out=[]
    profit, old_profit, adjusted, old_adjusted, cfo = [number(facts.get(k)) for k in
        ("parent_profit", "prior_parent_profit", "adjusted_profit", "prior_adjusted_profit", "operating_cash_flow")]
    if old_adjusted is not None and old_adjusted>0 and adjusted is not None and adjusted<=old_adjusted*Decimal("0.8"):
        out.append(tag("ADJUSTED_EARNINGS_REVIEW","FUNDAMENTAL","扣非盈利待核","同期扣非利润下降至少20%或转亏，需解释原因。",
            values={"current":adjusted,"previous":old_adjusted,"change_ratio":adjusted/old_adjusted-1},**common))
    if not financial and profit is not None and profit>0 and cfo is not None and cfo<0:
        out.append(tag("CASH_FLOW_REVIEW","FUNDAMENTAL","现金流待核","同期间归母盈利为正而经营现金流为负；不直接判定恶化。",
            values={"parent_profit":profit,"operating_cash_flow":cfo,"prior_operating_cash_flow":number(facts.get("prior_operating_cash_flow")),"ttm_operating_cash_flow":number(facts.get("ttm_operating_cash_flow"))},**common))
    if all(v is not None for v in (profit,old_profit,adjusted,old_adjusted)) and profit>old_profit and adjusted<old_adjusted:
        out.append(tag("PROFIT_BASIS_REVIEW","FUNDAMENTAL","利润口径差异待核","归母增长而扣非下降，需解释汇兑、套保、处置或并购等事项。",
            values={"parent_profit":profit,"prior_parent_profit":old_profit,"adjusted_profit":adjusted,"prior_adjusted_profit":old_adjusted},**common))
    if facts.get("restructuring_break") is True and facts.get("event_effective_date") and facts["event_effective_date"]<=as_of:
        out.append(tag("RESTRUCTURING_REVIEW","FUNDAMENTAL","重组口径待核","重大重组导致历史可比性中断。",**common))
    return out


REASON_LABELS = {
    "CURRENCY_OR_UNIT_CONFLICT":"市值与利润的币种或金额单位冲突",
    "CURRENCY_OR_UNIT_UNVERIFIED":"市值与利润的币种或金额单位尚未核验",
    "CAPITAL_OR_EARNINGS_SCOPE_CONFLICT":"市值与盈利归属口径冲突",
    "ORDINARY_SHARE_EARNINGS_UNVERIFIED":"普通股收益调整尚未独立核验；仅作已披露归母口径观察",
    "ZERO_OR_MISSING_STANDARD_DEVIATION":"标准差为零或缺失，不能形成上下参考区间",
    "NON_POSITIVE_LOWER_REFERENCE":"下参考线非正，历史分布不支持低位判断",
    "CURRENT_TTM_PERIOD_OR_VALUE_MISSING":"当前归母TTM金额或报告期缺失",

    "CALENDAR_COVERAGE_UNVERIFIED":"交易日历覆盖尚未确认",
    "LEGAL_HISTORY_START_UNKNOWN":"上市日期或序列合法起点待补齐",
    "HISTORY_LESS_THAN_THREE_YEARS":"合法可用历史不足三年",
    "INSUFFICIENT_VALID_WEEKS":"有效历史周样本不足120个",
    "INSUFFICIENT_TIME_COVERAGE":"有效历史周覆盖不足80%或尚不可判定",
    "EARNINGS_MEASURE_UNVERIFIED":"供应商PE盈利期间口径待核",
    "PIT_UNVERIFIED":"历史当时可得性未验证，仅限明确标识的回溯观察",
    "EARNINGS_TIME_BASIS_UNVERIFIED":"利润时间口径未确认为当时已披露",
    "CURRENT_POINT_STALE_OR_UNVERIFIED":"当前值日期过期或未确认交易日",
    "REFERENCE_DISTORTED":"明确异常规则命中，参考线失真待核",
    "DATA_QUALITY_UNVERIFIED":"数据质量尚未通过验证",
    "FULL_HISTORICAL_INDUSTRY_UNVERIFIED":"完整历史行业成分及口径待核",
    "FULL_INDUSTRY_SERIES_MISSING":"完整行业序列待补齐，未使用代表股替代",
    "FULL_INDUSTRY_COVERAGE_UNVERIFIED":"完整行业覆盖或申万2021分类待核",
    "ENTITY_NOT_IN_SNAPSHOT":"当前快照尚无该对象数据",
    "SERIES_NOT_AVAILABLE":"该对象序列尚不可用",
    "MISSING_CURRENT_PE":"当前PE数据缺失",
    "INVALID_CAPITAL_INPUT":"价格、市值或股本输入无效",
    "INVALID_EARNINGS_INPUT":"利润输入无效",
    "NON_POSITIVE_EARNINGS":"归母TTM非正，PE不适用",
    "MISSING_OR_INVALID_PE":"PE缺失或数值无效",
    "FUNDAMENTAL_FACTS_INVALID":"财务来源字段或比较期间需核对",
}


def reason_label(code):
    if code.startswith("SERIES_READ_FAILED"):
        return "序列读取失败，需检查缓存与来源证据"
    return REASON_LABELS.get(code, "来源返回待核事项："+code)


def financial_context_observation(context, *, entity_id, as_of, financial=False):
    """Consume the real vo1.financial-context.v1 producer, without promoting PIT.

    Only report-date/notice-date rows within the point's information boundary are
    used. Vendor growth ratios stay vendor-reported; unmatched raw comparatives
    are not silently substituted for adjusted growth ratios.
    """
    if not context:
        return dict(tags=[],status="NOT_EVALUATED",reason="财务来源尚未取得")
    if context.get("entity_id") != entity_id or context.get("schema_version")!="vo1.financial-context.v1":
        raise ValueError("FINANCIAL_CONTEXT_IDENTITY_MISMATCH")
    histories={}
    for kind in ("income","cashflow","balance"):
        records={}
        for row in context.get("reports",{}).get(kind,[]):
            notice=row.get("notice_date")
            if not notice or not notice<as_of or row["report_period"]>as_of:
                continue
            if row.get("currency")!="CNY" or row.get("scope")!="PROVIDER_CONSOLIDATED" or not row.get("source_refs"):
                continue
            if row.get("issuer_id")!=context.get("issuer_id"):
                raise ValueError("FINANCIAL_CONTEXT_ISSUER_MISMATCH")
            records[row["report_period"]]=row
        histories[kind]=records
    if not histories["income"]:
        return dict(tags=[],status="NOT_EVALUATED",reason="估值日之前尚无可用的已公告利润表")
    period=max(histories["income"])
    row=histories["income"][period]
    values=row["values"]
    previous=str(int(period[:4])-1)+period[4:]
    prior=histories["income"].get(previous,{})
    cash=histories["cashflow"].get(period)
    sources=list(row["source_refs"])
    common=dict(period=period,comparison_period=previous,source_refs=sources,updated_at=row["notice_date"])
    tags=[]
    adj=number(values.get("deducted_parent_netprofit_cny"))
    old_adj=number(prior.get("values",{}).get("deducted_parent_netprofit_cny"))
    adj_yoy=number(values.get("provider_deducted_netprofit_yoy_percent"))
    parent_yoy=number(values.get("provider_parent_netprofit_yoy_percent"))
    if old_adj is not None and old_adj>0 and adj is not None and ((adj_yoy is not None and adj_yoy<=-20) or adj<0):
        tags.append(tag("ADJUSTED_EARNINGS_REVIEW","FUNDAMENTAL","扣非盈利待核",
            "供应商披露的同期扣非利润下降至少20%或由正转负；比较口径尚未独立核验。",
            rule="PROVIDER_ADJUSTED_YOY_LE_MINUS_20_OR_TURN_LOSS",
            values={"adjusted_profit":adj,"prior_adjusted_profit":old_adj,"provider_yoy_percent":adj_yoy},**common))
    if parent_yoy is not None and adj_yoy is not None and parent_yoy>0 and adj_yoy<0:
        tags.append(tag("PROFIT_BASIS_REVIEW","FUNDAMENTAL","利润口径差异待核",
            "供应商报告归母同比增长、扣非同比下降，需解释汇兑、套保、处置或并购，不能直接判为主业恶化。",
            values={"provider_parent_yoy_percent":parent_yoy,"provider_adjusted_yoy_percent":adj_yoy},**common))
    cash_values=cash.get("values",{}) if cash else {}
    profit=number(values.get("parent_netprofit_cny"))
    cfo=number(cash_values.get("operating_cash_flow_cny"))
    prior_cash=histories["cashflow"].get(previous,{})
    prior_cfo=number(prior_cash.get("values",{}).get("operating_cash_flow_cny"))
    annual_cash=histories["cashflow"].get(str(int(period[:4])-1)+"-12-31",{})
    annual_cfo=number(annual_cash.get("values",{}).get("operating_cash_flow_cny"))
    ttm_cfo=cfo if period.endswith("12-31") else cfo+annual_cfo-prior_cfo if all(v is not None for v in (cfo,annual_cfo,prior_cfo)) else None
    if not financial and cash and profit is not None and profit>0 and cfo is not None and cfo<0:
        refs=sources+cash["source_refs"]+prior_cash.get("source_refs",[])+annual_cash.get("source_refs",[])
        tags.append(tag("CASH_FLOW_REVIEW","FUNDAMENTAL","现金流待核",
            "同一累计期间归母盈利为正而经营现金流为负；需解释回款、采购付款及营运资本，不能直接判定恶化或以季节性放行。",
            values={"parent_profit":profit,"operating_cash_flow":cfo,"prior_operating_cash_flow":prior_cfo,
                    "ttm_operating_cash_flow":ttm_cfo,"ttm_basis":"CURRENT_PROVIDER_REVISION"},
            period=period,comparison_period=previous,source_refs=refs,updated_at=max(row["notice_date"],cash["notice_date"])))
    for item in tags:
        item.update(pit=False,historical_signal_eligible=False,comparison_basis="PROVIDER_CURRENT_REVISION_NOT_INDEPENDENTLY_VERIFIED")
    return dict(tags=tags,status="SOURCE_REPORTED_REVIEW_ONLY",period=period,comparison_period=previous,
        source_refs=sources,pit=False,historical_signal_eligible=False,financial_quality_status="NOT_EVALUATED",
        financial_sector_metrics_status=context.get("financial_sector_metrics_status"),
        values={"parent_profit":profit,"adjusted_profit":adj,"operating_cash_flow":cfo,
                "prior_operating_cash_flow":prior_cfo,"ttm_operating_cash_flow":ttm_cfo},
        gaps=context.get("gaps",[]))
