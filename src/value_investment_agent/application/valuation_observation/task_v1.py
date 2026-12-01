"""Bounded batch tasks over existing atomic IO/locks; GET never mutates."""
from datetime import datetime, timezone, date
import json
import hashlib
import re
from uuid import uuid4
from ...infrastructure.valuation_observation.repository_v1 import ObservationRepository, digest, safe_key
from ..portfolio.private_journal_lock import LockTimeout

VERSION = 'valuation-observation-task-v2-industry-business-objects'
TERMINAL = {'SUCCESS', 'PARTIAL', 'BLOCKED', 'FAILED', 'CANCELLED'}

def now():
    return datetime.now(timezone.utc).isoformat()

def representative_selection(project):
    """Read and validate the explicit current selection, excluding deferred entries."""
    path = project / 'config/industry-representatives-v2.json'
    if not path.is_file():
        return None
    raw = path.read_bytes()
    selection = json.loads(raw.decode('utf-8-sig'))
    industries = selection['industries']
    representatives = [r for industry in industries for r in industry['representatives']]
    ids = [r['stock_id'] for r in representatives]
    if (selection.get('selection_id') != 'sw2021-l1-curated-20261130-v2'
            or len(industries) != 31 or len(ids) != 35 or len(set(ids)) != 35
            or sum(len(i['representatives']) == 1 for i in industries) != 27
            or sum(len(i['representatives']) == 2 for i in industries) != 4
            or any(i.get('taxonomy') != 'SW2021' or i.get('level') != 'L1' for i in industries)
            or any(not re.fullmatch(r'(SSE|SZSE|BSE):\d{6}', key) for key in ids)):
        raise ValueError('INVALID_FIXED_REPRESENTATIVE_SELECTION')
    return dict(selection_id=selection['selection_id'], sha256=hashlib.sha256(raw).hexdigest(),
                source_path='config/industry-representatives-v2.json', snapshot=selection)


class ObservationTasks:
    def __init__(self, project, builder=None):
        self.repo = ObservationRepository(project)
        self.builder = builder

    def read(self, task_id):
        value = self.repo.read('tasks/' + safe_key(task_id) + '/task.json')
        value['allowed_actions'] = ([] if value.get('worker_active') and value['status']=='CANCELLED' else ['cancel'] if value['status'] in {'QUEUED', 'RUNNING'} else
                                    ['resume', 'retry'] if value['status'] != 'SUCCESS' else [])
        value['resumable'] = 'resume' in value['allowed_actions']
        return value

    def _save(self, value):
        value = dict(value)
        value.pop('allowed_actions', None)
        value.pop('resumable', None)
        self.repo.immutable('tasks/' + value['task_id'] + '/events/' + uuid4().hex + '.json', value)
        self.repo.replace('tasks/' + value['task_id'] + '/task.json', value)

    def create(self, request):
        if not isinstance(request, dict) or set(request) != {'operation', 'request_key', 'payload'}:
            raise ValueError('INVALID_TASK_REQUEST')
        if request['operation'] not in {'REFRESH_ALL', 'COMPLETE_MISSING', 'REBUILD_RANKING', 'PROBE'}:
            raise ValueError('INVALID_OPERATION')
        if not isinstance(request['request_key'], str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,100}', request['request_key']):
            raise ValueError('INVALID_REQUEST_KEY')
        payload = request['payload']
        if not isinstance(payload, dict) or len(json.dumps(payload)) > 8192:
            raise ValueError('INVALID_PAYLOAD')
        if set(payload)-{'top_n','as_of_trade_date','base_snapshot_id','universe_scope','taxonomy_id','window_years','index_ids'}:
            raise ValueError('UNSUPPORTED_PAYLOAD_FIELD')
        config_path=self.repo.project/'config/valuation-observation-v1.json'
        config_snapshot=json.loads(config_path.read_text(encoding='utf-8')) if config_path.is_file() else None
        if config_snapshot:
            if payload.get('taxonomy_id',config_snapshot['taxonomy']['id']) != config_snapshot['taxonomy']['id']:
                raise ValueError('UNSUPPORTED_TAXONOMY')
            if payload.get('index_ids',config_snapshot['index_ids']) != config_snapshot['index_ids']:
                raise ValueError('UNSUPPORTED_INDEX_SET')
        if payload.get('top_n', 30) != 30:
            raise ValueError('TOP_N_MUST_BE_30')
        if payload.get('universe_scope', 'CN_A_ORDINARY_EX_ST_DELISTING_V1') != 'CN_A_ORDINARY_EX_ST_DELISTING_V1':
            raise ValueError('UNSUPPORTED_UNIVERSE')
        day = payload.get('as_of_trade_date')
        if day is not None and date.fromisoformat(day) > datetime.now(timezone.utc).date():
            raise ValueError('FUTURE_TRADE_DATE')
        key = digest(request['request_key'])
        with self.repo.lock('tasks'):
            index = 'requests/' + key + '.json'
            if self.repo.exists(index):
                previous = self.repo.read(index)
                if previous['request_sha256'] != digest(request):
                    raise RuntimeError('IDEMPOTENCY_KEY_CONFLICT')
                return self.read(previous['task_id'])
            selection = representative_selection(self.repo.project)
            base = None
            if request['operation'] == 'COMPLETE_MISSING':
                if not payload.get('base_snapshot_id'):
                    raise ValueError('BASE_SNAPSHOT_REQUIRED')
                base = self.repo.snapshot(payload['base_snapshot_id'])
                if day is not None and day != base['as_of_trade_date']:
                    raise ValueError('BASE_DATE_CONFLICT')
                day = base['as_of_trade_date']
            execution_key = digest(dict(operation=request['operation'], payload=dict(payload, as_of_trade_date=day), config=config_snapshot, selection=selection))
            for active_path in (self.repo.root/'tasks').glob('*/task.json'):
                active = self.repo.read(active_path.relative_to(self.repo.root).as_posix())
                if active.get('execution_key') == execution_key and active['status'] in {'QUEUED','RUNNING'}:
                    self.repo.immutable(index, dict(task_id=active['task_id'], request_sha256=digest(request)))
                    return self.read(active['task_id'])
            business_target = (len(selection['snapshot']['industries']) + sum(len(i['representatives']) for i in selection['snapshot']['industries']) + len((config_snapshot or {}).get('index_ids',[]))) if selection else None
            created = now()
            task_id = 'vo1-' + uuid4().hex
            value = dict(task_id=task_id, operation=request['operation'], scope='PUBLIC_VALUATION_OBSERVATION',
                         status='QUEUED', created_at=created, started_at=None, finished_at=None,
                         last_heartbeat=created, current_step='QUEUED', completed_steps=0, total_steps=business_target,
                         progress_counts={'planned_objects':business_target} if business_target else {}, steps=[], base_snapshot_id=payload.get('base_snapshot_id'),
                         latest_published_snapshot_id=None, error_code=None, error_detail=None,
                         request=request, input_sha256=digest(request), workflow_version=VERSION,
                         execution_key=execution_key, config_snapshot=config_snapshot, representative_selection=selection,
                         as_of_trade_date=day, base_rank_snapshot_id=base['rank_snapshot_id'] if base else None,
                         attempt=0, action='no_order', formal_eligibility=False)
            self.repo.immutable('tasks/' + task_id + '/request.json', request)
            self._save(value)
            self.repo.immutable(index, dict(task_id=task_id, request_sha256=digest(request)))
            self.repo.replace('latest-attempt.json', dict(task_id=task_id, created_at=created))
            return self.read(task_id)

    def control(self, task_id, operation):
        with self.repo.lock('tasks'):
            task = self.read(task_id)
            if operation == 'cancel':
                if task['status'] in {'QUEUED', 'RUNNING'}:
                    task.update(status='CANCELLED', finished_at=now(), current_step='CANCELLED')
                    self._save(task)
            elif operation in {'resume', 'retry'}:
                if task.get('worker_active'):
                    raise RuntimeError('CANCELLATION_ACKNOWLEDGEMENT_PENDING')
                if task['status'] not in TERMINAL - {'SUCCESS'}:
                    raise RuntimeError('TASK_NOT_RESUMABLE')
                task.update(status='QUEUED', finished_at=None, error_code=None, error_detail=None)
                self._save(task)
            else:
                raise ValueError('INVALID_TASK_OPERATION')
            return self.read(task_id)

    def cancelled(self, task_id):
        return self.read(task_id)['status'] == 'CANCELLED'

    def checkpoint(self, task_id, **changes):
        with self.repo.lock('tasks'):
            task = self.read(task_id)
            if task['status'] == 'CANCELLED':
                raise InterruptedError('TASK_CANCELLED')
            task.update(changes, last_heartbeat=now())
            self._save(task)
            return self.read(task_id)

    def recover_interrupted(self):
        # An unused observation module must not mutate a read-only application.
        # Tasks created after startup belong to the live runner, not recovery.
        if not any((self.repo.root / 'tasks').glob('*/task.json')):
            return
        try:
            with self.repo.lock('runner', timeout=0):
                for path in (self.repo.root / 'tasks').glob('*/task.json'):
                    with self.repo.lock('tasks'):
                        task = self.read(path.parent.name)
                        if task['status'] in TERMINAL and task.get('worker_active'):
                            task['worker_active'] = False
                            self._save(task)
                        if task['status'] in {'RUNNING', 'QUEUED'}:
                            task.update(status='PARTIAL', worker_active=False, current_step='INTERRUPTED', finished_at=now(),
                                        error_code='INTERRUPTED_REQUIRES_RESUME', error_detail='服务中断；可从检查点继续。')
                            self._save(task)
        except LockTimeout:
            return

    def run(self, task_id):
        try:
            with self.repo.lock('runner', timeout=0):
                task = self.read(task_id)
                if task['status'] != 'QUEUED':
                    return task
                task = self.checkpoint(task_id, status='RUNNING', worker_active=True, started_at=now(), attempt=task['attempt'] + 1)
                try:
                    if self.builder is None:
                        from .build_v1 import build_observation
                        builder = build_observation
                    else:
                        builder = self.builder
                    result = builder(self, task)
                    self.checkpoint(task_id, **result, finished_at=now(), current_step='FINISHED')
                except InterruptedError:
                    pass
                except Exception as error:
                    if not self.cancelled(task_id):
                        self.checkpoint(task_id, status='FAILED', finished_at=now(),
                                           error_code=type(error).__name__, error_detail=str(error)[:500])
                finally:
                    with self.repo.lock('tasks'):
                        ended = self.read(task_id)
                        ended['worker_active'] = False
                        self._save(ended)
                return self.read(task_id)
        except LockTimeout:
            with self.repo.lock('tasks'):
                existing = self.read(task_id)
                if existing['status'] == 'QUEUED':
                    existing.update(status='BLOCKED', current_step='RUNNER_BUSY', error_code='RUNNER_BUSY',
                                    error_detail='其他VO1批次正在运行，可稍后继续。')
                    self._save(existing)
                return self.read(task_id)
