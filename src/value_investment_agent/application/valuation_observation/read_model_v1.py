"""Read-only VO1 projections. No imports of network providers or task runners."""
from datetime import date, datetime, timedelta
from decimal import Decimal
import json
from pathlib import Path
from ...infrastructure.valuation_observation.repository_v1 import ObservationRepository, safe_key
from ...domain.valuation_observation.pe_series_v1 import reference_statistics
from ...domain.valuation_observation.contracts_v1 import serialize, months_before

from ...domain.valuation_observation.industry_board_statistics_v1 import (
    CONTRACT as BOARD_STATS_CONTRACT, fixed_statistics, legal_history_start,
)

INDEX_NAMES = {'CSI:000300':'沪深300', 'CSI:000905':'中证500', 'CSI:000852':'中证1000',
               'SSE:000001':'上证综指', 'SZSE:399001':'深证成指', 'SZSE:399006':'创业板指', 'CSI:000922':'中证红利'}

def config(project):
    return json.loads((Path(project) / 'config/valuation-observation-v1.json').read_text(encoding='utf-8'))

def weekly(points):
    result = {}
    for point in sorted(points, key=lambda x:x['date']):
        result[date.fromisoformat(point['date']).isocalendar()[:2]] = point
    return list(result.values())

class ObservationReadModel:
    def __init__(self, project):
        self.repo = ObservationRepository(project)

    def catalog(self):
        cfg = config(self.repo.project)
        return dict(index_ids=cfg['index_ids'], indices=[dict(entity_type='index', entity_id=k, name=INDEX_NAMES[k]) for k in cfg['index_ids']],
                    window_years=cfg['window_years_supported'], band_modes=['CURRENT_WINDOW_FIXED', 'ROLLING_ASOF'],
                    taxonomy=cfg['taxonomy'], universe_scope=cfg['universe_scope'],
                    capabilities=['PROVIDER_PE_OBSERVATION', 'SOURCE_BOUND_EVIDENCE', 'BOUNDED_REFRESH'],
                    action='no_order', formal_eligibility=False)

    def overview(self):
        snapshot = self.repo.snapshot()
        progress_path=self.repo.project/'config/valuation-observation-progress-v1.json'
        progress=json.loads(progress_path.read_text(encoding='utf-8')) if progress_path.is_file() else {'milestones':[]}
        task = None
        if self.repo.exists('latest-attempt.json'):
            ref = self.repo.read('latest-attempt.json')
            full = self.repo.read('tasks/' + safe_key(ref['task_id']) + '/task.json')
            task = {k:full.get(k) for k in ('task_id','status','operation','current_step','completed_steps',
                'total_steps','progress_counts','latest_published_snapshot_id','error_code','created_at','finished_at','worker_active')}
        if snapshot is None:
            return dict(readiness='EMPTY', snapshot_id=None, coverage={}, latest_task=task,
                        engineering_milestones=progress['milestones'], engineering_progress_basis='MANUALLY_MAINTAINED', runtime_progress=task, entities=[], action='no_order')
        result = {k:v for k,v in snapshot.items() if k not in {'series', 'ranking', 'industries', 'indices', 'calendar'}}
        if task:
            task['allowed_actions'] = [] if task.get('worker_active') and task['status']=='CANCELLED' else ['cancel'] if task['status'] in {'QUEUED','RUNNING'} else ['resume','retry'] if task['status']!='SUCCESS' else []
        result.update(latest_task=task, runtime_progress=task,
                      engineering_milestones=progress['milestones'], engineering_progress_basis='MANUALLY_MAINTAINED')
        return result

    def section(self, name, snapshot_id):
        snapshot = self.repo.snapshot(snapshot_id)
        if snapshot is None:
            return dict(items=[], status='EMPTY')
        return dict(items=snapshot.get(name, []), snapshot_id=snapshot['snapshot_id'],
                    rank_snapshot_id=snapshot['rank_snapshot_id'], coverage=snapshot['coverage'],
                    ranking_scope=snapshot['ranking_scope'], as_of_trade_date=snapshot['as_of_trade_date'],
                    reasons=snapshot.get('warnings', []))

    def entity(self, kind, entity_id, snapshot_id):
        return self._entity_from_verified_snapshot(self.repo.snapshot(snapshot_id), kind, entity_id)

    @staticmethod
    def _entity_from_verified_snapshot(snapshot, kind, entity_id):
        if snapshot is None:
            raise FileNotFoundError('SNAPSHOT_NOT_FOUND')
        entity = next((x for x in snapshot['entities'] if x['entity_type']==kind and x['entity_id']==entity_id), None)
        if entity is None:
            raise FileNotFoundError('ENTITY_NOT_FOUND')
        return dict(entity, identity=dict(snapshot_id=snapshot['snapshot_id'], entity_type=kind, entity_id=entity_id),
                    available_series=entity.get('available_series', []), industry_links=entity.get('industry_links', []),
                    index_links=entity.get('index_links', []), implemented_dividend_events=entity.get('implemented_dividend_events', []),
                    planned_dividend_events=entity.get('planned_dividend_events', []))

    def series(self, kind, entity_id, snapshot_id, series_id, years=8, mode='CURRENT_WINDOW_FIXED'):
        if years not in (3,5,8,10) or mode not in ('CURRENT_WINDOW_FIXED','ROLLING_ASOF'):
            raise ValueError('INVALID_CHART_PARAMETERS')
        snapshot = self.repo.snapshot(snapshot_id)
        return self._series_from_verified_snapshot(snapshot, kind, entity_id, series_id, years, mode)

    def _series_from_verified_snapshot(self, snapshot, kind, entity_id, series_id,
                                       years=8, mode='CURRENT_WINDOW_FIXED'):
        """Internal request-scoped projection of a repo.snapshot()-verified manifest.

        No instance/global cache: callers own this request's snapshot. Entity/series
        binding and each referenced series hash are still checked on every call.
        """
        if years not in (3,5,8,10) or mode not in ('CURRENT_WINDOW_FIXED','ROLLING_ASOF'):
            raise ValueError('INVALID_CHART_PARAMETERS')
        entity = self._entity_from_verified_snapshot(snapshot, kind, entity_id)
        if series_id not in [x['series_id'] for x in entity['available_series']]:
            raise FileNotFoundError('SERIES_NOT_FOUND_FOR_ENTITY')
        snapshot_id = snapshot['snapshot_id']
        raw = self.repo.verified(snapshot['series'][series_id])
        all_points = raw['points']
        end = snapshot['as_of_trade_date'] or (all_points[-1]['date'] if all_points else None)
        if not end:
            raise ValueError('NO_SERIES_DATES')
        start = months_before(date.fromisoformat(end), years*12).isoformat()
        if mode == 'CURRENT_WINDOW_FIXED':
            method = dict(raw['descriptor'], entity_type=kind)
            # Do not promote a vendor taxonomy or a representative basket.
            if kind == 'industry' and entity.get('taxonomy'):
                method.setdefault('taxonomy', entity['taxonomy'])
            stats = fixed_statistics(all_points, as_of=end, calendar=snapshot.get('calendar', {}),
                legal_start=legal_history_start(entity, method, raw), years=years, method=method)
            current = stats.get('current') or {}
            display = [dict(p, mean=stats['mean'], lower=stats['lower'], upper=stats['upper'],
                            point_evidence_id=raw.get('evidence_id')) for p in stats['points']]
            stats['points'] = display
            return serialize(dict(identity=dict(snapshot_id=snapshot_id, rank_snapshot_id=snapshot['rank_snapshot_id'],
                    entity_type=kind,entity_id=entity_id,series_id=series_id),
                method=dict(method,band_mode=mode,window_years=years,stddev_ddof=1,
                    statistics_contract_version=BOARD_STATS_CONTRACT,
                    requested_window=stats['requested_window'],effective_statistics_window=stats['effective_window']),
                coverage=dict(actual_start=stats['actual_start'],actual_end=stats['actual_end'],
                    expected_points=stats['expected_weeks'],observed_points=stats['observed_weeks'],
                    valid_positive_pe_points=stats['valid_weeks'],full_window_available=stats['coverage']==1,
                    time_coverage=stats['coverage']),
                summary=dict(latest_pe=current.get('pe'),latest_point_date=current.get('date'),
                    comparison_trade_date=end,freshness_status=stats['freshness_status'],lag_trading_sessions=stats['lag_trading_sessions'],
                    mean=stats['mean'],stddev=stats['stddev'],lower=stats['lower'],upper=stats['upper'],
                    percentile_midrank=stats['percentile']/100 if stats['percentile'] is not None else None,
                    percentile=stats['percentile'],percentile_scale='0_100',z=stats['z'],
                    observation_state=stats['observation_state'],reference_valid=stats['reference_valid'],
                    statistics_contract_version=BOARD_STATS_CONTRACT,
                    observed_band_coverage=stats['observed_band_coverage'],
                    flags=stats['reasons']+stats['eligibility_reasons']),points=display,board_statistics=stats,financial_context=raw.get('financial_context')))
        sampled = weekly([p for p in all_points if p['date'] <= end])
        points = [dict(p) for p in sampled if p['date'] >= start]
        # Only a verified complete calendar may establish a time coverage denominator.
        calendar = snapshot.get('calendar', {})
        calendar_full = (calendar.get('coverage_start','9999') <= start and calendar.get('coverage_end','') >= end)
        dates = calendar.get('dates', []) if calendar_full and calendar.get('status') in {'VERIFIED','SOURCE_REPORTED_VALIDATED'} else []
        expected = [p['date'] for p in weekly([dict(date=d) for d in dates if start <= d <= end])]
        stats = dict(mean=None, stddev=None, lower=None, upper=None, percentile=None,
                     state='NOT_APPLICABLE', valid_weeks=0, expected_weeks=None)
        if expected:
            stats = reference_statistics(sampled, at=end, expected_dates=expected, years=years,
                                         mode=mode, current_pe=points[-1]['pe'] if points else None)
        for point in points:
            current = stats
            if mode == 'ROLLING_ASOF' and dates:
                previous = [p['date'] for p in weekly([dict(date=d) for d in dates if d < point['date']])]
                current = reference_statistics(sampled, at=point['date'], expected_dates=previous, years=years,
                                               mode=mode, current_pe=point.get('pe'))
            point.update(mean=current.get('mean'), lower=current.get('lower'), upper=current.get('upper'))
            point['point_evidence_id'] = raw['evidence_id']
        latest_date = sampled[-1]['date'] if sampled else None
        valid = sum(p.get('pe') is not None and Decimal(str(p['pe']))>0 for p in points)
        fresh = latest_date == snapshot['as_of_trade_date'] and latest_date is not None
        return serialize(dict(identity=dict(snapshot_id=snapshot_id, rank_snapshot_id=snapshot['rank_snapshot_id'],
                entity_type=kind, entity_id=entity_id, series_id=series_id),
            method=dict(raw['descriptor'], band_mode=mode, window_years=years, stddev_ddof=1, statistics_contract_version='vo1-legacy-rolling-104w',
                        requested_window=dict(start=start,end=end), effective_statistics_window=dict(start=points[0]['date'] if points else None,end=latest_date)),
            coverage=dict(actual_start=all_points[0]['date'] if all_points else None, actual_end=latest_date,
                          expected_points=len(expected) if expected else None, observed_points=len(points),
                          valid_positive_pe_points=valid, full_window_available=bool(expected and set(expected).issubset({p['date'] for p in points}))),
            summary=dict(latest_pe=points[-1]['pe'] if points else None, latest_point_date=latest_date,
                         comparison_trade_date=snapshot['as_of_trade_date'], freshness_status='CURRENT' if fresh else 'HISTORICAL_OR_UNVERIFIED',
                         lag_trading_sessions=sum(d>latest_date for d in dates if d<=end) if latest_date and dates else None,
                         mean=stats.get('mean'), stddev=stats.get('stddev'), lower=stats.get('lower'), upper=stats.get('upper'),
                         percentile_midrank=stats.get('percentile'), observation_state=stats.get('state') if fresh else 'NOT_APPLICABLE',
                         observed_band_coverage=stats.get('observed_band_coverage'),
                         flags=[] if expected else ['CALENDAR_COVERAGE_UNVERIFIED']), points=points))

    def evidence(self, evidence_id):
        pointer = self.repo.read('evidence/' + safe_key(evidence_id) + '.pointer.json')
        return self.repo.verified(pointer)
