"""Lock an existing task state without creating directories/files or repairing state."""
from contextlib import contextmanager
import os
import time

from ..portfolio.private_journal_lock import InterProcessLock, LockTimeout


@contextmanager
def task_state_read_lock(service, task_id, *, timeout_seconds=2.0):
    path = service._directory(task_id) / "state.lock"
    # O_RDWR supports Windows byte-range locking; deliberately omit O_CREAT.
    fd = os.open(path, os.O_RDWR)
    locked = False
    try:
        # The generic Windows primitive initializes an empty lock by writing.
        # Readers must never do that. POSIX flock does not need an initial byte.
        if os.name == "nt" and os.fstat(fd).st_size == 0:
            raise ValueError("TASK_STATE_LOCK_UNINITIALIZED")
        deadline = time.monotonic() + timeout_seconds
        while True:
            try:
                InterProcessLock._lock_fd(fd)
                locked = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    raise LockTimeout("TASK_STATE_READ_LOCK_BUSY") from None
                time.sleep(0.01)
        yield
    finally:
        try:
            if locked:
                InterProcessLock._unlock_fd(fd)
        finally:
            os.close(fd)
