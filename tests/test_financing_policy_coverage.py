from copy import deepcopy
import pytest
from value_investment_agent.application.research.financing_policy_coverage import compare_financing_policy_coverage


def case():
    schedule = {'period_end':'2026-09-30', 'reported_ytd_cny':{'borrowings_received_cny':'100', 'debt_repayments_paid_cny':'80'},
        'later_issues':{'a':{'terms':{'interest_start':'2026-10-01','maturity':'2026-12-30','face_value_cny':'20','issue_price_per_100_face_cny':'98'}}}}
    modeled = {name:{'new_borrowing':'130','debt_repayment':'95'} for name in ('bear','base','bull')}
    return schedule, modeled


def test_exact_assumption_gap_not_cash_or_approval():
    s,m=case(); result=compare_financing_policy_coverage(schedule=s,modeled=m)
    row=result['scenarios'][0]
    assert row['additional_funding_assumption_cny']=='10.4'
    assert row['contractual_principal_shortfall_cny']=='5'
    assert not result['actual_cash_verified'] and not result['formal_eligibility']
    assert result['status']=='ASSUMPTIONS_REQUIRE_EVIDENCE'


def test_later_year_issuance_does_not_cover_current_year():
    s,m=case(); later=deepcopy(s['later_issues']['a']); later['terms'].update(interest_start='2027-01-01',maturity='2027-12-30')
    s['later_issues']['b']=later
    assert compare_financing_policy_coverage(schedule=s,modeled=m)['scenarios'][0]['issuance_at_disclosed_price_cny']=='19.6'


def test_below_observed_flow_remains_conflict():
    s,m=case();m['bear']['new_borrowing']='90'
    assert compare_financing_policy_coverage(schedule=s,modeled=m)['scenarios'][0]['reported_flow_conflict']


@pytest.mark.parametrize('bad',['NaN','Infinity','-1',None,True])
def test_invalid_input_rejected(bad):
    s,m=case();m['base']['new_borrowing']=bad
    with pytest.raises(ValueError):compare_financing_policy_coverage(schedule=s,modeled=m)


def test_old_projection_is_unknown_not_zero():
    s,_=case();assert compare_financing_policy_coverage(schedule=s,modeled=None)['status']=='UNAVAILABLE'
