"""PIT cumulative earnings and descriptive weekly PE statistics."""
from decimal import Decimal
from datetime import timedelta
from .contracts_v1 import decimal, day, months_before, latest, result, instant, close_at, require_close, financial_identity

def calculate_ttm(reports, *, cutoff):
    cutoff = instant(cutoff)
    eligible = []
    identity = None
    for row in reports:
        if row.get("actual") is not True or instant(row["available_at"]) > cutoff:
            continue
        if instant(row["published_at"]) > instant(row["available_at"]):
            raise ValueError("Report availability precedes publication")
        if not row.get("revision_id") or row.get("pit_status") != "VERIFIED":
            raise ValueError("Verified report version required")
        current_identity = financial_identity(row)
        if identity is not None and identity != current_identity:
            raise ValueError("Mixed issuer/currency/scope/accounting basis")
        identity = current_identity
        if row.get("period_basis") not in ("CUMULATIVE", "SINGLE_QUARTER"):
            raise ValueError("Explicit period_basis required")
        if row["period_basis"] != "CUMULATIVE":
            continue  # Independent single-quarter records cannot duplicate YTD reports.
        period = day(row["report_period_end"])
        if (period.month, period.day) not in ((3,31),(6,30),(9,30),(12,31)):
            raise ValueError("Calendar fiscal quarter end required")
        if period > cutoff.date():
            raise ValueError("Future actual period")
        eligible.append(dict(row, report_period_end=period.isoformat()))
    rows = latest(eligible, cutoff, "report_period_end")
    if not rows:
        return result(earnings=None, reason="MISSING_REPORT")
    end = max(rows)
    period = day(end)
    keys = [end] if period.month == 12 else [end, f"{period.year-1}-12-31", f"{period.year-1}-{period.month:02d}-{period.day:02d}"]
    if any(k not in rows for k in keys):
        return result(earnings=None, reason="MISSING_TTM_BRIDGE")
    selected = [rows[k] for k in keys]
    if any(r.get("status", "ACTIVE") in ("CANCELLED", "WITHDRAWN", "SUPERSEDED") for r in selected):
        return result(earnings=None, reason="WITHDRAWN_REPORT")
    if any(r.get("status", "ACTIVE") != "ACTIVE" for r in selected):
        raise ValueError("Unknown report status")
    # A restatement/comparability tag is additional evidence, never a substitute
    # for issuer/currency/scope/earnings/accounting identities above.
    tags = {r.get("comparability_key") for r in selected}
    if len(tags) != 1 or None in tags:
        return result(earnings=None, reason="INCOMPARABLE_REPORTS")
    values = [decimal(r["earnings"]) for r in selected]
    return result(earnings=values[0] if len(values)==1 else values[0]+values[1]-values[2], reports=selected,
                  issuer_id=identity[0], currency=identity[1], scope=identity[2],
                  earnings_basis=identity[3], accounting_basis=identity[4], earnings_measure="TTM",
                  earnings_time_basis="ASOF_DISCLOSED")


def calculate_pe(price, total_common_shares, earnings, *, extreme_pe_threshold="1000"):
    """Arithmetic primitive. Use calculate_pe_point for source/basis admission."""
    if any(x is None for x in (price, total_common_shares, earnings)):
        return result(pe=None, reason="MISSING_INPUT")
    p, n, e = map(decimal, (price, total_common_shares, earnings))
    if p <= 0 or n <= 0:
        return result(pe=None, reason="INVALID_CAPITAL")
    threshold = decimal(extreme_pe_threshold)
    if threshold <= 0:
        raise ValueError("Positive descriptive extreme threshold required")
    return result(market_cap=p*n, earnings=e, pe=p*n/e if e>0 else None,
                  extreme_pe=e>0 and p*n/e>threshold, extreme_pe_threshold=threshold,
                  reason=None if e>0 else "NON_POSITIVE_EARNINGS")

def reference_statistics(points, *, at, expected_dates, years=8, mode="CURRENT_WINDOW_FIXED", min_samples=104, min_coverage="0.8", current_pe=None):
    if min_samples < 2 or not Decimal(0) <= decimal(min_coverage) <= Decimal(1):
        raise ValueError("Invalid statistics threshold")
    if mode not in ("CURRENT_WINDOW_FIXED", "ROLLING_ASOF") or years not in (3,5,8,10):
        raise ValueError("Invalid reference configuration")
    at = day(at)
    start = months_before(at, years*12)
    included = lambda d: start <= d <= at if mode == "CURRENT_WINDOW_FIXED" else start <= d < at
    expected = {day(d) for d in expected_dates if included(day(d))}
    if len({d.isocalendar()[:2] for d in expected}) != len(expected):
        raise ValueError("Expected dates must be weekly endpoints")
    seen = set()
    values = []
    acquired = 0
    for point in points:
        d = day(point["date"])
        if d in seen:
            raise ValueError("Duplicate point")
        seen.add(d)
        if d not in expected:
            continue
        complete = point.get("data_complete", point.get("pe") is not None)
        if not isinstance(complete, bool) or (not complete and point.get("pe") is not None):
            raise ValueError("Inconsistent point data completeness")
        acquired += complete
        if point.get("pe") is not None and decimal(point["pe"]) > 0:
            values.append(decimal(point["pe"]))
    n = len(values)
    coverage = Decimal(n)/len(expected) if expected else Decimal(0)
    output = dict(valid_weeks=n, acquired_weeks=acquired, expected_weeks=len(expected), coverage=coverage,
                  observed_band_coverage=None, lower_bound_usable=False,
                  mean=None, stddev=None, lower=None, upper=None, percentile=None, state="NOT_APPLICABLE", mode=mode)
    if n < max(2,min_samples) or coverage < decimal(min_coverage):
        return result(**output)
    mean = sum(values)/n
    std = (sum((v-mean)**2 for v in values)/(n-1)).sqrt()
    lower, upper = mean-std, mean+std
    output.update(mean=mean, stddev=std, lower=lower, upper=upper, lower_bound_usable=lower>0 and std>0,
                  observed_band_coverage=Decimal(sum(lower<=v<=upper for v in values))/n)
    if current_pe is not None and decimal(current_pe)>0:
        x = decimal(current_pe)
        output["percentile"] = (Decimal(sum(v<x for v in values))+Decimal('0.5')*sum(v==x for v in values))/n
        if std > 0:
            output["state"] = "ABOVE_REFERENCE" if x>upper else "BELOW_REFERENCE" if lower>0 and x<lower else "WITHIN_REFERENCE"
    return result(**output)


def calculate_pe_point(price, shares, earnings, *, as_of, cutoff):
    """Admit dated unadjusted price, issuer-total shares and PIT TTM result."""
    require_close(as_of, cutoff)
    financial_identity(earnings)
    if earnings.get("earnings_measure") != "TTM" or earnings.get("earnings_time_basis") != "ASOF_DISCLOSED":
        raise ValueError("Disclosed TTM required")
    for row in (price, shares):
        if row.get("issuer_id") != earnings["issuer_id"]:
            raise ValueError("Issuer mismatch")
        if instant(row["available_at"]) > instant(cutoff):
            raise ValueError("Future price or shares")
    if (price.get("price_basis") != "UNADJUSTED" or day(price["date"]) != day(as_of)
            or price.get("currency") != earnings["currency"]):
        raise ValueError("Wrong quote basis/date/currency")
    if (shares.get("capital_basis") != "A_PRICE_ISSUER_TOTAL_COMMON_SHARES"
            or not day(shares["valid_from"]) <= day(as_of)
            or shares.get("valid_to") is not None and day(as_of) >= day(shares["valid_to"])):
        raise ValueError("Wrong historical issuer shares")
    for report in earnings.get("reports", []):
        if instant(report["available_at"]) > instant(cutoff):
            raise ValueError("Future earnings")
    if not earnings.get("reports"):
        raise ValueError("TTM report evidence required")
    verified = calculate_ttm(earnings["reports"], cutoff=cutoff)
    if verified.get("earnings") != earnings.get("earnings") or financial_identity(verified) != financial_identity(earnings):
        raise ValueError("TTM result does not match report evidence")
    output = calculate_pe(price.get("close"), shares.get("total_common_shares"), earnings.get("earnings"))
    return dict(output, date=day(as_of).isoformat(), point_at=close_at(as_of), information_cutoff=close_at(as_of),
                capital_basis=shares["capital_basis"], earnings_measure="TTM", earnings_time_basis="ASOF_DISCLOSED")


def weekly_endpoints(trading_dates, *, as_of, exists_from, calendar_through):
    """Calendar is authoritative and complete through the current natural week.

    Select the last completed session, not the last quote acquired. Empty holiday
    weeks have no endpoint. An endpoint is provisional if a later scheduled
    session remains in its natural week.
    """
    end, start = day(as_of), day(exists_from)
    week_end = end + timedelta(days=6-end.weekday())
    if day(calendar_through) < week_end:
        raise ValueError("Calendar must cover the entire current week")
    dates = [day(d) for d in trading_dates]
    if len(dates) != len(set(dates)) or any(d > day(calendar_through) for d in dates):
        raise ValueError("Invalid calendar dates")
    if end not in dates:
        raise ValueError("as_of must be a completed trading session")
    weeks = {}
    for d in sorted(dates):
        if start <= d <= end:
            weeks[d.isocalendar()[:2]] = d
    return [dict(date=d.isoformat(), provisional=any(future > end and future.isocalendar()[:2] == d.isocalendar()[:2] for future in dates),
                 point_at=close_at(d), information_cutoff=close_at(d)) for d in weeks.values()]


def sample_weekly(points, *, trading_dates, as_of, exists_from, calendar_through):
    endpoints = weekly_endpoints(trading_dates, as_of=as_of, exists_from=exists_from, calendar_through=calendar_through)
    by_date = {}
    for point in points:
        d = day(point["date"]).isoformat()
        if d in by_date:
            raise ValueError("Duplicate daily point")
        if point.get("information_cutoff") is not None and instant(point["information_cutoff"]) > close_at(d):
            raise ValueError("Point uses after-close information")
        if point.get("point_at") is not None and instant(point["point_at"]) != close_at(d):
            raise ValueError("Point is not a formal close")
        by_date[d] = point
    return [dict(by_date.get(e["date"], {"pe": None, "data_complete": False, "reason": "MISSING_WEEK_ENDPOINT"}), **e)
            for e in endpoints]


SERIES_DIMENSIONS = ("series_id", "earnings_time_basis", "membership_basis", "capital_basis", "coverage_basis", "earnings_measure")


def series_statistics(points, *, trading_dates, as_of, exists_from, calendar_through,
                      series, years=8, mode="CURRENT_WINDOW_FIXED", min_samples=104, min_coverage="0.8"):
    """Return raw weekly points plus fixed horizontal or strictly prior rolling lines.

    Calendar and legal existence define denominators, never first acquired data.
    Every point must identify its series; optional dimensions must match metadata.
    """
    if any(not series.get(k) for k in SERIES_DIMENSIONS):
        raise ValueError("Explicit series identity and dimensions required")
    for point in points:
        if point.get("series_id") != series["series_id"] or any(
                k in point and point[k] != series[k] for k in SERIES_DIMENSIONS):
            raise ValueError("Cannot mix series or earnings measures")
    sampled = sample_weekly(points, trading_dates=trading_dates, as_of=as_of,
                            exists_from=exists_from, calendar_through=calendar_through)
    expected = [p["date"] for p in sampled]
    requested_start = months_before(as_of, years*12)
    effective_start = max(requested_start, day(exists_from))
    visible = [p for p in sampled if day(p["date"]) >= effective_start]
    stats = reference_statistics(sampled, at=as_of, expected_dates=expected, years=years,
                                 mode=mode, min_samples=min_samples, min_coverage=min_coverage,
                                 current_pe=visible[-1].get("pe") if visible else None)
    output = []
    for point in visible:
        point_stats = reference_statistics(sampled, at=as_of if mode=="CURRENT_WINDOW_FIXED" else point["date"],
                    expected_dates=expected, years=years, mode=mode, min_samples=min_samples,
                    min_coverage=min_coverage, current_pe=point.get("pe"))
        output.append(dict(point, reference=point_stats))
    return result(series=dict(series), reference_mode=mode, points=output, statistics=stats,
                  requested_window={"years": years, "start": requested_start, "end": day(as_of)},
                  effective_statistics_window={"start": effective_start, "end": day(as_of)},
                  data_coverage={k:stats[k] for k in ("valid_weeks", "acquired_weeks", "expected_weeks", "coverage")},
                  shorter_existence=day(exists_from)>requested_start,
                  reference_label="Current-window retrospective reference; not a historical signal" if mode=="CURRENT_WINDOW_FIXED"
                    else "Rolling reference on the supplied series; PIT depends on input provenance")
