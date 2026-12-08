"""Stable research membership and deterministic checks over existing native readers.

No acquisition, LLM, model defaults, approval or portfolio writes. Checks describe
registered evidence only; NO_CHANGE never certifies an exhaustive event scan.
"""
from copy import deepcopy
from datetime import datetime, timezone
import json
from pathlib import Path
from uuid import uuid4

from ...infrastructure.valuation_observation.repository_v1 import ObservationRepository, digest


def _now():
    return datetime.now(timezone.utc).isoformat()


def classify(previous, current):
    if current['research'].get('status') in {'UNASSESSABLE', 'NOT_STARTED', 'BLOCKED'}:
        return 'BLOCKED'
    if previous is None:
        return 'INITIAL_REVIEW'
    if previous['research_fingerprint'] != current['research_fingerprint']:
        return 'RESEARCH_INPUT_CHANGED'
    if previous['price_fingerprint'] != current['price_fingerprint']:
        return 'PRICE_REVIEW'
    return 'NO_CHANGE'


def project_native(value):
    """Project one verified native response, preserving independent E1/F2 scope."""
    if not isinstance(value, dict):
        raise ValueError('NATIVE_RESEARCH_OBJECT_REQUIRED')
    if not isinstance(value.get('status'), str):
        raise ValueError('NATIVE_RESEARCH_STATUS_REQUIRED')
    if value.get('action') != 'no_order' or value.get('formal_eligibility') is not False:
        raise ValueError('NATIVE_RESEARCH_BOUNDARY_INVALID')
    research = {k: deepcopy(value[k]) for k in (
        'symbol', 'status', 'reason', 'receipt_binding', 'input_descriptor_sha256',
        'financial_basis', 'research_as_of', 'research_case', 'valuation',
        'valuation_status', 'blockers', 'source_bindings', 'operating_assumptions',
        'annual_ledgers', 'main_range_adopted', 'financial_update_observation',
        'parent_cash_observation', 'parent_financing_evidence', 'implemented_distribution') if k in value}
    # Historical E1 is never substituted for a successor of the displayed input.
    e1 = deepcopy(value.get('successor_update') or {'status': 'NOT_STARTED'})
    historical_e1 = deepcopy(value.get('historical_successor_update'))
    price = deepcopy(value.get('direct_cash_alignment') or value.get('pending_candidate_alignment')
                     or {'status': 'NOT_STARTED', 'reason_codes': ['F2_ALIGNMENT_NOT_AVAILABLE']})
    if not isinstance(e1, dict) or not isinstance(e1.get('status'), str):
        raise ValueError('E1_PROJECTION_STATUS_REQUIRED')
    if not isinstance(price, dict) or not isinstance(price.get('status'), str):
        raise ValueError('F2_PROJECTION_STATUS_REQUIRED')
    # Volatile evaluated_at must not turn every refresh into a price change.
    def stable(v):
        if isinstance(v, dict):
            return {k: stable(x) for k, x in v.items() if k not in {
                'evaluated_at', 'generated_at', 'checked_at', 'computed_at', 'read_at'}}
        if isinstance(v, list):
            return [stable(x) for x in v]
        return v
    price['conditional_draft'] = {k: deepcopy(value[k]) for k in (
        'condition_price', 'condition_price_status', 'condition_price_blockers',
        'dated_research_review_thresholds') if k in value}
    result = dict(research=research, e1=e1, historical_e1=historical_e1,
                  price_review=price, quote_observation=deepcopy(value.get('quote_observation')))
    result['research_fingerprint'] = digest(stable({'research': research, 'e1': e1, 'historical_e1': historical_e1}))
    result['price_fingerprint'] = digest(stable({'price_review': price, 'quote': result['quote_observation']}))
    return result


class LongTermReview:
    def __init__(self, project, reader=None):
        self.project = Path(project).resolve()
        # Reuse existing atomic IO, immutable artifacts and OS lock primitives.
        self.repo = ObservationRepository(self.project)
        self.repo.root = self.project / 'runtime/long-term-research-v1'
        self.reader = reader
        self.config = json.loads((self.project / 'config/long-term-research-v1.json').read_text(encoding='utf-8'))
        if self.config.get('action') != 'no_order':
            raise ValueError('RESEARCH_CATALOG_BOUNDARY_INVALID')
        self.catalog = self.config['companies']

    def _symbol(self, symbol):
        if symbol not in self.catalog:
            raise ValueError('COMPANY_OUTSIDE_DECLARED_SCOPE')
        return symbol

    def _state(self, symbol):
        self._symbol(symbol)
        key = symbol + '/current.json'
        if self.repo.exists(key):
            state = self.repo.verified(self.repo.read(key))
            if state.get('symbol') != symbol or state.get('action') != 'no_order':
                raise ValueError('MEMBER_IDENTITY_INVALID')
            return state
        return dict(symbol=symbol, name=self.catalog[symbol]['name'], status='NOT_JOINED',
                    reason='', priority=2, revision=0, updated_at=None, events=[], checks=[], action='no_order')

    def _save(self, state):
        ref = self.repo.immutable(state['symbol'] + '/states/' + uuid4().hex + '.json', state)
        self.repo.replace(state['symbol'] + '/current.json', ref)

    def members(self):
        return dict(action='no_order', members=[{k:v for k,v in self._state(s).items()
                    if k not in {'events', 'checks'}} for s in self.catalog])

    def membership(self, symbol, body):
        self._symbol(symbol)
        if set(body) != {'status', 'reason', 'priority', 'expected_revision'}:
            raise ValueError('MEMBERSHIP_FIELDS_INVALID')
        if (body['status'] not in {'ACTIVE', 'PAUSED', 'ARCHIVED'}
                or not isinstance(body['reason'], str) or not 1 <= len(body['reason'].strip()) <= 500
                or type(body['priority']) is not int or not 1 <= body['priority'] <= 3
                or type(body['expected_revision']) is not int):
            raise ValueError('MEMBERSHIP_INPUT_INVALID')
        with self.repo.lock('member-' + symbol):
            state = self._state(symbol)
            if state['revision'] != body['expected_revision']:
                raise ValueError('MEMBERSHIP_REVISION_CONFLICT')
            if state['status'] == 'NOT_JOINED' and body['status'] != 'ACTIVE':
                raise ValueError('JOIN_REQUIRED_BEFORE_PAUSE_OR_ARCHIVE')
            if all(state[k] == body[k] for k in ('status', 'reason', 'priority')):
                return state
            event = dict(body, changed_at=_now(), previous_status=state['status'])
            state.update(status=body['status'], reason=body['reason'].strip(), priority=body['priority'],
                         revision=state['revision'] + 1, updated_at=event['changed_at'])
            state['events'].append(event)
            self._save(state)
            return state

    def history(self, symbol):
        state = self._state(symbol)
        return dict(action='no_order', items=[self.repo.verified(r) for r in reversed(state['checks'])],
                    membership_events=state['events'])

    def check(self, symbol):
        self._symbol(symbol)
        # One native replay per company at a time. A second click never starts an LLM.
        with self.repo.lock('check-' + symbol):
            state = self._state(symbol)
            if state['status'] != 'ACTIVE':
                raise ValueError('ACTIVE_RESEARCH_MEMBER_REQUIRED')
            previous = self.repo.verified(state['checks'][-1]) if state['checks'] else None
            try:
                value = self.reader(symbol)
                if not isinstance(value, dict):
                    raise ValueError('NATIVE_RESEARCH_OBJECT_REQUIRED')
                if value.get('symbol') != symbol:
                    raise ValueError('NATIVE_RESEARCH_ISSUER_MISMATCH')
                result = project_native(value)
            except (ValueError, OSError, KeyError, TypeError, ArithmeticError, RuntimeError) as error:
                value = dict(symbol=symbol, action='no_order', formal_eligibility=False,
                             status='UNASSESSABLE', reason=type(error).__name__ + ': ' + str(error))
                result = project_native(value)
            classification = classify(previous, result)
            check = dict(result, schema_version='long-term-review-v1', action='no_order',
                symbol=symbol, check_id='check-' + uuid4().hex, checked_at=_now(),
                classification=classification, scope='REGISTERED_EVIDENCE_ONLY',
                previous_check_id=previous['check_id'] if previous else None,
                implementation_sha256=digest(Path(__file__).read_text(encoding='utf-8')),
                model_cost_cny=0, new_research_created=False, formal_eligibility=False,
                personal_quantity=None, thesis_still_valid=None,
                limitation='仅核对已登记证据，未采集新公告；无变化不等于原论点已获批准。',
                modules=[dict(module_id='E1', activity='REPLAY_REGISTERED_SUCCESSOR', status=result['e1']['status']),
                         dict(module_id='F1', activity='NATIVE_RECOMPUTE', status=result['research']['status']),
                         dict(module_id='F2', activity='REVALIDATE_BOUND_ALIGNMENT', status=result['price_review']['status']),
                         dict(module_id='D1', activity='NOT_EXECUTED', status='NO_MODEL_CALL')])
            # The membership can be paused while replay runs; retain check without undoing that decision.
            with self.repo.lock('member-' + symbol):
                state = self._state(symbol)
                ref = self.repo.immutable(symbol + '/checks/' + check['check_id'] + '.json', check)
                state['checks'].append(ref)
                self._save(state)
            return check