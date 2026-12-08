"""Offline source contracts for all 35 selected securities, not investment verdicts."""
from decimal import Decimal
import json
import socket

import pytest

from value_investment_agent.infrastructure.valuation_observation.providers_v1 import PublicProviders
from value_investment_agent.infrastructure.valuation_observation.stock_components_v1 import (
    financial_context, parse_components, parse_listing,
)

# Exact V2 selected identities; no per-company financial special cases.
SELECTED = 'SZSE:002311 SSE:600309 SSE:600019 SSE:601899 SZSE:002475 SSE:600660 SZSE:000333 SSE:600519 SSE:600887 SSE:600398 SSE:603195 SZSE:300760 SSE:600900 SSE:601985 SSE:601816 SSE:600048 SSE:601888 SZSE:300012 SSE:601398 SSE:600036 SSE:601318 SSE:600673 SSE:600585 SSE:601668 SZSE:300750 SSE:600406 SSE:600031 SSE:600760 SZSE:002415 SZSE:002027 SSE:600941 SSE:601088 SSE:601857 SSE:600323 SZSE:300896'.split()


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Offline contract tests cannot contact public services')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)


def rows(entity_id='SZSE:000333'):
    exchange, code = entity_id.split(':')
    identity = dict(SECURITY_CODE=code, SECUCODE=code + ('.SH' if exchange=='SSE' else '.SZ'), ORG_CODE='TEST_ONLY_ISSUER')
    income = []
    for period, notice, parent, deducted in [('2025-09-30','2025-10-30','70','60'), ('2025-12-31','2026-03-30','100','90'), ('2026-09-30','2026-10-30','90','40')]:
        income.append(dict(identity, REPORT_DATE=period, NOTICE_DATE=notice, REPORT_TYPE_CODE='001',
                           PARENT_NETPROFIT=parent, DEDUCT_PARENT_NETPROFIT=deducted,
                           PARENT_NETPROFIT_RATIO='28.57', DPN_RATIO='-33.33'))
    cash = [dict(r, NETCASH_OPERATE=value, CONSTRUCT_LONG_ASSET='7') for r,value in zip(income,['5','15','-2'])]
    balance = [dict(r, TOTAL_ASSETS='900', TOTAL_LIABILITIES='400', TOTAL_EQUITY='500',
                    ACCOUNTS_RECE='120', INVENTORY='150') for r in income]
    market = [dict(identity, TRADE_DATE='2026-11-02', TOTAL_MARKET_CAP='1000', CLOSE_PRICE='10', TOTAL_SHARES='100', PE_TTM='8.33')]
    return market, income, cash, balance


@pytest.mark.parametrize('entity_id', SELECTED)
def test_all_selected_identities_use_same_fields_and_cached_transport(tmp_path, monkeypatch, entity_id):
    market, income, cash, balance = rows(entity_id)
    tables = dict(RPT_VALUEANALYSIS_DET=market, RPT_DMSK_FN_INCOME=income,
                  RPT_DMSK_FN_CASHFLOW=cash, RPT_DMSK_FN_BALANCE=balance)
    calls = []
    def get(url, params):
        calls.append(params)
        if 'secid' in params:
            body = dict(rc=0, data=dict(f57=entity_id.split(':')[1], f189=20200928))
        else:
            data = tables[params['reportName']]
            body = dict(success=True, result=dict(pages=1, count=len(data), data=data))
        return json.dumps(body).encode(), dict(sha256='TEST_ONLY', payload='TEST_ONLY.raw')
    provider = PublicProviders(tmp_path)
    monkeypatch.setattr(provider, '_get', get)
    result = provider.stock_components_series(entity_id)
    context = result['financial_context']
    assert len(calls)==5 and result['points'][0]['earnings_ttm']=='120'
    assert result['listing_date']=='2020-09-28'
    assert result['descriptor']['listing_source_refs']
    assert context['pit'] is False and context['historical_signal_eligible'] is False
    current = context['reports']['income'][-1]
    assert current['values']['deducted_parent_netprofit_cny']=='40'
    assert current['values']['provider_deducted_netprofit_yoy_percent']=='-33.33'
    assert context['reports']['cashflow'][-1]['values']['operating_cash_flow_cny']=='-2'
    assert context['reports']['balance'][-1]['period_basis']=='PERIOD_END_STOCK'
    assert current['fields']['parent_netprofit_cny']['conversion_factor']=='1'
    assert current['issuer_original_report_unit']=='NOT_VERIFIED'
    assert context['financial_quality_status']=='NOT_EVALUATED'


def test_missing_notice_never_borrowed_from_other_statement():
    market, income, cash, balance = rows()
    cash[-1]['NOTICE_DATE']=None
    context = financial_context('SZSE:000333', income, cash, balance)
    current = context['reports']['cashflow'][-1]
    assert current['notice_date'] is None
    assert current['availability_rule']=='UNAVAILABLE_NOTICE_DATE_MISSING'
    assert any(g['reason']=='NOTICE_DATE_MISSING' for g in context['gaps'])
    income[-1]['NOTICE_DATE']=None
    result = parse_components('SZSE:000333', market, income, [])
    assert result['points'][0]['earnings_report_period']=='2025-12-31'
    assert result['points'][0]['earnings_ttm']=='100'


def test_notice_day_does_not_admit_new_report_and_missing_profit_is_not_zero():
    market, income, cash, balance = rows()
    market[0]['TRADE_DATE']='2026-10-30'
    result = parse_components('SZSE:000333', market, income, [])
    assert result['points'][0]['earnings_ttm']=='100'
    market[0]['TRADE_DATE']='2026-11-02'
    income[-1]['PARENT_NETPROFIT']=None
    result = parse_components('SZSE:000333', market, income, [])
    assert result['points'][0]['earnings_ttm'] is None
    assert result['financial_context']['reports']['income'][-1]['values']['parent_netprofit_cny'] is None


@pytest.mark.parametrize('bad', [float('nan'), float('inf'), True, 'not-a-number'])
def test_invalid_optional_financial_values_are_not_silently_zero(bad):
    _, income, cash, balance = rows()
    cash[-1]['NETCASH_OPERATE']=bad
    with pytest.raises(ValueError):
        financial_context('SZSE:000333', income, cash, balance)


def test_optional_source_failures_preserve_core_components(tmp_path, monkeypatch):
    market, income, _, _ = rows()
    provider = PublicProviders(tmp_path)
    def get(url, params):
        name=params.get('reportName')
        if name not in ('RPT_VALUEANALYSIS_DET','RPT_DMSK_FN_INCOME'):
            raise RuntimeError('TEST_ONLY_SOURCE_OUTAGE')
        data=market if name=='RPT_VALUEANALYSIS_DET' else income
        return json.dumps(dict(result=dict(pages=1,count=len(data),data=data))).encode(), {'sha256':'TEST_ONLY'}
    monkeypatch.setattr(provider,'_get',get)
    result=provider.stock_components_series('SZSE:000333')
    assert result['points'][0]['earnings_ttm']=='120'
    assert result['listing_date'] is None
    assert result['financial_context']['reports']['cashflow']==[]
    assert {g['source'] for g in result['financial_context']['gaps']} >= {'cashflow','balance','listing'}


def test_declared_count_truncation_rejected(tmp_path, monkeypatch):
    provider=PublicProviders(tmp_path)
    monkeypatch.setattr(provider,'_get',lambda *a: (json.dumps(dict(result=dict(pages=1,count=2,data=[{}]))).encode(),{}))
    with pytest.raises(ValueError,match='INCOMPLETE'):
        provider._component_report('000333','RPT_DMSK_FN_INCOME',200)


def test_listing_identity_missing_date_and_invalid_date_fail_closed():
    for data in [dict(f57='600036',f189=20200928),dict(f57='300896'),dict(f57='300896',f189=20200230)]:
        with pytest.raises(ValueError):
            parse_listing('SZSE:300896',data,[])


def test_cross_statement_issuer_scope_change_is_not_comparable():
    _, income, cash, balance=rows()
    balance[-1]['ORG_CODE']='OTHER_TEST_ONLY_ISSUER'
    with pytest.raises(ValueError,match='SCOPE_CHANGED'):
        financial_context('SZSE:000333',income,cash,balance)

@pytest.mark.parametrize('current_parent,expected_reason', [
    ('90', None), ('-30', 'NON_POSITIVE_PARENT_EARNINGS'),
    ('-31', 'NON_POSITIVE_PARENT_EARNINGS'), (None, 'PUBLISHED_TTM_BRIDGE_INCOMPLETE'),
    ('-29.999999', None),
])
def test_v2_default_pe_is_calculated_not_provider_value(current_parent, expected_reason):
    market, income, _, _ = rows()
    income[-1]['PARENT_NETPROFIT'] = current_parent
    market[0]['PE_TTM'] = '999'
    result = parse_components('SZSE:000333', market, income, [])
    point = result['points'][0]
    assert point['provider_pe_ttm'] == '999'
    assert point['pe_reason'] == expected_reason
    if expected_reason is not None:
        assert point['pe'] is None and point['provider_pe_difference'] is None
    else:
        expected = Decimal('1000') / (Decimal(current_parent) + 100 - 70)
        assert Decimal(point['pe']) == expected
        assert Decimal(point['provider_pe_difference']) == expected - 999
    descriptor = result['descriptor']
    assert descriptor['method_id'].endswith('_V2')
    assert descriptor['pit'] is False and descriptor['historical_signal_eligible'] is False
    assert descriptor['ordinary_share_earnings_verified'] is False
    assert descriptor['other_equity_distribution_adjustment'] == 'NOT_VERIFIED'


def test_market_and_financial_org_scope_must_match():
    market, income, _, _ = rows()
    market[0]['ORG_CODE'] = 'WRONG_ISSUER'
    with pytest.raises(ValueError, match='ISSUER_SCOPE_CONFLICT'):
        parse_components('SZSE:000333', market, income, [])
