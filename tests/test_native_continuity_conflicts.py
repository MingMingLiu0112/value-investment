"""TEST_ONLY native-output contracts; optional real candidate cold replay."""
from copy import deepcopy
from datetime import date, datetime, timezone
import json
import os
from pathlib import Path

import pytest

from value_investment_agent.application.research import pending_candidate_alignment as service


@pytest.fixture
def case(monkeypatch):
    ref = dict(path="TEST_ONLY/opening.pdf", sha256="a" * 64)
    analysis = dict(symbol="600887", consumed_operating_inputs={"ordinary_shares": "100"},
        source_bindings=[ref], source_catalog=[dict(id="cninfo:123", kind="official_issuer_filing",
            issuer_identity={"security_code": "600887"}, local_path=ref["path"], sha256=ref["sha256"],
            location="https://static.cninfo.com.cn/finalpage/2026-03-01/123.PDF")],
        official_fact_anchors=[dict(source_id="cninfo:123", field="ordinary_shares", unit="shares",
                                   period_end="2025-12-31", source_value="100")])
    base = dict(binding=ref, source_url="https://static.cninfo.com.cn/finalpage/2026-08-01/124.PDF",
                published_date="2026-08-01", source_available_at="2026-08-01T00:00:00+00:00")
    h1 = dict(base, status="NATIVE_CAPITAL_CHECKPOINT_VERIFIED", terms=dict(
        kind="H1_REPORT_UNCHANGED", unchanged_report_period=True, inherited_opening_class_scope=True,
        period_start="2026-01-01", period_end="2026-06-30", symbol="600887",
        share_scope="TOTAL_ISSUED_SHARES", ordinary_shares="100", term_pages={"unchanged": [42]}))
    native = dict(reports=[h1], unresolved_sources=[])
    monkeypatch.setattr(service, "_native_basis_fields", lambda *a, **kw: deepcopy(native))
    def run(end="2026-06-30"):
        return service._cash_only_native_continuity(analysis, date(2025, 12, 31),
            date.fromisoformat(end), datetime(2026, 12, 4, tzinfo=timezone.utc), {}, lambda b: None, {})
    def report(shares="90", cancelled="10"):
        return dict(base, status="NATIVE_REPORT_FIELDS_VERIFIED", terms=dict(
            parser_version="interim-capital-distribution-fields-v2", symbol="600887",
            period_end="2026-06-30", ordinary_shares=shares, cancelled_shares=cancelled,
            cancellation_state="DISCLOSED_BUYBACK_COMPLETED_BY_REPORT_END",
            term_pages={"capital": [42], "cancellation": [43]}))
    return native, run, report, ref


@pytest.mark.parametrize("shares", ["90", "100", "110"])
def test_gross_cancellation_never_disappears_in_net_share_endpoint(case, shares):
    # Equal/increased endpoints cannot offset a positive verified gross reduction.
    native, run, report, _ = case
    native["reports"].append(report(shares=shares))
    result = run()
    assert result["status"] == "CONFLICT"
    assert "NATIVE_UNCHANGED_INTERVAL_GROSS_CANCELLATION_CONFLICT" in {r["reason"] for r in result["conflicts"]}
    assert not result["verified_segments"]
    assert not result["proofs"][0]["covers_requested_interval"]
    assert not result["current_price_basis_compatible"]


def test_ordinary_report_endpoint_conflicts_without_gross_action(case):
    native, run, report, _ = case
    native["reports"].append(report(cancelled="0"))
    assert "NATIVE_UNCHANGED_INTERVAL_CHECKPOINT_CONFLICT" in {r["reason"] for r in run()["conflicts"]}


@pytest.mark.parametrize("reason", ["INTERIM_CAPITAL_ROLLFORWARD_CONFLICT",
    "INTERIM_CANCELLATION_DIFFERS_FROM_CAPITAL_TABLE", "SSE_CHECKPOINT_REPORT_SHARE_CHANGE_OR_CONFLICT",
    "SSE_CHECKPOINT_TREASURY_EXCEEDS_TOTAL", "SSE_CHECKPOINT_SHARE_QUANTITY_INVALID"])
def test_explicit_parser_conflict_cannot_be_hidden_as_unsupported(case, reason):
    native, run, _, ref = case
    native["unresolved_sources"].append(dict(binding=ref, reason=reason))
    result = run()
    assert result["status"] == "CONFLICT" and not result["verified_segments"]
    assert result["conflicts"][0]["parser_reason"] == reason
    assert result["conflicts"][0]["effective_date"] is None


def test_unknown_effective_interval_blocks_without_invented_date(case):
    native, run, report, _ = case
    row = report(shares="100")
    row["terms"].pop("parser_version")
    native["reports"].append(row)
    result = run()
    assert result["status"] == "UNVERIFIED" and result["conflicts"] == []
    pending, = result["pending_action_evidence"]
    assert pending["effective_date"] is None and pending["period_start"] is None
    assert not result["verified_segments"] and not result["proofs"][0]["covers_requested_interval"]


def test_report_period_not_fully_within_comparison_does_not_guess_date(case):
    native, run, report, _ = case
    native["reports"].append(report(shares="100"))
    result = run("2026-05-31")
    assert result["status"] == "UNVERIFIED" and result["conflicts"] == []
    assert result["pending_action_evidence"] and not result["verified_segments"]


def test_prior_period_cancellation_does_not_invalidate_current_h1(case):
    native, run, report, _ = case
    row = report(); row["terms"]["period_end"] = "2025-06-30"
    native["reports"].append(row)
    assert run()["status"] == "NATIVE_PERIOD_CONTINUITY_VERIFIED"


def test_unsupported_layout_does_not_claim_conflict_or_extend_h1(case):
    native, run, _, ref = case
    native["unresolved_sources"].append(dict(binding=ref, reason="FULL_INTERIM_REPORT_IDENTITY_REQUIRED"))
    result = run("2026-12-03")
    assert result["status"] == "UNVERIFIED" and result["conflicts"] == []
    assert result["verified_segments"][0]["period_end"] == "2026-06-30"
    assert result["uncovered_intervals"][0]["after"] == "2026-06-30"


def test_real_yili_keeps_h1_segment_and_h2_gap():
    location = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not location:
        pytest.skip("Set F2_FINANCING_REAL_ROOT for actual retained candidate")
    from value_investment_agent.application.research.parent_owner_distribution_alignment_v2 import read_parent_owner_distribution_alignment
    root = Path(location)
    config = json.loads((root / "config/pending-candidate-alignments-v1/8752a06e0eae9a4201e2d4dab0b395fc85bd116841f5a42c60fb4b0db75e067e.json").read_text(encoding="utf-8"))
    result = read_parent_owner_distribution_alignment(root=root, receipt_binding=config["candidate_binding"],
                                                     now=datetime.now(timezone.utc))
    capital = next(c for c in result["checks"] if c["id"] == "capital_structure")
    continuity = capital["details"]["reconciliation"]["cash_only_v3_proof"]["native_period_continuity"]
    assert continuity["status"] == "UNVERIFIED" and continuity["conflicts"] == []
    assert continuity["verified_segments"][0]["ordinary_shares"] == "6325360667"
    assert continuity["verified_segments"][0]["period_end"] == "2026-06-30"
    assert continuity["uncovered_intervals"][0]["after"] == "2026-06-30"
    assert not result["currentpricecomparison"] and result["action"] == "no_order"
