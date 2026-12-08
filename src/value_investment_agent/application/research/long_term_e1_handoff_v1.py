"""Evidence-bound review -> existing E1 tasks; no economic adoption or new store."""
from datetime import datetime, timezone
from uuid import uuid4
from hashlib import sha256
from pathlib import Path

from .long_term_review_v1 import LongTermReview, project_native, classify
from .long_term_public_task_v1 import PublicUpdateTaskService
from .task_state_read_lock_v1 import task_state_read_lock
from ...infrastructure.valuation_observation.repository_v1 import digest

OP = 'RECOMPILE_REGISTERED_E1'


def _request_key(symbol, payload):
    return 'long-term-e1-' + digest(dict(symbol=symbol, payload=payload))


class LongTermE1Handoff(LongTermReview):
    def __init__(self, project, reader=None, tasks=None):
        super().__init__(project, reader)
        self.tasks = tasks or PublicUpdateTaskService(self.project)

    def _plan(self, symbol, projected):
        plan = dict(status='BLOCKED', reason_codes=[], changed_fields=[],
                    formal_eligibility=False, action='no_order', update_binding=None,
                    public_update=None, announcement_review_required=None)
        try:
            prior = self.tasks._previous(symbol)
            if prior:
                value = self.tasks._bound(prior)['result']
                plan['public_update'] = dict(
                    task_id=prior['path'].split('/transparent-v1/')[-1].split('/')[0],
                    classification=value['classification'], scan_from=value['scan_from'],
                    scan_to=value['scan_to'], binding=prior)
                plan['announcement_review_required'] = value['classification'] != 'NO_NEW_DISCLOSURES'
            if projected['research'].get('status') in {'UNASSESSABLE', 'NOT_STARTED', 'BLOCKED'}:
                raise ValueError('CURRENT_RESEARCH_NOT_VERIFIED')
            from ..product.first_research_update_view_v1 import REGISTRY, SCHEMA
            path = self.project / REGISTRY
            ref = None
            if path.exists():
                registry = self.tasks._bound(self.tasks._binding(path))
                if registry.get('schema_version') != SCHEMA or registry.get('action') != 'no_order':
                    raise ValueError('E1_REGISTRY_INVALID')
                ref = registry['cases'].get(symbol)
            if ref:
                update, revised = self.tasks._registered_e1_inputs(symbol, ref)
                displayed = projected['research'].get('receipt_binding')
                if displayed == update['successor_binding']:
                    plan.update(status='NO_RECALCULATION', reason_codes=['DISPLAYED_SUCCESSOR_ALREADY_COMPUTED'])
                elif displayed != update['predecessor_binding']:
                    raise ValueError('REGISTERED_E1_PREDECESSOR_DIFFERS_FROM_CURRENT_RESEARCH')
                elif projected['e1'].get('status') != 'SOURCE_BOUND_CONDITIONAL_SUCCESSOR':
                    raise ValueError('MATCHED_E1_NATIVE_REPLAY_NOT_VERIFIED')
                else:
                    fields = update.get('changed_input_fields')
                    if not isinstance(fields, list) or not fields or not all(isinstance(x, str) for x in fields):
                        raise ValueError('E1_CHANGED_INPUTS_REQUIRED')
                    plan.update(status='E1_READY', reason_codes=['MATCHED_SOURCE_BOUND_RESEARCH_REVISION'],
                                changed_fields=fields, update_binding=ref, successor_spec_binding=revised,
                                scope='REGISTERED_REVISION_RECOMPUTATION_NOT_AUTOMATIC_ANNOUNCEMENT_ADOPTION')
                    key = _request_key(symbol, {'update_binding': ref})
                    task_id = 'rt-' + sha256(key.encode('utf-8')).hexdigest()[:32]
                    if (self.tasks._directory(task_id) / 'input.json').is_file():
                        with task_state_read_lock(self.tasks, task_id):
                            spec, state, binding = self.tasks._load(task_id, recover=False)
                        if (spec['symbol'] != symbol or spec['operation'] != OP
                                or spec['payload'] != {'update_binding': ref}):
                            raise ValueError('EXISTING_E1_TASK_IDENTITY_MISMATCH')
                        task = self.tasks._view(spec, state, binding, datetime.now(timezone.utc))
                        if task.get('currently_consumable') and task['status'] == 'SUCCESS':
                            plan.update(status='F2_ONLY' if projected.get('classification') == 'PRICE_REVIEW'
                                        else 'NO_RECALCULATION',
                                        reason_codes=['E1_ALREADY_COMPUTED_FOR_SAME_INPUT'],
                                        completed_task_id=task_id)

            elif projected.get('classification') == 'RESEARCH_INPUT_CHANGED':
                plan.update(status='INPUT_REQUIRED', reason_codes=['CHANGED_RESEARCH_REQUIRES_BOUND_SUCCESSOR_INPUT'])
            elif projected.get('classification') == 'PRICE_REVIEW':
                plan.update(status='F2_ONLY', reason_codes=['ONLY_PRICE_EVIDENCE_CHANGED_KEEP_VALUATION'])
            elif plan['announcement_review_required']:
                plan.update(status='INPUT_REQUIRED', reason_codes=['DISCLOSURE_CHANGE_NOT_YET_COMPILED_INTO_RESEARCH'])
            else:
                plan.update(status='NO_RECALCULATION', reason_codes=['NO_VERIFIED_RESEARCH_INPUT_CHANGE'])
        except (ValueError, OSError, KeyError, TypeError, RuntimeError) as error:
            plan.update(status='BLOCKED', reason_codes=[type(error).__name__ + ': ' + str(error)])
        return plan

    def review_update(self, symbol):
        self._symbol(symbol)
        with self.repo.lock('check-' + symbol):
            state = self._state(symbol)
            if state['status'] != 'ACTIVE':
                raise ValueError('ACTIVE_RESEARCH_MEMBER_REQUIRED')
            previous = self.repo.verified(state['checks'][-1]) if state['checks'] else None
            try:
                native = self.reader(symbol)
                if native.get('symbol') != symbol:
                    raise ValueError('NATIVE_RESEARCH_ISSUER_MISMATCH')
                result = project_native(native)
            except (ValueError, OSError, KeyError, TypeError, ArithmeticError, RuntimeError) as error:
                result = project_native(dict(symbol=symbol, action='no_order', formal_eligibility=False,
                    status='UNASSESSABLE', reason=type(error).__name__ + ': ' + str(error)))
            result['classification'] = classify(previous, result)
            plan = self._plan(symbol, result)
            check = dict(result, schema_version='long-term-e1-review-v1', action='no_order', symbol=symbol,
                check_id='check-' + uuid4().hex, checked_at=datetime.now(timezone.utc).isoformat(),
                previous_check_id=previous['check_id'] if previous else None,
                scope='REGISTERED_INPUT_AND_RETAINED_PUBLIC_UPDATE', update_plan=plan,
                implementation_sha256=digest(Path(__file__).read_text(encoding='utf-8')),
                model_cost_cny=0, new_research_created=False, formal_eligibility=False,
                personal_quantity=None, thesis_still_valid=None,
                limitation='检查与研究采用分开；新公告不自动改变假设或授予材料性批准。')
            with self.repo.lock('member-' + symbol):
                state = self._state(symbol)
                ref = self.repo.immutable(symbol + '/checks/' + check['check_id'] + '.json', check)
                state['checks'].append(ref)
                if plan.get('completed_task_id'):
                    link = dict(symbol=symbol, check_id=check['check_id'],
                                task_id=plan['completed_task_id'], action='no_order')
                    link_ref = self.repo.immutable(symbol + '/executions/' + check['check_id'] + '.json', link)
                    state.setdefault('e1_executions', {})[check['check_id']] = link_ref
                    check = dict(check, e1_execution=link)
                self._save(state)
            return check

    def _execution(self, symbol, check, ref):
        link = self.repo.verified(ref)
        if link.get('symbol') != symbol or link.get('check_id') != check['check_id']:
            raise ValueError('E1_EXECUTION_LINK_IDENTITY_INVALID')
        with task_state_read_lock(self.tasks, link['task_id']):
            spec, state, binding = self.tasks._load(link['task_id'], recover=False)
        if (spec['symbol'] != symbol or spec['operation'] != OP
                or spec['payload'] != {'update_binding': check['update_plan']['update_binding']}):
            raise ValueError('E1_EXECUTION_TASK_INPUT_MISMATCH')
        return link, self.tasks._view(spec, state, binding, datetime.now(timezone.utc))

    def history(self, symbol):
        value = super().history(symbol)
        state = self._state(symbol)
        for check in value['items']:
            ref = state.get('e1_executions', {}).get(check['check_id'])
            if ref:
                link, task = self._execution(symbol, check, ref)
                check['e1_execution'] = dict(link, status=task['status'],
                    currently_consumable=task.get('currently_consumable', False),
                    result_binding=task.get('result_binding'))
        return value

    def apply_update(self, symbol, check_id):
        self._symbol(symbol)
        with self.repo.lock('check-' + symbol), self.repo.lock('handoff-' + symbol):
            state = self._state(symbol)
            if state['status'] != 'ACTIVE':
                raise ValueError('ACTIVE_RESEARCH_MEMBER_REQUIRED')
            matches = [r for r in state['checks'] if r['path'].endswith('/' + check_id + '.json')]
            if len(matches) != 1:
                raise ValueError('EXACT_PERSISTED_CHANGE_REVIEW_REQUIRED')
            check = self.repo.verified(matches[0])
            if check.get('symbol') != symbol or check.get('schema_version') != 'long-term-e1-review-v1':
                raise ValueError('CHANGE_REVIEW_IDENTITY_INVALID')
            link_ref = state.get('e1_executions', {}).get(check_id)
            if link_ref:
                _, task = self._execution(symbol, check, link_ref)
                # Completed/running tasks are reads; queued work will be dispatched
                # by the route, so it must pass the same current-input checks.
                if task['status'] != 'QUEUED':
                    return dict(action='no_order', check_id=check_id, task_id=task['task_id'], task=task, reused=True)
            if matches[0] != state['checks'][-1] or check['update_plan']['status'] != 'E1_READY':
                raise ValueError('LATEST_ACTIONABLE_CHANGE_REVIEW_REQUIRED')
            # Re-read the same real consumer immediately before enqueueing; a
            # changed financial input, source or registry requires a fresh review.
            if check['implementation_sha256'] != digest(Path(__file__).read_text(encoding='utf-8')):
                raise ValueError('CHANGE_REVIEW_IMPLEMENTATION_CHANGED')
            native = self.reader(symbol)
            if native.get('symbol') != symbol:
                raise ValueError('NATIVE_RESEARCH_ISSUER_MISMATCH')
            current = project_native(native)
            if current['research_fingerprint'] != check['research_fingerprint']:
                raise ValueError('RESEARCH_CHANGED_SINCE_REVIEW')
            plan = self._plan(symbol, dict(current, classification=check['classification']))
            if plan != check['update_plan']:
                raise ValueError('UPDATE_PLAN_CHANGED_SINCE_REVIEW')
            if link_ref:
                return dict(action='no_order', check_id=check_id, task_id=task['task_id'], task=task, reused=True)
            payload = {'update_binding': plan['update_binding']}
            key = _request_key(symbol, payload)
            # The existing task store deduplicates the immutable input across
            # reviews and recovers an orphaned enqueue after an interrupted save.
            task = self.tasks.create(symbol=symbol, operation=OP, payload=payload,
                                     request_key=key, timeout_seconds=300)
            link = dict(symbol=symbol, check_id=check_id, task_id=task['task_id'],
                        input_binding=task['input_binding'], action='no_order')
            with self.repo.lock('member-' + symbol):
                state = self._state(symbol)
                if state['status'] != 'ACTIVE':
                    self.tasks.cancel(task['task_id'])
                    raise ValueError('MEMBER_PAUSED_DURING_HANDOFF')
                ref = self.repo.immutable(symbol + '/executions/' + check_id + '.json', link)
                state.setdefault('e1_executions', {})[check_id] = ref
                self._save(state)
            return dict(action='no_order', check_id=check_id, task_id=task['task_id'], task=task,
                        reused=task['status'] != 'QUEUED')
