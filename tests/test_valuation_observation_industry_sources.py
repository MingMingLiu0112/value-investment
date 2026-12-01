import json
import pytest
from value_investment_agent.infrastructure.valuation_observation import PublicProviders


@pytest.fixture
def provider(tmp_path):
    (tmp_path / "config").mkdir()
    (tmp_path / "config/industry-representatives-v2.json").write_text(json.dumps({"industries": [dict(industry_id="SW2021:L1:110000", industry_index_code="801010.SI", industry_name="Agriculture")]}), encoding="utf-8")
    return PublicProviders(tmp_path)


def test_source_failure_is_recoverable_not_fake_points(provider, monkeypatch):
    def fail(*args, **kwargs):
        raise ConnectionError("certificate verification failed")
    monkeypatch.setattr(provider, "_get", fail)
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series={"SSE:600036": {"points": [{"pe": "10"}]}})
    assert got["points"] == [] and got["retryable"]
    assert got["status"] == "SOURCE_UNAVAILABLE"
    assert got["source_failure"]["params"]["swindexcode"] == "801010"
    assert got["source_refs"] == []
    assert got["descriptor"]["pit"] is False


def test_complete_index_not_claimed_complete_classification(provider, monkeypatch):
    calls = []
    def get(*args):
        calls.append(args)
        return json.dumps({"data": {"count": 1, "results": [{"stockcode": "600036", "stockname": "Bank"}]}}).encode(), {"sha256": "original", "fetched_at": "2026-12-01T10:00:00+08:00"}
    monkeypatch.setattr(provider, "_get", get)
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-11-30")
    assert len(calls) == 1
    assert got["status"] == "MEMBERSHIP_SCOPE_UNVERIFIED"
    assert not got["membership"]["complete"] and got["membership"]["index_response_complete"]
    assert got["descriptor"]["coverage_basis"] == "UNKNOWN"
    assert got["points"] == [] and got["source_refs"][0]["sha256"] == "original"


@pytest.mark.parametrize("rows,count", [([], 1), ([{"stockcode":"600036","stockname":"Bank"}]*2, 2), ([{"stockcode":"bad","stockname":"Bank"}], 1), ([], 0)])
def test_bad_membership_retains_original_without_fetching_components(provider, monkeypatch, rows, count):
    monkeypatch.setattr(provider, "_get", lambda *args: (json.dumps({"data": {"count": count, "results": rows}}).encode(), {"sha256": "original"}))
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01")
    assert got["status"] == "SOURCE_UNAVAILABLE" and not got["points"]
    assert got["source_refs"] == [{"sha256": "original"}]


def test_cancel_propagates(provider):
    provider.cancelled = lambda: True
    with pytest.raises(InterruptedError):
        provider.industry_series("SW2021:L1:110000", as_of="2026-12-01")


def test_unknown_industry_fails_before_network(provider):
    with pytest.raises(ValueError, match="UNKNOWN_SW2021"):
        provider.industry_series("SW2021:L1:999999", as_of="2026-12-01")



def sealed_inputs(provider, monkeypatch):
    import hashlib
    root = provider.root
    original = root / "classification-original.txt"
    original.write_text("Synthetic fixture: complete SW2021 classification, not index constituents.")
    members = [dict(entity_id="SSE:600036", issuer_id="issuer1", listed_from="2000-01-01"),
               dict(entity_id="SZSE:000001", issuer_id="issuer2", listed_from="2000-01-01")]
    snap = dict(schema_version="sw2021.complete-classification.v1", taxonomy="SW2021",
        universe_kind="INDUSTRY_CLASSIFICATION", industry_id="SW2021:L1:110000", snapshot_date="2026-12-01",
        complete=True, expected_member_count=2, members=members,
        source_refs=[dict(path=original.name, sha256=hashlib.sha256(original.read_bytes()).hexdigest(),
                         url="https://example.com/synthetic-test", scope_excerpt=original.read_text())])
    path = root / "classification.json"
    path.write_text(json.dumps(snap))
    manifest = root / "runtime/valuation-observation-v1/classification/110000/2026-12-01.json"
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps(dict(snapshot=dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))))
    monkeypatch.setattr(provider, "calendar", lambda: dict(dates=["2026-11-30", "2026-12-01"], source_refs=[]))
    def no_network(*a, **k):
        raise AssertionError("No network permitted for sealed consumption")
    monkeypatch.setattr(provider, "_get", no_network)
    raw = {}
    for member, cap, earnings in zip(members, ["100", "200"], ["20", "-5"]):
        raw[member["entity_id"]] = dict(entity_id=member["entity_id"], financial_context=dict(issuer_id=member["issuer_id"]),
            descriptor=dict(method_id="PROVIDER_CAP_REPORTED_EARNINGS_BRIDGE_V2", currency="CNY", amount_unit="CNY",
                capital_basis="A_PRICE_TIMES_ISSUER_TOTAL_SHARES_NOT_AH_COMBINED_MARKET_VALUE",
                earnings_measure="CONSOLIDATED_PARENT_NETPROFIT_TTM", source_refs=[]),
            points=[dict(date=day, market_cap=cap, earnings_ttm=earnings) for day in ["2026-11-30", "2026-12-01"]])
    return raw, path, manifest


def test_complete_classification_uses_sum_including_loss(provider, monkeypatch):
    raw, _, _ = sealed_inputs(provider, monkeypatch)
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series=raw)
    assert got["status"] == "AVAILABLE"
    assert got["descriptor"]["coverage_basis"] == "COMPLETE"
    assert got["descriptor"]["pit"] is False
    assert len(got["points"]) == 2
    point = got["points"][0]
    assert (point["market_cap"], point["earnings_ttm"], point["pe"], point["loss_count"]) == ("300", "15", "20", 1)


def test_missing_member_does_not_shrink_denominator(provider, monkeypatch):
    raw, _, _ = sealed_inputs(provider, monkeypatch)
    del raw["SZSE:000001"]
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series=raw)
    assert got["status"] == "PARTIAL"
    assert got["expected_member_count"] == 2
    assert got["missing_members"] == ["SZSE:000001"]
    assert all(p["pe"] is None and p["market_cap"] is None for p in got["points"])
    assert got["points"][0]["actual_member_count"] == 1


def test_calendar_gap_not_forward_filled(provider, monkeypatch):
    raw, _, _ = sealed_inputs(provider, monkeypatch)
    raw["SZSE:000001"]["points"].pop()
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series=raw)
    assert got["status"] == "PARTIAL"
    assert got["points"][0]["pe"] == "20"
    assert got["points"][1]["pe"] is None


def test_tampered_classification_rejected(provider, monkeypatch):
    raw, path, _ = sealed_inputs(provider, monkeypatch)
    path.write_text(path.read_text() + " ")
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series=raw)
    assert got["status"] == "PARTIAL" and got["points"] == []
    assert "HASH_MISMATCH" in got["reason"]


def test_sealed_index_scope_still_rejected(provider, monkeypatch):
    import hashlib
    raw, path, manifest = sealed_inputs(provider, monkeypatch)
    snap = json.loads(path.read_text()); snap["universe_kind"] = "INDEX_CONSTITUENTS"
    path.write_text(json.dumps(snap))
    manifest.write_text(json.dumps(dict(snapshot=dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))))
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series=raw)
    assert got["points"] == [] and "COMPLETE_DATED_CLASSIFICATION_REQUIRED" in got["reason"]



def test_sealed_component_cache_consumed_without_injection(provider, monkeypatch):
    import hashlib
    raw, path, manifest = sealed_inputs(provider, monkeypatch)
    snap = json.loads(path.read_text()); snap["component_refs"] = {}
    for index, (key, value) in enumerate(raw.items()):
        target = provider.root / ("component" + str(index) + ".json")
        target.write_text(json.dumps(value))
        snap["component_refs"][key] = dict(path=target.name, sha256=hashlib.sha256(target.read_bytes()).hexdigest())
    path.write_text(json.dumps(snap))
    manifest.write_text(json.dumps(dict(snapshot=dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))))
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01")
    assert got["status"] == "AVAILABLE" and got["points"][0]["pe"] == "20"


def test_prelisting_member_excluded_only_by_sealed_date(provider, monkeypatch):
    import hashlib
    raw, path, manifest = sealed_inputs(provider, monkeypatch)
    snap = json.loads(path.read_text()); snap["members"][1]["listed_from"] = "2026-12-01"
    path.write_text(json.dumps(snap))
    manifest.write_text(json.dumps(dict(snapshot=dict(path=path.name, sha256=hashlib.sha256(path.read_bytes()).hexdigest()))))
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series=raw)
    assert got["points"][0]["expected_member_count"] == 1
    assert got["points"][0]["not_yet_listed_count"] == 1
    assert got["points"][0]["pe"] == "5"
    assert got["points"][1]["pe"] == "20"


def test_nonpositive_total_earnings_is_complete_but_no_pe(provider, monkeypatch):
    raw, _, _ = sealed_inputs(provider, monkeypatch)
    for point in raw["SZSE:000001"]["points"]:
        point["earnings_ttm"] = "-25"
    got = provider.industry_series("SW2021:L1:110000", as_of="2026-12-01", member_series=raw)
    assert got["status"] == "AVAILABLE"
    assert got["points"][0]["earnings_ttm"] == "-5"
    assert got["points"][0]["pe"] is None
