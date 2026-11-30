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
        industries.append(dict(taxonomy='SW2021',level='L1',representatives=reps))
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
    def series(self,kind,key):
        self.calls.append((kind,key))
        if key in self.failed: raise ValueError('TEST_ONLY_SOURCE_FAILURE')
        return dict(name=key,financial_context={'source':'TEST_ONLY','profit_ttm':'80'},listing_date='2000-01-01',points=[dict(date=d,pe='10',market_cap=None,earnings_ttm=None) for d in ['2026-11-26','2026-11-27']],descriptor=dict(pe_field='PE_TTM',source_refs=[]))
    def dividend_events(self,key): return {'events':[]}


def test_fixed_35_freeze_and_complete_missing(tmp_path,monkeypatch):
    selection=setup_project(tmp_path)
    monkeypatch.setattr(build_v1,'PublicProviders',Provider)
    Provider.calls=[]; Provider.failed={'SSE:600001','SSE:600002'}
    tasks=ObservationTasks(tmp_path)
    request=dict(operation='REFRESH_ALL',request_key='test-only-fixed-01',payload={'as_of_trade_date':'2026-11-27'})
    task=tasks.create(request)
    frozen=task['representative_selection']
    assert frozen['sha256']==hashlib.sha256((tmp_path/'config/industry-representatives-v2.json').read_bytes()).hexdigest()
    assert tasks.create(request)['task_id']==task['task_id']
    # File changes after creation cannot mutate the scheduled identities.
    changed=json.loads(json.dumps(selection));changed['industries'][0]['representatives'][0]['stock_id']='SSE:699998'
    (tmp_path/'config/industry-representatives-v2.json').write_text(json.dumps(changed),encoding='utf-8')
    finished=tasks.run(task['task_id'])
    assert finished['status']=='PARTIAL',finished.get('error_detail')
    assert len(Provider.calls)==42
    assert ('stock','SSE:600001') in Provider.calls
    assert all(key not in {'SSE:699998','SSE:699999'} for _,key in Provider.calls)
    base=tasks.repo.snapshot(finished['latest_published_snapshot_id'])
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
    assert ended['status']=='PARTIAL',ended.get('error_detail')
    assert Provider.calls==[('stock','SSE:699998'),('stock','SSE:600002')]
    result=tasks.repo.snapshot(ended['latest_published_snapshot_id'])
    assert len(result['entities'])==42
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
