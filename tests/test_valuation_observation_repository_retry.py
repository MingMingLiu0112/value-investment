"""Offline atomic-pointer retry tests; synthetic Windows errors are TEST_ONLY."""
import errno
import pytest
from value_investment_agent.infrastructure.valuation_observation import repository_v1 as module


def win_permission(code):
    error = PermissionError(errno.EACCES, 'TEST_ONLY transient sharing failure')
    error.winerror = code
    return error


@pytest.mark.parametrize('code', [5, 32, 33])
def test_transient_twice_then_atomic_success(tmp_path, monkeypatch, code):
    repo = module.ObservationRepository(tmp_path)
    repo.replace('task.json', {'version': 'old'})
    target = repo.root / 'task.json'
    original = target.read_bytes()
    actual_replace = module.os.replace
    calls, sleeps = [], []
    def replace(source, destination):
        calls.append(source)
        assert target.read_bytes() == original
        assert source.read_bytes() == module.encoded({'version': 'new'})
        if len(calls) <= 2:
            raise win_permission(code)
        return actual_replace(source, destination)
    monkeypatch.setattr(module.os, 'replace', replace)
    monkeypatch.setattr(module.time, 'sleep', sleeps.append)
    repo.replace('task.json', {'version': 'new'})
    assert len(calls) == 3 and len(set(calls)) == 1
    assert sleeps == [0.025, 0.05]
    assert repo.read('task.json') == {'version': 'new'}
    assert list(repo.root.iterdir()) == [target]


def test_persistent_permission_raises_without_overwriting(tmp_path, monkeypatch):
    repo = module.ObservationRepository(tmp_path)
    repo.replace('task.json', {'version': 'old'})
    target = repo.root / 'task.json'
    original = target.read_bytes()
    failure = win_permission(5)
    calls, sleeps = [], []
    def replace(source, destination):
        calls.append(source)
        raise failure
    monkeypatch.setattr(module.os, 'replace', replace)
    monkeypatch.setattr(module.time, 'sleep', sleeps.append)
    with pytest.raises(PermissionError) as caught:
        repo.replace('task.json', {'version': 'new'})
    assert caught.value is failure
    assert len(calls) == 5 and len(set(calls)) == 1
    assert sleeps == [0.025, 0.05, 0.1, 0.2]
    assert target.read_bytes() == original
    assert list(repo.root.iterdir()) == [target]


@pytest.mark.parametrize('failure', [OSError(errno.EIO, 'TEST_ONLY IO failure'),
                                     PermissionError(errno.EACCES, 'TEST_ONLY non-Windows permission'),
                                     win_permission(87)])
def test_other_errors_are_not_retried(tmp_path, monkeypatch, failure):
    repo = module.ObservationRepository(tmp_path)
    repo.replace('task.json', {'version': 'old'})
    target = repo.root / 'task.json'
    original = target.read_bytes()
    calls = []
    def replace(source, destination):
        calls.append(source)
        raise failure
    def sleep(_):
        pytest.fail('Non-transient error must not sleep or retry')
    monkeypatch.setattr(module.os, 'replace', replace)
    monkeypatch.setattr(module.time, 'sleep', sleep)
    with pytest.raises(type(failure)) as caught:
        repo.replace('task.json', {'version': 'new'})
    assert caught.value is failure
    assert len(calls) == 1
    assert target.read_bytes() == original
    assert list(repo.root.iterdir()) == [target]
