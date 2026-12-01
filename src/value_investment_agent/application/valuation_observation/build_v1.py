"""Bounded public VO1 acquisition, deterministic domain calls, staged publication."""
from datetime import datetime, timezone, timedelta, date
from uuid import uuid4
from copy import deepcopy
import hashlib
import subprocess
from pathlib import Path
from .read_model_v1 import config, INDEX_NAMES
from .task_v1 import now
from ...infrastructure.valuation_observation.providers_v1 import PublicProviders
from ...infrastructure.valuation_observation.repository_v1 import digest
from ...domain.valuation_observation.dividend_rank_v1 import rank_dividends


def object_complete(entity):
    """Acquisition completeness, not PIT/valuation/admission eligibility."""
    if (entity.get('point_count', 0) < 2 or entity.get('status') not in {'AVAILABLE','PE_NOT_APPLICABLE'}
            or entity.get('component_status') == 'SOURCE_FAILED'
            or entity.get('refresh_status') == 'SOURCE_FAILED_RETAINED_PREVIOUS'
            or entity.get('source_status') in {'SOURCE_FAILED','FAILED','BLOCKED','PARTIAL','UNAVAILABLE','SOURCE_UNAVAILABLE'}):
        return False
    if entity.get('entity_type') == 'industry':
        return any(item.get('coverage_basis') == 'COMPLETE' for item in entity.get('available_series',[]))
    return True


def batch_outcome(entities, target):
    complete = sum(object_complete(e) for e in entities)
    failed = sum(e.get('status') == 'UNAVAILABLE'
                 or e.get('source_status') in {'SOURCE_FAILED', 'FAILED', 'UNAVAILABLE', 'SOURCE_UNAVAILABLE'}
                 or e.get('component_status') == 'SOURCE_FAILED'
                 or e.get('refresh_status') == 'SOURCE_FAILED_RETAINED_PREVIOUS' for e in entities)
    usable = sum(e.get('point_count',0)>1 for e in entities)
    status = 'SUCCESS' if target and complete == target else 'PARTIAL' if usable else 'FAILED' if failed else 'BLOCKED'
    return dict(status=status, complete_objects=complete, failed_objects=failed,
                incomplete_objects=target-complete, usable_objects=usable)


def build_observation(tasks, task):
    repo = tasks.repo
    cfg = task.get('config_snapshot') or config(repo.project)
    selection = task.get('representative_selection')
    task_id = task['task_id']
    base = repo.snapshot(task['base_snapshot_id']) if task['base_snapshot_id'] else None
    previous_snapshot = base or repo.snapshot()
    if base:
        cfg = base['config'] if not selection else cfg
    provider = PublicProviders(repo.project, allow_network=True,
        request_budget=cfg['network_budget']['requests_per_batch_max'], cancelled=lambda:tasks.cancelled(task_id))
    tasks.checkpoint(task_id, current_step='SOURCE_PREFLIGHT')
    plan_path = 'tasks/' + task_id + '/plan.json'
    package=Path(__file__).resolve().parents[2]
    code_hashes={str(p.relative_to(package)):hashlib.sha256(p.read_bytes()).hexdigest()
        for folder in ('application/valuation_observation','infrastructure/valuation_observation','domain/valuation_observation')
        for p in (package/folder).glob('*.py')}
    if repo.exists(plan_path):
        plan = repo.read(plan_path)
        if plan.get('code_hashes')!=code_hashes:
            raise ValueError('WORKFLOW_CHANGED_NEW_TASK_REQUIRED')
    else:
        calendar = base['calendar'] if base else provider.calendar()
        dates = calendar.get('dates', [])
        local_now = datetime.fromisoformat(task['created_at']).astimezone(timezone(timedelta(hours=8)))
        requested = task['as_of_trade_date']
        completed = [d for d in dates if d < local_now.date().isoformat() or
                     (d == local_now.date().isoformat() and local_now.hour >= 15)]
        if requested and requested not in completed:
            raise ValueError('TRADE_DATE_NOT_VERIFIED_COMPLETED')
        day = requested or (max(completed) if completed else None)
        plan = dict(previous_snapshot_id=previous_snapshot['snapshot_id'] if previous_snapshot else None, representative_selection=selection, config=cfg, config_sha256=digest(dict(config=cfg, representative_selection=selection)), code_hashes=code_hashes, calendar=calendar, as_of_trade_date=day,
                    accepted_at=task['created_at'], information_cutoff=day+'T15:00:00+08:00' if day else None)
        repo.immutable(plan_path, plan)
    previous_snapshot = repo.snapshot(plan['previous_snapshot_id']) if plan.get('previous_snapshot_id') else None
    cfg = plan['config']
    selection = plan.get('representative_selection')
    representatives = [r for i in selection['snapshot']['industries'] for r in i['representatives']] if selection else []
    day = plan['as_of_trade_date']
    tasks.checkpoint(task_id, as_of_trade_date=day)
    ranking = []
    warnings = []
    rank_counts = dict(universe_count=None, unresolved_count=None, ranking_candidate_count=None,
                       rankable_positive_count=0, rule_excluded_count=None)
    ranked_path = 'tasks/' + task_id + '/ranking.json'
    recovered_path = 'tasks/' + task_id + '/ranking-recovered.json'
    frozen_rank = repo.read(recovered_path) if repo.exists(recovered_path) else repo.read(ranked_path) if repo.exists(ranked_path) else None
    if frozen_rank and not frozen_rank.get('ranking_input_valid') and task['operation'] not in {'PROBE','COMPLETE_MISSING'}:
        frozen_rank = None
    ranking_input_valid = False
    if frozen_rank:
        ranking, rank_counts = frozen_rank['ranking'], frozen_rank['coverage']
        warnings = frozen_rank['warnings']
        ranking_input_valid = frozen_rank['ranking_input_valid']
    elif base:
        ranking, rank_counts = deepcopy(base['ranking']), deepcopy(base['coverage'])
        ranking_input_valid = bool(ranking)
    elif day and task['operation'] != 'PROBE' and (not selection or task['operation']=='REBUILD_RANKING'):
        try:
            inputs = provider.ranking_inputs(day)
        except Exception as error:
            inputs = dict(rows=[], reason=str(error)[:400])
        source_summary={k:v for k,v in inputs.items() if k not in {'rows','official_universe'}}
        source_summary['observed_rows']=len(inputs.get('rows',[]))
        repo.immutable('tasks/'+task_id+'/source-attempts/'+digest(source_summary)+'.json',source_summary)
        if inputs.get('reason'):
            warnings.append(inputs['reason'])
        warnings.extend(str(f)[:500] for f in inputs.get('failures',[]))
        if inputs.get('rows'):
            normalized_rows = []
            for item in inputs['rows']:
                normalized_rows.append(dict(item, security_id=item.get('security_id',item.get('entity_id')),
                    dividend=item.get('dividend',dict(status='UNKNOWN',dps=None)),
                    price_verified=item.get('price_verified',False)))
            result = rank_dividends(normalized_rows, as_of=day, universe_complete=inputs.get('universe_complete', False))
            rank_counts = {k:v for k,v in result.items() if k not in {'rows','action'}}
            ranking_input_valid = bool(result['rows']) or result['ranking_scope']=='VERIFIED_DEFINED_UNIVERSE'
            for n, row in enumerate(result['rows'], 1):
                ranking.append(dict(row, rank=n, stock_id=row['security_id'], entity_id=row['security_id'],
                    name=row.get('name',row['security_id']), dps_ttm_ex=row['dividend']['dps'],
                    chart_readiness='PENDING', default_series_id=None))
        else:
            if not inputs.get('reason'):
                warnings.append('RANKING_INPUTS_UNAVAILABLE')
    elif not day:
        warnings.append('VERIFIED_COMPLETED_TRADE_DATE_UNAVAILABLE')
    else:
        warnings.append('CURATED_SELECTION_RANKING_NOT_RUN' if selection else 'SOURCE_PROBE_ONLY_RANKING_NOT_RUN')
    rank_id = frozen_rank['rank_snapshot_id'] if frozen_rank else base['rank_snapshot_id'] if base else 'rank-' + uuid4().hex
    if not frozen_rank:
        from ...domain.valuation_observation.contracts_v1 import serialize
        rank_record=serialize(dict(ranking=ranking,coverage=rank_counts,rank_snapshot_id=rank_id,
                       warnings=warnings,ranking_input_valid=ranking_input_valid))
        if ranking_input_valid or task['operation'] in {'PROBE','COMPLETE_MISSING'}:
            repo.immutable(recovered_path if repo.exists(ranked_path) else ranked_path,rank_record)
        else:
            repo.immutable('tasks/'+task_id+'/ranking-attempts/'+digest(rank_record)+'.json',rank_record)
    stock_ids = [r['stock_id'] for r in representatives] if selection else ([r.get('entity_id',r.get('stock_id')) for r in ranking] or cfg['probe_stock_ids'])
    stock_names = {r.get('entity_id',r.get('stock_id')):r.get('name') for r in ranking}
    if selection:
        stock_names = {r['stock_id']:r['name'] for r in representatives}
    # Probe objects are independently labelled; never inserted into a dividend ranking.
    jobs = [('stock', s, stock_names.get(s,s)) for s in stock_ids]
    jobs.extend(('index', i, INDEX_NAMES[i]) for i in cfg['index_ids'])
    industry_specs = {i['industry_id']:i for i in selection['snapshot']['industries']} if selection else {}
    jobs.extend(('industry', key, i['industry_name']) for key,i in industry_specs.items())
    wanted = {(kind, key) for kind, key, _ in jobs}
    reuse = base or (repo.snapshot(task['latest_published_snapshot_id']) if task.get('attempt',0)>1 and task.get('latest_published_snapshot_id') else None)
    entities = deepcopy([e for e in reuse['entities'] if (e['entity_type'],e['entity_id']) in wanted and object_complete(e)]) if reuse else []
    series = deepcopy(reuse['series']) if reuse else {}
    indices = [e for e in entities if e['entity_type']=='index']
    industries = [e for e in entities if e['entity_type']=='industry']
    industry_preflight = deepcopy((reuse or {}).get('industry_preflight'))
    member_series = {}
    for entity in entities:
        sid = entity.get('default_series_id')
        if entity['entity_type']=='stock' and sid in series:
            member_series[entity['entity_id']] = repo.verified(series[sid])
    jobs = [j for j in jobs if not any(e['entity_type']==j[0] and e['entity_id']==j[1] for e in entities)]
    planned_objects=len(jobs)+len(entities)
    snapshot = dict(snapshot_id='', rank_snapshot_id=rank_id, as_of_trade_date=day,
                    information_cutoff=plan['information_cutoff'], created_at=now(), readiness='PARTIAL',
                    ranking_scope=rank_counts.get('ranking_scope', 'COVERED_ONLY'),
                    coverage=rank_counts, ranking=ranking, industries=industries, indices=indices,
                    entities=entities, series=series, calendar=plan['calendar'], warnings=warnings,
                    industry_preflight=industry_preflight,
                    action='no_order', formal_eligibility=False, config_sha256=plan['config_sha256'],config=cfg,
                    representative_selection=selection, code_hashes=code_hashes,
                    code_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=package.parents[1],text=True).strip())

    def outcome_now():
        result = batch_outcome(entities, planned_objects)
        if not selection and not ranking_input_valid and result['status']=='SUCCESS':
            result['status']='PARTIAL'
        return result

    def publish():
        if tasks.cancelled(task_id):
            raise InterruptedError('TASK_CANCELLED')
        from ...domain.valuation_observation.contracts_v1 import serialize
        snapshot['snapshot_id'] = 'snap-' + uuid4().hex
        snapshot['created_at'] = now()
        snapshot['coverage'].update(stock_curves_ready=sum(e['entity_type']=='stock' and e.get('point_count',0)>1 for e in entities) if (ranking or selection) else 0,
            stock_curves_target=len(stock_ids) if selection else 30, representative_stock_curves_ready=sum(e['entity_type']=='stock' and e.get('point_count',0)>1 for e in entities) if selection else 0, representative_stock_curves_target=len(stock_ids) if selection else 0, probe_stock_curves_ready=sum(e['entity_type']=='stock' and e.get('point_count',0)>1 for e in entities) if not ranking and not selection else 0,
            ranking_rows=len(ranking), industry_curves_ready=sum(e['entity_type']=='industry' and e.get('point_count',0)>1 for e in entities), industry_curves_target=len(industry_specs),
            index_curves_ready=sum(e['entity_type']=='index' and e.get('point_count',0)>1 for e in entities), index_curves_target=7)
        outcome = outcome_now()
        snapshot['readiness'] = 'COMPLETE' if outcome['status']=='SUCCESS' else 'PARTIAL'
        snapshot['business_outcome'] = outcome
        snapshot['industry_stage'] = dict(status='COMPLETE' if industry_specs and len(industries)==len(industry_specs) and all(object_complete(e) for e in industries) else 'NOT_PASSED', expected=len(industry_specs), complete=sum(object_complete(e) for e in industries))
        snapshot['coverage']['business_objects_target'] = planned_objects
        snapshot['coverage']['business_objects_complete'] = outcome['complete_objects']
        value = serialize(snapshot)
        has_curve = any(e.get('point_count',0)>1 for e in entities)
        current = repo.snapshot()
        promote = ((ranking_input_valid and (task['operation']!='PROBE')) or
                   (current is None and has_curve) or
                   (current is not None and current['rank_snapshot_id']==rank_id and has_curve) or
                   (current is not None and not current.get('ranking') and has_curve and
                    sum(e.get('point_count',0)>1 for e in entities)>=sum(e.get('point_count',0)>1 for e in current['entities'])))
        repo.publish(value, task_sequence=task['created_at'], base_rank=task.get('base_rank_snapshot_id'),promote=promote)
        tasks.checkpoint(task_id, latest_published_snapshot_id=value['snapshot_id'],
                         progress_counts=dict(completed_objects=len(entities), planned_objects=planned_objects, requests_used=provider.requests_used, **outcome))

    publish()
    for kind, entity_id, name in jobs:
        if tasks.cancelled(task_id):
            raise InterruptedError('TASK_CANCELLED')
        tasks.checkpoint(task_id, current_step='FETCH_'+kind.upper(), completed_steps=len(entities), total_steps=planned_objects)
        key = digest([kind,entity_id])
        cache = 'tasks/' + task_id + '/objects/' + key + '.json'
        entity = dict(entity_type=kind, entity_id=entity_id, name=name, available_series=[], default_series_id=None,
                      status='UNAVAILABLE', reason=None, point_count=0, selection_basis='CURATED_INDUSTRY_REPRESENTATIVES' if selection else ('RANKED' if ranking else 'SOURCE_PROBE_NOT_RANKED'))
        previous = next((e for e in (previous_snapshot or {}).get('entities',[]) if e['entity_type']==kind and e['entity_id']==entity_id and e.get('point_count',0)>1), None)
        try:
            if repo.exists(cache):
                raw = repo.verified(repo.read(cache))
            else:
                if kind == 'industry':
                    raw = provider.industry_series(entity_id, as_of=day, member_series=member_series)
                elif kind == 'stock' and hasattr(provider, 'stock_components_series'):
                    try:
                        raw = provider.stock_components_series(entity_id)
                    except Exception as component_error:
                        raw = provider.stock_series(entity_id)
                        raw['descriptor']['component_error'] = str(component_error)[:400]
                else:
                    raw = provider.stock_series(entity_id) if kind=='stock' else provider.index_series(entity_id)
                ref = repo.immutable('objects/' + digest(raw) + '.json', raw)
                if (len(raw.get('points',[]))>1 and not raw['descriptor'].get('component_error')
                        and raw.get('status') not in {'SOURCE_FAILED','FAILED','BLOCKED','PARTIAL','UNAVAILABLE','SOURCE_UNAVAILABLE'}
                        and (kind!='industry' or raw['descriptor'].get('coverage_basis')=='COMPLETE')):
                    repo.immutable(cache, ref)
            points = [p for p in raw['points'] if p['date'] <= (day or datetime.now(timezone.utc).date().isoformat())]
            if previous and len(points)<2:
                raise ValueError('REFRESH_INSUFFICIENT_POINTS_RETAINED_PREVIOUS')
            descriptor = dict(raw['descriptor'])
            descriptor.update(method_id=descriptor.get('method_id','PROVIDER_REPORTED_V1'),
                earnings_time_basis=descriptor.get('earnings_time_basis','PROVIDER_REPORTED'), membership_basis=descriptor.get('membership_basis','PROVIDER_DEFINED'),
                coverage_basis=descriptor.get('coverage_basis','UNKNOWN'), capital_basis=descriptor.get('capital_basis','PROVIDER_DEFINED'),
                earnings_measure=descriptor.get('earnings_measure', 'TTM' if descriptor.get('pe_field')=='PE_TTM' else 'UNKNOWN'))
            series_id = 'series-' + digest([kind,entity_id,descriptor])[:24]
            evidence_id = 'ev-' + digest([kind,entity_id,raw['descriptor']])[:24]
            evidence = dict(evidence_id=evidence_id, entity_type=kind, entity_id=entity_id,
                method=descriptor, source_refs=descriptor.get('source_refs',[]),
                explanation=descriptor.get('component_explanation','供应商原始PE；分子、分母及历史披露版本未独立核验。'), action='no_order')
            ev_ref = repo.immutable('evidence/' + evidence_id + '.json', evidence)
            repo.immutable('evidence/' + evidence_id + '.pointer.json', ev_ref)
            normalized = dict(raw, points=points, descriptor=descriptor, evidence_id=evidence_id)
            series[series_id] = repo.immutable('series/' + digest(normalized) + '.json', normalized)
            entity.update(name=name if kind=='index' else raw.get('name') or name, status='AVAILABLE' if len(points)>1 else 'SNAPSHOT_ONLY', point_count=len(points),
                available_series=[dict(series_id=series_id, name=descriptor.get('pe_field','供应商PE'), **descriptor)],
                default_series_id=series_id, latest_pe=points[-1]['pe'] if points else None,
                latest_point_date=points[-1]['date'] if points else None)
            entity['source_status'] = raw.get('status')
            entity['reason'] = raw.get('reason')
            for field in ('source_failure','details','source_refs','retryable','missing_members','expected_member_count','actual_member_count','membership_as_of','taxonomy','membership','gaps','recovery_action','financial_context','listing_date'):
                if field in raw:
                    entity[field] = deepcopy(raw[field])
            if kind == 'industry' and not object_complete(entity):
                entity.setdefault('source_failure', dict(status=raw.get('status') or 'INCOMPLETE', reason=raw.get('reason') or 'INDUSTRY_INCOMPLETE_SERIES', details=deepcopy(raw.get('details',{}))))
            if kind == 'stock':
                member_series[entity_id] = normalized
                entity['component_status'] = 'SOURCE_FAILED' if descriptor.get('component_error') else ('AVAILABLE' if any(p.get('market_cap') is not None and p.get('earnings_ttm') is not None for p in points) else 'MISSING')
                from ...infrastructure.valuation_observation.source_evidence_v1 import implemented_dividend_events
                verified_events=implemented_dividend_events(repo.project,entity_id)
                entity['implemented_dividend_events']=[e for e in verified_events['implemented_dividend_events'] if day and e['ex_date']<=day and e['announcement_date']<=day]
                entity['implementation_evidence_errors']=verified_events['errors']
                try:
                    dividends = provider.dividend_events(entity_id)
                    entity['reported_dividend_events'] = dividends['events']
                    entity['dividend_reason'] = '供应商事件待核实施原件及股份转换；不计入已核验排名。'
                except Exception as error:
                    entity['dividend_reason'] = str(error)[:300]
        except Exception as error:
            if tasks.cancelled(task_id):
                raise InterruptedError('TASK_CANCELLED') from error
            if previous:
                entity = deepcopy(previous)
                entity['refresh_status'] = 'SOURCE_FAILED_RETAINED_PREVIOUS'
                entity['retained_from_snapshot_id'] = previous_snapshot['snapshot_id']
                for item in entity.get('available_series',[]):
                    sid = item['series_id']
                    series[sid] = deepcopy(previous_snapshot['series'][sid])
            entity['reason'] = str(error)[:400]
            entity['source_failure'] = dict(status='SOURCE_FAILED', reason=str(error)[:400], details=dict(exception_type=type(error).__name__))
            entity['details'] = deepcopy(entity['source_failure']['details'])
            warnings.append(entity_id + ': ' + str(error)[:200])
        entities.append(entity)
        if kind=='index':
            indices.append(entity)
        elif kind=='industry':
            industries.append(entity)
        for row in ranking:
            if row.get('entity_id')==entity_id:
                row.update(default_series_id=entity.get('default_series_id'), chart_readiness=entity['status'], latest_pe=entity.get('latest_pe'))
        publish()
    outcome = outcome_now()
    return dict(status=outcome['status'], completed_steps=len(entities), total_steps=planned_objects,
                latest_published_snapshot_id=snapshot['snapshot_id'],
                error_code=None if outcome['status']=='SUCCESS' else 'DATA_COVERAGE_'+outcome['status'],
                error_detail=None if outcome['status']=='SUCCESS' else '业务对象已逐项处理；具体来源失败与数据缺口保留在各对象，任务结束不代表研究或历史信号资格。')
