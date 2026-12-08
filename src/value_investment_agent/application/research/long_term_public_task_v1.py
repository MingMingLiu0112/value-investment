"""Thin public-update operation on the existing immutable task store.
Frozen transparent_task_v1 stays byte-identical for historical tasks.
Only create/view/worker launch glue is versioned; run/cancel/retry/history/locks
and all economic computation remain the existing implementation.
"""
from copy import deepcopy
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo
import json
import os
import re
import subprocess
import sys
import time
from . import transparent_task_v1 as old
from .transparent_task_v1 import base, VERSION, _SESSION, STEPS, _identity, _actor_context, _verify_source_contract
from ..product.common import require_inside, write_new_bytes

OP = 'LONG_TERM_PUBLIC_UPDATE'
OPERATION_MODULES = dict(old.OPERATION_MODULES, LONG_TERM_PUBLIC_UPDATE='A')
CATALOG = 'config/long-term-research-v1.json'
E1 = 'RECOMPILE_REGISTERED_E1'
E1_SCHEMA = 'parent-owner-distribution-update-v1'


def _source_contract(operation):
    contract = old._source_contract(operation)
    root = old._CODE_ROOT
    names = [
        'application/research/long_term_public_task_v1.py',
        'application/research/long_term_public_update_v1.py',
        'application/product/daily_event_observation.py',
        'infrastructure/screening/public_refresh_transport_v1.py',
        'infrastructure/filings/official_pdf.py', 'disclosures.py', 'event_scan.py',
    ]
    if operation == E1:
        names.append('application/research/parent_owner_distribution_update_v1.py')
    for name in names:
        key = 'src/value_investment_agent/' + name
        contract['files'][key] = base._hash((root / key).read_bytes())
    return contract


class PublicUpdateTaskService(old.TransparentTaskService):
    def _distribution_e1(self, operation, payload):
        return (operation == E1 and isinstance(payload, dict)
                and isinstance(payload.get('update_binding'), dict)
                and self._bound(payload['update_binding']).get('schema_version') == E1_SCHEMA)

    def _registered_e1_inputs(self, symbol, update_binding):
        update = self._bound(update_binding)
        if update.get('schema_version') != E1_SCHEMA:
            return super()._registered_e1_inputs(symbol, update_binding)
        from ..product.first_research_update_view_v1 import REGISTRY, SCHEMA
        from .parent_owner_distribution_update_v1 import replay_parent_owner_distribution_update, _current
        registry = self._bound(self._binding(self.root / REGISTRY))
        if (registry.get('schema_version') != SCHEMA or registry.get('action') != 'no_order'
                or registry['cases'].get(symbol) != update_binding):
            raise ValueError('EXACT_REGISTERED_E1_UPDATE_REQUIRED')
        verified = replay_parent_owner_distribution_update(root=self.root,
            update_binding=update_binding, now=base._now())
        if verified['symbol'] != symbol:
            raise ValueError('REGISTERED_E1_SCOPE_MISMATCH')
        _current(self.root, symbol, verified['predecessor_binding'])
        return verified, verified['successor_spec_binding']

    def capabilities(self):
        result = super().capabilities()
        result['operations'].append(dict(operation=OP, enabled=True, network_authorization_required=True))
        return result

    def _previous(self, symbol):
        # Inspect only this operation in the existing store; no parallel current registry.
        if not self.base.exists():
            return None
        from itertools import islice
        paths = list(islice(self.base.glob('rt-*/input.json'), 4097))
        if len(paths) > 4096:
            raise ValueError('PUBLIC_UPDATE_TASK_DISCOVERY_LIMIT')
        rows = []
        for path in paths:
            spec = json.loads(path.read_bytes())
            if spec.get('symbol') != symbol or spec.get('operation') != OP:
                continue
            if len(rows) >= 100:
                raise ValueError('PUBLIC_UPDATE_COMPANY_HISTORY_LIMIT')
            spec, state, binding = self._load(spec['task_id'])
            if state['status'] != 'SUCCEEDED':
                continue
            view = self._view(spec, state, binding, base._now())
            if not view.get('currently_consumable'):
                raise ValueError('PREVIOUS_PUBLIC_UPDATE_NOT_VERIFIABLE')
            envelope = view['result']
            if envelope['result'].get('coverage_verified') is True:
                rows.append((state['updated_at'], view['result_binding']))
        return max(rows, key=lambda r: r[0])[1] if rows else None

    def prepare(self, *, symbol):
        result = super().prepare(symbol=symbol)
        row = dict(operation=OP, enabled=False, payload=None, user_fields=['network_authorized'])
        try:
            ref = self._binding(self.root / CATALOG)
            catalog = self._bound(ref)
            company = catalog['companies'][symbol]
            end = base._now().astimezone(ZoneInfo('Asia/Shanghai')).date() - timedelta(days=1)
            payload = dict(network_authorized=False, scan_from=company['public_scan_from'],
                           scan_to=end.isoformat(), previous_update_binding=self._previous(symbol),
                           catalog_binding=ref)
            self._validate_public(symbol, dict(payload, network_authorized=True))
            row.update(enabled=True, reason=None, payload=payload)
        except (ValueError, OSError, KeyError, TypeError) as error:
            row['reason'] = str(error)
        result['operations'].append(row)
        return result

    def _validate_public(self, symbol, payload):
        if set(payload) != {'network_authorized', 'scan_from', 'scan_to',
                            'previous_update_binding', 'catalog_binding'}:
            raise ValueError('EXACT_PUBLIC_UPDATE_INPUT_REQUIRED')
        if payload['network_authorized'] is not True:
            raise ValueError('EXPLICIT_PUBLIC_NETWORK_AUTHORIZATION_REQUIRED')
        if payload['catalog_binding'].get('path') != CATALOG:
            raise ValueError('EXACT_LONG_TERM_CATALOG_REQUIRED')
        catalog = self._bound(payload['catalog_binding'])
        if catalog.get('action') != 'no_order' or symbol not in catalog['companies']:
            raise ValueError('COMPANY_OUTSIDE_LONG_TERM_SCOPE')
        start, end = date.fromisoformat(payload['scan_from']), date.fromisoformat(payload['scan_to'])
        today = base._now().astimezone(ZoneInfo('Asia/Shanghai')).date()
        if (payload['scan_from'] != catalog['companies'][symbol]['public_scan_from']
                or not start <= end < today or (end-start).days + 1 > 93):
            raise ValueError('BOUNDED_ELAPSED_PUBLIC_WINDOW_REQUIRED')
        ref = payload['previous_update_binding']
        if ref is not None:
            original_path = self._raw_binding(ref)
            relative = original_path.relative_to(self.base).parts
            if len(relative) != 4 or relative[1] != 'attempts' or relative[3] != 'result.json':
                raise ValueError('PREVIOUS_UPDATE_MUST_BE_COMPLETED_TASK_OUTPUT')
            prior_spec, prior_state, _ = self._load(relative[0])
            if prior_spec['operation'] != OP or prior_state['status'] != 'SUCCEEDED':
                raise ValueError('PREVIOUS_UPDATE_MUST_BE_COMPLETED_TASK_OUTPUT')
            manifest = self._verify_manifest(prior_spec, prior_state['output_manifest'])
            if manifest['artifacts'][0] != ref:
                raise ValueError('PREVIOUS_UPDATE_MUST_BE_COMPLETED_TASK_OUTPUT')
            previous = self._bound(ref)
            value = previous.get('result', {})
            if (previous.get('operation') != OP or value.get('symbol') != symbol
                    or value.get('scan_from') != payload['scan_from']
                    or value.get('scan_to', '') > payload['scan_to']
                    or value.get('coverage_verified') is not True):
                raise ValueError('PREVIOUS_PUBLIC_UPDATE_IDENTITY_INVALID')
            for item in previous.get('artifact_bindings', []):
                self._raw_binding(item)
        return payload

    def _validate_payload(self, symbol, operation, payload):
        return self._validate_public(symbol, payload) if operation == OP else super()._validate_payload(symbol, operation, payload)

    def _view(self, spec, state, binding, now):
        if spec['operation'] != OP:
            return super()._view(spec, state, binding, now)
        result = deepcopy(state)
        native = state['status']
        status = {'SUCCEEDED': state.get('outcome', 'SUCCESS'),
                  'WAITING_EVIDENCE': 'BLOCKED'}.get(native, native)
        resume = native in {'QUEUED', 'RUNNING'} and state.get('worker_session') != _SESSION
        if resume:
            status = 'BLOCKED'
        _, current_failure, current_reason = self._check(spec, now)
        result.update(current_validation='UNASSESSABLE' if current_failure else 'VERIFIED',
                      current_validation_reason=current_reason, currently_consumable=False)
        if current_failure and native == 'SUCCEEDED':
            status = 'BLOCKED'
        if state.get('output_manifest') and native != 'CANCELLED' and not current_failure:
            try:
                manifest = self._verify_manifest(spec, state['output_manifest'])
                result['result_binding'] = deepcopy(manifest['artifacts'][0])
                result['result'] = self._bound(manifest['artifacts'][0])
                result['currently_consumable'] = native == 'SUCCEEDED'
            except (ValueError, OSError, KeyError, TypeError):
                status = 'FAILED'
                result['error_code'] = 'OUTPUT_MANIFEST_INVALID'
                result.update(current_validation='UNASSESSABLE',
                              current_validation_reason='OUTPUT_MANIFEST_INVALID')
        result.update(status=status, native_status=native, persisted_status=native,
            record_binding=deepcopy(binding), input_binding=self._binding(self._directory(spec['task_id']) / 'input.json'),
            operation=spec['operation'], symbol=spec['symbol'], resume_required=resume,
            progress=None, completed_steps=sum(x['status'] == 'SUCCESS' for x in state['steps']),
            total_steps=len(STEPS), native_metadata=dict(schema_version=VERSION,
                execution='NATIVE_ORIGIN_SERVICE', new_llm_calls=0, approval_changed=False),
            parent=deepcopy(spec.get('parent')), formal_eligibility=False, action='no_order')
        terminal = native in {'SUCCEEDED', 'FAILED', 'WAITING_EVIDENCE', 'CANCELLED'}
        started = state.get('started_at')
        finished = state.get('updated_at') if terminal else None
        duration, duration_basis = None, 'UNKNOWN_START_TIME'
        if started is not None:
            try:
                start_clock = datetime.fromisoformat(started)
                end_clock = datetime.fromisoformat(finished) if finished else now
                if (start_clock.utcoffset() is not None and end_clock.utcoffset() is not None
                        and end_clock >= start_clock):
                    duration = (end_clock - start_clock).total_seconds()
                    duration_basis = ('TERMINAL_VERSION_UPDATED_AT_MINUS_STARTED_AT' if terminal
                                      else 'OBSERVED_AT_MINUS_STARTED_AT')
            except (ValueError, TypeError):
                pass  # Unknown historical clocks remain unknown, not inferred.
        current_step = next((row['name'] for row in state['steps']
                             if row['status'] in {'RUNNING', 'FAILED'}), None)
        warnings = []
        if state.get('outcome') == 'PARTIAL':
            warnings.append('NATIVE_PARTIAL_RESULT')
        if result['current_validation'] == 'UNASSESSABLE':
            warnings.append('CURRENT_VALIDATION_UNASSESSABLE_HISTORY_PRESERVED')
        if started is None and state.get('attempts', 0):
            warnings.append('HISTORICAL_STARTED_AT_UNKNOWN')
        error = result.get('error_code') or result['current_validation_reason']
        source_refs = [dict(role=key, **deepcopy(value))
                       for key, value in spec['payload'].items()
                       if key.endswith('_binding') and isinstance(value, dict)
                       and set(value) == {'path', 'sha256'}]
        result.update(run_id=state.get('run_id'), module_id=OPERATION_MODULES[spec['operation']],
            module_version=spec['mode'], module_version_basis='TRANSPARENT_OPERATION_CONTRACT',
            started_at=started, finished_at=finished,
            finished_at_basis='TERMINAL_VERSION_UPDATED_AT' if terminal else None,
            duration_seconds=duration, duration_basis=duration_basis,
            current_step=current_step, error={'code': error} if error else None,
            warnings=warnings, retry_allowed=native in {'FAILED', 'WAITING_EVIDENCE', 'CANCELLED'},
            retry_basis='NEW_TASK_ID_REVALIDATES_INPUT_NOT_AUTOMATIC_SUCCESS',
            source_refs=source_refs, input_refs=[deepcopy(result['input_binding'])])
        return result

    def create(self, *, symbol, operation, payload, request_key, timeout_seconds=300,
               now=None, actor_context=None, _parent=None):
        if operation != OP and not self._distribution_e1(operation, payload):
            return super().create(symbol=symbol, operation=operation, payload=payload, request_key=request_key, timeout_seconds=timeout_seconds, now=now, actor_context=actor_context, _parent=_parent)
        from .long_term_review_v1 import LongTermReview
        if LongTermReview(self.root)._state(symbol)['status'] != 'ACTIVE':
            raise ValueError('ACTIVE_LONG_TERM_MEMBER_REQUIRED')
        now = base._now(now)
        if (not isinstance(symbol, str) or not re.fullmatch('[0-9]{6}', symbol)
                or not isinstance(request_key, str) or not 1 <= len(request_key) <= 128
                or type(timeout_seconds) is not int or not 1 <= timeout_seconds <= 1800):
            raise ValueError('INVALID_TASK_IDENTITY_OR_TIMEOUT')
        source_contract = _source_contract(operation)
        actor = _actor_context(operation, actor_context)
        payload = self._validate_payload(symbol, operation, deepcopy(payload))
        task_id = 'rt-' + base._hash(request_key.encode('utf-8'))[:32]
        spec = dict(schema_version=base.VERSION, task_id=task_id, symbol=symbol,
            mode=VERSION, operation=operation, payload=payload, timeout_seconds=timeout_seconds,
            implementation_sha256=_identity(), action='no_order', parent=deepcopy(_parent),
            actor_context=actor, source_contract=source_contract)
        if operation == 'VALUE_RESEARCH_REFRESH':
            spec['refresh_source_binding'] = self._refresh_source() if payload['source_mode'] == 'RETAINED' else None
        _verify_source_contract(source_contract)
        directory = self._directory(task_id)
        with self._lock(directory):
            if (directory / 'input.json').exists():
                old, state, binding = self._load(task_id)
                if old != spec:
                    raise ValueError('IMMUTABLE_REQUEST_KEY_CONFLICT')
                return self._view(old, state, binding, now)
            write_new_bytes(directory / 'input.json', base._bytes(spec))
            state = dict(status='QUEUED', attempts=0, created_at=now.isoformat(),
                worker_session=_SESSION, steps=[dict(name=s, status='QUEUED') for s in STEPS],
                output_manifest=None, error_code=None, new_llm_calls=0,
                action='no_order', formal_eligibility=False)
            state, binding = self._save(spec, state, None, now)
            return self._view(spec, state, binding, now)

    def _execute(self, spec, attempt):
        """Isolate native IO; timeout preserves raw logs/artifacts, no request cancellation."""
        if spec['operation'] != OP and not self._distribution_e1(spec['operation'], spec['payload']):
            return super()._execute(spec, attempt)
        input_path = self._directory(spec['task_id']) / 'input.json'
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONIOENCODING='utf-8')
        env['PYTHONPATH'] = str(Path(__file__).resolve().parents[3]) + os.pathsep + env.get('PYTHONPATH', '')
        with (attempt / 'stdout.log').open('xb') as out, (attempt / 'stderr.log').open('xb') as err:
            process = subprocess.Popen([sys.executable, '-B', '-m', __name__,
                str(self.root), str(input_path), str(attempt)], stdout=out, stderr=err, env=env)
            deadline = time.monotonic() + spec['timeout_seconds']
            try:
                while True:
                    try:
                        with self._lock(self._directory(spec['task_id'])):
                            _, persisted, _ = self._load(spec['task_id'])
                    except base.LockTimeout:
                        persisted = None  # a concurrent read/control owns this short lock
                    if persisted is not None and persisted['status'] == 'CANCELLED':
                        raise base._Cancelled('NATIVE_CANCELLED')
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise TimeoutError('NATIVE_ATTEMPT_TIMEOUT')
                    try:
                        process.wait(timeout=min(0.25, remaining))
                        break
                    except subprocess.TimeoutExpired:
                        continue
            finally:
                # Only this owned child handle. Never enumerate/kill arbitrary PIDs.
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=1)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait()
        if process.returncode:
            raise RuntimeError('NATIVE_WORKER_FAILED')
        return json.loads((attempt / 'native-result.json').read_bytes())


def _worker(root, input_path, attempt):
    from .long_term_public_update_v1 import run_update
    service = PublicUpdateTaskService(Path(root))
    path = require_inside(service.base, Path(input_path), 'public update input')
    spec = json.loads(path.read_bytes())
    is_e1 = service._distribution_e1(spec['operation'], spec['payload'])
    if (spec['operation'] != OP and not is_e1) or path != service._directory(spec['task_id']) / 'input.json':
        raise ValueError('EXACT_PUBLIC_UPDATE_TASK_REQUIRED')
    _, invalid, reason = service._check(spec, base._now())
    if invalid:
        raise ValueError(reason)
    attempt = require_inside(service._directory(spec['task_id']) / 'attempts', Path(attempt), 'owned attempt')
    payload = spec['payload']
    if is_e1:
        from .parent_owner_distribution_update_v1 import build_parent_owner_distribution_update
        update, revised = service._registered_e1_inputs(spec['symbol'], payload['update_binding'])
        built = build_parent_owner_distribution_update(root=service.root,
            predecessor_binding=update['predecessor_binding'], successor_spec_binding=revised,
            change_binding=update['change_binding'], output_dir=attempt / 'e1-recompilation',
            now=base._now())
        envelope = dict(operation=E1, outcome='SUCCESS', result=built['update'],
            artifact_bindings=[payload['update_binding'], built['update_binding'],
                built['update']['predecessor_binding'], built['update']['successor_binding']],
            action='no_order', formal_eligibility=False, current_published=False,
            approval_changed=False, new_llm_calls=0)
        _, invalid, reason = service._check(spec, base._now())
        if invalid:
            raise ValueError(reason)
        write_new_bytes(attempt / 'native-result.json', base._bytes(envelope))
        return
    previous = service._bound(payload['previous_update_binding'])['result'] if payload['previous_update_binding'] else None
    company = service._bound(payload['catalog_binding'])['companies'][spec['symbol']]
    with old._refresh_public_io(service, spec, attempt):
        result = run_update(root=service.root, symbol=spec['symbol'], issuer_name=company['name'],
            start=date.fromisoformat(payload['scan_from']), end=date.fromisoformat(payload['scan_to']),
            output_dir=attempt / 'public-update', previous=previous)
    artifacts = [{k:r[k] for k in ('path','sha256')} for r in result.get('source_bindings', [])]
    if result.get('observation_binding'):
        artifacts.append(result['observation_binding'])
        observation = service._bound(result['observation_binding'])
        artifacts.append(observation['scan_binding'])
    envelope = dict(operation=OP, outcome='PARTIAL' if result.get('coverage_verified') else 'BLOCKED',
        result=result, artifact_bindings=artifacts, action='no_order', formal_eligibility=False,
        current_published=False, approval_changed=False, new_llm_calls=0)
    _, invalid, reason = service._check(spec, base._now())
    if invalid:
        raise ValueError(reason)
    write_new_bytes(attempt / 'native-result.json', base._bytes(envelope))


if __name__ == '__main__':
    _worker(*sys.argv[1:])
