"""Explain financing assumptions without certifying settlement or refinancing."""
from datetime import date
from decimal import Decimal, localcontext


def _amount(value):
    if not isinstance(value, str):
        raise ValueError("FINANCING_COVERAGE_AMOUNT_REQUIRED")
    result = Decimal(value)
    if not result.is_finite() or result < 0:
        raise ValueError("FINANCING_COVERAGE_AMOUNT_INVALID")
    return result


def compare_financing_policy_coverage(*, schedule, modeled):
    if modeled is None:
        return {"status": "UNAVAILABLE", "reason": "HISTORICAL_POLICY_PROJECTION_MISSING",
                "action": "no_order", "actual_cash_verified": False}
    if set(modeled) != {"bear", "base", "bull"}:
        raise ValueError("FINANCING_COVERAGE_THREE_SCENARIOS_REQUIRED")
    year = date.fromisoformat(schedule["period_end"]).year
    reported = schedule["reported_ytd_cny"]
    with localcontext() as context:
        context.prec = 48
        borrowed = _amount(reported["borrowings_received_cny"])
        repaid = _amount(reported["debt_repayments_paid_cny"])
        # Only issues starting in the remaining portion of this financial year.
        later = Decimal(0)
        due = Decimal(0)
        for row in schedule["later_issues"].values():
            terms = row["terms"]
            start = date.fromisoformat(terms["interest_start"])
            maturity = date.fromisoformat(terms["maturity"])
            principal = _amount(terms["face_value_cny"])
            if date.fromisoformat(schedule["period_end"]) < start <= date(year, 12, 31):
                later += principal * _amount(terms["issue_price_per_100_face_cny"]) / 100
                if maturity.year == year:
                    due += principal
        rows = []
        for name in ("bear", "base", "bull"):
            policy = modeled[name]
            new = _amount(policy["new_borrowing"])
            repayment = _amount(policy["debt_repayment"])
            remaining = new - borrowed
            remaining_repayment = repayment - repaid
            rows.append({"scenario": name, "remaining_borrowing_assumption_cny": str(remaining),
                         "issuance_at_disclosed_price_cny": str(later),
                         "additional_funding_assumption_cny": str(max(Decimal(0), remaining - later)),
                         "remaining_repayment_assumption_cny": str(remaining_repayment),
                         "known_same_year_contractual_principal_cny": str(due),
                         "contractual_principal_shortfall_cny": str(max(Decimal(0), due - remaining_repayment)),
                         "reported_flow_conflict": remaining < 0 or remaining_repayment < 0})
    return {"status": "ASSUMPTIONS_REQUIRE_EVIDENCE", "period_end": schedule["period_end"],
            "scenarios": rows, "actual_cash_verified": False, "complete_debt_scope": False,
            "formal_eligibility": False, "action": "no_order"}
