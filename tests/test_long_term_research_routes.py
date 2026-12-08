from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from value_investment_agent.presentation.web_api.long_term_research_routes import register_long_term_research_routes, BASE
from value_investment_agent.presentation.web_api.local_auth import LocalOperatorSession
from test_long_term_review_v1 import root, native


def test_real_route_auth_read_and_refresh(root):
    api=FastAPI();calls=[]
    @api.get('/api/v1/first-research-inputs/{symbol}')
    def current(symbol:str):
        calls.append(symbol);return JSONResponse(native(symbol))
    session=LocalOperatorSession(bootstrap_secret='TEST_ONLY')
    register_long_term_research_routes(api,project=root,sessions=session,port=8791)
    with TestClient(api,base_url='http://127.0.0.1:8791',client=('127.0.0.1',51000)) as c:
        c.headers.update({'origin':'http://127.0.0.1:8791'})
        assert c.get(BASE).status_code==200
        assert c.get(BASE+'/600887/history').json()['items']==[]
        assert not calls
        body=dict(status='ACTIVE',reason='TEST_ONLY',priority=1,expected_revision=0)
        assert c.post(BASE+'/600887/membership',json=body).status_code==401
        c.headers['x-local-session']=session.unlock('TEST_ONLY')
        assert c.post(BASE+'/600887/membership',json=body).status_code==200
        a=c.post(BASE+'/600887/check',json={}).json()
        assert a['classification']=='INITIAL_REVIEW'
        assert c.get(BASE+'/600887/history').json()['items'][0]['check_id']==a['check_id']
        assert len(calls)==1
        b=c.post(BASE+'/600887/check',json={}).json()
        assert b['classification']=='NO_CHANGE'
        c.headers['origin']='https://external.invalid'
        assert c.post(BASE+'/600887/check',json={}).status_code==403
        assert len(calls)==2