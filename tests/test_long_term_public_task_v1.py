"""TEST_ONLY operation wiring; real acquisition is separately accepted."""
from datetime import timedelta
from zoneinfo import ZoneInfo
from copy import deepcopy
import pytest
from value_investment_agent.application.research import long_term_public_task_v1 as mod
from value_investment_agent.application.research.long_term_review_v1 import LongTermReview
from test_transparent_task_v1 import put, native


@pytest.fixture
def case(tmp_path):
    end=mod.base._now().astimezone(ZoneInfo('Asia/Shanghai')).date()-timedelta(days=1)
    start=end-timedelta(days=3)
    ref=put(tmp_path, mod.CATALOG, dict(action='no_order',companies={'600887':dict(name='TEST_ONLY',public_scan_from=str(start))}))
    LongTermReview(tmp_path).membership('600887',dict(status='ACTIVE',reason='TEST_ONLY',priority=2,expected_revision=0))
    svc=mod.PublicUpdateTaskService(tmp_path)
    payload=dict(network_authorized=True,scan_from=str(start),scan_to=str(end),catalog_binding=ref,previous_update_binding=None)
    return svc,payload


def create(case,**kwargs):
    svc,payload=case
    return svc.create(symbol='600887',operation=mod.OP,payload=payload,request_key='test-only-update',**kwargs)


def output(case):
    svc,payload=case
    return dict(native('PARTIAL'),operation=mod.OP,result=dict(schema_version='long-term-public-update-v1',
        symbol='600887',scan_from=payload['scan_from'],scan_to=payload['scan_to'],
        coverage_verified=True,classification='NEW_DISCLOSURES_REVIEW_REQUIRED',action='no_order'))


def test_operation_persistence_idempotence_and_previous(case,monkeypatch):
    svc,payload=case
    monkeypatch.setattr(svc,'_execute',lambda *a:output(case))
    first=create(case)
    assert create(case)['task_id']==first['task_id']
    done=svc.run(first['task_id'])
    assert done['status']=='PARTIAL' and done['module_id']=='A'
    assert done['new_llm_calls']==0 and done['completed_steps']==3
    ref=svc._previous('600887')
    assert ref==done['result_binding']
    payload['previous_update_binding']=ref
    next_task=svc.create(symbol='600887',operation=mod.OP,payload=payload,request_key='next')
    assert next_task['task_id']!=first['task_id']
    restored=mod.PublicUpdateTaskService(svc.root)
    spec,state,binding=restored._load(first['task_id'])
    assert restored._view(spec,state,binding,mod.base._now())['result_binding']==ref


@pytest.mark.parametrize('change',[
    {'network_authorized':False},
    {'scan_to':'2999-01-01'},
    {'scan_from':'2000-01-01'},
    {'extra':True},
])
def test_reject_invalid_inputs(case,change):
    svc,payload=case
    payload.update(change)
    with pytest.raises((ValueError,KeyError)):
        create(case)


def test_paused_cannot_start_but_history_readable(case,monkeypatch):
    svc,payload=case
    monkeypatch.setattr(svc,'_execute',lambda *a:output(case))
    task=create(case); svc.run(task['task_id'])
    LongTermReview(svc.root).membership('600887',dict(status='PAUSED',reason='TEST_ONLY',priority=2,expected_revision=1))
    with pytest.raises(ValueError,match='ACTIVE'):
        svc.create(symbol='600887',operation=mod.OP,payload=payload,request_key='paused')
    spec,state,binding=svc._load(task['task_id'])
    assert svc._view(spec,state,binding,mod.base._now())['currently_consumable']


def test_fake_previous_not_accepted(case):
    svc,payload=case
    payload['previous_update_binding']=put(svc.root,'runtime/fake.json',output(case))
    with pytest.raises(ValueError):
        create(case)


def test_other_company_cannot_borrow_catalog(case):
    svc,payload=case
    with pytest.raises((ValueError,KeyError)):
        svc.create(symbol='000568',operation=mod.OP,payload=payload,request_key='wrong')


def test_old_task_reader_unchanged(case,monkeypatch):
    svc,_=case
    old=mod.old.TransparentTaskService(svc.root)
    ref=put(svc.root,'runtime/public-evidence/test/bundle.json',{'synthetic':True})
    monkeypatch.setattr(old,'_execute',lambda *a:native())
    task=old.create(symbol='600887',operation='VERIFY_EVIDENCE',payload={'bundle_binding':ref},request_key='old')
    before=old.run(task['task_id'])
    spec,state,binding=svc._load(task['task_id'])
    after=svc._view(spec,state,binding,mod.base._now())
    assert before['result_binding']==after['result_binding']
    assert after['currently_consumable'] and after['status']=='SUCCESS'

def test_worker_manifest_binds_scan_and_rejects_later_corruption(case,monkeypatch):
    from contextlib import nullcontext
    from value_investment_agent.application.research import long_term_public_update_v1 as update
    svc,payload=case
    task=create(case)
    directory=svc._directory(task['task_id'])
    attempt=directory/'attempts'/'0009'
    attempt.mkdir(parents=True)
    scan=put(svc.root,'runtime/test-only-scan.json',dict(symbol='600887',action='no_order'))
    observation=put(svc.root,'runtime/test-only-observation.json',dict(scan_binding=scan))
    result=dict(output(case)['result'],source_bindings=[],observation_binding=observation)
    monkeypatch.setattr(update,'run_update',lambda **kw:result)
    monkeypatch.setattr(mod.old,'_refresh_public_io',lambda *args:nullcontext())
    mod._worker(str(svc.root),str(directory/'input.json'),str(attempt))
    envelope=mod.json.loads((attempt/'native-result.json').read_bytes())
    assert scan in envelope['artifact_bindings']
    monkeypatch.setattr(svc,'_execute',lambda *a:envelope)
    done=svc.run(task['task_id'])
    assert done['currently_consumable']
    (svc.root/scan['path']).write_text('changed',encoding='utf-8')
    spec,state,binding=svc._load(task['task_id'])
    failed=svc._view(spec,state,binding,mod.base._now())
    assert failed['status']=='FAILED' and not failed['currently_consumable']
