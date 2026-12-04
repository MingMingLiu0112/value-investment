"""Offline date contract; real F2 originals require an explicit local root."""

from copy import deepcopy
from datetime import date
from pathlib import Path
import hashlib
import json
import os

import pytest

from value_investment_agent.application.research.operating_event_dates_v2 import (
    bind_operating_event_dates_v2,
)
from value_investment_agent.infrastructure.filings.operating_event_terms import parse_operating_event_terms
from value_investment_agent.infrastructure.filings.pdf_text import extract_pages


WINDOW_PATH = "runtime/f2-yili-complete-window-20261204T011240/observation.json"
SCAN_PATH = "runtime/f2-yili-complete-window-20261204T011240/event-scan.json"
CASES = (
    ("1224925375", 3, "f4e3de317f3f48161f64cc531e6399d2b53692ecf6b8d55fc03fa5e17f72fb98", "2026-01-08", "2026-01-09"),
    ("1224919681", 1, "0d387990c3b4cbc4ebf232488deae71887f4cd05ae44f2f5baad66e0b9b014c4", "2026-01-05", "2026-01-06"),
)


@pytest.fixture
def offline_case():
    # TEST_ONLY parser-shaped terms. No issuance amounts, redemption amounts, or model claims.
    terms = dict(event_type="REPORTED_ISSUER_FINANCING_ISSUANCE",
        parser_version="operating-event-terms-v2", published_date="2026-01-08",
        symbol="600887", action="no_order", test_only_marker={"native_field": "preserve"})
    return (terms, date(2026, 1, 9), "2026-01-09T00:01:00+08:00",
        "https://static.cninfo.com.cn/finalpage/2026-01-09/123.PDF")


def original(root, case):
    ident, count, digest, signed, listed = case
    window = json.loads((root / WINDOW_PATH).read_text(encoding="utf-8"))
    source, = (item for item in window["source_bindings"] if item["id"] == f"cninfo:{ident}")
    path = root / source["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == digest == source["sha256"]
    pages = extract_pages(path)
    assert len(pages) == count
    terms = parse_operating_event_terms(pages, symbol="600887", grouped_redemptions=True)
    assert terms["published_date"] == signed
    return terms, date.fromisoformat(listed), window["acquired_at"], source["source_url"]


@pytest.mark.parametrize("event_type", [
    "REPORTED_ISSUER_FINANCING_ISSUANCE", "REPORTED_ISSUER_FINANCING_REDEMPTION"])
def test_offline_date_contract_preserves_terms(offline_case, event_type):
    terms, published, available_at, source_url = offline_case
    terms["event_type"] = event_type
    before = deepcopy(terms)
    bound = bind_operating_event_dates_v2(terms=terms, published=published,
        available_at=available_at, source_url=source_url)
    assert terms == before
    assert bound["document_signed_date"] == "2026-01-08"
    assert bound["published_date"] == "2026-01-09"
    assert bound["source_available_at"] == available_at
    assert bound["contract_version"] == "operating-event-dates-v2"
    assert {key: value for key, value in bound.items() if key not in {
        "document_signed_date", "source_available_at", "contract_version", "published_date"
    }} == {key: value for key, value in terms.items() if key != "published_date"}
    assert bound["action"] == "no_order"


@pytest.mark.parametrize("change", ["future", "url", "unsupported"])
def test_rejects_invalid_date_or_layout(offline_case, change):
    terms, published, available_at, source_url = offline_case
    if change == "future":
        published = date(2027, 1, 9)
    elif change == "url":
        source_url = source_url.replace("2026-01-09", "2026-01-10")
    else:
        terms["event_type"] = "REPORTED_OTHER_EVENT"
    with pytest.raises(ValueError):
        bind_operating_event_dates_v2(terms=terms, published=published,
            available_at=available_at, source_url=source_url)


def test_available_at_compares_china_calendar_day(offline_case):
    terms, published, _, source_url = offline_case
    bound = bind_operating_event_dates_v2(terms=terms, published=published,
        available_at="2026-01-08T16:01:00+00:00", source_url=source_url)
    assert bound["published_date"] == "2026-01-09"
    with pytest.raises(ValueError, match="OPERATING_EVENT_DOCUMENT_DATE_MISMATCH"):
        bind_operating_event_dates_v2(terms=terms, published=published,
            available_at="2026-01-08T15:59:00+00:00", source_url=source_url)


def test_real_f2_native_originals_and_v3_root_binding():
    from datetime import datetime, timezone
    from value_investment_agent.application.research import pending_candidate_alignment as service
    from value_investment_agent.application.research.value_research_analysis import _bound

    root_text = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_text:
        pytest.skip("F2_FINANCING_REAL_ROOT not set; real PDF/root integration not run")
    root = Path(root_text).resolve(strict=True)
    for case in CASES:
        terms, published, available_at, source_url = original(root, case)
        before = deepcopy(terms)
        bound = bind_operating_event_dates_v2(terms=terms, published=published,
            available_at=available_at, source_url=source_url)
        assert terms == before
        assert bound["document_signed_date"] == case[3]
        assert bound["published_date"] == case[4]
        assert bound["source_available_at"] == available_at
        assert bound["action"] == "no_order"
    scan = json.loads((root / SCAN_PATH).read_text(encoding="utf-8"))
    observation = json.loads((root / WINDOW_PATH).read_text(encoding="utf-8"))
    window = dict(acquired_at=observation["acquired_at"], announcements=[row for row in scan["announcements"]
        if row["announcement_id"] in {case[0] for case in CASES}])
    analysis = dict(symbol="600887", review_binding={"candidate_binding": {
        "path": "TEST_ONLY/candidate.json", "sha256": "a" * 64}},
        input_descriptor_sha256="b" * 64)
    read = lambda binding: _bound(root, binding)
    now = datetime(2026, 12, 4, 12, tzinfo=timezone.utc)
    old = service._operating_events(analysis, [window], now, read)
    assert all(not row["facts"] and row["unresolved"][0]["reason"] ==
        "OPERATING_EVENT_DOCUMENT_DATE_MISMATCH" for row in old)
    new = service._operating_events(analysis, [window], now, read, v3_financing_redemptions=True)
    assert len(new) == 2
    for row in new:
        fact, = row["facts"]
        case, = (case for case in CASES if case[0] == row["announcement_id"])
        assert fact["terms"]["document_signed_date"] == case[3]
        assert fact["terms"]["published_date"] == case[4]
        assert fact["terms"]["action"] == row["action"] == "no_order"
        assert row["materiality_approved"] is False
