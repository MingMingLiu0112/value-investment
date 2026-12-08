"""TEST_ONLY contracts; actual-source acceptance is recorded separately."""
from copy import deepcopy
from contextlib import nullcontext
from pathlib import Path
from hashlib import sha256
from datetime import datetime, timezone
import json
import pytest
from value_investment_agent.application.research.long_term_e1_handoff_v1 import LongTermE1Handoff
from value_investment_agent.infrastructure.valuation_observation.repository_v1 import digest
from test_long_term_review_v1 import root, native, join


@pytest.fixture(autouse=True)
def test_only_read_lock(monkeypatch):
    from value_investment_agent.application.research import long_term_e1_handoff_v1 as module
    actual = module.task_state_read_lock
    def lock(service, task_id):
        return nullcontext() if isinstance(service, Tasks) else actual(service, task_id)
    monkeypatch.setattr(module, "task_state_read_lock", lock)


class Tasks:
    def __init__(self, root):
        self.root = root
        self.update_ref = {'path':'runtime/update.json','sha256':'b'*64}
        self.update = {'predecessor_binding':native()['receipt_binding'],
                       'successor_binding':{'path':'runtime/new.json','sha256':'c'*64},
                       'changed_input_fields':['assumption_binding']}
        self.created = {}
        self.calls = 0
        self.public = None

    def _lock(self, directory): return nullcontext()
    def _directory(self, task_id): return self.root/'runtime/test-only-tasks'/task_id
    def _previous(self, symbol): return self.public
    def _binding(self, path): return {'path':str(path), 'sha256':'d'*64}
    def _bound(self, ref):
        if ref == self.public:
            return {'result':{'classification':'NEW_DISCLOSURES_REVIEW_REQUIRED',
                              'scan_from':'2026-12-01','scan_to':'2026-12-05'}}
        return {'schema_version':'current-first-research-updates-v1','action':'no_order',
                'cases':{'600887':self.update_ref,'000568':self.update_ref}}
    def _registered_e1_inputs(self, symbol, ref):
        if ref != self.update_ref: raise ValueError('EXACT_UPDATE_REQUIRED')
        return self.update, {'path':'runtime/spec.json','sha256':'e'*64}
    def create(self, **kwargs):
        self.calls += 1
        task_id = 'rt-' + sha256(kwargs['request_key'].encode()).hexdigest()[:32]
        directory=self._directory(task_id); directory.mkdir(parents=True,exist_ok=True)
        (directory/'input.json').write_text('TEST_ONLY')
        self.created.setdefault(task_id,dict(kwargs,task_id=task_id, input_binding={'path':'runtime/task.json','sha256':'f'*64}, status='QUEUED'))
        return self.created[task_id]
    def _load(self, task_id, recover=False):
        task = self.created[task_id]
        return task, task, {}
    def _view(self, spec, state, binding, now): return dict(state, currently_consumable=True)
    def cancel(self, task_id): self.created[task_id]['status']='CANCELLED'


@pytest.fixture
def setup(root):
    (root/'config/current-first-research-updates-v1.json').write_text('{}')
    value = native(); tasks = Tasks(root)
    service = LongTermE1Handoff(root, lambda _:deepcopy(value), tasks)
    join(service)
    return service, value, tasks


def test_review_executes_existing_e1_and_recovers_same_link(setup):
    s,v,t=setup
    check=s.review_update('600887')
    assert check['update_plan']['status']=='E1_READY'
    assert t.calls==0
    a=s.apply_update('600887',check['check_id'])
    assert t.calls==1 and a['task']['operation']=='RECOMPILE_REGISTERED_E1'
    assert a['task']['payload']=={'update_binding':t.update_ref}
    assert s.apply_update('600887',check['check_id'])['task_id']==a['task_id']
    assert t.calls==1
    hist=LongTermE1Handoff(s.project,lambda _:v,t).history('600887')
    assert hist['items'][0]['e1_execution']['task_id']==a['task_id']
    assert hist['items'][0]['formal_eligibility'] is False


def test_same_revision_new_check_reuses_store_identity(setup):
    s,v,t=setup
    a=s.apply_update('600887',s.review_update('600887')['check_id'])
    b=s.apply_update('600887',s.review_update('600887')['check_id'])
    assert a['task_id']==b['task_id']
    assert len(t.created)==1


@pytest.mark.parametrize('field', ['receipt_binding','valuation'])
def test_changed_input_after_review_rejected(setup,field):
    s,v,t=setup; check=s.review_update('600887')
    v[field]={'different':'input'}
    with pytest.raises(ValueError,match='RESEARCH_CHANGED_SINCE_REVIEW'):
        s.apply_update('600887',check['check_id'])
    assert not t.created


def test_registry_change_after_review_rejected(setup):
    s,v,t=setup; check=s.review_update('600887')
    t.update_ref={'path':'runtime/other.json','sha256':'1'*64}
    with pytest.raises(ValueError,match='UPDATE_PLAN_CHANGED'):
        s.apply_update('600887',check['check_id'])
    assert not t.created


def test_wrong_current_version_cannot_run_historical_e1(setup):
    s,v,t=setup
    t.update['predecessor_binding']={'path':'runtime/historical.json','sha256':'2'*64}
    check=s.review_update('600887')
    assert check['update_plan']['status']=='BLOCKED'
    assert 'PREDECESSOR_DIFFERS' in check['update_plan']['reason_codes'][0]
    with pytest.raises(ValueError,match='ACTIONABLE'):
        s.apply_update('600887',check['check_id'])
    assert not t.created


def test_no_change_and_price_change_do_not_revalue(setup):
    s,v,t=setup; (s.project/'config/current-first-research-updates-v1.json').unlink()
    a=s.review_update('600887')
    assert a['update_plan']['status']=='NO_RECALCULATION'
    v['pending_candidate_alignment']['quote']['close']='21'
    b=s.review_update('600887')
    assert b['update_plan']['status']=='F2_ONLY'
    assert not t.created


def test_new_research_without_input_and_new_disclosure_need_preparation(setup):
    s,v,t=setup; (s.project/'config/current-first-research-updates-v1.json').unlink()
    s.review_update('600887')
    v['financial_update_observation']={'status':'NEW_QUARTER'}
    assert s.review_update('600887')['update_plan']['status']=='INPUT_REQUIRED'
    t.public={'path':'runtime/research-task-execution-v1/transparent-v1/rt-test/attempts/0001/result.json','sha256':'3'*64}
    check=s.review_update('600887')
    assert check['update_plan']['status']=='INPUT_REQUIRED'
    assert check['update_plan']['announcement_review_required'] is True
    assert not t.created


def test_new_disclosure_does_not_approve_independent_registered_revision(setup):
    s,v,t=setup
    t.public={'path':'runtime/research-task-execution-v1/transparent-v1/rt-test/attempts/0001/result.json','sha256':'3'*64}
    plan=s.review_update('600887')['update_plan']
    assert plan['status']=='E1_READY'
    assert plan['announcement_review_required'] is True
    assert plan['formal_eligibility'] is False
    assert 'NOT_AUTOMATIC' in plan['scope']


def test_paused_or_superseded_check_rejected(setup):
    s,v,t=setup; a=s.review_update('600887');s.review_update('600887')
    with pytest.raises(ValueError,match='LATEST_ACTIONABLE'):
        s.apply_update('600887',a['check_id'])
    s.membership('600887',{'status':'PAUSED','reason':'TEST_ONLY','priority':1,'expected_revision':1})
    with pytest.raises(ValueError,match='ACTIVE'):
        s.apply_update('600887',a['check_id'])


def test_corruption_and_cross_company_link_rejected(setup):
    s,v,t=setup; a=s.review_update('600887');s.apply_update('600887',a['check_id'])
    state=s._state('600887'); ref=state['e1_executions'][a['check_id']]
    (s.repo.root/ref['path']).write_text('{}')
    with pytest.raises(ValueError,match='HASH_MISMATCH'):s.history('600887')


def test_current_failure_keeps_old_checks_and_blocks(setup):
    s,v,t=setup;a=s.review_update('600887')
    v.update(status='UNASSESSABLE',reason='SOURCE_CHANGED')
    b=s.review_update('600887')
    assert b['classification']=='BLOCKED' and b['update_plan']['status']=='BLOCKED'
    assert s.history('600887')['items'][1]['check_id']==a['check_id']

def test_route_review_to_background_execution_and_refresh(root, monkeypatch):
    from fastapi import FastAPI
    from fastapi.responses import JSONResponse
    from fastapi.testclient import TestClient
    from value_investment_agent.presentation.web_api import long_term_research_routes as routes
    from value_investment_agent.presentation.web_api.local_auth import LocalOperatorSession
    (root/'config/current-first-research-updates-v1.json').write_text('{}')
    tasks=Tasks(root)
    def run(task_id): tasks.created[task_id]['status']='SUCCESS'
    tasks.run=run
    monkeypatch.setattr(routes,'LongTermE1Handoff',lambda project,reader:LongTermE1Handoff(project,reader,tasks))
    api=FastAPI()
    @api.get('/api/v1/first-research-inputs/{symbol}')
    def read(symbol):return JSONResponse(native(symbol))
    session=LocalOperatorSession(bootstrap_secret='TEST_ONLY')
    routes.register_long_term_research_routes(api,project=root,sessions=session,port=8791)
    with TestClient(api,base_url='http://127.0.0.1:8791',client=('127.0.0.1',51000)) as c:
        c.headers['origin']='http://127.0.0.1:8791'
        assert c.post(routes.BASE+'/600887/review-update',json={}).status_code==401
        c.headers['x-local-session']=session.unlock('TEST_ONLY')
        assert c.post(routes.BASE+'/600887/membership',json=dict(status='ACTIVE',reason='TEST_ONLY',priority=1,expected_revision=0)).status_code==200
        check=c.post(routes.BASE+'/600887/review-update',json={}).json()
        assert check['update_plan']['status']=='E1_READY'
        assert c.post(routes.BASE+'/600887/apply-update',json={'check_id':'../x'}).status_code==409
        a=c.post(routes.BASE+'/600887/apply-update',json={'check_id':check['check_id']})
        assert a.status_code==202
        history=c.get(routes.BASE+'/600887/history').json()
        assert history['items'][0]['e1_execution']['task_id']==a.json()['task_id']
        assert history['items'][0]['e1_execution']['status']=='SUCCESS'
        assert c.post(routes.BASE+'/600887/apply-update',json={'check_id':check['check_id']}).json()['reused'] is True
        assert tasks.calls==1
        c.headers['origin']='https://external.invalid'
        assert c.post(routes.BASE+'/600887/review-update',json={}).status_code==403

def test_completed_revision_needs_no_second_recompute(setup):
    s,v,t=setup
    a=s.apply_update('600887',s.review_update('600887')['check_id'])
    t.created[a['task_id']]['status']='SUCCESS'
    b=s.review_update('600887')
    assert b['update_plan']['status']=='NO_RECALCULATION'
    assert b['e1_execution']['task_id']==a['task_id']
    assert t.calls==1
    v['pending_candidate_alignment']['quote']['close']='23'
    c=s.review_update('600887')
    assert c['update_plan']['status']=='F2_ONLY'
    assert s.history('600887')['items'][0]['e1_execution']['task_id']==a['task_id']

@pytest.mark.parametrize('change', ['input', 'new_check', 'implementation'])
def test_linked_queued_task_cannot_bypass_fresh_review(setup, monkeypatch, change):
    s,v,t=setup
    check=s.review_update('600887')
    a=s.apply_update('600887',check['check_id'])
    if change == 'input':
        v['valuation']={'changed':'TEST_ONLY'}
        reason='RESEARCH_CHANGED'
    elif change == 'new_check':
        s.review_update('600887')
        reason='LATEST_ACTIONABLE'
    else:
        import value_investment_agent.application.research.long_term_e1_handoff_v1 as module
        old=module.digest
        monkeypatch.setattr(module, 'digest', lambda value:'0'*64 if isinstance(value,str) and 'class LongTermE1Handoff' in value else old(value))
        reason='IMPLEMENTATION_CHANGED'
    with pytest.raises(ValueError,match=reason):
        s.apply_update('600887',check['check_id'])
    assert t.calls==1 and t.created[a['task_id']]['status']=='QUEUED'
