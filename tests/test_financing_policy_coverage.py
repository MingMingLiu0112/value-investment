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


def bound_case():
    s, m = case()
    s['later_issues']['a']['terms']['code'] = 'a'
    s['later_issues']['a']['sources'] = [{'path':'TEST_ONLY/issue.pdf','sha256':'a'*64}]
    context = dict(candidate_binding={'path':'TEST_ONLY/candidate.json','sha256':'b'*64},
        input_descriptor_sha256='c'*64,
        financial_source_binding={'path':'TEST_ONLY/report.pdf','sha256':'d'*64})
    return s, m, context


def test_bound_disclosures_explain_existing_policy_without_double_counting():
    s,m,c = bound_case()
    old = deepcopy((s,m,c))
    result = compare_financing_policy_coverage(schedule=s,modeled=m,candidate_context=c)
    proof = result['disclosure_matching']
    assert proof['candidate_binding'] == c['candidate_binding']
    assert proof['financial_source_binding'] == c['financial_source_binding']
    assert proof['issues'][0]['disclosed_gross_amount_cny'] == '19.6'
    assert result['scenarios'][0]['additional_funding_assumption_cny'] == '10.4'
    assert not proof['policy_modified'] and not proof['actual_cash_verified']
    assert not proof['cash_flow_recomputed'] and not proof['formal_eligibility']
    assert (s,m,c) == old
    c['candidate_binding']['sha256'] = 'f'*64
    assert proof['candidate_binding']['sha256'] == 'b'*64


@pytest.mark.parametrize('damage',['source_missing','source_hash','code','candidate','descriptor'])
def test_bound_disclosure_rejects_missing_identity(damage):
    s,m,c = bound_case()
    if damage == 'source_missing': s['later_issues']['a']['sources'] = []
    if damage == 'source_hash': s['later_issues']['a']['sources'][0]['sha256'] = 'broken'
    if damage == 'code': s['later_issues']['a']['terms']['code'] = 'other'
    if damage == 'candidate': c['candidate_binding']['sha256'] = 'broken'
    if damage == 'descriptor': c['input_descriptor_sha256'] = 'broken'
    with pytest.raises(ValueError):
        compare_financing_policy_coverage(schedule=s,modeled=m,candidate_context=c)


def test_disclosure_above_forecast_is_not_certified_as_adopted_cash():
    s,m,c = bound_case()
    m['base']['new_borrowing'] = '110'
    result = compare_financing_policy_coverage(schedule=s,modeled=m,candidate_context=c)
    base = next(row for row in result['scenarios'] if row['scenario']=='base')
    assert base['remaining_borrowing_assumption_cny'] == '10'
    assert base['issuance_at_disclosed_price_cny'] == '19.6'
    assert result['disclosure_matching']['treatment'] == 'COMPARE_WITH_EXISTING_FORECAST_NO_AUTOMATIC_ADDITION'
    assert not result['disclosure_matching']['cash_flow_recomputed']
    assert not result['actual_cash_verified']
