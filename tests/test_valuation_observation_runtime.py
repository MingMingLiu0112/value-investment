"""TEST_ONLY runtime invariants; synthetic artifacts are not public source acceptance."""
import json
from pathlib import Path
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from value_investment_agent.application.valuation_observation.task_v1 import ObservationTasks
from value_investment_agent.infrastructure.valuation_observation.repository_v1 import ObservationRepository
from value_investment_agent.presentation.web_api.valuation_observation_routes import register_valuation_observation_routes

def request(key='test-only-key'):
    return dict(operation='PROBE', request_key=key, payload=dict(top_n=30))

def test_idempotency_and_changed_request_rejected(tmp_path):
    service=ObservationTasks(tmp_path)
    task=service.create(request())
    assert service.create(request())['task_id']==task['task_id']
    changed=request(); changed['operation']='REFRESH_ALL'
    with pytest.raises(RuntimeError,match='IDEMPOTENCY'):
        service.create(changed)
    assert service.read(task['task_id'])['attempt']==0

def test_runner_cancel_and_recovery_preserve_history(tmp_path):
    def work(service, task):
        service.checkpoint(task['task_id'], current_step='TEST_ONLY_DONE')
        return dict(status='PARTIAL')
    service=ObservationTasks(tmp_path, work)
    task=service.create(request())
    assert service.run(task['task_id'])['status']=='PARTIAL'
    history=list((service.repo.root/'tasks'/task['task_id']/'events').glob('*.json'))
    service.control(task['task_id'],'resume')
    service.recover_interrupted()
    assert service.read(task['task_id'])['error_code']=='INTERRUPTED_REQUIRES_RESUME'
    assert all(p.exists() for p in history)
    service.control(task['task_id'],'retry')
    service.control(task['task_id'],'cancel')
    assert service.run(task['task_id'])['status']=='CANCELLED'

def test_running_lock_does_not_falsely_recover(tmp_path):
    service=ObservationTasks(tmp_path)
    task=service.create(request())
    service.checkpoint(task['task_id'],status='RUNNING')
    with service.repo.lock('runner'):
        service.recover_interrupted()
    assert service.read(task['task_id'])['status']=='RUNNING'

def test_old_completion_cannot_replace_new_rank(tmp_path):
    repo=ObservationRepository(tmp_path)
    old=dict(snapshot_id='old',rank_snapshot_id='rank-old',value=1)
    new=dict(snapshot_id='new',rank_snapshot_id='rank-new',value=2)
    repo.publish(old,task_sequence='1')
    repo.publish(new,task_sequence='2')
    late=dict(snapshot_id='late',rank_snapshot_id='rank-old',value=3)
    assert repo.publish(late,task_sequence='1',base_rank='rank-old') is False
    assert repo.snapshot()['snapshot_id']=='new'
    assert repo.snapshot('late')['value']==3
    (repo.root/'runs/new/manifest.json').write_text('{}')
    with pytest.raises(ValueError,match='HASH'):
        repo.snapshot()

def test_get_is_read_only_and_missing_is_not_fake_success(tmp_path,monkeypatch):
    def no_network(*args,**kwargs):
        raise AssertionError('GET must not access network')
    import requests
    monkeypatch.setattr(requests,'get',no_network)
    cfg=tmp_path/'config'; cfg.mkdir()
    (cfg/'valuation-observation-v1.json').write_text(json.dumps(dict(index_ids=[],window_years_supported=[8],taxonomy={},universe_scope='TEST_ONLY')))
    app=FastAPI()
    register_valuation_observation_routes(app,project=tmp_path,sessions=None,port=8001)
    client=TestClient(app)
    before={str(p):p.stat().st_mtime_ns for p in tmp_path.rglob('*') if p.is_file()}
    assert client.get('/api/v1/valuation-observation/overview').json()['data']['readiness']=='EMPTY'
    assert client.get('/api/v1/valuation-observation/catalog').status_code==200
    response=client.get('/api/v1/valuation-observation/entities/stock/SSE:600000?snapshot_id=absent')
    assert response.status_code==404 and response.json()['action']=='no_order'
    assert {str(p):p.stat().st_mtime_ns for p in tmp_path.rglob('*') if p.is_file()}==before

def test_paths_cannot_escape(tmp_path):
    repo=ObservationRepository(tmp_path)
    with pytest.raises(ValueError):
        repo.snapshot('../../secret')

def test_duplicate_runner_cannot_overwrite_running_state(tmp_path):
    service=ObservationTasks(tmp_path)
    task=service.create(request())
    service.checkpoint(task['task_id'],status='RUNNING',worker_active=True)
    with service.repo.lock('runner'):
        assert service.run(task['task_id'])['status']=='RUNNING'

def test_cancel_requires_worker_acknowledgement(tmp_path):
    service=ObservationTasks(tmp_path)
    task=service.create(request())
    service.checkpoint(task['task_id'],status='RUNNING',worker_active=True)
    service.control(task['task_id'],'cancel')
    with pytest.raises(RuntimeError,match='ACKNOWLEDGEMENT'):
        service.control(task['task_id'],'resume')
    assert service.cancelled(task['task_id'])


@pytest.mark.parametrize('status',['PARTIAL','FAILED','CANCELLED','SUCCESS'])
def test_crash_after_terminal_state_releases_worker_on_restart(tmp_path,status):
    service=ObservationTasks(tmp_path)
    task=service.create(request())
    service.checkpoint(task['task_id'],status=status,worker_active=True)
    service.recover_interrupted()
    result=service.read(task['task_id'])
    assert result['status']==status and result['worker_active'] is False
    assert ('resume' in result['allowed_actions']) == (status!='SUCCESS')

def test_unpublished_attempt_preserves_current(tmp_path):
    repo=ObservationRepository(tmp_path)
    repo.publish(dict(snapshot_id='good',rank_snapshot_id='r1'),task_sequence='1')
    repo.publish(dict(snapshot_id='failed',rank_snapshot_id='r2'),task_sequence='2',promote=False)
    assert repo.snapshot()['snapshot_id']=='good'

def test_overview_redacts_task_request(tmp_path):
    from value_investment_agent.application.valuation_observation.read_model_v1 import ObservationReadModel
    service=ObservationTasks(tmp_path)
    task=service.create(request())
    exposed=ObservationReadModel(tmp_path).overview()['latest_task']
    assert exposed['task_id']==task['task_id']
    assert 'request' not in exposed and 'input_sha256' not in exposed and 'request_key' not in str(exposed)

def test_post_auth_and_real_background_dispatch(tmp_path,monkeypatch):
    from value_investment_agent.presentation.web_api.local_auth import LocalOperatorSession
    session=LocalOperatorSession(bootstrap_secret='TEST_ONLY_bootstrap')
    token=session.unlock('TEST_ONLY_bootstrap')
    app=FastAPI()
    register_valuation_observation_routes(app,project=tmp_path,sessions=session,port=8001)
    calls=[]
    def run(self,task_id):
        calls.append(task_id)
        return self.checkpoint(task_id,status='SUCCESS')
    monkeypatch.setattr(ObservationTasks,'run',run)
    client=TestClient(app,base_url='http://127.0.0.1:8001',client=('127.0.0.1',30000))
    url='/api/v1/valuation-observation/tasks'
    assert client.post(url,json=request()).status_code==401
    client.headers['X-Local-Session']=token
    r=client.post(url,json=request());assert r.status_code==202
    identity=r.json()['data']['task_id']
    assert client.get(url+'/'+identity).json()['data']['status']=='SUCCESS'
    assert client.post(url,json=request()).json()['data']['task_id']==identity
    assert calls==[identity]


def test_empty_startup_recovery_has_no_filesystem_side_effect(tmp_path):
    service = ObservationTasks(tmp_path)
    service.recover_interrupted()
    assert not service.repo.root.exists()
