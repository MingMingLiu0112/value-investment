"""Issuer-level complete-set aggregation. Repeated security rows must agree."""
from decimal import Decimal
from .contracts_v1 import decimal, result, financial_identity, day

def aggregate_group(rows, *, expected_issuer_ids, membership_basis, positive_only=False):
    if membership_basis not in ("HISTORICAL_EFFECTIVE_MEMBERS", "CURRENT_MEMBERS_BACKCAST", "CURRENT_CLASSIFICATION_LISTED_ASOF_BACKCAST"):
        raise ValueError("Unsupported self-calculated membership basis")
    expected = set(expected_issuer_ids)
    common_basis = None
    by_id = {}
    for row in rows:
        identity = row["issuer_id"]
        basis = financial_identity(row)[1:]
        if row.get("capital_basis") != "A_PRICE_ISSUER_TOTAL_COMMON_SHARES" or row.get("earnings_measure") != "TTM":
            raise ValueError("Incompatible group capital/earnings basis")
        if common_basis is not None and basis != common_basis:
            raise ValueError("Mixed group financial basis")
        common_basis = basis
        if identity not in expected:
            raise ValueError("Unexpected issuer")
        values = tuple(decimal(row[k]) if row.get(k) is not None else None for k in ("market_cap", "earnings"))
        if identity in by_id and by_id[identity] != values:
            raise ValueError("Conflicting issuer duplicates")
        if values[0] is not None and values[0] <= 0:
            raise ValueError("Invalid market cap")
        by_id[identity] = values
    complete = len(by_id)==len(expected) and all(None not in v for v in by_id.values()) and bool(expected)
    known = [v for v in by_id.values() if None not in v]
    used = [v for v in known if not positive_only or v[1]>0]
    market = sum((v[0] for v in used), Decimal(0))
    earnings = sum((v[1] for v in used), Decimal(0))
    return result(pe=market/earnings if complete and earnings>0 else None,
                  market_cap=market if complete else None, earnings=earnings if complete else None,
                  member_count=len(expected), price_share_covered_count=sum(v[0] is not None for v in by_id.values()),
                  earnings_covered_count=sum(v[1] is not None for v in by_id.values()),
                  profitable_count=sum(v[1] is not None and v[1]>0 for v in by_id.values()),
                  loss_count=sum(v[1] is not None and v[1]<0 for v in by_id.values()),
                  unknown_count=len(expected)-len(known), market_cap_coverage=Decimal(1) if complete else None,
                  coverage_basis="COMPLETE" if complete else "UNKNOWN", membership_basis=membership_basis,
                  series_id="HY_AGGREGATE_POSITIVE_ONLY_V1" if positive_only else "HY_AGGREGATE_NET_V1",
                  algorithm="HY_AGGREGATE_POSITIVE_ONLY_V1" if positive_only else "HY_AGGREGATE_NET_V1")


def select_members(members, *, at, snapshot_date, membership_basis):
    """Left-closed/right-open membership intervals; retain historical exits."""
    at, snapshot = day(at), day(snapshot_date)
    if at > snapshot:
        raise ValueError("Point after membership snapshot")
    selected = set()
    for row in members:
        if membership_basis == "HISTORICAL_EFFECTIVE_MEMBERS":
            use = day(row["valid_from"]) <= at and (row.get("valid_to") is None or at < day(row["valid_to"]))
        elif membership_basis in ("CURRENT_MEMBERS_BACKCAST", "CURRENT_CLASSIFICATION_LISTED_ASOF_BACKCAST"):
            use = day(row["valid_from"]) <= snapshot and (row.get("valid_to") is None or snapshot < day(row["valid_to"]))
            if membership_basis == "CURRENT_CLASSIFICATION_LISTED_ASOF_BACKCAST":
                use = use and day(row["listed_from"]) <= at
        else:
            raise ValueError("Unsupported membership basis")
        if use:
            selected.add(row["issuer_id"])
    return sorted(selected)
