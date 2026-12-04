"""TEST_ONLY: purpose separation and shared gates; no network/production writes."""
from copy import deepcopy
from decimal import Decimal
import pytest
from test_industry_board_v1 import calendar, points, method, project, publish, raw, STOCK, ASOF
from value_investment_agent.application.valuation_observation.read_model_v1 import ObservationReadModel
from value_investment_agent.domain.valuation_observation.pe_applicability_v1 import assess_pe_applicability, apply_research_purpose
from value_investment_agent.domain.valuation_observation.industry_board_statistics_v1 import fixed_statistics


def diagnostic():
    rows=[dict(date=f'{y}-12-31',earnings_report_period=f'{y}-12-31',earnings_ttm=str(100+y%4)) for y in range(2008,2024)]
    return dict(as_of=ASOF,current=dict(earnings_ttm='100',earnings_report_period='2023-12-31'),profit_points=rows,source_refs=[{'url':'https://example.test/TEST_ONLY'}])


def assess(d=None,**policy):
    return assess_pe_applicability({}, {'status':'SOURCE_REPORTED_REVIEW_ONLY','tags':[]},d or diagnostic(),dict(evidence_refs=['TEST_ONLY'],research_mode='REGULAR_RESEARCH',**policy))


def test_unique_profit_periods_not_week_repetitions():
    d=diagnostic(); expected=assess(d)
    d['profit_points']*=20
    assert assess(d)['diagnostics']['unique_profit_periods']==16
    assert assess(d)['diagnostics']['earnings_percentile']==expected['diagnostics']['earnings_percentile']
    assert expected['status']=='REFERENCE_OK'


def test_small_positive_preserved_and_cyclical_not_opportunity():
    d=diagnostic(); d['current']['earnings_ttm']='0.01'
    a=assess(d,cycle_review_required=True)
    assert a['status']=='CAUTION' and 'NEAR_BREAKEVEN_EARNINGS' in a['reason_codes']
    assert a['diagnostics']['current_ttm']==Decimal('.01')
    s={'retrospective_observation':dict(eligible=True,state='BELOW_REFERENCE',reason_codes=[])}
    assert apply_research_purpose(s,a)['state']=='BELOW_REFERENCE'
    assert not apply_research_purpose(s,a)['opportunity_label_eligible']


@pytest.mark.parametrize('value',['0','-1'])
def test_negative_earnings_not_applicable(value):
    d=diagnostic();d['current']['earnings_ttm']=value
    a=assess(d);assert a['status']=='NOT_APPLICABLE'
    assert not apply_research_purpose({'retrospective_observation':dict(eligible=True,state='BELOW_REFERENCE',reason_codes=[])},a)['eligible']


def test_missing_period_stops_retrospective_despite_positive_pe():
    d=diagnostic();d['current'].pop('earnings_report_period')
    a=assess(d);assert a['status']=='UNKNOWN'
    assert not apply_research_purpose({'retrospective_observation':dict(eligible=True,state='BELOW_REFERENCE',reason_codes=[])},a)['eligible']


def test_window_conflict_and_business_change_explained():
    d=diagnostic();d['windows']={'3':dict(eligible=True,state='BELOW_REFERENCE'),'8':dict(eligible=True,state='ABOVE_REFERENCE')}
    d['business_changes']=[dict(date='2022-01-01',source='TEST_ONLY')]
    a=assess(d)
    assert {'WINDOW_POSITION_CONFLICT','KNOWN_BUSINESS_CHANGE'} <= set(a['reason_codes'])


def test_fixed_rolling_share_strict_gate_and_prior_samples(project):
    p=points();p[-1]['pe']='1000'
    publish(project,[raw(points=p,descriptor=method(pit=False))])
    model=ObservationReadModel(project)
    outputs=[model.series('stock',STOCK,'snap-test','series-0',3,m) for m in ['CURRENT_WINDOW_FIXED','ROLLING_ASOF']]
    for o in outputs:
        assert o['summary']['observation_state']=='NOT_APPLICABLE'
        assert o['historical_signal_eligible'] is False
        assert o['board_statistics']['min_valid_weeks']==120
        assert Decimal(o['summary']['mean'])<20
        assert o['board_statistics']['retrospective_observation']['state']=='ABOVE_REFERENCE'
        assert o['formal_eligibility'] is False and o['action']=='no_order'
    assert outputs[0]['summary']['mean']==outputs[1]['summary']['mean']
    assert outputs[1]['points'][0]['historical_signal_eligible'] is False


def test_future_points_do_not_change_past_statistics():
    p=points();base=fixed_statistics(p,as_of=ASOF,calendar=calendar(),legal_start='2010-01-01',years=3,method=method())
    p.append(dict(date='2030-01-01',pe='9000',earnings_ttm='1'))
    later=fixed_statistics(p,as_of=ASOF,calendar=calendar(),legal_start='2010-01-01',years=3,method=method())
    assert base==later

@pytest.mark.parametrize('extra',[dict(currency='USD'),dict(amount_unit='CNY_10000'),dict(scope_conflict=True)])
def test_retro_cannot_bypass_explicit_unit_or_scope_conflict(extra):
    stats=fixed_statistics(points(),as_of=ASOF,calendar=calendar(),legal_start='2010-01-01',years=3,method=method(pit=False,**extra))
    assert not stats['retrospective_observation']['eligible']
    assert not stats['historical_signal_eligible']


def test_projection_qualification_identical_when_current_period_missing(project):
    rows=points()
    for row in rows: row.pop('earnings_report_period',None)
    publish(project,[raw(points=rows,descriptor=method(pit=False))])
    output=ObservationReadModel(project).series('stock',STOCK,'snap-test','series-0',3,'CURRENT_WINDOW_FIXED')
    assert output['retrospective_observation']==output['summary']['retrospective_observation']==output['board_statistics']['retrospective_observation']
    assert not output['retrospective_observation']['eligible']
    assert 'CURRENT_TTM_PERIOD_OR_VALUE_MISSING' in output['retrospective_observation']['reason_codes']


@pytest.mark.parametrize('flag',['unit_conflict','scope_conflict'])
def test_method_conflict_cannot_be_reference_ok(flag):
    d=diagnostic();d[flag]=True
    assert assess(d)['status']=='NOT_APPLICABLE'


@pytest.mark.parametrize('field',['currency','amount_unit'])
def test_missing_unit_never_grants_retrospective_or_strict(field):
    descriptor=method();descriptor.pop(field)
    result=fixed_statistics(points(),as_of=ASOF,calendar=calendar(),legal_start='2010-01-01',years=3,method=descriptor)
    assert not result['retrospective_observation']['eligible']
    assert not result['historical_signal_eligible']
    assert 'CURRENCY_OR_UNIT_UNVERIFIED' in result['retrospective_observation']['reason_codes']
    assert 'CURRENCY_OR_UNIT_CONFLICT' not in result['retrospective_observation']['reason_codes']


def test_invalid_future_periods_and_revision_order():
    d=diagnostic();d['profit_points'] += [dict(date='2023-12-31',earnings_report_period='2030-12-31',earnings_ttm='999'),dict(date='2023-12-31',earnings_report_period='invalid',earnings_ttm='1')]
    d['profit_points'] += [dict(date='2023-12-31',earnings_report_period='2022-12-31',earnings_ttm='105')]
    first=assess(d);d['profit_points'].reverse();second=assess(d)
    assert first==second
    assert first['diagnostics']['unique_profit_periods']==16
    assert 'INVALID_PROFIT_PERIOD_EXCLUDED' in first['reason_codes']
    d['current']['earnings_report_period']='2030-12-31'
    assert assess(d)['status']=='UNKNOWN'


def test_rolling_points_missing_period_cannot_pass(project):
    rows=points()
    for row in rows: row.pop('earnings_report_period',None)
    publish(project,[raw(points=rows,descriptor=method(pit=True))])
    result=ObservationReadModel(project).series('stock',STOCK,'snap-test','series-0',3,'ROLLING_ASOF')
    assert all(not p['retrospective_observation']['eligible'] and not p['historical_signal_eligible'] for p in result['points'])



def test_same_date_conflict_not_arbitrarily_selected():
    d=diagnostic();d['profit_points'].append(dict(date='2023-12-31',earnings_report_period='2023-12-31',earnings_ttm='999'))
    result=assess(d)
    assert result['status']=='UNKNOWN'
    assert '2023-12-31' not in result['diagnostics']['profit_periods']
    assert 'SAME_DATE_PROFIT_CONFLICT' in result['missing_evidence']


@pytest.mark.parametrize('bad',[{'earnings_report_period':'2030-12-31'},{'earnings_report_period':'invalid'},{'earnings_ttm':None}])
def test_invalid_historical_basis_cannot_supply_valid_weeks(bad):
    rows=points()
    for row in rows: row.update(bad)
    result=fixed_statistics(rows,as_of=ASOF,calendar=calendar(),legal_start='2010-01-01',years=3,method=method(entity_type='stock'))
    assert result['valid_weeks']==0 and not result['reference_valid']
    assert not result['historical_signal_eligible'] and not result['retrospective_observation']['eligible']



def test_failed_source_keeps_history_but_no_current_observation(project):
    from value_investment_agent.application.valuation_observation.industry_board_v1 import IndustryBoard
    from value_investment_agent.infrastructure.valuation_observation.repository_v1 import ObservationRepository
    snapshot=publish(project,[raw(descriptor=method(pit=False))])
    snapshot['entities'][0].update(source_status='SOURCE_UNAVAILABLE',reason='TEST_ONLY_FAILURE')
    model=ObservationReadModel(project)
    adapter=IndustryBoard(model);adapter.source_catalog={}
    item=adapter._entity(snapshot,'stock',STOCK,'TEST_ONLY',years=3)
    assert item['data_status']=='REQUEST_FAILED'
    assert item['current_pe'] is not None and item['points']
    assert not item['retrospective_observation']['eligible']
    assert item['statistics']['retrospective_observation']==item['retrospective_observation']


def test_unknown_unit_is_unknown_not_an_asserted_conflict():
    d=diagnostic(); d['unit_unverified']=True
    result=assess(d)
    assert result['status']=='UNKNOWN'
    assert 'CURRENCY_OR_UNIT_UNVERIFIED' in result['reason_codes']
    assert 'CURRENCY_OR_UNIT_CONFLICT' not in result['reason_codes']
