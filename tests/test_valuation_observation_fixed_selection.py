"""TEST_ONLY fixed-list orchestration; no public requests."""
import hashlib
import json
from pathlib import Path

from value_investment_agent.application.valuation_observation.task_v1 import ObservationTasks
from value_investment_agent.application.valuation_observation import build_v1


def setup_project(root):
    cfg=json.loads((Path(__file__).parents[1]/'config/valuation-observation-v1.json').read_text(encoding='utf-8'))
    industries=[]
    n=0
    for i in range(31):
        reps=[]
        for _ in range(2 if i<4 else 1):
            n+=1
            reps.append(dict(stock_id=f'SSE:{600000+n}',name=f'TEST_ONLY_{n}'))
        industries.append(dict(industry_id=f'SW2021:L1:{110000+i}',industry_name=f'TEST_ONLY_INDUSTRY_{i}',taxonomy='SW2021',level='L1',representatives=reps))
    selection=dict(selection_id='sw2021-l1-curated-20261130-v2',industries=industries,deferred_representatives=[dict(stock_id='SSE:699999')])
    (root/'config').mkdir()
    (root/'config/valuation-observation-v1.json').write_text(json.dumps(cfg),encoding='utf-8')
    (root/'config/industry-representatives-v2.json').write_text(json.dumps(selection),encoding='utf-8')
    return selection


class Provider:
    calls=[]
    failed=set()
    requests_used=0
    def __init__(self,*a,**kw): pass
    def calendar(self): return {'dates':['2026-11-27']}
    def ranking_inputs(self,*a): raise AssertionError('fixed refresh must not fetch ranking')
    def stock_series(self,key): return self.series('stock',key)
    def index_series(self,key): return self.series('index',key)
    def industry_series(self,key,*,as_of,member_series=None):
        assert all(k.startswith('SSE:') for k in member_series)
        result=self.series('industry',key)
        result['descriptor'].update(coverage_basis='COMPLETE',membership_basis='FIXED_AS_OF_RETROSPECTIVE',taxonomy='SW2021',pit=False)
        return result
    def series(self,kind,key):
        self.calls.append((kind,key))
        if key in self.failed: raise ValueError('TEST_ONLY_SOURCE_FAILURE')
        return dict(name=key,financial_context={'source':'TEST_ONLY','profit_ttm':'80'},listing_date='2000-01-01',points=[dict(date=d,pe='10',market_cap=None,earnings_ttm=None) for d in ['2026-11-26','2026-11-27']],descriptor=dict(pe_field='PE_TTM',source_refs=[]))
    def dividend_events(self,key): return {'events':[]}


def test_fixed_35_freeze_and_complete_missing(tmp_path,monkeypatch):
    selection=setup_project(tmp_path)
    monkeypatch.setattr(build_v1,'PublicProviders',Provider)
    Provider.calls=[]; Provider.failed={'SSE:600001','SSE:600002','SW2021:L1:110000'}
    tasks=ObservationTasks(tmp_path)
    request=dict(operation='REFRESH_ALL',request_key='test-only-fixed-01',payload={'as_of_trade_date':'2026-11-27'})
    task=tasks.create(request)
    assert task['total_steps']==73
    frozen=task['representative_selection']
    assert frozen['sha256']==hashlib.sha256((tmp_path/'config/industry-representatives-v2.json').read_bytes()).hexdigest()
    assert tasks.create(request)['task_id']==task['task_id']
    # File changes after creation cannot mutate the scheduled identities.
    changed=json.loads(json.dumps(selection));changed['industries'][0]['representatives'][0]['stock_id']='SSE:699998'
    (tmp_path/'config/industry-representatives-v2.json').write_text(json.dumps(changed),encoding='utf-8')
    finished=tasks.run(task['task_id'])
    assert finished['status']=='PARTIAL',finished.get('error_detail')
    assert len(Provider.calls)==73
    assert ('stock','SSE:600001') in Provider.calls
    assert all(key not in {'SSE:699998','SSE:699999'} for _,key in Provider.calls)
    base=tasks.repo.snapshot(finished['latest_published_snapshot_id'])
    assert base['industry_stage']['status']=='NOT_PASSED'
    failed_industry=next(e for e in base['industries'] if e['entity_id']=='SW2021:L1:110000')
    assert failed_industry['source_failure']['reason']=='TEST_ONLY_SOURCE_FAILURE'
    assert failed_industry['details']['exception_type']=='ValueError'
    assert base['representative_selection']==frozen
    successful=next(e for e in base['entities'] if e['point_count']>1)
    assert successful['financial_context']=={'source':'TEST_ONLY','profit_ttm':'80'}
    assert successful['listing_date']=='2000-01-01'
    assert base['coverage']['representative_stock_curves_target']==35
    # New COMPLETE_MISSING reads the explicitly updated list, retains its successful overlap.
    original_bytes=(tasks.repo.root/'runs'/base['snapshot_id']/'manifest.json').read_bytes()
    Provider.calls=[];Provider.failed=set()
    complete=tasks.create(dict(operation='COMPLETE_MISSING',request_key='test-only-complete',payload={'base_snapshot_id':base['snapshot_id']}))
    ended=tasks.run(complete['task_id'])
    assert ended['status']=='SUCCESS',ended.get('error_detail')
    assert Provider.calls==[('stock','SSE:699998'),('stock','SSE:600002'),('industry','SW2021:L1:110000')]
    result=tasks.repo.snapshot(ended['latest_published_snapshot_id'])
    assert len(result['entities'])==73
    assert result['readiness']=='COMPLETE'
    assert result['coverage']['industry_curves_target']==31
    assert result['coverage']['industry_curves_ready']==31
    assert result['industries'][0]['available_series'][0]['membership_basis']=='FIXED_AS_OF_RETROSPECTIVE'
    assert result['rank_snapshot_id']==base['rank_snapshot_id']
    assert result['as_of_trade_date']==base['as_of_trade_date']
    assert original_bytes==(tasks.repo.root/'runs'/base['snapshot_id']/'manifest.json').read_bytes()


def test_selection_validation_and_retry_freeze(tmp_path):
    import pytest
    selection=setup_project(tmp_path)
    tasks=ObservationTasks(tmp_path)
    task=tasks.create(dict(operation='REFRESH_ALL',request_key='test-only-freeze-02',payload={}))
    tasks.checkpoint(task['task_id'],status='FAILED')
    (tmp_path/'config/industry-representatives-v2.json').write_text('{}',encoding='utf-8')
    resumed=tasks.control(task['task_id'],'retry')
    assert resumed['representative_selection']==task['representative_selection']
    assert tasks.create(task['request'])['task_id']==task['task_id']
    selection['industries'][0]['representatives'][0]['stock_id']='600001'
    (tmp_path/'config/industry-representatives-v2.json').write_text(json.dumps(selection),encoding='utf-8')
    with pytest.raises(ValueError,match='INVALID_FIXED'):
        tasks.create(dict(operation='REFRESH_ALL',request_key='test-only-invalid',payload={}))

def test_equivalent_active_refresh_deduplicates_different_request_keys(tmp_path):
    setup_project(tmp_path)
    tasks=ObservationTasks(tmp_path)
    def request(key): return dict(operation='REFRESH_ALL',request_key=key,payload={})
    first=tasks.create(request('test-only-refresh-a'))
    second=tasks.create(request('test-only-refresh-b'))
    assert second['task_id']==first['task_id']
    tasks.checkpoint(first['task_id'],status='RUNNING',worker_active=True)
    assert tasks.create(request('test-only-refresh-c'))['task_id']==first['task_id']
    tasks.checkpoint(first['task_id'],status='PARTIAL',worker_active=False)
    assert tasks.create(request('test-only-refresh-d'))['task_id']!=first['task_id']


def test_industry_partial_and_loss_terminal_are_distinct():
    from value_investment_agent.application.valuation_observation.build_v1 import batch_outcome, object_complete
    complete=dict(entity_type='industry',point_count=2,status='AVAILABLE',available_series=[{'coverage_basis':'COMPLETE','pit':False}],latest_pe=None,earnings_ttm='-1')
    assert object_complete(complete)  # Loss is valid acquired data, not an HTTP failure.
    assert batch_outcome([complete],1)['status']=='SUCCESS'
    partial=dict(complete,available_series=[{'coverage_basis':'PARTIAL'}])
    assert not object_complete(dict(complete,point_count=0))
    assert not object_complete(partial)
    assert batch_outcome([partial],1)['status']=='PARTIAL'
    failure=dict(entity_type='industry',point_count=0,status='UNAVAILABLE')
    assert batch_outcome([failure],1)['status']=='FAILED'
    assert batch_outcome([complete],73)['status']=='PARTIAL'
    retained=dict(complete,refresh_status='SOURCE_FAILED_RETAINED_PREVIOUS')
    assert batch_outcome([retained],1)['status']=='PARTIAL'


def test_industry_cancel_resume_reuses_completed_stock_index(tmp_path,monkeypatch):
    setup_project(tmp_path)
    tasks=ObservationTasks(tmp_path)
    cancelled_once=[]
    class CancellableProvider(Provider):
        def industry_series(self,key,*,as_of,member_series=None):
            if not cancelled_once:
                cancelled_once.append(key)
                tasks.control(active['task_id'],'cancel')
                raise InterruptedError('TEST_ONLY_CANCEL_INDUSTRY')
            return super().industry_series(key,as_of=as_of,member_series=member_series)
    monkeypatch.setattr(build_v1,'PublicProviders',CancellableProvider)
    Provider.calls=[];Provider.failed=set()
    active=tasks.create(dict(operation='REFRESH_ALL',request_key='test-industry-cancel',payload={'as_of_trade_date':'2026-11-27'}))
    cancelled=tasks.run(active['task_id'])
    assert cancelled['status']=='CANCELLED'
    before=tasks.repo.snapshot(cancelled['latest_published_snapshot_id'])
    assert len(before['entities'])==42
    assert cancelled['total_steps']==73
    Provider.calls=[]
    tasks.control(active['task_id'],'resume')
    finished=tasks.run(active['task_id'])
    assert finished['status']=='SUCCESS',finished.get('error_detail')
    assert len(Provider.calls)==31
    assert all(kind=='industry' for kind,key in Provider.calls)
    assert tasks.repo.snapshot(before['snapshot_id'])==before


def test_current_120_threshold_preserves_old_task_and_plan(tmp_path):
    """TEST_ONLY: config upgrade does not rewrite historical task evidence."""
    from value_investment_agent.infrastructure.valuation_observation.repository_v1 import digest
    setup_project(tmp_path)
    path=tmp_path/'config/valuation-observation-v1.json'
    current=json.loads(path.read_text(encoding='utf-8'))
    assert current['min_band_valid_weeks']==120
    old=dict(current,min_band_valid_weeks=104)
    path.write_text(json.dumps(old),encoding='utf-8')
    tasks=ObservationTasks(tmp_path)
    first=tasks.create(dict(operation='REFRESH_ALL',request_key='test-only-old-104',payload={}))
    plan=dict(config=first['config_snapshot'],config_sha256=digest(first['config_snapshot']))
    plan_path='tasks/'+first['task_id']+'/plan.json'
    tasks.repo.immutable(plan_path,plan)
    before=(tasks.repo.root/plan_path).read_bytes()
    tasks.checkpoint(first['task_id'],status='FAILED')
    path.write_text(json.dumps(current),encoding='utf-8')
    second=tasks.create(dict(operation='REFRESH_ALL',request_key='test-only-new-120',payload={}))
    assert second['config_snapshot']['min_band_valid_weeks']==120
    assert second['total_steps']==73
    resumed=tasks.control(first['task_id'],'retry')
    assert resumed['config_snapshot']['min_band_valid_weeks']==104
    assert tasks.repo.read(plan_path)==plan
    assert (tasks.repo.root/plan_path).read_bytes()==before


def test_source_failure_count_does_not_conflate_undated_or_unverified_data():
    from value_investment_agent.application.valuation_observation.build_v1 import batch_outcome
    failed = dict(entity_type='industry', status='SNAPSHOT_ONLY', point_count=0, source_status='SOURCE_UNAVAILABLE')
    undated = dict(entity_type='index', status='SNAPSHOT_ONLY', point_count=0, source_status='SNAPSHOT_ONLY')
    unverified = dict(entity_type='industry', status='SNAPSHOT_ONLY', point_count=0, source_status='MEMBERSHIP_SCOPE_UNVERIFIED')
    outcome = batch_outcome([failed, undated, unverified], 3)
    assert outcome['failed_objects'] == 1
    assert outcome['incomplete_objects'] == 3
    assert outcome['status'] == 'FAILED'
    assert batch_outcome([undated, unverified], 2)['failed_objects'] == 0
    assert batch_outcome([undated, unverified], 2)['status'] == 'BLOCKED'
