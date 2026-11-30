"""Read-only display projection of verified implementation evidence; never ranking."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit


def implemented_dividend_events(root, entity_id=None, *, artifact_refs=None):
    """Return display events and per-artifact errors without network or filesystem writes.

    Explicit artifact_refs are preferred for snapshot replay. With None, discover
    local immutable verified-implementation artifacts, reporting their content hashes.
    Neither path grants dividend-window completeness or current-share conversion.
    """
    base = (Path(root) / 'runtime/valuation-observation-v1').resolve()
    if artifact_refs is None:
        artifact_refs = [dict(path=p.relative_to(base).as_posix(), sha256=hashlib.sha256(p.read_bytes()).hexdigest())
                         for p in sorted((base / 'raw/verified-implementation').glob('*.json'))]
    events, errors, seen = [], [], set()

    def read(relative, expected_hash):
        path = (base / relative).resolve()
        if not path.is_relative_to(base):
            raise ValueError('EVIDENCE_PATH_OUTSIDE_ROOT')
        raw = path.read_bytes()
        if hashlib.sha256(raw).hexdigest() != expected_hash:
            raise ValueError('EVIDENCE_HASH_MISMATCH')
        return raw

    for ref in artifact_refs:
        try:
            record = json.loads(read(ref['path'], ref['sha256']))
            if entity_id is not None and record.get('entity_id') != entity_id:
                continue
            if (record.get('implementation_verified') is not True or record.get('method') != 'official_notice_terms'
                    or record.get('action') != 'no_order' or record.get('formal_eligibility') is not False):
                raise ValueError('NOT_VERIFIED_IMPLEMENTATION_ARTIFACT')
            amount = Decimal(record['cash_per_share'])
            if not amount.is_finite() or amount <= 0 or record['currency'] != 'CNY' or record['cash_basis'] != 'gross_per_share':
                raise ValueError('INVALID_CASH_BASIS')
            for key in ('announcement_date', 'record_date', 'ex_date', 'payment_date'):
                date.fromisoformat(record[key])
            sources = record['source_refs']
            originals, index_rows = [], []
            for source in sources:
                if source['status_code'] != 200:
                    raise ValueError('SOURCE_NOT_SUCCESSFUL')
                raw = read('raw/' + source['payload'], source['sha256'])
                url = urlsplit(source['url'])
                if url.scheme != 'https':
                    raise ValueError('SOURCE_SCHEME_INVALID')
                if url.hostname == 'static.cninfo.com.cn' and raw.startswith(b'%PDF'):
                    originals.append((url.path.lstrip('/'), source))
                elif url.hostname == 'www.cninfo.com.cn' and url.path == '/new/hisAnnouncement/query':
                    index_rows.extend(json.loads(raw).get('announcements') or [])
            code = record['entity_id'].split(':')[-1]
            if len(originals) != 1 or not any(r.get('secCode') == code and r.get('adjunctUrl') == originals[0][0] for r in index_rows):
                raise ValueError('OFFICIAL_INDEX_ORIGINAL_BINDING_MISSING')
            identity = (record['entity_id'], originals[0][1]['sha256'])
            if identity in seen:
                continue
            seen.add(identity)
            events.append(dict(entity_id=record['entity_id'], name=record['issuer_name'],
                announcement_date=record['announcement_date'], ex_date=record['ex_date'],
                record_date=record['record_date'], scheduled_payment_date=record['payment_date'],
                cash_per_share=format(amount,'f'), currency='CNY', cash_basis='gross_per_share',
                implementation_verified=True, status='OFFICIAL_IMPLEMENTATION_TERMS_VERIFIED',
                share_basis_verified=record.get('share_basis_verified') is True,
                current_share_conversion_factor=record.get('current_share_conversion_factor'),
                ranking_eligible=False, window_completeness='UNKNOWN', personal_receipt_verified=False,
                source_refs=sources, artifact_ref=dict(ref), evidence_pages=record['evidence_pages'],
                action='no_order', formal_eligibility=False))
        except (ValueError, KeyError, TypeError, OSError, ArithmeticError) as exc:
            errors.append(dict(artifact_ref=ref, error=f'{type(exc).__name__}: {exc}'))
    return dict(implemented_dividend_events=sorted(events,key=lambda e:(e['entity_id'],e['ex_date'])),
                errors=errors, purpose='DISPLAY_ONLY', ranking_eligible=False, action='no_order', formal_eligibility=False)
