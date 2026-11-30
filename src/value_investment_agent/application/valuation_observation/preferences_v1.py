"""Manual observation stars; no portfolio or admission mutation."""
from datetime import datetime, timezone
import json
from .read_model_v1 import ObservationReadModel


def preferences(project):
    repo = ObservationReadModel(project).repo
    return repo.read('preferences.json') if repo.exists('preferences.json') else {'favorites': [], 'updated_at': None, 'origin': 'USER_MANUAL'}


def set_favorite(project, value):
    if set(value) != {'entity_id', 'starred'} or type(value['starred']) is not bool:
        raise ValueError('INVALID_FAVORITE_INPUT')
    repo = ObservationReadModel(project).repo
    cfg = json.loads((repo.project / 'config/industry-representatives-v2.json').read_text(encoding='utf-8-sig'))
    allowed = {i['industry_id'] for i in cfg['industries']}
    allowed.update(r['stock_id'] for i in cfg['industries'] for r in i['representatives'])
    old = preferences(project)
    # Existing manually retained objects remain removable even after configuration changes.
    if value['entity_id'] not in allowed and value['entity_id'] not in old['favorites']:
        raise ValueError('UNKNOWN_OBSERVATION_ENTITY')
    with repo.lock('observation-preferences'):
        old = preferences(project)
        selected = set(old['favorites'])
        if value['starred']:
            selected.add(value['entity_id'])
        else:
            selected.discard(value['entity_id'])
        result = dict(old, favorites=sorted(selected), updated_at=datetime.now(timezone.utc).isoformat(), origin='USER_MANUAL')
        repo.replace('preferences.json', result)
        return result
