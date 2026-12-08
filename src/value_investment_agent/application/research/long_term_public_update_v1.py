"""Bounded public disclosure acquisition; task ownership remains with the caller.

Calling run_update authorizes the existing collector's network IO. This module
does not store results, infer materiality from titles, or execute E1/models.
"""
from copy import deepcopy
from datetime import date, datetime, timezone
import json
from pathlib import Path
from zoneinfo import ZoneInfo

from ..product.common import require_inside, sha256_file
from ..product.daily_event_observation import (
    collect_daily_event_observation, verify_retained_event_coverage,
)

SCHEMA = 'long-term-public-update-v1'
SCOPE = 'VERIFIED_CNINFO_WINDOW_ONLY_NOT_MATERIALITY_OR_E1'
FIELDS = ('announcement_id', 'title', 'published_at', 'source_url', 'evidence_refs')


def _read(root, binding):
    path = require_inside(root / 'runtime', root / binding['path'], 'public update source')
    raw = path.read_bytes()
    import hashlib
    if hashlib.sha256(raw).hexdigest() != binding['sha256']:
        raise ValueError('SOURCE_HASH_MISMATCH')
    return json.loads(raw)


def _rows(root, observation, symbol, start, end, now):
    verified = verify_retained_event_coverage(
        root, observation, symbol=symbol, required_from=start, required_to=end, now=now)
    if verified.get('coverage_status') != 'COMPLETE':
        raise ValueError('FULL_COVERAGE_REQUIRED')
    scan = _read(root, observation['scan_binding'])
    rows = [{key: deepcopy(row[key]) for key in FIELDS} for row in scan['announcements']]
    indexed = {row['announcement_id']: row for row in rows}
    if len(indexed) != len(rows):
        raise ValueError('DUPLICATE_ANNOUNCEMENT_ID')
    return indexed


def _identity(row):
    # Archive paths change on every scan; original bytes and official identity do not.
    return (row['announcement_id'], row['title'], row['published_at'], row['source_url'],
            sorted((ref['id'], ref['sha256'], ref['source_url']) for ref in row['evidence_refs']))


def run_update(root, symbol, issuer_name, start: date, end: date,
               output_dir: Path, previous: dict | None = None) -> dict:
    """Scan <=93 calendar days including both endpoints, extending one baseline.

    A previous successful result must have the same start and a nondecreasing
    end. Its full retained window is reverified before comparison. BLOCKED keeps
    previous untouched; callers must retain the last successful baseline.
    NEW means first observed relative to that baseline, never published today.
    Company eligibility belongs to the caller's catalog/task adapter.
    """
    result = dict(schema_version=SCHEMA, symbol=symbol,
        scan_from=start.isoformat() if type(start) is date else None,
        scan_to=end.isoformat() if type(end) is date else None,
        classification='BLOCKED', announcements=[], new_count=None, changed_count=None,
        coverage_verified=False, reason_codes=[], next_action='RETRY_OR_REVIEW_EVIDENCE',
        scope=SCOPE, action='no_order', e1_recomputed=False,
        observation_binding=None, source_bindings=[], model_cost_cny=0,
        observation_basis='FIRST_OBSERVATION' if previous is None else 'PREVIOUS_VERIFIED_WINDOW',
        new_count_basis='FIRST_OBSERVED_NOT_PUBLICATION_DATE')
    stage = 'INPUT_INVALID'
    try:
        root = Path(root).resolve()
        now = datetime.now(timezone.utc)
        if (not isinstance(symbol, str) or len(symbol) != 6
                or not symbol.isascii() or not symbol.isdigit() or not isinstance(issuer_name, str)
                or not issuer_name.strip() or type(start) is not date or type(end) is not date
                or not start <= end < now.astimezone(ZoneInfo('Asia/Shanghai')).date()
                or (end - start).days + 1 > 93):
            raise ValueError('INVALID_SYMBOL_ISSUER_OR_ELAPSED_WINDOW')
        output_dir = require_inside(root / 'runtime', Path(output_dir), 'public update archive')
        old = {}
        if previous is not None:
            stage = 'PREVIOUS_INVALID'
            if (previous.get('schema_version') != SCHEMA or previous.get('symbol') != symbol
                    or previous.get('scan_from') != start.isoformat()
                    or previous.get('coverage_verified') is not True
                    or previous.get('classification') not in {
                        'NEW_DISCLOSURES_REVIEW_REQUIRED', 'NO_NEW_DISCLOSURES'}
                    or previous.get('action') != 'no_order'):
                raise ValueError('PREVIOUS_IDENTITY_OR_COVERAGE_MISMATCH')
            prior_end = date.fromisoformat(previous['scan_to'])
            if not start <= prior_end <= end:
                raise ValueError('PREVIOUS_WINDOW_MISMATCH')
            prior_observation = _read(root, previous['observation_binding'])
            old = _rows(root, prior_observation, symbol, start, prior_end, now)
            projected = {row['announcement_id']: row for row in previous['announcements']}
            if (len(projected) != len(previous['announcements']) or set(projected) != set(old)
                    or any(_identity(projected[key]) != _identity(row) for key, row in old.items())):
                raise ValueError('PREVIOUS_ANNOUNCEMENTS_MISMATCH')
        stage = 'COLLECTION_FAILED'
        archive = output_dir / 'observation'
        observation = collect_daily_event_observation(root=root, symbol=symbol,
            issuer_name=issuer_name, start=start, end=end, output_dir=archive,
            retain_raw_index=True)
        stage = 'COVERAGE_VERIFICATION_FAILED'
        observation_path = archive / 'observation.json'
        binding = dict(path=observation_path.relative_to(root).as_posix(),
                       sha256=sha256_file(observation_path))
        if _read(root, binding) != observation:
            raise ValueError('OBSERVATION_ARCHIVE_MISMATCH')
        current = _rows(root, observation, symbol, start, end, datetime.now(timezone.utc))
        rows = []
        for key, row in sorted(current.items()):
            change = ('NEW' if key not in old else
                      'UNCHANGED' if _identity(row) == _identity(old[key]) else 'CHANGED')
            rows.append(dict(row, change=change))
        missing = sorted(set(old) - set(current))
        new_count = sum(row['change'] == 'NEW' for row in rows)
        changed_count = sum(row['change'] == 'CHANGED' for row in rows)
        reasons = []
        if new_count:
            reasons.append('NEW_ANNOUNCEMENTS')
        if changed_count:
            reasons.append('ANNOUNCEMENT_CONTENT_CHANGED')
        if missing:
            reasons.append('PREVIOUS_ANNOUNCEMENTS_MISSING')
        review = bool(reasons)
        result.update(classification='NEW_DISCLOSURES_REVIEW_REQUIRED' if review else 'NO_NEW_DISCLOSURES',
            announcements=rows, new_count=new_count, changed_count=changed_count,
            coverage_verified=True, reason_codes=reasons,
            next_action='REVIEW_DISCLOSURES_BEFORE_E1' if review else 'WAIT_FOR_NEXT_SCAN',
            observation_binding=binding, source_bindings=deepcopy(observation['source_bindings']))
        if missing:
            result['missing_announcement_ids'] = missing
            result['previous'] = deepcopy(previous)
        return result
    except Exception as error:
        # asyncio cancellation/KeyboardInterrupt already inherit BaseException;
        # concurrent futures and domain cancellation may inherit Exception.
        if 'cancel' in type(error).__name__.lower():
            raise
        result['reason_codes'] = [stage, type(error).__name__ + ': ' + str(error)]
        if previous is not None:
            result['previous'] = deepcopy(previous)
        return result
