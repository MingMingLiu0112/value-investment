"""Offline orchestration tests: no real collector or network is executed."""
from concurrent.futures import CancelledError
from copy import deepcopy
from datetime import date, timedelta
import hashlib
import json
import socket

import pytest

from value_investment_agent.application.research import long_term_public_update_v1 as mod

START = date(2026, 1, 1)
END = date(2026, 1, 31)


@pytest.fixture(autouse=True)
def forbid_network(monkeypatch):
    def denied(*args, **kwargs):
        raise AssertionError('NETWORK_FORBIDDEN_IN_OFFLINE_TEST')
    monkeypatch.setattr(socket.socket, 'connect', denied)
    monkeypatch.setattr(socket, 'create_connection', denied)


@pytest.fixture
def harness(tmp_path, monkeypatch):
    rows = []
    calls = []

    def save(path, value):
        raw = json.dumps(value).encode()
        path.write_bytes(raw)
        return {'path': path.relative_to(tmp_path).as_posix(),
                'sha256': hashlib.sha256(raw).hexdigest()}

    def collect(**kwargs):
        calls.append(kwargs)
        assert kwargs['retain_raw_index'] is True
        archive = kwargs['output_dir']
        archive.mkdir(parents=True)
        scan = save(archive / 'event-scan.json', {'announcements': deepcopy(rows)})
        observation = {'scan_binding': scan, 'source_bindings': [],
                       'scan_from': kwargs['start'].isoformat(), 'scan_to': kwargs['end'].isoformat()}
        save(archive / 'observation.json', observation)
        return observation

    verified = []

    def verify(root, observation, **kwargs):
        verified.append(kwargs)
        assert observation['scan_from'] == kwargs['required_from'].isoformat()
        assert observation['scan_to'] == kwargs['required_to'].isoformat()
        return {'coverage_status': 'COMPLETE'}

    monkeypatch.setattr(mod, 'collect_daily_event_observation', collect)
    monkeypatch.setattr(mod, 'verify_retained_event_coverage', verify)

    def run(previous=None, **overrides):
        args = dict(root=tmp_path, symbol='600887', issuer_name='伊利', start=START,
                    end=END, output_dir=tmp_path / 'runtime' / str(len(calls)), previous=previous)
        args.update(overrides)
        return mod.run_update(**args)

    return rows, calls, verified, run


def announcement(identity='1'):
    url = 'https://static.cninfo.com.cn/finalpage/2026-01-02/a.PDF'
    return dict(announcement_id=identity, title='季度报告', published_at='2026-01-02T00:00:00+08:00',
                source_url=url, evidence_refs=[dict(id='cninfo:' + identity, path='runtime/a.pdf',
                                                   sha256='a' * 64, source_url=url)])


def test_new_unchanged_and_extending_window(harness):
    rows, calls, verified, run = harness
    rows.append(announcement())
    first = run()
    assert first['classification'] == 'NEW_DISCLOSURES_REVIEW_REQUIRED'
    assert first['new_count'] == 1 and first['changed_count'] == 0
    assert first['e1_recomputed'] is False and first['model_cost_cny'] == 0
    assert first['action'] == 'no_order'
    assert first['observation_basis'] == 'FIRST_OBSERVATION'
    assert first['new_count_basis'] == 'FIRST_OBSERVED_NOT_PUBLICATION_DATE'
    assert calls[0]['output_dir'].name == 'observation'
    saved = deepcopy(first)
    rows[0]['evidence_refs'][0]['path'] = 'runtime/another-archive/a.pdf'
    second = run(first, end=END + timedelta(days=1))
    assert second['classification'] == 'NO_NEW_DISCLOSURES'
    assert second['observation_basis'] == 'PREVIOUS_VERIFIED_WINDOW'
    assert second['announcements'][0]['change'] == 'UNCHANGED'
    assert first == saved
    assert len(verified) == 3


@pytest.mark.parametrize('field', ['title', 'published_at', 'source_url', 'sha256'])
def test_same_id_changed_content_requires_review(harness, field):
    rows, _, _, run = harness
    rows.append(announcement())
    first = run()
    if field == 'sha256':
        rows[0]['evidence_refs'][0][field] = 'b' * 64
    else:
        rows[0][field] += 'changed'
    result = run(first)
    assert result['classification'] == 'NEW_DISCLOSURES_REVIEW_REQUIRED'
    assert result['changed_count'] == 1
    assert 'ANNOUNCEMENT_CONTENT_CHANGED' in result['reason_codes']


def test_missing_is_not_no_change(harness):
    rows, _, _, run = harness
    rows.append(announcement())
    first = run()
    rows.clear()
    result = run(first)
    assert result['classification'] == 'NEW_DISCLOSURES_REVIEW_REQUIRED'
    assert result['missing_announcement_ids'] == ['1']
    assert result['previous'] == first


def test_verified_empty_window(harness):
    result = harness[3]()
    assert result['classification'] == 'NO_NEW_DISCLOSURES'
    assert result['coverage_verified'] is True
    assert result['new_count'] == result['changed_count'] == 0


@pytest.mark.parametrize('field,value', [('schema_version', 'wrong'), ('symbol', '000568'),
    ('scan_from', '2025-12-31'), ('scan_to', '2026-02-01'), ('coverage_verified', False),
    ('classification', 'BLOCKED')])
def test_previous_contract_rejected_before_collection(harness, field, value):
    _, calls, _, run = harness
    first = run()
    first[field] = value
    result = run(first)
    assert result['classification'] == 'BLOCKED'
    assert result['reason_codes'][0] == 'PREVIOUS_INVALID'
    assert len(calls) == 1
    assert result['previous'] == first


@pytest.mark.parametrize('overrides', [dict(symbol='６００８８７'), dict(symbol='60088'),
    dict(symbol='6008877'), dict(symbol='60088a'), dict(symbol=600887), dict(symbol=None),
    dict(issuer_name=''),
    dict(end=START - timedelta(days=1)), dict(end=START + timedelta(days=93)),
    dict(start='2026-01-01'), dict(end=date(2099, 1, 1))])
def test_invalid_inputs_never_collect(harness, overrides):
    _, calls, _, run = harness
    assert run(**overrides)['classification'] == 'BLOCKED'
    assert not calls


def test_93_day_boundary(harness):
    assert harness[3](end=START + timedelta(days=92))['coverage_verified'] is True


def test_symbol_scope_is_owned_by_caller(harness):
    assert harness[3](symbol='600519')['coverage_verified'] is True


@pytest.mark.parametrize('target,exception', [('collect_daily_event_observation', OSError('offline')),
    ('verify_retained_event_coverage', ValueError('hash mismatch'))])
def test_failures_preserve_previous_without_empty_coverage(harness, monkeypatch, target, exception):
    rows, _, _, run = harness
    rows.append(announcement())
    previous = run()
    def fail(*args, **kwargs):
        raise exception
    monkeypatch.setattr(mod, target, fail)
    result = run(previous)
    assert result['classification'] == 'BLOCKED'
    assert result['coverage_verified'] is False
    assert result['new_count'] is None and result['changed_count'] is None
    assert result['previous'] == previous


@pytest.mark.parametrize('error', [CancelledError(), KeyboardInterrupt()])
def test_cancellation_propagates(harness, monkeypatch, error):
    def cancel(**kwargs):
        raise error
    monkeypatch.setattr(mod, 'collect_daily_event_observation', cancel)
    with pytest.raises(type(error)):
        harness[3]()


def test_tampered_previous_projection(harness):
    rows, calls, _, run = harness
    rows.append(announcement())
    previous = run()
    previous['announcements'][0]['title'] = 'forged'
    assert run(previous)['classification'] == 'BLOCKED'
    assert len(calls) == 1


def test_coverage_failure_prevents_diff(harness, monkeypatch):
    rows, _, _, run = harness
    rows.append(announcement())
    monkeypatch.setattr(mod, 'verify_retained_event_coverage', lambda *a, **k: {'coverage_status': 'INCOMPLETE'})
    result = run()
    assert result['classification'] == 'BLOCKED'
    assert result['announcements'] == [] and result['new_count'] is None


def test_new_id_alongside_existing_and_second_company(harness):
    rows, _, _, run = harness
    rows.append(announcement())
    previous = run(symbol='000568')
    rows.append(announcement('2'))
    result = run(previous, symbol='000568')
    assert result['new_count'] == 1 and result['changed_count'] == 0
    assert [row['change'] for row in result['announcements']] == ['UNCHANGED', 'NEW']


def test_previous_hash_failure(harness):
    _, calls, _, run = harness
    previous = run()
    previous['observation_binding']['sha256'] = '0' * 64
    result = run(previous)
    assert result['reason_codes'][0] == 'PREVIOUS_INVALID'
    assert len(calls) == 1


def test_current_verification_failure_after_previous_passes(harness, monkeypatch):
    rows, calls, verified, run = harness
    rows.append(announcement())
    previous = run()
    original = mod.verify_retained_event_coverage
    def verify(*args, **kwargs):
        if len(calls) == 2:
            raise ValueError('current original corrupt')
        return original(*args, **kwargs)
    monkeypatch.setattr(mod, 'verify_retained_event_coverage', verify)
    result = run(previous)
    assert result['reason_codes'][0] == 'COVERAGE_VERIFICATION_FAILED'
    assert result['previous'] == previous
    assert result['coverage_verified'] is False and result['new_count'] is None


def test_output_outside_runtime_rejected(harness, tmp_path):
    _, calls, _, run = harness
    assert run(output_dir=tmp_path / 'outside')['classification'] == 'BLOCKED'
    assert not calls
