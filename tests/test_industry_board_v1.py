"""Synthetic only: never writes production snapshots or calls public providers."""
from copy import deepcopy
from datetime import date, timedelta
from decimal import Decimal
import json
from pathlib import Path
import pytest

from value_investment_agent.application.valuation_observation.industry_board_v1 import board, IndustryBoard
from value_investment_agent.application.valuation_observation.read_model_v1 import ObservationReadModel
from value_investment_agent.infrastructure.valuation_observation.repository_v1 import ObservationRepository
from value_investment_agent.domain.valuation_observation.industry_board_statistics_v1 import (
    fixed_statistics, CONTRACT, financial_context_observation,
)
from value_investment_agent.infrastructure.valuation_observation.stock_components_v1 import financial_context

PROJECT=Path(__file__).resolve().parents[1]
ASOF="2024-01-05"
STOCK="SZSE:002311"


def calendar(start="2020-01-01", end=ASOF):
    begin, finish=date.fromisoformat(start),date.fromisoformat(end)
    dates=[]
    while begin<=finish:
        if begin.weekday()<5:
            dates.append(begin.isoformat())
        begin+=timedelta(days=1)
    return dict(status="VERIFIED",coverage_start=start,coverage_end=end,dates=dates)


def method(**extra):
    return dict(dict(currency="CNY",amount_unit="CNY",earnings_measure="TTM",pit=True,earnings_time_basis="ASOF_DISCLOSED",
        capital_basis="A_PRICE_ISSUER_TOTAL_COMMON_SHARES",coverage_basis="COMPLETE",listing_date="2010-01-01",
        source_refs=[{"url":"https://example.test/synthetic-source","sha256":"synthetic"}]),**extra)


def points(cal=None):
    dates=(cal or calendar())["dates"]
    return [dict(date=d,pe=str(10+i%7),market_cap="1000",earnings_ttm="100",earnings_report_period=str(int(d[:4])-1)+"-12-31") for i,d in enumerate(dates)]


@pytest.fixture
def project(tmp_path, monkeypatch):
    # Any accidental acquisition fails immediately, not skipped.
    import requests
    monkeypatch.setattr(requests.sessions.Session,"request",lambda *a,**k: (_ for _ in ()).throw(AssertionError("NO_NETWORK")))
    (tmp_path/"config").mkdir()
    (tmp_path/"config/industry-representatives-v2.json").write_bytes((PROJECT/"config/industry-representatives-v2.json").read_bytes())
    (tmp_path/"config/valuation-observation-v1.json").write_text(json.dumps({"index_ids":[],"window_years_supported":[3,5,8,10]}),encoding="utf-8")
    return tmp_path


def publish(project, objects=None, cal=None):
    repo=ObservationRepository(project)
    entities=[]; series={}
    for n,raw in enumerate(objects or []):
        sid="series-"+str(n)
        entities.append(dict(entity_type=raw["entity_type"],entity_id=raw["entity_id"],name=raw.get("name","test"),
            status="AVAILABLE",default_series_id=sid,available_series=[dict(raw["descriptor"],series_id=sid)]))
        series[sid]=repo.immutable("objects/"+sid+".json",raw)
    snap=dict(snapshot_id="snap-test",rank_snapshot_id="rank-test",as_of_trade_date=ASOF,calendar=cal or calendar(),
        config={"index_ids":[]},entities=entities,series=series,industries=[],indices=[],coverage={},ranking=[],ranking_scope="COVERED_ONLY")
    repo.publish(snap,task_sequence="2024-01-06T00:00:00+08:00")
    return snap


def raw(identity=STOCK,kind="stock",**changes):
    return dict(dict(entity_id=identity,entity_type=kind,name="Synthetic",descriptor=method(),points=points(),evidence_id="ev-test"),**changes)


def rep(value,identity=STOCK):
    return next(r for t in value["tiles"] for r in t["representatives"] if r["entity_id"]==identity)


def test_31_35_empty_keeps_identities_and_manual_evidence_without_dynamic_facts(project):
    value=board(project)
    assert len(value["tiles"])==31
    assert sum(t["representative_count"] for t in value["tiles"])==35
    assert sum(t["representative_count"]==1 for t in value["tiles"])==27
    assert sum(t["representative_count"]==2 for t in value["tiles"])==4
    assert value["coverage"]["stocks"]["data_missing"]==35
    assert rep(value)["selection_basis"]["kind"]=="MANUAL_RESEARCH_CONFIGURATION"
    assert rep(value)["selection_basis"]["sources"][0]["url"]
    assert all(not r["attention"] for t in value["tiles"] for r in t["representatives"])
    assert value["action"]=="no_order" and value["formal_eligibility"] is False


def test_board_fixed_details_consistent_and_no_representative_as_industry(project):
    publish(project,[raw()])
    value=board(project,years=3)
    stock=rep(value)
    detail=ObservationReadModel(project).series("stock",STOCK,"snap-test","series-0",3)
    for key in ("mean","stddev","lower","upper","percentile","z"):
        assert stock["statistics"][key]==detail["summary"][key]
    assert stock["statistics"]["contract_version"]==CONTRACT
    assert stock["data_status"]=="VALID"
    assert all(t["industry"]["current_pe"] is None for t in value["tiles"])
    assert stock["points"][-1]["point_evidence_id"]=="ev-test"
    assert Decimal(detail["summary"]["percentile_midrank"])*100==Decimal(stock["percentile"])


def test_board_explicit_snapshot_keeps_identity_and_rejects_missing_version(project):
    publish(project, [raw()])
    first = board(project, years=8, snapshot_id="snap-test")
    shorter = board(project, years=5, snapshot_id="snap-test")
    assert first["snapshot_id"] == shorter["snapshot_id"] == "snap-test"
    assert first["as_of_trade_date"] == shorter["as_of_trade_date"] == ASOF
    assert first["years"] == 8 and shorter["years"] == 5
    with pytest.raises(FileNotFoundError):
        board(project, years=8, snapshot_id="snap-missing")


def test_current_value_is_excluded_and_three_year_option_not_off_by_week():
    cal=calendar()
    data=points(cal)
    data[-1]["pe"]="100000"
    stat=fixed_statistics(data,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert stat["reference_valid"] is True
    assert stat["span_eligible"] is True
    assert stat["mean"]<20
    assert stat["observation_state"]=="ABOVE_REFERENCE"
    data[-1]["pe"]="1"
    assert fixed_statistics(data,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())["mean"]==stat["mean"]


def test_actual_start_never_shrinks_requested_coverage():
    cal=calendar("2016-01-01")
    data=[p for p in points(cal) if p["date"]>="2021-01-01"]
    long=fixed_statistics(data,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=8,method=method())
    short=fixed_statistics(data,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert not long["reference_valid"] and long["coverage"]<Decimal("0.8")
    assert short["reference_valid"]
    assert long["actual_start"]=="2021-01-01"
    assert long["effective_window"]["start"]=="2016-01-05"


def test_120_default_and_80_percent_are_independent():
    cal=calendar()
    full=points(cal)
    stat=fixed_statistics(full,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    # Keep 119 valid weekly endpoints and current. Never pass via the old 104 gate.
    endpoints=[p["date"] for p in stat["points"] if p["date"]<ASOF]
    retained=set(endpoints[-119:]+[ASOF])
    data=[p for p in full if p["date"] in retained]
    result=fixed_statistics(data,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert result["valid_weeks"]==119 and not result["reference_valid"]
    retained=set(endpoints[-120:]+[ASOF])
    result=fixed_statistics([p for p in full if p["date"] in retained],as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert result["valid_weeks"]==120 and result["coverage"]<Decimal("0.8") and not result["reference_valid"]


def test_pit_false_and_stale_suppress_high_low_even_with_good_statistics(project):
    data=points(); data[-1]["pe"]="100000"
    publish(project,[raw(points=data,descriptor=method(pit=False))])
    stock=rep(board(project,3))
    assert stock["statistics"]["reference_valid"] is True
    assert stock["observation_state"]=="NOT_APPLICABLE"
    assert stock["data_status"]=="METHOD_UNVERIFIED"
    assert not any(t["category"]=="VALUATION" for t in stock["tags"])
    assert "PIT_UNVERIFIED" in stock["reason_codes"]
    assert "历史当时可得性" in "；".join(stock["reasons"])


def test_stale_sigma_zero_and_nonpositive_lower():
    cal=calendar()
    data=points(cal)
    stat=fixed_statistics(data[:-1],as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert stat["freshness_status"]!="CURRENT" and stat["observation_state"]=="NOT_APPLICABLE"
    constant=[dict(p,pe="10") for p in data]
    equal=fixed_statistics(constant,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert equal["z"] is None and equal["percentile"]==50 and equal["observation_state"]=="NOT_APPLICABLE"
    extreme=[dict(p,pe="10000" if i%11==0 else "1") for i,p in enumerate(data)]
    spread=fixed_statistics(extreme,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert spread["lower"]<0 and not spread["lower_bound_usable"]


@pytest.mark.parametrize("changes",[{"market_cap":"0"},{"close_price":"-1"},{"total_shares":"NaN"},{"pe":"Infinity"}])
def test_invalid_current_not_low(project,changes):
    data=points(); data[-1].update(changes)
    publish(project,[raw(points=data)])
    stock=rep(board(project,3))
    assert stock["current_pe"] is None and stock["observation_state"]=="NOT_APPLICABLE"
    assert stock["data_status"]=="DATA_MISSING"


def test_loss_not_missing_and_input_immutable(project):
    data=points(); data[-1].update(earnings_ttm="-1",pe="1")
    snap=publish(project,[raw(points=data)])
    before=deepcopy(snap)
    stock=rep(board(project,3))
    assert stock["current_pe"] is None and stock["data_status"]=="PE_NOT_APPLICABLE"
    assert ObservationRepository(project).snapshot()==before


def test_calendar_endpoint_missing_not_backfilled_and_unknown_start_blocks():
    cal=calendar()
    data=[p for p in points(cal) if date.fromisoformat(p["date"]).weekday()!=4 or p["date"]==ASOF]
    stat=fixed_statistics(data,as_of=ASOF,calendar=cal,legal_start="2010-01-01",years=3,method=method())
    assert stat["valid_weeks"]==0
    unknown=fixed_statistics(points(cal),as_of=ASOF,calendar=cal,years=3,method=method())
    assert not unknown["reference_valid"] and "LEGAL_HISTORY_START_UNKNOWN" in unknown["reasons"]


def test_industry_partial_never_becomes_whole_industry(project):
    m=method(coverage_basis="COVERED_SUBSET",taxonomy="SW2021",membership_basis="CURRENT_MEMBERS_BACKCAST")
    publish(project,[raw("SW2021:L1:110000","industry",descriptor=m)])
    whole=board(project,3)["tiles"][0]["industry"]
    assert whole["current_pe"] is None
    assert whole["covered_sample_pe"] is not None
    assert whole["observation_state"]=="NOT_APPLICABLE"


def test_provider_context_tags_real_producer_and_date_financial_guards(project):
    def row(period, notice, **fields):
        return dict(SECURITY_CODE="002311",SECUCODE="002311.SZ",ORG_CODE="issuer",REPORT_TYPE_CODE="001",REPORT_DATE=period,NOTICE_DATE=notice,**fields)
    income=[row("2023-09-30","2023-10-30",PARENT_NETPROFIT="120",DEDUCT_PARENT_NETPROFIT="60",PARENT_NETPROFIT_RATIO="20",DPN_RATIO="-40"),
            row("2022-09-30","2022-10-30",PARENT_NETPROFIT="100",DEDUCT_PARENT_NETPROFIT="100")]
    cfo=[row("2023-09-30","2023-10-31",NETCASH_OPERATE="-20"),row("2022-09-30","2022-10-31",NETCASH_OPERATE="30"),row("2022-12-31","2023-04-01",NETCASH_OPERATE="80")]
    refs={k:[dict(url="https://example.test/"+k)] for k in ("income","cashflow")}
    context=financial_context(STOCK,income,cfo,[],report_refs=refs)
    result=financial_context_observation(context,entity_id=STOCK,as_of=ASOF)
    assert {t["code"] for t in result["tags"]}=={"ADJUSTED_EARNINGS_REVIEW","PROFIT_BASIS_REVIEW","CASH_FLOW_REVIEW"}
    assert result["values"]["ttm_operating_cash_flow"]==30
    assert all(t["source_refs"] and not t["pit"] for t in result["tags"])
    financial=financial_context_observation(context,entity_id=STOCK,as_of=ASOF,financial=True)
    assert "CASH_FLOW_REVIEW" not in {t["code"] for t in financial["tags"]}
    same_day=financial_context_observation(context,entity_id=STOCK,as_of="2023-10-31")
    assert "CASH_FLOW_REVIEW" not in {t["code"] for t in same_day["tags"]}
    publish(project,[raw(financial_context=context,descriptor=method(pit=False))])
    stock=rep(board(project,3))
    assert len([t for t in stock["tags"] if t["category"]=="FUNDAMENTAL"])==3
    assert stock["observation_state"]=="NOT_APPLICABLE" and stock["attention"]
    assert stock["selection_basis"]["dynamic_fact"] is False


def test_corrupt_object_isolated_and_rolling_uses_shared_gate(project):
    publish(project,[raw(),raw("SSE:600309")])
    r=ObservationReadModel(project)
    legacy=r.series("stock",STOCK,"snap-test","series-0",3,"ROLLING_ASOF")
    assert legacy["method"]["statistics_contract_version"]==CONTRACT
    (r.repo.root/"objects/series-0.json").write_text("{}",encoding="utf-8")
    result=board(project,3)
    assert rep(result)["data_status"]=="REQUEST_FAILED"
    assert rep(result,"SSE:600309")["current_pe"] is not None


def test_static_forward_not_ttm_and_bad_window(project):
    publish(project,[raw(descriptor=method(earnings_measure="FORWARD"))])
    stock=rep(board(project,3))
    assert stock["current_pe"] is not None and stock["pe_ttm"] is None and stock["percentile"] is None
    assert stock["data_status"]=="METHOD_UNVERIFIED"
    with pytest.raises(ValueError):
        board(project,4)



def test_board_reads_manifest_once_each_request_and_verifies_each_series(project, monkeypatch):
    publish(project,[raw(),raw("SSE:600309")])
    read_model=ObservationReadModel(project)
    projection=IndustryBoard(read_model)
    calls=[]
    original=Path.read_bytes
    def counted(path):
        if path.is_relative_to(read_model.repo.root):
            calls.append(path.relative_to(read_model.repo.root).as_posix())
        return original(path)
    monkeypatch.setattr(Path,"read_bytes",counted)
    first=projection.board(3)
    assert calls.count("runs/snap-test/manifest.json")==1
    assert calls.count("objects/series-0.json")==1
    assert calls.count("objects/series-1.json")==1
    assert first["coverage"]["stocks"]["with_current_pe"]==2
    calls.clear()
    # Reusing the read model must not reuse artifact data across requests.
    (read_model.repo.root/"objects/series-0.json").write_text("{}",encoding="utf-8")
    second=projection.board(3)
    assert calls.count("runs/snap-test/manifest.json")==1
    assert calls.count("objects/series-0.json")==1
    assert calls.count("objects/series-1.json")==1
    assert rep(second)["data_status"]=="REQUEST_FAILED"
    assert "ARTIFACT_HASH_MISMATCH" in " ".join(rep(second)["reason_codes"])
    assert rep(second,"SSE:600309")["current_pe"] is not None
    with pytest.raises(ValueError,match="ARTIFACT_HASH_MISMATCH"):
        read_model.series("stock",STOCK,"snap-test","series-0",3)
    # A corrupt manifest is fatal, never replaced by a cached successful request.
    (read_model.repo.root/"runs/snap-test/manifest.json").write_text("{}",encoding="utf-8")
    with pytest.raises(ValueError,match="ARTIFACT_HASH_MISMATCH"):
        projection.board(3)


def test_external_series_matches_bound_projection_and_preserves_entity_binding(project):
    publish(project,[raw(),raw("SSE:600309")])
    read_model=ObservationReadModel(project)
    snapshot=read_model.repo.snapshot()
    for mode in ("CURRENT_WINDOW_FIXED","ROLLING_ASOF"):
        external=read_model.series("stock",STOCK,"snap-test","series-0",3,mode)
        bound=read_model._series_from_verified_snapshot(snapshot,"stock",STOCK,"series-0",3,mode)
        assert external==bound
    with pytest.raises(FileNotFoundError,match="SERIES_NOT_FOUND_FOR_ENTITY"):
        read_model._series_from_verified_snapshot(snapshot,"stock",STOCK,"series-1",3)
