import pytest
from value_investment_agent.infrastructure.valuation_observation import PublicProviders

def test_offline_and_budget(tmp_path):
    with pytest.raises(RuntimeError, match='NETWORK_DISABLED'):
        PublicProviders(tmp_path)._get('https://example.com')
    with pytest.raises(RuntimeError, match='BUDGET'):
        PublicProviders(tmp_path, True, 0)._get('https://example.com')
    with pytest.raises(RuntimeError, match='CANCELLED'):
        PublicProviders(tmp_path, True, cancelled=lambda: True)._get('https://example.com')

def test_raw_cache_integrity(tmp_path, monkeypatch):
    class Response:
        content = b'{"actual":"response"}'
        status_code = 200
        url = 'https://example.com'
    monkeypatch.setattr('requests.get', lambda *a, **k: Response())
    p = PublicProviders(tmp_path, True, 1)
    body, ref = p._get(Response.url)
    assert p.requests_used == 1
    assert PublicProviders(tmp_path)._get(Response.url)[0] == body
    (tmp_path / 'runtime/valuation-observation-v1/raw' / ref['payload']).write_bytes(b'changed')
    with pytest.raises(ValueError, match='hash mismatch'):
        p._get(Response.url)

def test_series_never_claims_pit(tmp_path):
    p = PublicProviders(tmp_path)
    result = p._series('CSI:000300', 'index', [('2026-01-01', 12), ('bad', 4), ('2026-01-02', float('nan'))], {})
    assert len(result['points']) == 1
    assert result['descriptor']['pit'] is False
    assert result['points'][0]['earnings_ttm'] is None


def test_negative_pe_and_numeric_strings(tmp_path):
    p = PublicProviders(tmp_path)
    r = p._series('CSI:000300', 'index', [('2026-01-01','1,234.50'),('2026-01-02','-3')], {})
    assert r['points'][0]['pe'] == '1234.50'
    assert r['points'][1]['pe'] is None

def test_daily_budget_shared_and_date_cache_partition(tmp_path, monkeypatch):
    class Response:
        content = b'{}'
        status_code = 200
        url = 'https://example.com/a'
    monkeypatch.setattr('requests.get', lambda *a, **k: Response())
    p = PublicProviders(tmp_path, True, 1, daily_request_budget=1)
    p._get(Response.url)
    second = PublicProviders(tmp_path, True, 1, daily_request_budget=1)
    second.cache_date = '2000-01-01'
    with pytest.raises(RuntimeError, match='DAILY_REQUEST_BUDGET'):
        second._get(Response.url)

def test_index_identity_mismatch(tmp_path, monkeypatch):
    import pandas as pd
    p=PublicProviders(tmp_path)
    monkeypatch.setattr(p, '_get', lambda *a, **kw: (b'',{}))
    monkeypatch.setattr(pd, 'read_excel', lambda *a, **kw: pd.DataFrame({'Date':[20261127],'Index Code':[300],'English Name(Full)':['Wrong Index'],'P/E1':[12]}))
    with pytest.raises(ValueError, match='INDEX_NAME_MISMATCH'):
        p.index_series('CSI:000300')

def test_official_implementation_rejects_amount_mismatch(tmp_path, monkeypatch):
    import json
    from value_investment_agent.infrastructure.filings import pdf_text
    p=PublicProviders(tmp_path)
    index={'hasMore':False,'announcements':[{'secCode':'600036','announcementTitle':'分红实施公告','adjunctUrl':'finalpage/2026-07-04/1225409111.PDF'}]}
    def fetch(url, **kwargs):
        if 'hisAnnouncement' in url:
            return json.dumps(index).encode(), {'sha256':'index'}
        return b'%PDF-test', {'payload':'test.raw','sha256':'pdf'}
    monkeypatch.setattr(p,'_get',fetch)
    monkeypatch.setattr(pdf_text,'extract_pages',lambda *a, **kw:['证券代码：600036 招商银行 股东会审议通过 A股每股现金红利人民币1.003元（含税） A股2026/7/9－2026/7/102026/7/10'])
    with pytest.raises(ValueError,match='AMOUNT'):
        p.verify_dividend_implementation('SSE:600036','招商银行',announcement_date='2026-07-04',ex_date='2026-07-10',cash_per_share='2',as_of='2026-11-27')
    result=p.verify_dividend_implementation('SSE:600036','招商银行',announcement_date='2026-07-04',ex_date='2026-07-10',cash_per_share='1.003',as_of='2026-11-27')
    assert result['implementation_verified'] is True
    assert result['share_basis_verified'] is False
    assert result['current_share_conversion_factor'] is None
    assert p.repo.verified(result['artifact_ref'])['cash_per_share']=='1.003'


def test_calendar_rejects_duplicate_and_unordered_dates():
    for dates in [['2026-01-02','2026-01-02'],['2026-01-02','2026-01-01'],[]]:
        with pytest.raises(ValueError):
            PublicProviders.validate_calendar_dates(dates)
    assert PublicProviders.validate_calendar_dates(['2026-01-01','2026-01-02'])==['2026-01-01','2026-01-02']


def test_ranking_failure_is_unresolved(tmp_path, monkeypatch):
    p=PublicProviders(tmp_path)
    def fail():
        raise RuntimeError('HTTP_403')
    monkeypatch.setattr(p,'ordinary_a_universe',fail)
    result=p.ranking_inputs('2026-11-27')
    assert result['status']=='UNRESOLVED'
    assert result['universe_count'] is None
    assert 'HTTP_403' in result['failures'][0]['error']

def test_timeout_retries_consume_instance_budget(tmp_path, monkeypatch):
    import requests
    calls=[]
    def fail(*a, **kw):
        calls.append(1)
        raise requests.Timeout('timeout')
    monkeypatch.setattr(requests,'get',fail)
    p=PublicProviders(tmp_path,True,request_budget=1)
    with pytest.raises(RuntimeError,match='REQUEST_BUDGET_EXHAUSTED'):
        p._get('https://example.com/timeout')
    assert len(calls)==p.requests_used==1
    q=PublicProviders(tmp_path,True,request_budget=2)
    with pytest.raises(requests.Timeout):
        q._get('https://example.com/timeout2')
    assert q.requests_used==2
    assert len(calls)==3


@pytest.mark.parametrize('failed', ['official','ledger','both'])
def test_partial_sources_preserve_universe(tmp_path,monkeypatch,failed):
    p=PublicProviders(tmp_path)
    row={'entity_id':'SSE:600036','name':'招商银行'}
    monkeypatch.setattr(p,'ordinary_a_universe',lambda:dict(rows=[row],source_refs=[{'sha256':'universe'}]))
    def official():
        if failed in ('official','both'):
            raise RuntimeError('official unavailable')
        return dict(rows=[row],complete=True,source_refs=[{'sha256':'official'}])
    def ledger(*a):
        if failed in ('ledger','both'):
            raise RuntimeError('ledger unavailable')
        return dict(rows=[row],events=[row],complete=True,source_refs=[{'sha256':'ledger'}])
    monkeypatch.setattr(p,'official_universe',official)
    monkeypatch.setattr(p,'dividend_ledger',ledger)
    result=p.ranking_inputs('2026-11-27')
    assert result['universe_count']==1
    assert result['actual_counts']['universe_rows']==1
    assert result['rows'][0]['dividend_state']=='UNKNOWN'
    assert len(result['failures'])==(2 if failed=='both' else 1)
    assert result['actual_counts']['official_identity_rows']==(0 if failed in ('official','both') else 1)
    assert result['actual_counts']['dividend_events']==(0 if failed in ('ledger','both') else 1)

@pytest.fixture
def test_only_implementation_artifact(tmp_path):
    """TEST_ONLY synthetic evidence; never production source evidence."""
    import hashlib
    import json
    from pathlib import Path
    base=tmp_path/'runtime/valuation-observation-v1'
    raw_dir=base/'raw'
    raw_dir.mkdir(parents=True)
    def build(*, index_code='600036', index_adjunct='finalpage/2026-01-10/1224927640.PDF'):
        sources=[]
        payloads=[
            ('https://www.cninfo.com.cn/new/hisAnnouncement/query',json.dumps({'announcements':[{'secCode':index_code,'adjunctUrl':index_adjunct}]}).encode()),
            ('https://static.cninfo.com.cn/finalpage/2026-01-10/1224927640.PDF',b'%PDF-TEST_ONLY-NOT-A-REAL-FILING'),
        ]
        for url,body in payloads:
            sha=hashlib.sha256(body).hexdigest()
            (raw_dir/(sha+'.raw')).write_bytes(body)
            sources.append(dict(url=url,sha256=sha,payload=sha+'.raw',status_code=200,retrieved_at='2026-11-30T00:00:00+00:00'))
        record=dict(entity_id='SSE:600036',issuer_name='TEST_ONLY issuer',announcement_date='2026-01-10',record_date='2026-01-15',ex_date='2026-01-16',payment_date='2026-01-16',cash_per_share='1.013',currency='CNY',cash_basis='gross_per_share',implementation_verified=True,method='official_notice_terms',action='no_order',formal_eligibility=False,share_basis_verified=False,current_share_conversion_factor=None,source_refs=sources,evidence_pages=[1])
        body=json.dumps(record).encode()
        path=raw_dir/'TEST_ONLY-artifact.json'
        path.write_bytes(body)
        return dict(path=path.relative_to(base).as_posix(),sha256=hashlib.sha256(body).hexdigest()),sources
    return tmp_path,build


def test_source_evidence_test_only_success(test_only_implementation_artifact):
    from value_investment_agent.infrastructure.valuation_observation.source_evidence_v1 import implemented_dividend_events
    root,build=test_only_implementation_artifact
    ref,_=build()
    result=implemented_dividend_events(root,'SSE:600036',artifact_refs=[ref])
    assert result['errors']==[]
    event,=result['implemented_dividend_events']
    assert event['cash_per_share']=='1.013'
    assert event['ranking_eligible'] is False
    assert event['share_basis_verified'] is False
    assert result['purpose']=='DISPLAY_ONLY'


@pytest.mark.parametrize('target',['artifact','raw'])
def test_source_evidence_rejects_corrupted_hash(test_only_implementation_artifact,target):
    from value_investment_agent.infrastructure.valuation_observation.source_evidence_v1 import implemented_dividend_events
    root,build=test_only_implementation_artifact
    ref,sources=build()
    base=root/'runtime/valuation-observation-v1'
    path=base/ref['path'] if target=='artifact' else base/'raw'/sources[1]['payload']
    path.write_bytes(path.read_bytes()+b'TEST_ONLY_CORRUPTION')
    result=implemented_dividend_events(root,artifact_refs=[ref])
    assert result['implemented_dividend_events']==[]
    assert 'EVIDENCE_HASH_MISMATCH' in result['errors'][0]['error']


@pytest.mark.parametrize('mismatch',[{'index_code':'600000'},{'index_adjunct':'finalpage/2026-01-10/1999999999.PDF'}])
def test_source_evidence_rejects_wrong_company_or_unbound_index(test_only_implementation_artifact,mismatch):
    from value_investment_agent.infrastructure.valuation_observation.source_evidence_v1 import implemented_dividend_events
    root,build=test_only_implementation_artifact
    ref,_=build(**mismatch)
    result=implemented_dividend_events(root,artifact_refs=[ref])
    assert result['implemented_dividend_events']==[]
    assert 'OFFICIAL_INDEX_ORIGINAL_BINDING_MISSING' in result['errors'][0]['error']


def test_market_components_independent_ttm_and_missing_bridge():
    from value_investment_agent.infrastructure.valuation_observation.stock_components_v1 import parse_components
    market = [dict(SECURITY_CODE='600036', SECUCODE='600036.SH', TRADE_DATE='2026-11-30', TOTAL_MARKET_CAP=1000, CLOSE_PRICE=10, TOTAL_SHARES=100, PE_TTM=999)]
    def report(period, profit, notice):
        return dict(SECURITY_CODE='600036', SECUCODE='600036.SH', REPORT_TYPE_CODE='001', REPORT_DATE=period, NOTICE_DATE=notice, PARENT_NETPROFIT=profit)
    income=[report('2026-09-30',116,'2026-10-31'), report('2025-12-31',150,'2026-03-28'),report('2025-09-30',113,'2026-10-31')]
    result=parse_components('SSE:600036',market,income,[])
    assert result['points'][0]['earnings_ttm']=='153'
    assert result['points'][0]['market_cap']=='1000'
    assert result['descriptor']['pit'] is False
    assert parse_components('SSE:600036',market,income[:-1],[])['points'][0]['earnings_ttm'] is None
    income[0]['NOTICE_DATE']='2026-11-30'
    assert parse_components('SSE:600036',market,income,[])['points'][0]['earnings_report_period']=='2025-12-31'
    market[0]['TOTAL_MARKET_CAP']=1001
    with pytest.raises(ValueError, match='SHARE_BASIS_CONFLICT'):
        parse_components('SSE:600036',market,income,[])


def test_market_components_reject_wrong_issuer_and_conflicting_period():
    from value_investment_agent.infrastructure.valuation_observation.stock_components_v1 import parse_components
    row=dict(SECURITY_CODE='600036',SECUCODE='600036.SH', REPORT_TYPE_CODE='001',REPORT_DATE='2025-12-31',NOTICE_DATE='2026-03-28',PARENT_NETPROFIT=0)
    assert parse_components('SSE:600036',[],[row],[])['points']==[]
    with pytest.raises(ValueError,match='CONFLICTING_REPORT_REVISIONS'):
        parse_components('SSE:600036',[],[row,dict(row,PARENT_NETPROFIT=1)],[])
    with pytest.raises(ValueError,match='ISSUER_MISMATCH'):
        parse_components('SSE:600036',[],[dict(row,SECURITY_CODE='600887')],[])



def test_index_history_real_field_contract_and_non_session_rejection(tmp_path, monkeypatch):
    import json
    p = PublicProviders(tmp_path); p.cache_date = "2026-12-01"
    rows = [dict(tradeDate=d, indexCode="000300", indexNameEnAll="CSI 300 Index", peg=pe)
            for d, pe in [("20181201", 11.3), ("20181203", 11.3)]]
    monkeypatch.setattr(p,"_get",lambda *args: (json.dumps(dict(data=rows)).encode(),dict(sha256="raw")))
    monkeypatch.setattr(p,"calendar",lambda: dict(dates=["2018-12-03"], source_refs=[]))
    got=p._index_history("CSI:000300")
    assert [x["date"] for x in got["points"]] == ["2018-12-03"]
    assert got["descriptor"]["excluded_non_session_count"] == 1
    assert got["descriptor"]["excluded_non_session_dates"] == ["2018-12-01"]
    assert got["descriptor"]["earnings_measure"] == "UNKNOWN"
    assert got["descriptor"]["pe_field"] == "peg"


def test_index_history_leap_date_and_identity(tmp_path, monkeypatch):
    import json
    p=PublicProviders(tmp_path);p.cache_date="2104-02-29"
    def get(url,params):
        assert params["startDate"] == "20960229"
        return json.dumps(dict(data=[dict(tradeDate="20960229",indexCode="WRONG",indexNameEnAll="CSI 300 Index",peg=1)])).encode(),{}
    monkeypatch.setattr(p,"_get",get)
    monkeypatch.setattr(p,"calendar",lambda: dict(dates=[],source_refs=[]))
    with pytest.raises(ValueError,match="IDENTITY"):
        p._index_history("CSI:000300")


def test_index_same_method_retains_dates_and_conflicts(tmp_path,monkeypatch):
    p=PublicProviders(tmp_path)
    old=dict(entity_id="CSI:000300",descriptor=dict(pe_field="PE1",source_refs=[{"sha256":"old"}]),
        points=[dict(date="2026-11-01",pe="10"),dict(date="2026-11-02",pe="11")])
    monkeypatch.setattr(p.repo,"snapshot",lambda: dict(entities=[dict(entity_id="CSI:000300",entity_type="index",default_series_id="s")],series={"s":{"sha256":"sealed"}}))
    monkeypatch.setattr(p.repo,"verified",lambda ref: old)
    current=dict(entity_id="CSI:000300",descriptor=dict(pe_field="PE1",source_refs=[{"sha256":"new"}]),
        points=[dict(date="2026-11-02",pe="99"),dict(date="2026-11-03",pe="12")])
    got=p._retain_index_history(current)
    assert [x["pe"] for x in got["points"]] == ["10","11","12"]
    assert got["status"] == "PARTIAL" and len(got["history_conflicts"]) == 1
    assert got["points"][0]["source_refs"] == [{"sha256":"old"}]
    other=dict(entity_id="CSI:000300",descriptor=dict(pe_field="peg"),points=[])
    assert p._retain_index_history(other)["points"] == []
