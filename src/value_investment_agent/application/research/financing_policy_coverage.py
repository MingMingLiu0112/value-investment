"""Explain financing assumptions without certifying settlement or refinancing."""
from copy import deepcopy
from datetime import date
import re
from decimal import Decimal, localcontext


def _amount(value):
    if not isinstance(value, str):
        raise ValueError("FINANCING_COVERAGE_AMOUNT_REQUIRED")
    result = Decimal(value)
    if not result.is_finite() or result < 0:
        raise ValueError("FINANCING_COVERAGE_AMOUNT_INVALID")
    return result


def compare_financing_policy_coverage(*, schedule, modeled, candidate_context=None):
    if modeled is None:
        return {"status": "UNAVAILABLE", "reason": "HISTORICAL_POLICY_PROJECTION_MISSING",
                "action": "no_order", "actual_cash_verified": False}
    if set(modeled) != {"bear", "base", "bull"}:
        raise ValueError("FINANCING_COVERAGE_THREE_SCENARIOS_REQUIRED")
    if candidate_context is not None:
        if set(candidate_context) != {"candidate_binding", "input_descriptor_sha256", "financial_source_binding"}:
            raise ValueError("FINANCING_COVERAGE_CANDIDATE_CONTEXT_INVALID")
        for key in ("candidate_binding", "financial_source_binding"):
            ref = candidate_context[key]
            if (not isinstance(ref, dict) or set(ref) != {"path", "sha256"}
                    or not isinstance(ref["path"], str) or not ref["path"]
                    or not isinstance(ref["sha256"], str)
                    or not re.fullmatch(r"[0-9a-f]{64}", ref["sha256"])):
                raise ValueError("FINANCING_COVERAGE_SOURCE_BINDING_INVALID")
        fingerprint = candidate_context["input_descriptor_sha256"]
        if not isinstance(fingerprint, str) or not re.fullmatch(r"[0-9a-f]{64}", fingerprint):
            raise ValueError("FINANCING_COVERAGE_DESCRIPTOR_INVALID")
    year = date.fromisoformat(schedule["period_end"]).year
    reported = schedule["reported_ytd_cny"]
    with localcontext() as context:
        context.prec = 48
        borrowed = _amount(reported["borrowings_received_cny"])
        repaid = _amount(reported["debt_repayments_paid_cny"])
        # Only issues starting in the remaining portion of this financial year.
        later = Decimal(0)
        due = Decimal(0)
        matched_issues = []
        for code, row in schedule["later_issues"].items():
            terms = row["terms"]
            start = date.fromisoformat(terms["interest_start"])
            maturity = date.fromisoformat(terms["maturity"])
            principal = _amount(terms["face_value_cny"])
            if date.fromisoformat(schedule["period_end"]) < start <= date(year, 12, 31):
                disclosed = principal * _amount(terms["issue_price_per_100_face_cny"]) / 100
                later += disclosed
                if candidate_context is not None:
                    sources = row.get("sources")
                    if not isinstance(sources, list) or not sources:
                        raise ValueError("FINANCING_COVERAGE_ISSUE_SOURCES_REQUIRED")
                    for ref in sources:
                        if (not isinstance(ref, dict) or set(ref) != {"path", "sha256"}
                                or not isinstance(ref["path"], str) or not ref["path"]
                                or not isinstance(ref["sha256"], str)
                                or not re.fullmatch(r"[0-9a-f]{64}", ref["sha256"])):
                            raise ValueError("FINANCING_COVERAGE_ISSUE_SOURCE_INVALID")
                    if terms.get("code") != code:
                        raise ValueError("FINANCING_COVERAGE_ISSUE_CODE_MISMATCH")
                    matched_issues.append(dict(code=code, interest_start=start.isoformat(),
                        maturity=maturity.isoformat(), face_value_cny=str(principal),
                        issue_price_per_100_face_cny=terms["issue_price_per_100_face_cny"],
                        disclosed_gross_amount_cny=str(disclosed), sources=deepcopy(sources)))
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
    result = {"status": "ASSUMPTIONS_REQUIRE_EVIDENCE", "period_end": schedule["period_end"],
            "scenarios": rows, "actual_cash_verified": False, "complete_debt_scope": False,
            "formal_eligibility": False, "action": "no_order"}

    if candidate_context is not None:
        result["disclosure_matching"] = dict(
            schema_version="candidate-financing-disclosure-matching-v1",
            **deepcopy(candidate_context), issues=matched_issues,
            status="BOUND_DISCLOSURE_COMPARISON_NOT_CASH_ADOPTION",
            treatment="COMPARE_WITH_EXISTING_FORECAST_NO_AUTOMATIC_ADDITION",
            policy_modified=False, actual_cash_verified=False,
            cash_flow_recomputed=False, formal_eligibility=False, action="no_order")
    return result
