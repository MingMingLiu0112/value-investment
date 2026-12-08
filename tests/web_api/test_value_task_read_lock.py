"""Real immutable task writes and OS locks; no task recovery or native execution."""
from concurrent.futures import ThreadPoolExecutor, wait
from contextlib import contextmanager
from datetime import datetime, timezone
import threading
import time

import pytest

from value_investment_agent.application.research.transparent_task_v1 import TransparentTaskService, base
from value_investment_agent.application.portfolio.private_journal_lock import InterProcessLock
from value_investment_agent.presentation.web_api.value_workbench_routes import _task_read, _task_history
from value_investment_agent.application.research import task_state_read_lock_v1 as read_locks


def snapshot(root):
    return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns)
            for p in root.rglob("*") if p.is_file()}


@pytest.fixture
def stored(tmp_path):
    service = TransparentTaskService(tmp_path)
    bundle = tmp_path / "runtime/public-evidence/TEST_ONLY/bundle.json"
    bundle.parent.mkdir(parents=True)
    bundle.write_bytes(base._bytes({"TEST_ONLY": True}))
    task = service.create(symbol="000568", operation="VERIFY_EVIDENCE",
        payload={"bundle_binding": service._binding(bundle)}, request_key="TEST_ONLY_READ_LOCK")
    return service, task["task_id"]


def test_get_uses_real_lock_for_both_loads_but_releases_it_for_view(stored, monkeypatch):
    service, task_id = stored
    before = snapshot(service.root)
    load, view, lock = service._load, service._view, service._lock
    read_lock = read_locks.task_state_read_lock
    entered = []
    held = False

    @contextmanager
    def tracked(reader_service, identity):
        nonlocal held
        with read_lock(reader_service, identity):
            held = True
            entered.append(identity)
            try:
                yield
            finally:
                held = False

    def checked_load(identity, *, recover=False):
        assert held and recover is False
        return load(identity, recover=recover)

    def checked_view(*args):
        assert not held
        # A separate lock object must be able to acquire the actual OS lock.
        with lock(service._directory(task_id)):
            pass
        return view(*args)

    monkeypatch.setattr(read_locks, "task_state_read_lock", tracked)
    monkeypatch.setattr(service, "_load", checked_load)
    monkeypatch.setattr(service, "_view", checked_view)
    assert _task_read(service, task_id)["status"] == "QUEUED"
    assert len(entered) == 2
    assert snapshot(service.root) == before


@pytest.mark.parametrize("read_stage", [1, 2])
def test_get_never_reads_writer_version_before_head_publication(stored, monkeypatch, read_stage):
    service, task_id = stored
    directory = service._directory(task_id)
    version_written = threading.Event()
    release_writer = threading.Event()
    reader_attempted_lock = threading.Event()
    head = service._head
    original_lock_fd = InterProcessLock._lock_fd
    reader_thread = None

    def paused_head(path, binding):
        version_written.set()
        assert release_writer.wait(5)
        return head(path, binding)

    def lock_fd(fd):
        if threading.get_ident() == reader_thread and version_written.is_set():
            reader_attempted_lock.set()
        return original_lock_fd(fd)

    monkeypatch.setattr(service, "_head", paused_head)
    monkeypatch.setattr(InterProcessLock, "_lock_fd", staticmethod(lock_fd))

    def write():
        with service._lock(directory):
            spec, state, binding = service._load(task_id, recover=False)
            service._save(spec, state, binding, datetime.now(timezone.utc), status="RUNNING")

    def read():
        nonlocal reader_thread
        reader_thread = threading.get_ident()
        return _task_read(service, task_id)

    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = None
        if read_stage == 1:
            writer = pool.submit(write)
            assert version_written.wait(5)
            future = pool.submit(read)
        else:
            view = service._view
            def start_writer_in_view(*args):
                nonlocal writer
                result = view(*args)
                writer = pool.submit(write)
                assert version_written.wait(5)
                return result
            monkeypatch.setattr(service, "_view", start_writer_in_view)
            future = pool.submit(read)
        try:
            # First read-stage lock is already released before _view; wait until
            # the writer has actually reached its unpublished-version window.
            assert version_written.wait(5)
            assert reader_attempted_lock.wait(5)
            # Exceeds the old 50ms timeout; production default must still wait.
            time.sleep(0.15)
        finally:
            release_writer.set()
        writer.result(timeout=5)
        assert not wait([future], timeout=5).not_done
        after_writer = snapshot(service.root)
        if read_stage == 1:
            assert future.result(timeout=5)["status"] == "RUNNING"
        else:
            with pytest.raises(ValueError, match="TASK_CHANGED_DURING_PUBLIC_READ"):
                future.result(timeout=5)
        assert snapshot(service.root) == after_writer


@pytest.mark.parametrize("reader", [_task_read, _task_history])
def test_orphan_version_still_requires_explicit_resume_without_get_writes(stored, monkeypatch, reader):
    service, task_id = stored
    with service._lock(service._directory(task_id)):
        spec, state, binding = service._load(task_id, recover=False)
        monkeypatch.setattr(service, "_head", lambda *args: None)
        service._save(spec, state, binding, datetime.now(timezone.utc), status="RUNNING")
    before = snapshot(service.root)
    with pytest.raises(ValueError, match="EXPLICIT_RESUME_REQUIRED"):
        reader(service, task_id)
    assert snapshot(service.root) == before


def test_missing_task_get_does_not_create_lock_or_directory(tmp_path):
    service = TransparentTaskService(tmp_path)
    before = snapshot(tmp_path)
    with pytest.raises(FileNotFoundError):
        _task_read(service, "rt-" + "a" * 32)
    assert snapshot(tmp_path) == before
    assert not service.base.exists()


def test_read_lock_rejects_empty_windows_lock_without_initializing_it(stored):
    import os
    if os.name != "nt":
        pytest.skip("Windows lock initialization guard")
    service, task_id = stored
    path = service._directory(task_id) / "state.lock"
    path.write_bytes(b"")
    before = snapshot(service.root)
    with pytest.raises(ValueError, match="TASK_STATE_LOCK_UNINITIALIZED"):
        _task_read(service, task_id)
    assert snapshot(service.root) == before


def test_read_lock_respects_strict_no_io_effects(stored):
    from test_operating_cash_consumption_v1 import no_io_effects
    service, task_id = stored
    before = snapshot(service.root)
    with no_io_effects():
        assert _task_read(service, task_id)["status"] == "QUEUED"
        assert _task_history(service, task_id)[-1]["record"]["status"] == "QUEUED"
    assert snapshot(service.root) == before


def test_busy_read_lock_is_bounded_and_never_repairs_state(stored):
    from value_investment_agent.application.portfolio.private_journal_lock import LockTimeout
    service, task_id = stored
    before = snapshot(service.root)
    def read():
        with read_locks.task_state_read_lock(service, task_id, timeout_seconds=0.02):
            pytest.fail("Writer still owns the lock")
    with ThreadPoolExecutor(max_workers=1) as pool:
        with service._lock(service._directory(task_id)):
            with pytest.raises(LockTimeout, match="TASK_STATE_READ_LOCK_BUSY"):
                pool.submit(read).result(timeout=2)
    assert snapshot(service.root) == before


def test_history_loads_locked_but_traverses_immutable_records_unlocked(stored, monkeypatch):
    service, task_id = stored
    before = snapshot(service.root)
    actual_lock = read_locks.task_state_read_lock
    actual_load, actual_bound = service._load, service._bound
    held = False
    inside_load = False
    locks = []
    traversal = []
    @contextmanager
    def tracked(svc, identity):
        nonlocal held
        with actual_lock(svc, identity):
            held = True
            locks.append(identity)
            try:
                yield
            finally:
                held = False
    def load(identity, *, recover=False):
        nonlocal inside_load
        assert held and recover is False
        inside_load = True
        try:
            return actual_load(identity, recover=recover)
        finally:
            inside_load = False
    def bound(ref):
        if not inside_load:
            assert not held
            traversal.append(ref)
        return actual_bound(ref)
    monkeypatch.setattr(read_locks, "task_state_read_lock", tracked)
    monkeypatch.setattr(service, "_load", load)
    monkeypatch.setattr(service, "_bound", bound)
    assert len(_task_history(service, task_id)) == 1
    assert len(locks) == 2 and len(traversal) == 1
    assert snapshot(service.root) == before


@pytest.mark.parametrize("read_stage", [1, 2])
def test_history_waits_for_real_writer_and_keeps_changed_check(stored, monkeypatch, read_stage):
    service, task_id = stored
    directory = service._directory(task_id)
    unpublished = threading.Event()
    release = threading.Event()
    attempted = threading.Event()
    reader_thread = None
    head, lock_fd = service._head, InterProcessLock._lock_fd
    def pause_head(path, ref):
        unpublished.set()
        assert release.wait(5)
        return head(path, ref)
    def observe_lock(fd):
        if threading.get_ident() == reader_thread and unpublished.is_set():
            attempted.set()
        return lock_fd(fd)
    monkeypatch.setattr(service, "_head", pause_head)
    monkeypatch.setattr(InterProcessLock, "_lock_fd", staticmethod(observe_lock))
    def write():
        with service._lock(directory):
            spec, state, ref = service._load(task_id, recover=False)
            service._save(spec, state, ref, datetime.now(timezone.utc), status="RUNNING")
    def read():
        nonlocal reader_thread
        reader_thread = threading.get_ident()
        return _task_history(service, task_id)
    with ThreadPoolExecutor(max_workers=2) as pool:
        writer = None
        if read_stage == 1:
            writer = pool.submit(write)
            assert unpublished.wait(5)
        else:
            actual_load = service._load
            reads = 0
            def load(identity, *, recover=False):
                nonlocal writer, reads
                if threading.get_ident() == reader_thread:
                    reads += 1
                    if reads == 2:
                        # Second _load already owns the read lock: start writer
                        # before that via the unlocked record traversal instead.
                        pass
                result = actual_load(identity, recover=recover)
                if threading.get_ident() == reader_thread:
                    reads += 10
                return result
            actual_bound = service._bound
            def bound(ref):
                nonlocal writer
                result = actual_bound(ref)
                if threading.get_ident() == reader_thread and reads == 11 and writer is None:
                    writer = pool.submit(write)
                    assert unpublished.wait(5)
                return result
            monkeypatch.setattr(service, "_load", load)
            monkeypatch.setattr(service, "_bound", bound)
        future = pool.submit(read)
        try:
            assert unpublished.wait(5)
            assert attempted.wait(5)
            time.sleep(0.15)
        finally:
            release.set()
        writer.result(timeout=5)
        assert not wait([future], timeout=5).not_done
        after = snapshot(service.root)
        if read_stage == 1:
            assert _task_history(service, task_id)[-1]["record"]["status"] == "RUNNING"
            assert future.result(timeout=5)[-1]["record"]["status"] == "RUNNING"
        else:
            with pytest.raises(ValueError, match="TASK_CHANGED_DURING_HISTORY_READ"):
                future.result(timeout=5)
        assert snapshot(service.root) == after
