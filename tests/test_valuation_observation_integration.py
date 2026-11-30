"""Synthetic, offline builder/read-model integration; never production evidence."""
from copy import deepcopy
from datetime import date, timedelta
import json
import socket

import pytest

from value_investment_agent.application.valuation_observation import build_v1
from value_investment_agent.application.valuation_observation.read_model_v1 import ObservationReadModel
from value_investment_agent.application.valuation_observation.task_v1 import ObservationTasks

DAY = '2026-01-02'
STOCK = 'SSE:600036'


def sessions(start, end):
    current, stop = date.fromisoformat(start), date.fromisoformat(end)
    result = []
    while current <= stop:
        if current.weekday() < 5:
            result.append(current.isoformat())
        current += timedelta(days=1)
    return result


@pytest.fixture
def rig(tmp_path, monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail('Integration fixture attempted real network access')
    monkeypatch.setattr(socket.socket, 'connect', forbidden)
    cfg = dict(network_budget=dict(requests_per_batch_max=300), probe_stock_ids=[STOCK],
               index_ids=[], taxonomy=dict(id='TEST_ONLY'), window_years_supported=[3, 5, 8, 10],
               universe_scope='CN_A_ORDINARY_EX_ST_DELISTING_V1')
    (tmp_path / 'config').mkdir()
    config_path = tmp_path / 'config/valuation-observation-v1.json'
    config_path.write_text(json.dumps(cfg), encoding='utf-8')
    state = dict(calls=[], fail_rank=False, fail_series=False, cancel_once=False,
                 rows=[dict(security_id=STOCK, name='TEST_ONLY', price_verified=True,
                            quote_date=DAY, close='20', dividend=dict(status='KNOWN_POSITIVE', dps='1'))])
    service = ObservationTasks(tmp_path)

    class SyntheticProvider:
        def __init__(self, *args, **kwargs):
            self.requests_used = 0

        def calendar(self):
            state['calls'].append('calendar')
            dates = sessions('2017-12-29', DAY)
            return dict(dates=dates, status='VERIFIED', coverage_start=dates[0], coverage_end=dates[-1])

        def ranking_inputs(self, day):
            state['calls'].append('ranking')
            if state['fail_rank']:
                raise RuntimeError('TEST_ONLY ranking outage')
            return dict(rows=deepcopy(state['rows']), universe_complete=True)

        def stock_series(self, entity_id):
            state['calls'].append(('stock', entity_id))
            if state['cancel_once']:
                state['cancel_once'] = False
                service.control(state['active_task'], 'cancel')
                raise InterruptedError('TEST_ONLY cancellation')
            if state['fail_series']:
                raise RuntimeError('TEST_ONLY series outage')
            return dict(entity_type='stock', entity_id=entity_id, name='TEST_ONLY',
                        descriptor=dict(pe_field='PE_TTM', pit=False, source_refs=[]),
                        points=[dict(date='2025-12-26', pe=10), dict(date=DAY, pe=12)])

        def index_series(self, entity_id):
            pytest.fail('Unexpected index job under frozen test configuration')

        def dividend_events(self, entity_id):
            state['calls'].append(('dividends', entity_id))
            return dict(events=[])

    monkeypatch.setattr(build_v1, 'PublicProviders', SyntheticProvider)
    return service, state, config_path


def create(service, key, operation='REFRESH_ALL', **payload):
    return service.create(dict(operation=operation, request_key=key,
                               payload=dict(as_of_trade_date=DAY, **payload)))


def seed(rig):
    service, state, _ = rig
    task = create(service, 'test-only-seed')
    service.run(task['task_id'])
    snapshot = service.repo.snapshot()
    assert snapshot['entities'][0]['point_count'] == 2
    return snapshot


def test_builder_failure_preserves_old_snapshot(rig):
    service, state, _ = rig
    old = seed(rig)
    pointer = service.repo.read('current.json')
    state.update(fail_rank=True, fail_series=True)
    task = create(service, 'test-only-outage')
    service.run(task['task_id'])
    assert service.repo.read('current.json') == pointer
    assert service.repo.snapshot() == old
    attempt = service.read(task['task_id'])
    staged = service.repo.snapshot(attempt['latest_published_snapshot_id'])
    assert staged['warnings'] and staged['entities'][0]['refresh_status'] == 'SOURCE_FAILED_RETAINED_PREVIOUS'
    assert staged['entities'][0]['latest_point_date']==old['entities'][0]['latest_point_date']


def test_complete_missing_reuses_base_without_fetch_or_config_drift(rig):
    service, state, config_path = rig
    old = seed(rig)
    changed = json.loads(config_path.read_text(encoding='utf-8'))
    changed.update(index_ids=['CSI:000300'], probe_stock_ids=['SSE:600000'])
    changed['taxonomy'] = dict(id='CHANGED_TEST_ONLY')
    config_path.write_text(json.dumps(changed), encoding='utf-8')
    state['calls'].clear()
    state.update(fail_rank=True, fail_series=True)
    task = create(service, 'test-only-complete', 'COMPLETE_MISSING', base_snapshot_id=old['snapshot_id'])
    service.run(task['task_id'])
    new = service.repo.snapshot()
    assert state['calls'] == []
    for key in ('rank_snapshot_id', 'as_of_trade_date', 'ranking', 'entities', 'series', 'config', 'config_sha256'):
        assert new[key] == old[key], key
    for ref in new['series'].values():
        assert service.repo.verified(ref)['points']


def test_rank_freeze_survives_cancel_and_resume(rig):
    service, state, _ = rig
    task = create(service, 'test-only-freeze')
    state.update(cancel_once=True, active_task=task['task_id'])
    service.run(task['task_id'])
    assert service.read(task['task_id'])['status'] == 'CANCELLED'
    old = service.repo.snapshot()
    frozen = service.repo.read('tasks/' + task['task_id'] + '/ranking.json')
    state['rows'][0]['security_id'] = 'SSE:600000'
    state['calls'].clear()
    service.control(task['task_id'], 'resume')
    service.run(task['task_id'])
    new = service.repo.snapshot()
    assert 'ranking' not in state['calls']
    assert new['rank_snapshot_id'] == old['rank_snapshot_id'] == frozen['rank_snapshot_id']
    assert [r['entity_id'] for r in new['ranking']] == [STOCK]
    assert new['entities'][0]['point_count'] == 2


@pytest.mark.parametrize('calendar_case', ['truncated', 'wrong_week_endpoint'])
def test_calendar_gaps_do_not_claim_full_window(rig, calendar_case):
    service, _, _ = rig
    snapshot = deepcopy(seed(rig))
    start = '2023-01-02' if calendar_case == 'truncated' else '2017-12-29'
    dates = sessions(start, DAY)
    points = [dict(date=d, pe=10 + i % 3) for i, d in enumerate(dates)
              if date.fromisoformat(d).weekday() == 4 and d >= '2018-01-02']
    if calendar_case == 'wrong_week_endpoint':
        points[10]['date'] = (date.fromisoformat(points[10]['date']) - timedelta(days=1)).isoformat()
    entity = snapshot['entities'][0]
    series_id = entity['default_series_id']
    raw = service.repo.verified(snapshot['series'][series_id])
    raw['points'] = points
    snapshot['series'][series_id] = service.repo.immutable('test-only/changed-series.json', raw)
    snapshot.update(snapshot_id='test-only-calendar', calendar=dict(dates=dates, status='VERIFIED',
                    coverage_start=dates[0], coverage_end=dates[-1]))
    service.repo.publish(snapshot, task_sequence='9999')
    result = ObservationReadModel(service.repo.project).series('stock', STOCK, snapshot['snapshot_id'], series_id)
    assert result['coverage']['full_window_available'] is False
    if calendar_case == 'truncated':
        assert result['coverage']['expected_points'] is None
        assert result['summary']['mean'] is None
        assert 'CALENDAR_COVERAGE_UNVERIFIED' in result['summary']['flags']
    else:
        assert result['coverage']['observed_points'] == result['coverage']['expected_points'] - 1


def test_failed_ranking_input_is_retried_after_source_recovers(rig):
    service, state, _ = rig
    state['fail_rank'] = True
    task = create(service, 'test-only-retry')
    service.run(task['task_id'])
    state['fail_rank'] = False
    state['calls'].clear()
    service.control(task['task_id'], 'retry')
    service.run(task['task_id'])
    assert 'ranking' in state['calls'], 'Failed input must not become an immutable successful checkpoint'
    assert [r['entity_id'] for r in service.repo.snapshot()['ranking']] == [STOCK]


def test_restart_acknowledges_cancelled_worker(rig):
    service, _, _ = rig
    task = create(service, 'test-only-crash')
    service.checkpoint(task['task_id'], status='RUNNING', worker_active=True)
    service.control(task['task_id'], 'cancel')
    # No runner owns the lock: persisted state models a crash before the worker finally block.
    restarted = ObservationTasks(service.repo.project)
    restarted.recover_interrupted()
    recovered = restarted.read(task['task_id'])
    assert recovered['status'] == 'CANCELLED'
    assert recovered['worker_active'] is False
    assert 'resume' in recovered['allowed_actions']

def test_component_outage_can_be_completed_without_overwriting_old_evidence(rig, monkeypatch):
    service, state, _ = rig
    provider=build_v1.PublicProviders
    state['component_outage']=True
    def components(self, entity_id):
        if state['component_outage']:
            raise RuntimeError('TEST_ONLY_COMPONENT_OUTAGE')
        raw=self.stock_series(entity_id)
        raw['descriptor']['method_id']='TEST_ONLY_COMPONENTS'
        for point in raw['points']:
            point.update(market_cap='1000',earnings_ttm='80')
        return raw
    monkeypatch.setattr(provider,'stock_components_series',components,raising=False)
    old=seed(rig)
    assert old['entities'][0]['component_status']=='SOURCE_FAILED'
    state['component_outage']=False
    task=create(service,'test-only-component-recovery','COMPLETE_MISSING',base_snapshot_id=old['snapshot_id'])
    service.run(task['task_id'])
    new=service.repo.snapshot()
    assert new['entities'][0]['component_status']=='AVAILABLE'
    e=new['entities'][0]
    result=ObservationReadModel(service.repo.project).series('stock',STOCK,new['snapshot_id'],e['default_series_id'])
    assert result['points'][-1]['earnings_ttm']=='80'
    assert service.repo.snapshot(old['snapshot_id'])==old


def test_refresh_outage_retains_old_entity_and_series_but_still_fetches(rig):
    service,state,_=rig
    old=seed(rig)
    old_entity=old['entities'][0]
    state['calls'].clear()
    state['fail_series']=True
    task=create(service,'test-only-retain-failed-refresh')
    service.run(task['task_id'])
    attempted=service.read(task['task_id'])
    new=service.repo.snapshot(attempted['latest_published_snapshot_id'])
    assert ('stock',STOCK) in state['calls']
    entity=new['entities'][0]
    assert entity['refresh_status']=='SOURCE_FAILED_RETAINED_PREVIOUS'
    assert entity['latest_point_date']==old_entity['latest_point_date']
    assert entity['default_series_id']==old_entity['default_series_id']
    sid=entity['default_series_id']
    assert new['series'][sid]==old['series'][sid]
    assert service.repo.verified(new['series'][sid])['points']
    assert service.repo.snapshot(old['snapshot_id'])==old
