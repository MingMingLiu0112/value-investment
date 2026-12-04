import json
from copy import deepcopy
import pytest
from value_investment_agent.application.research.long_term_review_v1 import LongTermReview, project_native, classify

@pytest.fixture
def root(tmp_path):
    (tmp_path/'config').mkdir()
    (tmp_path/'config/long-term-research-v1.json').write_text(json.dumps({'action':'no_order','companies':{'600887':{'name':'伊利'},'000568':{'name':'泸州'}}}),encoding='utf-8')
    return tmp_path

def native(symbol='600887'):
    return {'symbol':symbol,'action':'no_order','formal_eligibility':False,'status':'SOURCE_BOUND_FIRST_INPUT_COMPILED',
            'receipt_binding':{'path':'runtime/a.json','sha256':'a'*64},'valuation':{'base':'10'},
            'research_case':{'symbol':symbol,'thesis':'conditional'},
            'successor_update':{'status':'SOURCE_BOUND_CONDITIONAL_SUCCESSOR','change_rationale':'new report',
                                'predecessor_valuation':{'base':'9'},'successor_valuation':{'base':'10'}},
            'pending_candidate_alignment':{'status':'BLOCKED','quote':{'close':'20'},'reason_codes':['SHARES_UNKNOWN']}}

def join(s,symbol='600887'):
    return s.membership(symbol,{'status':'ACTIVE','reason':'长期理解经营','priority':1,'expected_revision':0})

def test_membership_retains_history_and_ignores_screening(root):
    s=LongTermReview(root,lambda symbol:native(symbol))
    assert s.members()['members'][0]['status']=='NOT_JOINED'
    join(s)
    first=s.check('600887')
    s.membership('600887',{'status':'ARCHIVED','reason':'暂停投入','priority':2,'expected_revision':1})
    assert LongTermReview(root).history('600887')['items'][0]['check_id']==first['check_id']
    with pytest.raises(ValueError,match='ACTIVE_RESEARCH_MEMBER_REQUIRED'):s.check('600887')
    s.membership('600887',{'status':'ACTIVE','reason':'恢复','priority':1,'expected_revision':2})
    assert s.check('600887')['classification']=='NO_CHANGE'
    assert s._state('000568')['status']=='NOT_JOINED'

def test_change_routing_preserves_f2_rejection_and_e1_difference(root):
    value=native();s=LongTermReview(root,lambda _:deepcopy(value));join(s)
    a=s.check('600887');assert a['classification']=='INITIAL_REVIEW'
    b=s.check('600887');assert b['classification']=='NO_CHANGE'
    value['pending_candidate_alignment']['quote']['close']='19'
    c=s.check('600887');assert c['classification']=='PRICE_REVIEW'
    value['receipt_binding']['sha256']='b'*64
    d=s.check('600887');assert d['classification']=='RESEARCH_INPUT_CHANGED'
    assert d['e1']['predecessor_valuation']=={'base':'9'}
    assert d['price_review']['reason_codes']==['SHARES_UNKNOWN']
    assert all(x['model_cost_cny']==0 and x['formal_eligibility'] is False for x in s.history('600887')['items'])
    assert d['previous_check_id']==c['check_id']
    value.update(status='UNASSESSABLE',reason='SOURCE_HASH_CHANGED')
    assert s.check('600887')['classification']=='BLOCKED'

def test_read_is_zero_write_and_corrupt_history_is_rejected(root):
    s=LongTermReview(root,lambda _:native());join(s);s.check('600887')
    before={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in s.repo.root.rglob('*.json')}
    s.members();s.history('600887')
    assert before=={p:(p.read_bytes(),p.stat().st_mtime_ns) for p in s.repo.root.rglob('*.json')}
    ref=s._state('600887')['checks'][0]
    (s.repo.root/ref['path']).write_text('{}',encoding='utf-8')
    with pytest.raises(ValueError,match='HASH_MISMATCH'):s.history('600887')

def test_revision_scope_and_identity(root):
    s=LongTermReview(root,lambda _:native('000568'));join(s)
    with pytest.raises(ValueError,match='REVISION_CONFLICT'):
        s.membership('600887',{'status':'PAUSED','reason':'pause','priority':1,'expected_revision':0})
    failed=s.check('600887')
    assert failed['classification']=='BLOCKED'
    assert 'ISSUER_MISMATCH' in failed['research']['reason']
    assert s.history('600887')['items'][0]['check_id']==failed['check_id']
    with pytest.raises(ValueError,match='OUTSIDE_DECLARED_SCOPE'):s.history('600519')

def test_volatile_time_not_change_and_historical_e1_not_promoted():
    value=native();value['historical_successor_update']=value.pop('successor_update')
    a=project_native(value)
    value['pending_candidate_alignment']['evaluated_at']='later'
    b=project_native(value)
    assert classify(a,b)=='NO_CHANGE'
    assert b['e1']['status']=='NOT_STARTED'
    assert b['historical_e1']['status']=='SOURCE_BOUND_CONDITIONAL_SUCCESSOR'

def test_condition_price_change_is_not_no_change():
    a=project_native(native())
    changed=native();changed['condition_price_status']='BLOCKED'
    changed['condition_price_blockers']=['PRICE_POLICY_SOURCE_CHANGED']
    assert classify(a,project_native(changed))=='PRICE_REVIEW'

def test_reader_exception_persists_failed_check(root):
    def fail(symbol):raise ValueError('SOURCE_DAMAGED')
    s=LongTermReview(root,fail);join(s)
    result=s.check('600887')
    assert result['classification']=='BLOCKED'
    assert 'SOURCE_DAMAGED' in s.history('600887')['items'][0]['research']['reason']

@pytest.mark.parametrize('bad',[None,[],{'symbol':'600887','action':'no_order','formal_eligibility':False},
    dict(native(),successor_update={'reason':'missing status'})])
def test_invalid_projection_is_a_persisted_failure(root,bad):
    s=LongTermReview(root,lambda _:bad);join(s)
    assert s.check('600887')['classification']=='BLOCKED'
    assert len(s.history('600887')['items'])==1

def test_runtime_failure_is_recorded(root):
    def fail(_):raise RuntimeError('NATIVE_RUNTIME_FAILED')
    s=LongTermReview(root,fail);join(s)
    assert s.check('600887')['classification']=='BLOCKED'

def test_new_financial_observation_routes_to_research():
    a=project_native(native());value=native()
    value['financial_update_observation']={'status':'NEW_QUARTER','profit_change':'-0.47'}
    assert classify(a,project_native(value))=='RESEARCH_INPUT_CHANGED'
