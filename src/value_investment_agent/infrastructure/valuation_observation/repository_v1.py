"""VO1 immutable artifacts over existing atomic IO and OS lock primitives."""
from __future__ import annotations

import hashlib
import json
import os
import re
import time
from pathlib import Path
from uuid import uuid4

from ...application.product.common import write_new_bytes, require_inside
from ...application.portfolio.private_journal_lock import InterProcessLock


def encoded(value):
    return (json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
                       allow_nan=False) + '\n').encode('utf-8')


def digest(value):
    return hashlib.sha256(encoded(value)).hexdigest()


def safe_key(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,100}', value):
        raise ValueError('INVALID_ARTIFACT_KEY')
    return value


class ObservationRepository:
    def __init__(self, project):
        self.project = Path(project).resolve()
        self.root = self.project / 'runtime/valuation-observation-v1'

    def lock(self, name='publication', timeout=1):
        return InterProcessLock(self.root / 'locks' / (safe_key(name) + '.lock'), timeout_seconds=timeout)

    def read(self, relative):
        path = require_inside(self.root, self.root / relative, 'VO1 artifact')
        return json.loads(path.read_text(encoding='utf-8'))

    def exists(self, relative):
        return require_inside(self.root, self.root / relative, 'VO1 artifact').is_file()

    def replace(self, relative, value):
        path = require_inside(self.root, self.root / relative, 'VO1 pointer')
        path.parent.mkdir(parents=True, exist_ok=True)
        temporary = path.with_name('.' + path.name + '-' + uuid4().hex)
        write_new_bytes(temporary, encoded(value))
        try:
            delays = (0.025, 0.05, 0.1, 0.2)
            for attempt in range(len(delays) + 1):
                try:
                    os.replace(temporary, path)
                    break
                except PermissionError as error:
                    # Windows readers/AV can briefly deny atomic replacement.
                    # Never retry other errors or suppress the exhausted failure.
                    if getattr(error, 'winerror', None) not in {5, 32, 33} or attempt == len(delays):
                        raise
                    time.sleep(delays[attempt])
        finally:
            temporary.unlink(missing_ok=True)

    def immutable(self, relative, value):
        path = require_inside(self.root, self.root / relative, 'VO1 immutable artifact')
        raw = encoded(value)
        if path.exists():
            if path.read_bytes() != raw:
                raise ValueError('IMMUTABLE_ARTIFACT_CONFLICT')
        else:
            write_new_bytes(path, raw)
        return {'path': relative, 'sha256': hashlib.sha256(raw).hexdigest()}

    def verified(self, ref):
        path = require_inside(self.root, self.root / ref['path'], 'VO1 reference')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != ref['sha256']:
            raise ValueError('ARTIFACT_HASH_MISMATCH')
        return json.loads(raw)

    def snapshot(self, snapshot_id=None):
        if snapshot_id is None:
            if not self.exists('current.json'):
                return None
            pointer = self.read('current.json')
        else:
            pointer = self.read('runs/' + safe_key(snapshot_id) + '/pointer.json')
        return self.verified(pointer)

    def publish(self, snapshot, *, task_sequence, base_rank=None, promote=True):
        key = safe_key(snapshot['snapshot_id'])
        ref = self.immutable('runs/' + key + '/manifest.json', snapshot)
        self.immutable('runs/' + key + '/pointer.json', ref)
        if not promote:
            return False
        with self.lock():
            current = self.read('current.json') if self.exists('current.json') else None
            if current:
                old = self.verified(current)
                if base_rank is not None and old['rank_snapshot_id'] != base_rank:
                    return False
                if base_rank is None and current.get('task_sequence', '') > task_sequence:
                    return False
            self.replace('current.json', dict(ref, task_sequence=task_sequence))
        return True
