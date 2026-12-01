"""Public read-only observation API and explicitly authorized background jobs."""
from fastapi import BackgroundTasks, FastAPI, Request
from fastapi.responses import JSONResponse
from ...application.valuation_observation.read_model_v1 import ObservationReadModel
from ...application.valuation_observation.task_v1 import ObservationTasks
from .local_auth import authorize, LocalAuthorizationError, AUTHORIZATION_REQUIRED


def register_valuation_observation_routes(api: FastAPI, *, project, sessions, port):
    view = ObservationReadModel(project)
    tasks = ObservationTasks(project)
    prefix = '/api/v1/valuation-observation'

    def response(data=None, status=200, error=None):
        body = dict(schema_version='valuation_observation.v1', action='no_order', formal_eligibility=False, data=data)
        if error:
            body.update(status='ERROR', detail=error, error=dict(code=error, message=error, retryable=status in (409,503)))
        return JSONResponse(body, status_code=status, headers={'Cache-Control':'no-store'})

    def call(fn):
        try:
            return response(fn())
        except FileNotFoundError:
            return response(status=404, error='ARTIFACT_NOT_FOUND')
        except (ValueError, KeyError, TypeError) as exc:
            return response(status=422, error=str(exc)[:400])
        except RuntimeError as exc:
            return response(status=409, error=str(exc)[:400])

    def denied(request):
        try:
            authorize(request, session=sessions, port=port)
        except LocalAuthorizationError as error:
            return response(status=401 if error.code==AUTHORIZATION_REQUIRED else 403, error=error.code)
        return None

    @api.on_event('startup')
    def recover_vo1():
        # Startup recovery is explicit; public GET remains side-effect free.
        tasks.recover_interrupted()

    @api.get(prefix+'/board')
    def industry_board(window_years: int=8, snapshot_id: str | None=None):
        from ...application.valuation_observation.industry_board_v1 import board
        return call(lambda:board(project, years=window_years, snapshot_id=snapshot_id))

    @api.get(prefix+'/preferences')
    def observation_preferences():
        from ...application.valuation_observation.preferences_v1 import preferences
        return call(lambda:preferences(project))

    @api.post(prefix+'/preferences')
    async def observation_preferences_write(request: Request):
        error=denied(request)
        if error is not None:
            return error
        import json
        from ...application.valuation_observation.preferences_v1 import set_favorite
        raw=await request.body()
        if len(raw)>4000:
            return response(status=422,error='REQUEST_TOO_LARGE')
        try:
            payload=json.loads(raw)
        except (ValueError,TypeError):
            return response(status=422,error='INVALID_JSON')
        return call(lambda:set_favorite(project,payload))

    @api.get(prefix+'/catalog')
    def catalog():
        return call(view.catalog)

    @api.get(prefix+'/overview')
    def overview():
        return call(view.overview)

    @api.get(prefix+'/ranking')
    def ranking(snapshot_id: str | None=None):
        return call(lambda:view.section('ranking',snapshot_id))

    @api.get(prefix+'/industries')
    def industries(snapshot_id: str | None=None):
        return call(lambda:view.section('industries',snapshot_id))

    @api.get(prefix+'/indices')
    def indices(snapshot_id: str | None=None):
        return call(lambda:view.section('indices',snapshot_id))

    @api.get(prefix+'/entities/{entity_type}/{entity_id}')
    def entity(entity_type: str, entity_id: str, snapshot_id: str):
        return call(lambda:view.entity(entity_type,entity_id,snapshot_id))

    @api.get(prefix+'/entities/{entity_type}/{entity_id}/series')
    def series(entity_type: str, entity_id: str, snapshot_id: str, series_id: str,
               window_years: int=8, band_mode: str='CURRENT_WINDOW_FIXED', frequency: str='weekly'):
        if frequency!='weekly':
            return response(status=422,error='UNSUPPORTED_FREQUENCY')
        return call(lambda:view.series(entity_type,entity_id,snapshot_id,series_id,window_years,band_mode))

    @api.get(prefix+'/evidence/{evidence_id}')
    def evidence(evidence_id: str):
        return call(lambda:view.evidence(evidence_id))

    @api.get(prefix+'/tasks/{task_id}')
    def task(task_id: str, request: Request):
        error=denied(request)
        return error if error is not None else call(lambda:tasks.read(task_id))

    @api.post(prefix+'/tasks')
    async def create(request: Request, background: BackgroundTasks):
        error=denied(request)
        if error is not None:
            return error
        try:
            raw=await request.body()
            if len(raw)>12000:
                raise ValueError('REQUEST_TOO_LARGE')
            import json
            value=tasks.create(json.loads(raw))
            if value['status']=='QUEUED':
                background.add_task(tasks.run,value['task_id'])
            return response(value,202)
        except (ValueError,KeyError,TypeError) as exc:
            return response(status=422,error=str(exc)[:400])
        except RuntimeError as exc:
            return response(status=409,error=str(exc)[:400])

    @api.post(prefix+'/tasks/{task_id}/{operation}')
    def control(task_id: str, operation: str, request: Request, background: BackgroundTasks):
        error=denied(request)
        if error is not None:
            return error
        def execute():
            value=tasks.control(task_id,operation)
            if value['status']=='QUEUED':
                background.add_task(tasks.run,task_id)
            return value
        return call(execute)
