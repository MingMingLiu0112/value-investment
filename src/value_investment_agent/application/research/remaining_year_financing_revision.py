"""Prepare an explicit financing revision for the existing E1 successor.

The first year is revised; an explicit option also revises terminal rollover. Reported
YTD cash is not principal outstanding and the remainder is never a facility.
The existing successor still cold-replays sources and enforces cash feasibility.
"""
from copy import deepcopy
from datetime import datetime
from decimal import Decimal, InvalidOperation, localcontext

from .direct_owner_cash_research_v1 import _read
from .agent_review.quarterly_parent_cash_source import replay_quarterly_parent_cash
from .parent_direct_owner_cash_sources import _read_statement


FIELDS = {"new_borrowing": "borrowings_received_cny",
          "debt_repayment": "debt_repayments_paid_cny"}


def historical_q4_financing_reference(*, root, template_binding, now):
    """Reparse FY and Q3 comparative: historical seasonal cash, never a forecast."""
    template = _read(root, template_binding)
    receipt = _read(root, template["predecessor_binding"])
    original = _read(root, receipt["spec_binding"])
    year = int(template["period_end"][:4]) - 1
    matches = [s for s in original["owner_sources"] if s["period_end"] == f"{year}-12-31"]
    if len(matches) != 1 or template["period_end"] != f"{year + 1}-09-30":
        raise ValueError("FINANCING_REVISION_COMPARABLE_PERIOD_REQUIRED")
    annual = _read_statement(root, original["symbol"], original["issuer_name"], matches[0], now)
    quarter = replay_quarterly_parent_cash(root=root, source=template["quarterly_source"],
        symbol=original["symbol"], issuer_name=original["issuer_name"],
        period_end=template["period_end"], now=now, include_financing=True)
    rows = {}
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for target, qfield in FIELDS.items():
            field = "debt_repaid_cny" if target == "debt_repayment" else qfield
            fy = annual["cash_flow"][field]
            q3 = quarter["financing"][qfield]
            if any(r["scope"] != "ISSUER_PARENT_STANDALONE" or r["currency"] != "CNY" for r in (fy, q3)):
                raise ValueError("FINANCING_REVISION_SCOPE_MISMATCH")
            value = _amount(fy["current"]) - _amount(q3["comparative"])
            if value < 0:
                raise ValueError("FINANCING_REVISION_HISTORICAL_PERIOD_CONFLICT")
            rows[target] = dict(value=str(value), classification="DERIVED_FACT",
                annual_fact=fy, comparative_ytd_fact=q3)
    return dict(period_start=f"{year}-10-01", period_end=f"{year}-12-31",
        source_bindings=[deepcopy(matches[0]), deepcopy(template["quarterly_source"])],
        rows=rows, action="no_order", forecast=False, refinancing_capacity_verified=False)


def _amount(value):
    try:
        if not isinstance(value, str):
            raise ValueError("FINANCING_REVISION_DECIMAL_STRING_REQUIRED")
        number = Decimal(value)
        if not number.is_finite() or number < 0:
            raise ValueError("FINANCING_REVISION_NONNEGATIVE_FINITE_REQUIRED")
        return number
    except InvalidOperation as error:
        raise ValueError("FINANCING_REVISION_INVALID_AMOUNT") from error


def prepare_remaining_year_financing_revision(*, root, template_binding,
                                             q4_assumptions, run_id, now, terminal_one_turn=False):
    """Return a new v1 spec and audit, without overwriting or registering anything."""
    if now.utcoffset() is None or not isinstance(run_id, str) or not run_id.strip():
        raise ValueError("FINANCING_REVISION_TIME_OR_ID_REQUIRED")
    if type(terminal_one_turn) is not bool:
        raise ValueError("FINANCING_REVISION_EXPLICIT_TERMINAL_MODE_REQUIRED")
    old = _read(root, template_binding)
    if (old.get("schema_version") != "parent-remaining-year-successor-spec-v1"
            or old.get("action") != "no_order" or run_id == old.get("run_id")
            or datetime.fromisoformat(old["computed_at"]) > now):
        raise ValueError("FINANCING_REVISION_TEMPLATE_INVALID")
    predecessor_receipt = _read(root, old["predecessor_binding"])
    original = _read(root, predecessor_receipt["spec_binding"])
    original_result = _read(root, predecessor_receipt["result_binding"])
    observed = replay_quarterly_parent_cash(
        root=root, source=old["quarterly_source"], symbol=original["symbol"],
        issuer_name=original["issuer_name"], period_end=old["period_end"],
        now=now, include_financing=True,
    )
    if set(q4_assumptions) != {"bear", "base", "bull"}:
        raise ValueError("FINANCING_REVISION_THREE_SCENARIOS_REQUIRED")
    revised = deepcopy(old)
    revised.update(run_id=run_id, research_version=run_id, computed_at=now.isoformat())
    # Keep the economic as-of date: this is a later recalculation, not new news.
    revised["change_rationale"] += "；修订首年融资为已披露9M现金流加显式Q4条件预测，非债务余额或获批续借。"
    if terminal_one_turn:
        revised["change_rationale"] = "9M actual cash plus conditional Q4 financing. Finite later years retained; terminal gross rollover explicitly revised to one annual turn of projected closing debt, with original interest retained. Not verified refinancing capacity."
    audit = {"schema_version": "remaining-year-financing-revision-v1",
             "action": "no_order", "template_binding": deepcopy(template_binding),
             "quarterly_source": deepcopy(old["quarterly_source"]),
             "forecast_assumptions": deepcopy(q4_assumptions), "scenarios": {},
             "formal_eligibility": False, "actual_refinancing_verified": False}
    year = int(old["period_end"][:4])
    with localcontext() as arithmetic:
        arithmetic.prec = 48
        for name, assumption in q4_assumptions.items():
            if (set(assumption) != {*FIELDS, "rationale", "counter_evidence", "reopen_condition"}
                    or any(not isinstance(assumption[k], str) or not assumption[k].strip()
                           for k in ("rationale", "counter_evidence", "reopen_condition"))):
                raise ValueError("FINANCING_REVISION_EXPLICIT_ASSUMPTIONS_REQUIRED")
            rows = revised["scenarios"][name]["years"]
            if not rows or rows[0]["year"] != year:
                raise ValueError("FINANCING_REVISION_FIRST_YEAR_MISMATCH")
            audit["scenarios"][name] = {}
            for field, source_field in FIELDS.items():
                fact = observed["financing"][source_field]
                if fact["scope"] != "ISSUER_PARENT_STANDALONE" or fact["currency"] != "CNY":
                    raise ValueError("FINANCING_REVISION_SCOPE_MISMATCH")
                actual, forecast = _amount(fact["current"]), _amount(assumption[field])
                value = actual + forecast
                rows[0]["policy"][field] = str(value)
                path = f"years.{year}.policy.{field}"
                # Existing E1 verifies exact changed-field provenance against its predecessor.
                old_value = _amount(original_result["compiled"]["scenarios"][name]["years"][0]["policy"][field])
                provenance = revised["scenarios"][name]["field_provenance"]
                if value == old_value:
                    provenance.pop(path, None)
                else:
                    provenance[path] = dict(classification="FORECAST_ASSUMPTION",
                        evidence_anchors=["Q3_PARENT_9M"],
                        rationale=f"9M FACT {actual} + Q4 FORECAST {forecast}; " + assumption["rationale"],
                        counter_evidence=assumption["counter_evidence"],
                        reopen_condition=assumption["reopen_condition"])
                audit["scenarios"][name][field] = dict(
                    reported_ytd_cny=str(actual), forecast_remaining_cny=str(forecast),
                    full_year_cny=str(value), source_fact=deepcopy(fact))
            if terminal_one_turn:
                from ...domain.valuation.direct_parent_owner_cash_v1 import _step, _flow, _amounts, STATE_KEYS
                prior = original_result["compiled"]["scenarios"][name]
                state = _amounts(prior["opening"], STATE_KEYS)
                for year_row in rows:
                    _, state = _step(state, _flow(year_row["policy"]), year=year_row["year"],
                        shares=Decimal(prior["ordinary_shares"]),
                        cost=Decimal(revised["scenarios"][name]["cost_of_equity"]))
                if state["debt"] <= 0:
                    raise ValueError("FINANCING_REVISION_POSITIVE_TERMINAL_DEBT_REQUIRED")
                terminal = revised["scenarios"][name]["terminal"]
                for field in FIELDS:
                    terminal["policy"][field] = str(state["debt"])
                    path = "terminal.policy." + field
                    if state["debt"] == _amount(prior["terminal"]["policy"][field]):
                        revised["scenarios"][name]["field_provenance"].pop(path, None)
                        continue
                    revised["scenarios"][name]["field_provenance"][path] = dict(
                        classification="FORECAST_ASSUMPTION", evidence_anchors=["Q3_PARENT_9M"],
                        rationale="Explicit conditional one annual rollover of projected closing debt from shared accounting; original interest retained, no financing facility certified.",
                        counter_evidence="Actual debt may turn over more often; future refinancing unproved. Not an adopted main range.",
                        reopen_condition="Changed actual debt, maturities, financing cost or availability.")
                audit["scenarios"][name]["terminal_rollover"] = dict(
                    mode="ONE_TURN_OF_PROJECTED_CLOSING_DEBT", amount_cny=str(state["debt"]),
                    classification="FORECAST_ASSUMPTION", refinancing_verified=False)
    return {"spec": revised, "audit": audit}
