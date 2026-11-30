"""Events use gross cash_amount / per_shares and holder-only share_factor to D.
Coverage must attest the entire calendar window; factor includes same-day bonus shares.
"""
from decimal import Decimal
from .contracts_v1 import day, months_before, decimal, latest, result, instant, require_close

def calculate_dividend(events, *, as_of, cutoff, coverage_complete):
    require_close(as_of, cutoff)
    start, end = months_before(as_of), day(as_of)
    total = Decimal(0)
    used = []
    regular = special = Decimal(0)
    try:
        normalized = []
        identities = set()
        for raw in events:
            if instant(raw["available_at"]) > instant(cutoff):
                continue
            if not raw.get("batch_id") or not raw.get("security_id"):
                raise ValueError("Canonical batch and security required")
            identities.add(raw["security_id"])
            # Adapter assigns canonical batch across proposal/resolution/implementation.
            # Vendor record IDs are provenance, not additional distributions.
            normalized.append(dict(raw, event_id=raw["batch_id"]))
        if len(identities) > 1:
            raise ValueError("Mixed securities")
        for event in latest(normalized, cutoff, "batch_id").values():
            if event["status"] in ("CANCELLED", "WITHDRAWN", "PROPOSED", "APPROVED", "SUPERSEDED"):
                continue
            if not start < day(event["ex_date"]) <= end:
                continue
            implementation_at = instant(event["implementation_available_at"])
            if implementation_at > instant(cutoff):
                continue
            if implementation_at < instant(event["implementation_published_at"]):
                raise ValueError("Implementation availability precedes publication")
            if (event["status"] != "IMPLEMENTED" or not event["implementation_evidence"]
                or event["currency"] != "CNY" or event["tax_basis"] != "GROSS"
                or event["security_type"] != "A_COMMON"
                or event["factor_basis"] != "HOLDER_SHARE_CONVERSION"
                or day(event["share_factor_from"]) != day(event["record_date"])
                or day(event["share_factor_to"]) != end
                or day(event["record_date"]) > day(event["ex_date"])
                or instant(event["factor_available_at"]) > instant(cutoff)
                or not set(event["share_change_types"]).issubset({"BONUS", "SPLIT", "CONSOLIDATION"})):
                raise ValueError("Unverified event basis")
            amount, units, factor = map(decimal, (event["cash_amount"], event["per_shares"], event["share_factor"]))
            if amount < 0 or units <= 0 or factor <= 0:
                raise ValueError("Invalid event amount or conversion")
            if factor != 1 and not event["share_change_types"]:
                raise ValueError("Non-unit factor requires holder share changes")
            adjusted = amount / units / factor
            total += adjusted
            if event.get("kind") == "regular":
                regular += adjusted
            elif event.get("kind") == "special":
                special += adjusted
            used.append(event)
        if coverage_complete is not True:
            raise ValueError("Incomplete event coverage")
    except (KeyError, ValueError, TypeError) as exc:
        return result(status="UNKNOWN", dps=None, reason=str(exc))
    classified = all(e.get("kind") in ("regular", "special") for e in used)
    return result(regular_dps=regular if classified else None, special_dps=special if classified else None,
                  basis_id="CN_A_GROSS_CASH_EXDATE_TTM_CURRENT_SHARE_V1",
                  status="KNOWN_POSITIVE" if total > 0 else "KNOWN_ZERO", dps=total,
                  events=used, window_start=start, window_end=end,
                  special_classification_complete=classified)

def rank_dividends(rows, *, as_of, universe_complete=False, limit=30):
    as_of = day(as_of)
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 1:
        raise ValueError("Positive limit required")
    ids = [r["security_id"] for r in rows]
    if len(ids) != len(set(ids)):
        raise ValueError("Duplicate security")
    ranked, excluded = [], {}
    unresolved = price_count = dividend_count = 0
    for row in rows:
        if row.get("exclusion_reason"):
            reason = row["exclusion_reason"]
            excluded[reason] = excluded.get(reason, 0) + 1
            continue
        dividend = row["dividend"]
        try:
            dps = decimal(dividend["dps"])
            dividend_ok = ((dividend["status"] == "KNOWN_POSITIVE" and dps > 0)
                           or (dividend["status"] == "KNOWN_ZERO" and dps == 0))
        except (ValueError, KeyError):
            dividend_ok = False
        try:
            price_ok = (row.get("price_verified") is True and day(row["quote_date"]) == as_of
                        and decimal(row["close"]) > 0)
        except (ValueError, KeyError, TypeError):
            price_ok = False
        price_count += price_ok
        dividend_count += dividend_ok
        if not price_ok or not dividend_ok:
            unresolved += 1
        elif dividend["status"] == "KNOWN_POSITIVE":
            ranked.append(dict(row, dividend_yield=decimal(dividend["dps"]) / decimal(row["close"])))
    ranked.sort(key=lambda r: (-r["dividend_yield"], r["security_id"]))
    return result(rows=ranked[:limit], universe_count=len(rows), rule_excluded_count=sum(excluded.values()),
                  ranking_candidate_count=len(rows)-sum(excluded.values()), price_resolved_count=price_count,
                  dividend_resolved_count=dividend_count, rankable_positive_count=len(ranked),
                  unresolved_count=unresolved, excluded_by_reason=excluded,
                  ranking_scope="VERIFIED_DEFINED_UNIVERSE" if universe_complete is True and not unresolved else "COVERED_ONLY")
