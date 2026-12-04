"""TEST_ONLY financing revision contract."""
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
import pytest
from value_investment_agent.application.research import remaining_year_financing_revision as m

@pytest.fixture
def args(monkeypatch):
    names=('bear','base','bull')
    template=dict(schema_version='parent-remaining-year-successor-spec-v1', action='no_order', run_id='old', computed_at='2026-11-18T00:00:00+00:00', research_as_of='2026-11-18', period_end='2026-09-30', quarterly_source={}, predecessor_binding={'path':'receipt'}, change_rationale='existing', scenarios={n:dict(years=[dict(year=2026,policy=dict(new_borrowing='60',debt_repayment='60')),dict(year=2027,policy=dict(new_borrowing='60',debt_repayment='60'))],terminal={'unchanged':True},field_provenance={}) for n in names})
    values={'template':template,'receipt':dict(spec_binding={'path':'original'},result_binding={'path':'result'}),'original':dict(symbol='TEST_ONLY',issuer_name='TEST_ONLY'),'result':dict(compiled=dict(scenarios=deepcopy(template['scenarios'])))}
    monkeypatch.setattr(m,'_read',lambda root,b:deepcopy(values[b['path']]))
    fact=dict(currency='CNY',scope='ISSUER_PARENT_STANDALONE',physical_page=14)
    monkeypatch.setattr(m,'replay_quarterly_parent_cash',lambda **kw:dict(financing={'borrowings_received_cny':dict(fact,current='182'),'debt_repayments_paid_cny':dict(fact,current='202')}))
    return dict(root=Path('.'),template_binding={'path':'template'},q4_assumptions={n:dict(new_borrowing='40',debt_repayment='30',rationale='conditional',counter_evidence='not a facility',reopen_condition='new statement') for n in names},run_id='new',now=datetime(2026,12,3,tzinfo=timezone.utc))

def test_gross_actual_plus_forecast_preserves_other_years(args):
    r=m.prepare_remaining_year_financing_revision(**args)
    for row in r['spec']['scenarios'].values():
        assert row['years'][0]['policy']==dict(new_borrowing='222',debt_repayment='232')
        assert row['years'][1]['policy']==dict(new_borrowing='60',debt_repayment='60')
        assert row['terminal']=={'unchanged':True}
        assert len(row['field_provenance'])==2
    assert r['spec']['research_as_of']=='2026-11-18'
    assert r['audit']['actual_refinancing_verified'] is False

@pytest.mark.parametrize('bad',[None,True,'NaN','Infinity','-1','bad'])
def test_invalid_forecast_rejected(args,bad):
    args['q4_assumptions']['bear']['new_borrowing']=bad
    with pytest.raises(ValueError): m.prepare_remaining_year_financing_revision(**args)

def test_missing_scenario(args):
    del args['q4_assumptions']['bear']
    with pytest.raises(ValueError): m.prepare_remaining_year_financing_revision(**args)

def test_missing_rationale(args):
    args['q4_assumptions']['base']['rationale']=''
    with pytest.raises(ValueError): m.prepare_remaining_year_financing_revision(**args)

@pytest.mark.parametrize("old_terminal", ["60", "90"])
def test_explicit_terminal_one_turn_uses_shared_annual_debt_accounting(args, monkeypatch, old_terminal):
    from value_investment_agent.domain.valuation.direct_parent_owner_cash_v1 import FLOW_KEYS
    old_read=m._read
    def read(root,binding):
        value=old_read(root,binding)
        scenarios=value.get('scenarios') if binding['path']=='template' else value.get('compiled',{}).get('scenarios')
        if scenarios:
            for row in scenarios.values():
                row.update(opening=dict(book='100',cash='100',capacity='100',debt='100'),ordinary_shares='10',cost_of_equity='0.1')
                for year in row['years']:
                    policy={k:'0' for k in FLOW_KEYS}
                    policy.update(parent_profit='10',operating_cash='10',payout_ratio='0.5',new_borrowing='60',debt_repayment='60')
                    year['policy']=policy
                row['terminal']={'policy':dict(row['years'][-1]['policy'])}
                row['terminal']['policy'].update(new_borrowing=old_terminal,debt_repayment=old_terminal)
        return value
    monkeypatch.setattr(m,'_read',read)
    result=m.prepare_remaining_year_financing_revision(**args,terminal_one_turn=True)
    for row in result['spec']['scenarios'].values():
        assert row['terminal']['policy']['debt_repayment']=='90'
        assert row['terminal']['policy']['new_borrowing']=='90'
        assert row['terminal']['policy']['interest_outside_cfo']=='0'
        assert ('terminal.policy.new_borrowing' in row['field_provenance']) == (old_terminal != '90')
