"""Carry already verified annual gross cash into F2's exact-model matcher."""
from copy import deepcopy
from decimal import Decimal

def read_f2_cash_entitlement(pages, *, symbol):
    """Preserve payment uncertainty; do not recompute a rounded per-share total."""
    from ...infrastructure.filings.szse_cash_entitlement import parse_mixed_cash_entitlement
    from ...infrastructure.filings.native_capital_observation_v1 import parse_native_capital_observation

    result = parse_mixed_cash_entitlement(pages, symbol=symbol)
    if result.get("parser_version") != "szse-mixed-payment-cash-entitlement-v1":
        return result
    native = parse_native_capital_observation(pages, symbol=symbol)
    pairs = {
        "symbol": "symbol", "published_date": "observation_date",
        "eligible_distribution_shares": "distribution_base_shares",
        "excluded_repurchase_shares": "excluded_repurchase_shares",
        "record_date": "record_date", "ex_date": "ex_date",
        "clearing_house_scheduled_payment_date": "agency_payment_date",
    }
    if (native.get("status") != "VERIFIED" or native.get("kind") != "dividend_implementation"
            or native.get("action") != "no_order"
            or any(result.get(left) != native.get(right) for left, right in pairs.items())):
        raise ValueError("F2_ANNUAL_ENTITLEMENT_NATIVE_IDENTITY_MISMATCH")
    amount = native.get("declared_ordinary_dividend_cny")
    try:
        gross = Decimal(str(amount))
        valid = gross.is_finite() and gross > 0
    except (ValueError, TypeError, ArithmeticError):
        valid = False
    refs = [deepcopy(ref) for ref in native.get("evidence_refs", [])
            if ref.get("field") == "declared_ordinary_dividend_cny"]
    if not valid or not refs:
        raise ValueError("F2_ANNUAL_ENTITLEMENT_GROSS_SOURCE_REQUIRED")
    return dict(result, gross_declared_cash_cny=amount, gross_declared_cash_evidence=refs,
                f2_adapter_version="f2-cash-entitlement-v2")
