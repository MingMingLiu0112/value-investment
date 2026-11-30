"""Offline replay of official A-share listing dates; no live provider calls."""
import hashlib
import io
import json
from pathlib import Path

import pytest
from openpyxl import Workbook

from value_investment_agent.infrastructure.valuation_observation.providers_v1 import PublicProviders
from value_investment_agent.infrastructure.valuation_observation.stock_components_v1 import parse_official_listing
from test_valuation_observation_financial_context import SELECTED


@pytest.fixture
def official_archive(tmp_path):
    folder=tmp_path/'runtime/daily-marketwide/test-only-archive'
    originals=folder/'official-raw'; originals.mkdir(parents=True)
    sources=[]
    for exchange in ['SSE','SZSE']:
        ids=[s.split(':')[1] for s in SELECTED if s.startswith(exchange+':')]
        if exchange=='SSE':
            body=json.dumps(dict(result=[dict(A_STOCK_CODE=code,SEC_NAME_CN='TEST_ONLY',LIST_DATE='2001-08-27',ESTABLISH_DATE='1990-01-01') for code in ids],pageHelp=dict(total=len(ids)))).encode()
            url='https://query.sse.com.cn/sseQuery/commonQuery.do?STOCK_TYPE=1&sqlId=COMMON_SSE_CP_GPJCTPZ_GPLB_GP_L'
            label='SSE_1'
        else:
            wb=Workbook();ws=wb.active
            ws.append(['板块','A股代码','A股简称','A股上市日期','成立日期'])
            for code in ids:ws.append(['创业板' if code.startswith('3') else '主板',code,'TEST_ONLY','2020-09-28','1990-01-01'])
            buf=io.BytesIO();wb.save(buf);wb.close();body=buf.getvalue()
            url='https://www.szse.cn/api/report/ShowReport?SHOWTYPE=xlsx&CATALOGID=1110&TABKEY=tab1';label='SZSE_A'
        sha=hashlib.sha256(body).hexdigest();path=originals/(sha+'.bin');path.write_bytes(body)
        sources.append(dict(label=label,url=url,http_status=200,sha256=sha,local_path=str(path),fetched_at='2026-11-10T08:51:04+00:00'))
    manifest=folder/'official-universe.json'
    manifest.write_text(json.dumps(dict(sources=sources,records=[dict(symbol='600519',listed_on='1990-01-01')])) ,encoding='utf-8')
    return tmp_path,manifest,sources


def test_all_35_listing_dates_replay_originals_without_network(official_archive,monkeypatch):
    root,manifest,sources=official_archive
    p=PublicProviders(root)
    def forbidden(*a,**kw):pytest.fail('Verified official originals must prevent all network requests')
    monkeypatch.setattr(p,'_get',forbidden)
    before={str(x):x.stat().st_mtime_ns for x in root.rglob('*') if x.is_file()}
    for entity in SELECTED:
        value=p.stock_listing(entity)
        assert value['listing_date']==('2001-08-27' if entity.startswith('SSE:') else '2020-09-28')
        assert value['status']=='OFFICIAL_ARCHIVED' and value['pit'] is False
        assert value['current_membership_verified'] is False
        assert value['source_refs'][0]['manifest_sha256']==hashlib.sha256(manifest.read_bytes()).hexdigest()
        assert value['source_field']==('LIST_DATE' if entity.startswith('SSE:') else 'A股上市日期')
    assert p.requests_used==0
    assert before=={str(x):x.stat().st_mtime_ns for x in root.rglob('*') if x.is_file()}


def test_relocated_original_uses_recorded_existing_path(official_archive,monkeypatch):
    root,manifest,sources=official_archive
    source=sources[0];original=Path(source['local_path']);external=root/'retained-source.bin';original.rename(external)
    source['local_path']=str(external)
    manifest.write_text(json.dumps(dict(sources=sources)),encoding='utf8')
    p=PublicProviders(root)
    monkeypatch.setattr(p,'_get',lambda *a,**k:pytest.fail('Must replay recorded source path'))
    value=p.stock_listing('SSE:600519')
    assert value['source_refs'][0]['local_path']==str(external.resolve())


@pytest.mark.parametrize('failure',['hash','host','field','missing'])
def test_invalid_archive_cannot_supply_listing_but_valid_push2_can(official_archive,monkeypatch,failure):
    root,manifest,sources=official_archive
    source=sources[0];path=Path(source['local_path'])
    if failure=='hash':path.write_bytes(b'tampered')
    elif failure=='host':source['url']=source['url'].replace('query.sse.com.cn','example.com')
    elif failure=='missing':path.unlink()
    else:
        d=json.loads(path.read_bytes())
        for row in d['result']:row['ESTABLISH_DATE']=row.pop('LIST_DATE')
        body=json.dumps(d).encode();path.write_bytes(body);source['sha256']=hashlib.sha256(body).hexdigest()
    manifest.write_text(json.dumps(dict(sources=sources)),encoding='utf8')
    p=PublicProviders(root);calls=[]
    def fallback(url,params):
        calls.append(url)
        return json.dumps(dict(rc=0,data=dict(f57='600519',f189=20010827))).encode(),dict(sha256='TEST_ONLY')
    monkeypatch.setattr(p,'_get',fallback)
    value=p.stock_listing('SSE:600519')
    assert value['listing_date']=='2001-08-27' and value['status']=='SOURCE_REPORTED'
    assert value['archive_gaps'] and len(calls)==1


@pytest.mark.parametrize('change',[dict(security_type='B股'),dict(exchange='SZSE'),dict(listed_on='2027-01-01')])
def test_official_listing_rejects_wrong_security_and_future_date(change):
    row=dict(symbol='600519',exchange='SSE',security_type='A股',listed_on='2001-08-27');row.update(change)
    with pytest.raises(ValueError):
        parse_official_listing('SSE:600519',row,[dict(fetched_at='2026-11-10T08:51:04+00:00')])

def test_duplicate_archives_parse_szse_only_once(official_archive, monkeypatch):
    root, manifest, sources = official_archive
    from value_investment_agent import official_universe
    calls=[]; original=official_universe.parse_szse
    def counted(body):
        calls.append(1)
        return original(body)
    monkeypatch.setattr(official_universe,'parse_szse',counted)
    for n in range(20):
        folder=root/'runtime/daily-marketwide'/('copy-'+str(n));folder.mkdir()
        (folder/'official-universe.json').write_text(manifest.read_text(encoding='utf8'),encoding='utf8')
    provider=PublicProviders(root)
    monkeypatch.setattr(provider,'_get',lambda *a,**k:pytest.fail('Unexpected network'))
    for entity in SELECTED:
        if entity.startswith('SZSE:'): assert provider.stock_listing(entity)['listing_date']=='2020-09-28'
    assert len(calls)==1


def test_newest_observation_wins_as_complete_batch_not_directory_order(official_archive,monkeypatch):
    root,manifest,sources=official_archive
    newer=json.loads(json.dumps(sources[0])); newer['fetched_at']='2026-11-11T08:51:04+00:00'
    body=json.dumps(dict(result=[dict(A_STOCK_CODE='600519',SEC_NAME_CN='TEST_ONLY',LIST_DATE='2001-08-28')],pageHelp=dict(total=1))).encode()
    newer['sha256']=hashlib.sha256(body).hexdigest()
    path=root/'newer.bin';path.write_bytes(body);newer['local_path']=str(path)
    folder=root/'runtime/daily-marketwide/aaa-newest';folder.mkdir()
    (folder/'official-universe.json').write_text(json.dumps(dict(sources=[newer])),encoding='utf8')
    provider=PublicProviders(root)
    value,errors=provider._archived_official_listing('SSE:600519')
    assert value['listing_date']=='2001-08-28'
    assert provider._archived_official_listing('SSE:600036')[0] is None  # No older-batch hole filling.
    assert value['source_refs'][0]['sha256']==newer['sha256']


def test_conflicting_latest_batch_rejected_atomically_with_exact_error(official_archive):
    root,manifest,sources=official_archive
    newer=json.loads(json.dumps(sources[0]));newer['fetched_at']='2026-11-11T08:51:04+00:00'
    body=json.dumps(dict(result=[dict(A_STOCK_CODE='600519',SEC_NAME_CN='TEST_ONLY',LIST_DATE=d) for d in ['2001-08-27','2001-08-28']],pageHelp=dict(total=2))).encode()
    newer['sha256']=hashlib.sha256(body).hexdigest()
    path=root/'conflict.bin';path.write_bytes(body);newer['local_path']=str(path)
    folder=root/'runtime/daily-marketwide/new-conflict';folder.mkdir()
    (folder/'official-universe.json').write_text(json.dumps(dict(sources=[newer])),encoding='utf8')
    value,errors=PublicProviders(root)._archived_official_listing('SSE:600519')
    assert value['listing_date']=='2001-08-27'
    error=next(e for e in errors if e.get('sha256')==newer['sha256'])
    assert 'DATE_CONFLICT' in error['reason']
    assert error['local_path']==str(path)
    assert value['archive_gaps']==errors
