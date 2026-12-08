"""Shared F2 consumes existing SZ report facts without widening admission."""
from copy import deepcopy
from datetime import date, datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import socket

import pytest
from pypdf import PdfWriter

from value_investment_agent.application.research import pending_candidate_alignment as service
from value_investment_agent.application.research.value_research_analysis import _bound
from test_native_capital_observation_v1 import sample

NOW = datetime(2026, 12, 8, 8, tzinfo=timezone.utc)
START = date(2026, 6, 30)
END = date(2026, 11, 20)
URL = "https://static.cninfo.com.cn/finalpage/2026-08-26/1225501255.PDF"


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*args, **kwargs): raise AssertionError("Network forbidden")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)


def contract(root, binding, shares, symbol):
    analysis = dict(symbol=symbol, consumed_operating_inputs=dict(ordinary_shares=shares),
        source_bindings=[binding], official_fact_anchors=[dict(field="ordinary_shares", unit="shares",
            source_id="cninfo:1225501255", period_end="2026-06-30", source_value=shares)])
    sources = {(binding["path"], binding["sha256"], URL): "2026-10-31T09:37:21.876549+00:00"}
    return dict(root=root, analysis=analysis, sources=sources, cache={}, binding=binding)


@pytest.fixture
def case(tmp_path):
    # TEST_ONLY extraction cache: exercise native grammar, not a fabricated real PDF.
    path = tmp_path / "test-only.pdf"
    writer = PdfWriter(); writer.add_blank_page(width=100, height=100)
    with path.open("wb") as stream: writer.write(stream)
    binding = dict(path=path.name, sha256=sha256(path.read_bytes()).hexdigest())
    result = contract(tmp_path, binding, "990", "000001")
    result["cache"][binding["sha256"]] = sample()
    return result


def replay(case, *, start=START, end=END):
    return service._native_basis_fields(case["analysis"], start, end, NOW, case["sources"],
        lambda b: _bound(case["root"], b), case["cache"], [])


def assert_narrow(result, shares):
    report, = result["reports"]
    assert not result["unresolved_sources"]
    assert report["status"] == "NATIVE_REPORT_FIELDS_VERIFIED"
    assert report["terms"]["ordinary_shares"] == shares and report["consumed_opening_fact"]
    assert report["terms"]["closing_continuity_proven"] is False
    assert result["closing_capital"]["status"] == "EXACT_CLOSING_REPORT_ANCHOR_MISSING"
    assert result["opening_pending_actions"] == dict(status="UNVERIFIED", known_completed_actions=[])
    assert result["distribution_inclusion"] == dict(status="NOT_VERIFIED", comparisons=[])
    for flag in ("historical_availability_proven", "complete_action_coverage", "materiality_approved", "formal_eligibility"):
        assert result[flag] is False
    assert result["action"] == "no_order"


def test_native_report_fields_reach_shared_consumer_without_new_action(case):
    before = deepcopy(case["analysis"])
    result = replay(case)
    assert_narrow(result, "990")
    assert result["reports"][0]["terms"]["cancelled_shares"] == "10"
    assert case["analysis"] == before


@pytest.mark.parametrize("damage", ["issuer", "date", "hash", "anchor", "bound_path", "opening_quantity",
    "unknown_quantity", "unit", "arithmetic", "statement_date", "summary"])
def test_identity_dates_exact_quantity_and_binding_reject(case, damage):
    pages = case["cache"][case["binding"]["sha256"]]
    if damage == "issuer": case["analysis"]["symbol"] = "600887"
    elif damage == "date":
        key, = case["sources"]
        case["sources"] = {(*key[:2], URL.replace("2026-08-26", "2026-05-01")): case["sources"][key]}
    elif damage == "hash":
        key, = case["sources"]
        case["sources"] = {(key[0], "0" * 64, key[2]): case["sources"][key]}
    elif damage == "anchor": case["analysis"]["official_fact_anchors"][0]["source_id"] = "cninfo:OTHER"
    elif damage == "bound_path": case["analysis"]["source_bindings"] = [dict(case["binding"], path="other.pdf")]
    elif damage == "opening_quantity": case["analysis"]["consumed_operating_inputs"]["ordinary_shares"] = "991"
    elif damage == "unknown_quantity":
        case["cache"][case["binding"]["sha256"]] = sample()[:2] + ["股本990.00单位：元"]
    elif damage == "unit": pages[2] = pages[2].replace("单位：股", "单位：元")
    elif damage == "arithmetic": pages[3] = pages[3].replace("990", "989")
    elif damage == "statement_date": pages.append("合并资产负债表编制单位：测试股份有限公司2026年9月30日")
    elif damage == "summary": pages[0] += "摘要"
    result = replay(case)
    assert not result["reports"] and result["unresolved_sources"]
    assert result["closing_capital"]["ordinary_shares"] is None


@pytest.mark.parametrize("error", ["INTERIM_FIELD_MISSING_OR_AMBIGUOUS", "INTERIM_SHARE_ROLLFORWARD_CONFLICT"])
def test_recognized_legacy_failure_never_falls_back(case, monkeypatch, error):
    from value_investment_agent.infrastructure.filings import interim_capital_distribution, native_capital_observation_v1
    def reject(*a, **k): raise ValueError(error)
    def forbidden(*a, **k): raise AssertionError("Must not hide legacy contradiction")
    monkeypatch.setattr(interim_capital_distribution, "parse_interim_capital_distribution", reject)
    monkeypatch.setattr(native_capital_observation_v1, "parse_native_capital_observation", forbidden)
    result = replay(case)
    assert not result["reports"] and result["unresolved_sources"]


def test_report_period_does_not_become_publication_date_checkpoint(case):
    result = replay(case, start=date(2025, 12, 31), end=date(2026, 8, 26))
    assert len(result["reports"]) == 1
    assert not result["reports"][0]["consumed_opening_fact"]
    assert result["closing_capital"]["ordinary_shares"] is None
    assert not result["complete_action_coverage"]


@pytest.mark.parametrize("damage", [None, "issuer", "publication_date", "anchor_date"])
def test_real_same_original_shared_consumer(damage):
    configured = os.environ.get("NATIVE_CAPITAL_REAL_ROOT")
    if configured is None: pytest.skip("Explicit retained-original root required")
    root = Path(configured)
    binding = dict(path="runtime/e2-first-input-000568-20261031/original.pdf",
        sha256="33fbc65e9bc5c41a80d2cc5f8ae0eaa2990424c81bb93b90029ccdb05e092ade")
    path = _bound(root, binding)
    before = (sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)
    case = contract(root, binding, "1471901463", "000568")
    if damage == "issuer": case["analysis"]["symbol"] = "600887"
    if damage == "publication_date":
        key, = case["sources"]
        case["sources"] = {(*key[:2], URL.replace("2026-08-26", "2026-05-01")): case["sources"][key]}
    if damage == "anchor_date": case["analysis"]["official_fact_anchors"][0]["period_end"] = "2026-06-29"
    result = replay(case)
    if damage:
        assert not result["reports"] and result["unresolved_sources"]
    else:
        assert_narrow(result, "1471901463")
        terms = result["reports"][0]["terms"]
        assert terms["term_pages"]["ordinary_shares"] == [30]
        assert terms["cancelled_shares"] == "40500"
        assert terms["cancellation_date"] == "2026-06-03"
        assert terms["payment_completion_state"] == "UNKNOWN"
        from value_investment_agent.infrastructure.filings.interim_capital_distribution import parse_interim_capital_distribution
        from value_investment_agent.infrastructure.filings.sse_capital_checkpoint_v1 import parse_sse_capital_checkpoint
        pages = case["cache"][binding["sha256"]]
        with pytest.raises(ValueError, match="FULL_INTERIM_REPORT_IDENTITY_REQUIRED"):
            parse_interim_capital_distribution(pages, symbol="000568")
        with pytest.raises(ValueError, match="SSE_CHECKPOINT_FIELD_MISSING_OR_AMBIGUOUS: report code"):
            parse_sse_capital_checkpoint(pages, symbol="000568", published_date="2026-08-26")
    assert before == (sha256(path.read_bytes()).hexdigest(), path.stat().st_mtime_ns)


@pytest.mark.parametrize("damage,reason", [
    ("rollforward", "NATIVE_SHARE_ROLLFORWARD_CONFLICT"),
    ("cancellation", "NATIVE_CANCELLATION_SHARE_TABLE_CONFLICT"),
    ("statement_date", "NATIVE_STATEMENT_REPORT_PERIOD_CONFLICT"),
    ("cancellation_date", "NATIVE_CANCELLATION_PERIOD_OR_AMOUNT_CONFLICT"),
    ("unknown", "NATIVE_GROSS_ACTION_QUANTITY_UNVERIFIED"),
])
def test_continuity_consumer_blocks_competing_native_conflicts_and_unknown(case, monkeypatch, damage, reason):
    """A valid competing interval must not mask a new decoder's rejection/unknown."""
    pages = case["cache"][case["binding"]["sha256"]]
    if damage == "rollforward": pages[3] = pages[3].replace("990", "989")
    if damage == "cancellation": pages[4] = pages[4].replace("10股", "11股")
    if damage == "statement_date": pages.append("合并资产负债表编制单位：测试股份有限公司2026年9月30日")
    if damage == "cancellation_date": pages[4] = pages[4].replace("6月3日", "7月3日")
    if damage == "unknown": pages[4] = "未提供注销完成数量。"
    # Run the real shared dispatch and existing native decoder first.
    native = replay(case, start=date(2025, 12, 31))
    if damage != "unknown":
        assert native["unresolved_sources"][0]["reason"] == reason
    else:
        assert native["reports"][0]["terms"]["cancelled_shares"] == "UNKNOWN"

    a = case["analysis"]
    a["official_fact_anchors"][0]["period_end"] = "2025-12-31"
    a["source_catalog"] = [dict(id="cninfo:1225501255", kind="official_issuer_filing",
        local_path=case["binding"]["path"], sha256=case["binding"]["sha256"],
        issuer_identity=dict(security_code="000001"), location=URL)]
    # TEST_ONLY previously verified interval: isolate the continuity consumer,
    # while the competing report's fields/reasons above came from real parsing.
    interval = dict(status="NATIVE_CAPITAL_CHECKPOINT_VERIFIED", binding=case["binding"],
        source_url=URL, source_available_at="2026-10-31T09:37:21.876549+00:00",
        published_date="2026-08-26", terms=dict(kind="H1_REPORT_UNCHANGED", symbol="000001",
            unchanged_report_period=True, inherited_opening_class_scope=True,
            share_scope="TOTAL_ISSUED_SHARES", ordinary_shares="990",
            period_start="2026-01-01", period_end="2026-06-30", term_pages={}))
    returned = dict(reports=[interval], unresolved_sources=[])
    monkeypatch.setattr(service, "_native_basis_fields", lambda *args, **kwargs: returned)
    def continuity():
        return service._cash_only_native_continuity(a, date(2025, 12, 31), START, NOW,
            case["sources"], lambda b: _bound(case["root"], b), {})
    assert continuity()["status"] == "NATIVE_PERIOD_CONTINUITY_VERIFIED"
    returned = dict(reports=[interval, *native["reports"]], unresolved_sources=native["unresolved_sources"])
    result = continuity()
    assert result["status"] == ("UNVERIFIED" if damage == "unknown" else "CONFLICT")
    assert result["verified_segments"] == [] and result["uncovered_intervals"]
    assert result["current_price_basis_compatible"] is False
    assert result["formal_eligibility"] is False and result["action"] == "no_order"
    if damage == "unknown":
        item, = result["pending_action_evidence"]
        assert item["reason"] == reason and item["cancelled_shares"] == "UNKNOWN"
    else:
        assert result["unresolved_sources"][0]["reason"] == reason
        assert result["conflicts"][0]["reason"] == "NATIVE_CAPITAL_PARSER_EXPLICIT_CONFLICT"
        assert result["conflicts"][0]["parser_reason"] == reason
