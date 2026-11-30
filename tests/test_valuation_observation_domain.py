from datetime import date, timedelta
from decimal import Decimal
import pytest
from value_investment_agent.domain.valuation_observation import *

CUTOFF = "2024-02-29T15:00:00+08:00"

def event(**changes):
    row = dict(batch_id="batch-one", security_id="SSE:600001", implementation_available_at="2023-03-01T10:00:00+08:00", implementation_published_at="2023-03-01T09:00:00+08:00", record_date="2023-02-27", share_factor_from="2023-02-27", share_factor_to="2024-02-29", factor_available_at="2023-03-01T10:00:00+08:00", share_change_types=["SPLIT"], event_id="one", available_at="2023-03-01T10:00:00+08:00", status="IMPLEMENTED", ex_date="2023-03-01", implementation_evidence="filing", currency="CNY", tax_basis="GROSS", security_type="A_COMMON", factor_basis="HOLDER_SHARE_CONVERSION", cash_amount="10", per_shares="10", share_factor="2", kind="special")
    return dict(row, **changes)

def dividend(events, complete=True):
    return calculate_dividend(events, as_of="2024-02-29", cutoff=CUTOFF, coverage_complete=complete)

def test_calendar_boundary_and_share_conversion():
    assert dividend([event(), event()])["dps"] == Decimal("0.5")
    assert dividend([event(ex_date="2023-02-28")])["status"] == "KNOWN_ZERO"
    assert dividend([event(ex_date="2024-02-29")])["dps"] == Decimal("0.5")
    assert dividend([event(ex_date="2024-03-01")])["dps"] == 0

def test_versions_and_unknown():
    cancelled = event(status="CANCELLED", available_at="2024-02-29T14:00:00+08:00")
    assert dividend([event(), cancelled])["dps"] == 0
    assert dividend([event(), dict(cancelled, available_at="2024-02-29T16:00:00+08:00")])["dps"] == Decimal("0.5")
    assert dividend([], False)["status"] == "UNKNOWN"
    assert dividend([event(factor_basis="ADJUSTED_PRICE")])["status"] == "UNKNOWN"

def test_rank_unknown_and_tie():
    rows = [dict(security_id=s, dividend=dividend([event()]), close="10", quote_date="2024-02-29", price_verified=True) for s in ["B", "A"]]
    result = rank_dividends(rows, as_of="2024-02-29", universe_complete=True)
    assert [r["security_id"] for r in result["rows"]] == ["A", "B"]
    rows[0]["dividend"] = dividend([], False)
    assert rank_dividends(rows, as_of="2024-02-29", universe_complete=True)["ranking_scope"] == "COVERED_ONLY"

def test_ttm_bridge_and_future_revision():
    reports = [dict(**financial(), published_at="2023-10-31T16:00:00+08:00", revision_id="v1", pit_status="VERIFIED", period_basis="CUMULATIVE", report_period_end=p, earnings=e, actual=True, comparability_key="CNY-consolidated-parent", available_at="2023-11-01T10:00:00+08:00") for p,e in [("2023-09-30","90"),("2022-12-31","100"),("2022-09-30","70")]]
    reports.append(dict(reports[0], earnings="900", available_at="2024-03-01T10:00:00+08:00"))
    assert calculate_ttm(reports, cutoff=CUTOFF)["earnings"] == 120
    assert calculate_ttm(reports[:1], cutoff=CUTOFF)["earnings"] is None
    assert calculate_pe("10", "100", "-5")["pe"] is None

def test_group_losses_dedup_and_missing():
    rows = [dict(**financial("a"), capital_basis="A_PRICE_ISSUER_TOTAL_COMMON_SHARES", earnings_measure="TTM", market_cap="100", earnings="10"), dict(**financial("b"), capital_basis="A_PRICE_ISSUER_TOTAL_COMMON_SHARES", earnings_measure="TTM", market_cap="100", earnings="-5")]
    kwargs = dict(expected_issuer_ids=["a","b"], membership_basis="CURRENT_MEMBERS_BACKCAST")
    assert aggregate_group(rows+[rows[0]], **kwargs)["pe"] == 40
    assert aggregate_group(rows, positive_only=True, **kwargs)["pe"] == 10
    assert aggregate_group(rows[:1], **kwargs)["pe"] is None
    with pytest.raises(ValueError):
        aggregate_group(rows+[dict(rows[0], earnings="20")], **kwargs)

def test_statistics_ddof_and_rolling_exclusion():
    dates = [date(2024,1,5)+timedelta(weeks=i) for i in range(3)]
    points = [dict(date=str(d), pe=str(v)) for d,v in zip(dates,[1,3,100])]
    kwargs = dict(at=str(dates[-1]), expected_dates=dates, min_samples=2)
    rolling = reference_statistics(points, mode="ROLLING_ASOF", **kwargs)
    assert rolling["mean"] == 2
    assert rolling["stddev"] == Decimal(2).sqrt()
    assert reference_statistics(points, **kwargs)["mean"] > 30
    assert reference_statistics(points, at=str(dates[-1]), expected_dates=dates)["mean"] is None

def test_degenerate_midrank_serialization():
    dates = ["2024-01-05", "2024-01-12"]
    result = reference_statistics([dict(date=d, pe="10") for d in dates], at=dates[-1], expected_dates=dates, min_samples=2, current_pe="10")
    assert result["percentile"] == Decimal("0.5")
    assert result["state"] == "NOT_APPLICABLE"
    assert serialize(result)["mean"] == "10"
    assert result["action"] == "no_order"


# Synthetic acceptance cases map to section 16 of the user VO1 specification.
def financial(issuer="issuer-a"):
    return dict(issuer_id=issuer, currency="CNY", scope="CONSOLIDATED",
                earnings_basis="ATTRIBUTABLE_TO_PARENT", accounting_basis="CAS")


def report(period, earnings, available="2023-10-30T10:00:00+08:00", **changes):
    return dict(dict(**financial(), report_period_end=period, earnings=earnings,
        actual=True, period_basis="CUMULATIVE", comparability_key="original-scope",
        published_at=available, available_at=available, revision_id="v1", pit_status="VERIFIED"), **changes)


def bridge():
    return [report("2023-09-30", "90"), report("2022-12-31", "100"), report("2022-09-30", "70")]


def ranked_row(identity, dps):
    return dict(security_id=identity, dividend=dict(status="KNOWN_POSITIVE", dps=dps),
                close="20", quote_date="2024-02-29", price_verified=True)


def test_D01_D02_batch_versions_and_independent_interim():
    proposal = event(status="PROPOSED", available_at="2023-02-01T10:00:00+08:00")
    resolution = event(status="APPROVED", available_at="2023-02-02T10:00:00+08:00")
    implemented = event(cash_amount="5", share_factor="1", share_change_types=[])
    interim = event(event_id="two", batch_id="interim", cash_amount="10", share_factor="1", share_change_types=[])
    value = dividend([proposal, resolution, implemented, dict(implemented, event_id="vendor-copy"), interim])
    assert value["dps"] == Decimal("1.5")
    assert len(value["events"]) == 2
    assert rank_dividends([ranked_row("A", value["dps"])], as_of="2024-02-29")["rows"][0]["dividend_yield"] == Decimal("0.075")


def test_D03_distinct_implementation_availability_and_payment():
    assert dividend([event(pay_date="2025-01-01")])["dps"] == Decimal("0.5")
    assert dividend([event(ex_date="2024-03-01")])["dps"] == 0
    assert dividend([event(implementation_available_at="2024-02-29T16:00:00+08:00")])["dps"] == 0
    assert dividend([event(implementation_published_at="2024-03-01T09:00:00+08:00")])["status"] == "UNKNOWN"
    missing = event()
    del missing["implementation_available_at"]
    assert dividend([missing])["status"] == "UNKNOWN"


@pytest.mark.parametrize("change", [
    {"factor_basis":"FORWARD_ADJUSTED_PRICE"}, {"factor_basis":"BACKWARD_ADJUSTED_PRICE"},
    {"factor_basis":"TOTAL_SHARE_CHANGE"}, {"share_change_types":["ISSUANCE"]},
    {"share_change_types":["BUYBACK"]}, {"share_change_types":["RIGHTS"]},
    {"share_factor_from":"2023-03-01"}, {"share_factor_to":"2024-03-01"},
    {"factor_available_at":"2024-03-01T10:00:00+08:00"}, {"share_factor":"0"}])
def test_D04_D05_share_conversion_rejects_counterexamples(change):
    assert dividend([event(**change)])["status"] == "UNKNOWN"


def test_D05_same_day_bonus_keeps_record_share_basis():
    value = dividend([event(ex_date="2024-02-29", share_change_types=["BONUS"])])
    assert value["dps"] == Decimal("0.5")


def test_D06_special_components_and_unknown_classification():
    regular = event(cash_amount="3", share_factor="1", kind="regular")
    special = event(batch_id="special", cash_amount="0.2", per_shares="1", share_factor="1")
    value = dividend([regular, special])
    assert (value["dps"],value["regular_dps"],value["special_dps"]) == (Decimal("0.5"),Decimal("0.3"),Decimal("0.2"))
    unknown = dividend([regular, dict(special, kind="unknown")])
    assert unknown["dps"] == Decimal("0.5")
    assert unknown["regular_dps"] is None
    assert unknown["special_classification_complete"] is False


def test_D07_D08_coverage_calendar_and_leap_day():
    assert dividend([], complete=False)["dps"] is None
    assert dividend([])["status"] == "KNOWN_ZERO"
    from value_investment_agent.domain.valuation_observation.contracts_v1 import months_before
    assert months_before("2024-02-29").isoformat() == "2023-02-28"
    assert dividend([event(ex_date="2023-02-28")])["dps"] == 0
    assert dividend([event(ex_date="2024-02-29")])["dps"] > 0


def test_D09_D10_unrounded_order_and_one_missing_of_thousand():
    rows = [ranked_row("A","1.00001"), ranked_row("B","1.00002"), ranked_row("C","1.00002")]
    assert [r["security_id"] for r in rank_dividends(rows, as_of="2024-02-29")["rows"]] == ["B","C","A"]
    rows = [ranked_row(str(i), "1") for i in range(1000)]
    rows[-1]["dividend"] = dict(status="UNKNOWN", dps=None)
    snapshot = rank_dividends(rows, as_of="2024-02-29", universe_complete=True)
    assert len(snapshot["rows"]) == 30
    assert snapshot["unresolved_count"] == 1
    assert snapshot["ranking_scope"] == "COVERED_ONLY"


def test_versions_future_cancel_conflict_and_timezone():
    conflict = event(cash_amount="20")
    assert dividend([event(), conflict])["status"] == "UNKNOWN"
    assert dividend([event(), event(status="CANCELLED", available_at="2024-02-29T07:00:00Z")])["dps"] == 0
    assert dividend([event(), event(status="CANCELLED", available_at="2024-02-29T07:00:01Z")])["dps"] > 0
    for cutoff in ("2024-02-29T15:00:00", "2024-02-29T16:00:00+08:00", "2024-02-28T15:00:00+08:00"):
        with pytest.raises(ValueError):
            calculate_dividend([], as_of="2024-02-29", cutoff=cutoff, coverage_complete=True)


@pytest.mark.parametrize("field,value", [("issuer_id","other"),("currency","USD"),("scope","PARENT_ONLY"),
    ("earnings_basis","ADJUSTED_PROFIT"),("accounting_basis","IFRS")])
def test_P01_explicit_financial_identity_not_comparability_key(field, value):
    rows = bridge()
    rows[1][field] = value
    with pytest.raises(ValueError):
        calculate_ttm(rows, cutoff=CUTOFF)
    rows = bridge()
    del rows[1][field]
    with pytest.raises(ValueError):
        calculate_ttm(rows, cutoff=CUTOFF)


def test_P01_P02_P03_disclosure_and_revision_not_retrieval():
    old = report("2022-12-31", "100", "2023-04-01T10:00:00+08:00")
    new = [dict(r, available_at="2023-10-31T09:30:00+08:00", published_at="2023-10-30T16:00:00+08:00") for r in bridge() if r["report_period_end"] != "2022-12-31"]
    rows = [old]+new
    before = calculate_ttm(rows, cutoff="2023-10-30T15:00:00+08:00")
    after = calculate_ttm(rows, cutoff="2023-10-31T15:00:00+08:00")
    assert calculate_pe("24", "100", before["earnings"])["pe"] == 24
    assert calculate_pe("24", "100", after["earnings"])["pe"] == 20
    revised = dict(new[0], earnings="999", revision_id="v2", available_at="2024-03-01T09:30:00+08:00", published_at="2024-03-01T09:00:00+08:00", retrieved_at="2026-01-01T09:00:00+08:00")
    assert calculate_ttm(rows+[revised], cutoff=CUTOFF)["earnings"] == 120


def test_P04_same_day_annual_q1_and_single_quarter():
    rows = [report("2022-12-31","100"),report("2023-03-31","30"),report("2022-03-31","20")]
    rows.append(dict(rows[1], period_basis="SINGLE_QUARTER", earnings="999"))
    assert calculate_ttm(rows, cutoff=CUTOFF)["earnings"] == 110
    with pytest.raises(ValueError):
        calculate_ttm([report("2024-12-31","100")], cutoff=CUTOFF)


def test_P05_non_positive_and_extreme_not_trimmed():
    for value in ("0","-1"):
        assert calculate_pe("24","100",value)["pe"] is None
    assert calculate_pe("24","100","0.000001")["pe"] == Decimal("2400000000")


def admitted_pe_inputs():
    price = dict(issuer_id="issuer-a", currency="CNY", date="2024-02-29", price_basis="UNADJUSTED", available_at=CUTOFF, close="24")
    shares = dict(issuer_id="issuer-a", total_common_shares="100", capital_basis="A_PRICE_ISSUER_TOTAL_COMMON_SHARES", valid_from="2020-01-01", valid_to=None, available_at="2020-01-01T10:00:00+08:00")
    return price, shares, calculate_ttm(bridge(), cutoff=CUTOFF)


def test_P06_P07_issuer_capital_and_dated_unadjusted_price():
    args = admitted_pe_inputs()
    assert calculate_pe_point(*args, as_of="2024-02-29", cutoff=CUTOFF)["pe"] == 20
    for index, changes in [(1,{"capital_basis":"A_SHARES_ONLY"}),(1,{"valid_from":"2024-03-01"}),
            (1,{"valid_to":"2024-02-29"}),(0,{"price_basis":"FORWARD_ADJUSTED"}),
            (0,{"date":"2024-02-28"}),(0,{"issuer_id":"other"}),(0,{"currency":"USD"})]:
        modified = list(admitted_pe_inputs())
        modified[index] = dict(modified[index], **changes)
        with pytest.raises(ValueError):
            calculate_pe_point(*modified, as_of="2024-02-29", cutoff=CUTOFF)


def group_row(identity, earnings):
    return dict(**financial(identity), market_cap="100", earnings=earnings,
                capital_basis="A_PRICE_ISSUER_TOTAL_COMMON_SHARES", earnings_measure="TTM")


def test_G01_G02_ratio_of_sums_and_separate_series():
    args = dict(expected_issuer_ids=["a","b"],membership_basis="HISTORICAL_EFFECTIVE_MEMBERS")
    rows = [group_row("a","10"),group_row("b","1")]
    assert aggregate_group(rows, **args)["pe"] == Decimal(200)/11
    rows[1]["earnings"] = "-5"
    net, positive = aggregate_group(rows, **args), aggregate_group(rows, positive_only=True, **args)
    assert (net["pe"],positive["pe"]) == (40,10)
    assert net["series_id"] != positive["series_id"]


def test_G03_complete_forty_not_six_and_loss_coverage():
    rows = [group_row(str(i), "10") for i in range(6)]
    result = aggregate_group(rows, expected_issuer_ids=[str(i) for i in range(40)], membership_basis="CURRENT_MEMBERS_BACKCAST")
    assert result["member_count"] == 40
    assert result["unknown_count"] == 34
    assert result["pe"] is None and result["market_cap_coverage"] is None


def test_G04_membership_boundaries_and_current_classification():
    members = [dict(issuer_id="old", valid_from="2020-01-01",valid_to="2024-01-10",listed_from="2020-01-01"),
               dict(issuer_id="new", valid_from="2024-01-10",valid_to=None,listed_from="2024-01-10")]
    args = dict(snapshot_date="2024-02-01", membership_basis="HISTORICAL_EFFECTIVE_MEMBERS")
    assert select_members(members, at="2024-01-09", **args) == ["old"]
    assert select_members(members, at="2024-01-10", **args) == ["new"]
    assert select_members(members, at="2024-01-09", snapshot_date="2024-02-01", membership_basis="CURRENT_MEMBERS_BACKCAST") == ["new"]
    assert select_members(members, at="2024-01-09", snapshot_date="2024-02-01", membership_basis="CURRENT_CLASSIFICATION_LISTED_ASOF_BACKCAST") == []


def test_S01_sample_sigma_midrank_observed_band():
    dates = ["2024-01-05","2024-01-12","2024-01-19"]
    result = reference_statistics([dict(date=d,pe=str(v)) for d,v in zip(dates,[10,12,14])],
        at=dates[-1], expected_dates=dates, min_samples=2, current_pe="12")
    assert (result["mean"],result["stddev"],result["lower"],result["upper"]) == (12,2,10,14)
    assert result["percentile"] == Decimal("0.5")
    assert result["observed_band_coverage"] == 1


def test_S02_negative_lower_and_default_threshold_coverage():
    dates = [date(2020,1,3)+timedelta(weeks=i) for i in range(140)]
    points = [dict(date=d,pe="10") for d in dates[:104]]
    args = dict(at=dates[-1],expected_dates=dates)
    assert reference_statistics(points, **args)["mean"] is None  # 104 but less than 80%.
    assert reference_statistics(points, at=dates[103],expected_dates=dates[:104])["mean"] == 10
    short = [dict(date=d,pe=str(v)) for d,v in zip(dates[:3],[1,1,100])]
    stat = reference_statistics(short, at=dates[2],expected_dates=dates[:3],min_samples=2,current_pe="0.5")
    assert stat["lower"] < 0 and stat["lower_bound_usable"] is False
    assert stat["state"] != "BELOW_REFERENCE"


def metadata():
    return dict(series_id="stock-a-ttm", earnings_time_basis="ASOF_DISCLOSED", membership_basis="CURRENT_MEMBERS_BACKCAST",
        capital_basis="A_PRICE_ISSUER_TOTAL_COMMON_SHARES", coverage_basis="COMPLETE", earnings_measure="TTM")


def test_weekly_calendar_holiday_gap_provisional_and_timezone():
    dates = ["2024-01-02","2024-01-03","2024-01-04","2024-01-05","2024-01-08","2024-01-09","2024-01-10","2024-01-12"]
    args = dict(trading_dates=dates,as_of="2024-01-10",exists_from="2024-01-01",calendar_through="2024-01-14")
    sampled = sample_weekly([dict(date="2024-01-04",pe="99"),dict(date="2024-01-10",pe="12")], **args)
    assert [p["date"] for p in sampled] == ["2024-01-05","2024-01-10"]
    assert sampled[0]["pe"] is None  # Never substitute Thursday for missing Friday.
    assert [p["provisional"] for p in sampled] == [False,True]
    assert sampled[1]["point_at"].isoformat() == "2024-01-10T15:00:00+08:00"
    with pytest.raises(ValueError):
        weekly_endpoints(**dict(args, calendar_through="2024-01-10"))


def test_S03_fixed_horizontal_rolling_excludes_current_and_future():
    dates = [date(2024,1,5)+timedelta(weeks=i) for i in range(5)]
    points = [dict(date=d,pe=str(v),series_id="stock-a-ttm") for d,v in zip(dates,[10,12,14,16,1000])]
    args = dict(trading_dates=dates,exists_from=dates[0],calendar_through=dates[-1]+timedelta(days=2),series=metadata(),min_samples=2)
    fixed = series_statistics(points, as_of=dates[-1], **args)
    assert len({p["reference"]["mean"] for p in fixed["points"]}) == 1
    old = series_statistics(points[:4], as_of=dates[3],mode="ROLLING_ASOF", **args)
    extended = series_statistics(points, as_of=dates[-1],mode="ROLLING_ASOF", **args)
    assert old["points"] == extended["points"][:4]
    assert old["points"][3]["reference"]["mean"] == 12


def test_S04_legal_existence_not_first_acquired_point():
    dates = [date(2016,1,1)+timedelta(weeks=i) for i in range(417)]
    points = [dict(date=d,pe="12",series_id="stock-a-ttm") for d in dates[-156:]]
    args = dict(trading_dates=dates,as_of=dates[-1],calendar_through=dates[-1]+timedelta(days=2),series=metadata())
    old = series_statistics(points,exists_from=dates[0], **args)
    new = series_statistics(points,exists_from=dates[-156], **args)
    assert old["statistics"]["mean"] is None
    assert new["statistics"]["mean"] == 12
    assert old["data_coverage"]["expected_weeks"] > new["data_coverage"]["expected_weeks"]
    assert new["shorter_existence"] is True


def test_S05_no_mixed_static_forward_ttm_series():
    for measure in ("LAST_FISCAL_YEAR","FORWARD"):
        with pytest.raises(ValueError):
            series_statistics([dict(date="2024-01-05",pe="10",series_id="stock-a-ttm",earnings_measure=measure)],
                trading_dates=["2024-01-05"],as_of="2024-01-05",exists_from="2024-01-01",calendar_through="2024-01-07",series=metadata())



def test_withdrawn_report_and_tampered_ttm_are_not_admitted():
    rows = bridge()
    rows.append(dict(rows[0], revision_id="withdrawn", status="CANCELLED", available_at=CUTOFF))
    assert calculate_ttm(rows, cutoff=CUTOFF)["reason"] == "WITHDRAWN_REPORT"
    price, shares, earnings = admitted_pe_inputs()
    earnings["earnings"] = Decimal("999")
    with pytest.raises(ValueError):
        calculate_pe_point(price,shares,earnings,as_of="2024-02-29",cutoff=CUTOFF)
    assert calculate_pe("24","100","0.000001")["extreme_pe"] is True


def test_bad_ranking_input_is_unknown_not_zero_or_rule_excluded():
    rows = [ranked_row("A","1"),ranked_row("B","-1"),ranked_row("C","1")]
    rows[0]["close"] = "NaN"
    rows[2]["quote_date"] = "2024-02-28"
    value = rank_dividends(rows,as_of="2024-02-29",universe_complete=True)
    assert value["unresolved_count"] == 3
    assert value["rule_excluded_count"] == 0
    assert value["rows"] == []


def test_weekly_complete_friday_and_empty_holiday_week():
    dates = ["2024-01-05","2024-01-19"]
    values = weekly_endpoints(dates,as_of=dates[-1],exists_from=dates[0],calendar_through="2024-01-21")
    assert len(values) == 2
    assert values[-1]["provisional"] is False
    with pytest.raises(ValueError):
        sample_weekly([dict(date=dates[-1],pe="10", information_cutoff="2024-01-19T16:00:00+08:00")],
            trading_dates=dates,as_of=dates[-1],exists_from=dates[0],calendar_through="2024-01-21")


def test_complete_loss_is_not_missing_week_and_nonfinite_rejected():
    dates = ["2024-01-05","2024-01-12","2024-01-19"]
    value = reference_statistics([dict(date=dates[0],pe=None,data_complete=True),dict(date=dates[1],pe="12")],
        at=dates[-1],expected_dates=dates,min_samples=2)
    assert value["acquired_weeks"] == 2 and value["valid_weeks"] == 1 and value["expected_weeks"] == 3
    with pytest.raises(ValueError):
        calculate_pe("NaN","100","10")
    with pytest.raises(ValueError):
        reference_statistics([dict(date=dates[0],pe="12",data_complete=False)],at=dates[-1],expected_dates=dates)
