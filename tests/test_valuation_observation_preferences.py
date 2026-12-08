"""Offline manual-star persistence; no production data or account mutation."""
import json
import pytest
from value_investment_agent.application.valuation_observation.preferences_v1 import preferences, set_favorite

@pytest.fixture
def project(tmp_path):
    (tmp_path/'config').mkdir()
    (tmp_path/'config/industry-representatives-v2.json').write_text(json.dumps({'industries':[{'industry_id':'SW2021:L1:480000','representatives':[{'stock_id':'SSE:600036'}]}]}),encoding='utf-8')
    return tmp_path

def test_read_empty_is_readonly_and_manual_star_persists(project):
    assert preferences(project)['favorites']==[]
    assert not (project/'runtime').exists()
    assert set_favorite(project,{'entity_id':'SSE:600036','starred':True})['favorites']==['SSE:600036']
    assert preferences(project)['favorites']==['SSE:600036']
    set_favorite(project,{'entity_id':'SW2021:L1:480000','starred':True})
    assert len(preferences(project)['favorites'])==2
    set_favorite(project,{'entity_id':'SSE:600036','starred':False})
    assert preferences(project)['favorites']==['SW2021:L1:480000']

@pytest.mark.parametrize('value',[{'entity_id':'SSE:600036','starred':'false'},{'entity_id':'../secret','starred':True},{'entity_id':'SSE:600036','starred':True,'approve':True},{}])
def test_invalid_star_cannot_mutate(project,value):
    with pytest.raises(ValueError): set_favorite(project,value)
    assert preferences(project)['favorites']==[]

def test_api_preferences_are_read_only_without_auth_and_reject_write(project):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from value_investment_agent.presentation.web_api.valuation_observation_routes import register_valuation_observation_routes
    app=FastAPI()
    register_valuation_observation_routes(app,project=project,sessions=None,port=8001)
    client=TestClient(app)
    response=client.get('/api/v1/valuation-observation/preferences')
    assert response.status_code==200
    assert response.json()['data']['favorites']==[]
    assert client.post('/api/v1/valuation-observation/preferences',json={'entity_id':'SSE:600036','starred':True}).status_code in (401,403)
    assert not (project/'runtime').exists()

def test_real_selection_board_reads_identities_without_runtime_writes(tmp_path):
    from pathlib import Path
    from fastapi import FastAPI
    from fastapi.testclient import TestClient
    from value_investment_agent.presentation.web_api.valuation_observation_routes import register_valuation_observation_routes
    cfg=tmp_path/'config';cfg.mkdir()
    source=Path(__file__).parents[1]/'config/industry-representatives-v2.json'
    (cfg/source.name).write_bytes(source.read_bytes())
    app=FastAPI();register_valuation_observation_routes(app,project=tmp_path,sessions=None,port=8001)
    client=TestClient(app)
    response=client.get('/api/v1/valuation-observation/board?window_years=8')
    assert response.status_code==200
    data=response.json()['data']
    assert len(data['tiles'])==31
    assert sum(len(i['representatives']) for i in data['tiles'])==35
    assert data['coverage']['stocks']['with_current_pe']==0
    assert not (tmp_path/'runtime').exists()
    assert client.get('/api/v1/valuation-observation/board?window_years=7').status_code==422
