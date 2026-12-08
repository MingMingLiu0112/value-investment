"""Explicit local member/check writes; public reads never start research."""
import json
from fastapi import Request, BackgroundTasks
from .local_auth import authorize, LocalAuthorizationError, AUTHORIZATION_REQUIRED
from .value_workbench_routes import _reply, _body, _queries
from ...application.research.long_term_e1_handoff_v1 import LongTermE1Handoff

BASE = '/api/v1/value/long-term-research'


def register_long_term_research_routes(api, *, project, sessions, port):
    def native(symbol):
        # Invoke the already-registered production consumer, including its read
        # scope, F2 version dispatch and E1 identity checks. No HTTP self-call.
        route = next(r for r in api.routes if getattr(r, 'path', '') == '/api/v1/first-research-inputs/{symbol}')
        response = route.endpoint(symbol)
        if response.status_code != 200:
            raise ValueError('NATIVE_RESEARCH_READ_FAILED')
        return json.loads(response.body)

    def service():
        return LongTermE1Handoff(project, native)

    @api.get(BASE)
    def members(request: Request):
        try:
            _queries(request, set())
            return _reply(service().members())
        except (ValueError, OSError, KeyError) as e:
            return _reply(dict(action='no_order', reason=str(e)), 422)

    @api.get(BASE + '/{symbol}/history')
    def history(symbol: str, request: Request):
        try:
            _queries(request, set())
            return _reply(service().history(symbol))
        except (ValueError, OSError, KeyError) as e:
            return _reply(dict(action='no_order', reason=str(e)), 422)

    @api.post(BASE + '/{symbol}/{operation}')
    async def change(symbol: str, operation: str, request: Request, background: BackgroundTasks):
        try:
            authorize(request, session=sessions, port=port)
        except LocalAuthorizationError as e:
            return _reply(dict(action='no_order', reason=e.detail),
                          401 if e.code == AUTHORIZATION_REQUIRED else 403)
        try:
            _queries(request, set())
            body = await _body(request)
            if operation == 'review-update' and body == {}:
                from starlette.concurrency import run_in_threadpool
                return _reply(await run_in_threadpool(service().review_update, symbol))
            if operation == 'apply-update' and set(body) == {'check_id'}:
                from starlette.concurrency import run_in_threadpool
                import re
                if not isinstance(body['check_id'], str) or not re.fullmatch('check-[0-9a-f]{32}', body['check_id']):
                    raise ValueError('INVALID_CHANGE_REVIEW_ID')
                svc = service()
                result = await run_in_threadpool(svc.apply_update, symbol, body['check_id'])
                if result['task']['status'] == 'QUEUED':
                    background.add_task(svc.tasks.run, result['task_id'])
                return _reply(result, 202)
            if operation == 'membership':
                return _reply(service().membership(symbol, body))
            if operation == 'check' and body == {}:
                # Offload deterministic cold replay; keep event loop responsive.
                from starlette.concurrency import run_in_threadpool
                return _reply(await run_in_threadpool(service().check, symbol))
            raise ValueError('UNSUPPORTED_LONG_TERM_OPERATION')
        except (ValueError, OSError, KeyError, TypeError, RuntimeError) as e:
            return _reply(dict(action='no_order', reason=str(e)), 409)