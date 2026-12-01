"""Bounded SW source probe. Index membership is not industry-classification proof."""
import json
import hashlib
import re
from pathlib import Path
from datetime import date

SW_COMPONENT_URL = "https://www.swsresearch.com/institute-sw/api/index_publish/details/component_stocks/"


def industry_series(provider, industry_id, *, as_of, member_series=None):
    date.fromisoformat(str(as_of))
    config = json.loads((provider.root / "config/industry-representatives-v2.json").read_text(encoding="utf-8"))
    matches = [row for row in config["industries"] if row["industry_id"] == industry_id]
    if len(matches) != 1:
        raise ValueError("UNKNOWN_SW2021_INDUSTRY")
    item = matches[0]
    code = item["industry_index_code"].removesuffix(".SI")
    if not code.isdigit() or len(code) != 6:
        raise ValueError("INVALID_SW_INDEX_CODE")
    params = dict(swindexcode=code, page="1", page_size="10000")
    result = dict(entity_type="industry", entity_id=industry_id, name=item["industry_name"],
        points=[], status="SOURCE_UNAVAILABLE", retryable=True, source_refs=[],
        expected_member_count=None, actual_member_count=0, missing_members=[],
        membership=dict(requested_as_of=str(as_of), index_code=code, complete=False),
        descriptor=dict(provider="SWSResearch", taxonomy="SW2021", taxonomy_id="SW2021",
            method_id="SW2021_COMPLETE_CLASSIFICATION_AGGREGATE_V1",
            membership_basis="FIXED_AS_OF_RETROSPECTIVE", coverage_basis="UNKNOWN",
            pit=False, historical_signal_eligible=False, currency="CNY",
            limitation="Current revised evidence; index constituents alone do not establish complete industry classification."),
        recovery_action="Acquire a complete dated SW2021 classification membership original; then reuse verified stock components.",
        action="no_order")
    try:
        snapshot = _classification_snapshot(provider.root, industry_id, str(as_of))
        if snapshot is not None:
            return _aggregate_snapshot(provider, result, snapshot, member_series or {}, str(as_of))
    except Exception as exc:
        if provider.cancelled() or isinstance(exc, InterruptedError):
            raise InterruptedError("TASK_CANCELLED") from exc
        result.update(status="PARTIAL", reason="CLASSIFICATION_INPUT_INVALID: " + str(exc),
            gaps=["CLASSIFICATION_INPUT_INVALID"], retryable=False)
        return result
    refs = result["source_refs"]
    try:
        if provider.cancelled():
            raise InterruptedError("TASK_CANCELLED")
        body, ref = provider._get(SW_COMPONENT_URL, params)
        refs.append(ref)
        data = json.loads(body)["data"]
        rows, count = data["results"], data["count"]
        if isinstance(count, bool) or int(count) != count or not isinstance(rows, list):
            raise ValueError("SW_MEMBER_SCHEMA_MISMATCH")
        count = int(count)
        if count <= 0 or count != len(rows):
            raise ValueError("SW_MEMBER_RESPONSE_INCOMPLETE")
        codes = []
        for row in rows:
            stock = str(row["stockcode"])
            if len(stock) != 6 or not stock.isdigit() or not row.get("stockname"):
                raise ValueError("SW_MEMBER_IDENTITY_INVALID")
            codes.append(stock)
        if len(set(codes)) != count:
            raise ValueError("SW_MEMBER_DUPLICATE")
        result["membership"].update(index_member_count=count, index_members=rows,
            observed_at=ref.get("fetched_at"), index_response_complete=True)
        result.update(status="MEMBERSHIP_SCOPE_UNVERIFIED", retryable=False,
            reason="SW_INDEX_MEMBERS_NOT_VERIFIED_AS_COMPLETE_SW2021_CLASSIFICATION",
            gaps=["CLASSIFICATION_UNIVERSE_COMPLETENESS", "CLASSIFICATION_SNAPSHOT_DATE"])
    except Exception as exc:
        if provider.cancelled() or isinstance(exc, InterruptedError):
            raise InterruptedError("TASK_CANCELLED") from exc
        result.update(reason=type(exc).__name__ + ": " + str(exc)[:600],
            gaps=["SW2021_COMPLETE_MEMBERSHIP_UNAVAILABLE"],
            source_failure=dict(url=SW_COMPONENT_URL, params=params,
                error_type=type(exc).__name__, message=str(exc)[:600]))
    # Injected representatives are reusable inputs, never evidence of the universe.
    return result



def _sealed_json(root, ref):
    """Read a locally admitted artifact, never a network URL or unchecked path."""
    path = (root / ref["path"]).resolve()
    if not path.is_relative_to(root.resolve()):
        raise ValueError("ARTIFACT_OUTSIDE_ROOT")
    body = path.read_bytes()
    if hashlib.sha256(body).hexdigest() != ref["sha256"]:
        raise ValueError("ARTIFACT_HASH_MISMATCH")
    return json.loads(body)


def _classification_snapshot(root, industry_id, as_of):
    """Admission contract (not an automatic classification attestation).

    runtime/valuation-observation-v1/classification/<L1 code>/<as_of>.json
    is a manifest {snapshot: {path, sha256}}. The sealed normalized snapshot
    requires schema_version sw2021.complete-classification.v1, taxonomy SW2021,
    universe_kind INDUSTRY_CLASSIFICATION, complete true, industry_id,
    snapshot_date, expected_member_count, members [{entity_id, issuer_id,
    listed_from}], and source_refs [{path,sha256,url,scope_excerpt}]. Original
    references must be retained and locally hash verified. An admission producer
    must verify the complete classification scope from those originals; this
    consumer does not promote index responses to that contract.
    Optional component_refs maps entity_id to sealed existing stock raw JSON.
    """
    path = root / "runtime/valuation-observation-v1/classification" / industry_id.split(":")[-1] / (as_of + ".json")
    if not path.exists():
        return None
    manifest_bytes = path.read_bytes()
    manifest = json.loads(manifest_bytes)
    snap = _sealed_json(root, manifest["snapshot"])
    required = dict(schema_version="sw2021.complete-classification.v1", taxonomy="SW2021",
                    universe_kind="INDUSTRY_CLASSIFICATION", industry_id=industry_id, snapshot_date=as_of)
    if any(snap.get(k) != v for k, v in required.items()) or snap.get("complete") is not True:
        raise ValueError("COMPLETE_DATED_CLASSIFICATION_REQUIRED")
    rows = snap["members"]
    if not rows or type(snap["expected_member_count"]) is not int or len(rows) != snap["expected_member_count"]:
        raise ValueError("CLASSIFICATION_MEMBER_COUNT_MISMATCH")
    ids, issuers = set(), set()
    for row in rows:
        if not re.fullmatch(r"(SSE|SZSE|BSE):[0-9]{6}", row["entity_id"]):
            raise ValueError("CLASSIFICATION_SECURITY_INVALID")
        if not isinstance(row["issuer_id"], str) or not row["issuer_id"].strip():
            raise ValueError("CLASSIFICATION_ISSUER_REQUIRED")
        if row["entity_id"] in ids or row["issuer_id"] in issuers:
            raise ValueError("CLASSIFICATION_DUPLICATE_ISSUER_OR_SECURITY")
        if date.fromisoformat(row["listed_from"]) > date.fromisoformat(as_of):
            raise ValueError("CLASSIFICATION_UNLISTED_MEMBER")
        ids.add(row["entity_id"]); issuers.add(row["issuer_id"])
    if not snap.get("source_refs"):
        raise ValueError("CLASSIFICATION_ORIGINAL_REQUIRED")
    for ref in snap["source_refs"]:
        original = (root / ref["path"]).resolve()
        if not original.is_relative_to(root.resolve()):
            raise ValueError("ARTIFACT_OUTSIDE_ROOT")
        if not ref.get("scope_excerpt") or not str(ref.get("url", "")).startswith("https://"):
            raise ValueError("CLASSIFICATION_SCOPE_EVIDENCE_REQUIRED")
        if hashlib.sha256(original.read_bytes()).hexdigest() != ref["sha256"]:
            raise ValueError("CLASSIFICATION_ORIGINAL_HASH_MISMATCH")
    snap["admission_refs"] = [dict(path=str(path.relative_to(root)), sha256=hashlib.sha256(manifest_bytes).hexdigest()), manifest["snapshot"]]
    return snap


def _aggregate_snapshot(provider, result, snap, supplied, as_of):
    from ...domain.valuation_observation.aggregation_v1 import aggregate_group
    from ...domain.valuation_observation.contracts_v1 import serialize
    rows = snap["members"]
    components, failures = {}, {}
    refs = list(snap["source_refs"]) + snap["admission_refs"]
    for member in rows:
        if provider.cancelled():
            raise InterruptedError("TASK_CANCELLED")
        key = member["entity_id"]
        try:
            raw = supplied.get(key)
            if raw is None and key in snap.get("component_refs", {}):
                ref = snap["component_refs"][key]
                raw = _sealed_json(provider.root, ref)
                refs.append(ref)
            if raw is None:
                raise ValueError("MEMBER_COMPONENTS_MISSING")
            d = raw["descriptor"]
            if (raw["entity_id"] != key or raw["financial_context"]["issuer_id"] != member["issuer_id"]
                or d.get("method_id") != "PROVIDER_CAP_REPORTED_EARNINGS_BRIDGE_V2"
                or d.get("currency") != "CNY" or d.get("amount_unit") != "CNY"
                or d.get("capital_basis") != "A_PRICE_TIMES_ISSUER_TOTAL_SHARES_NOT_AH_COMBINED_MARKET_VALUE"
                or d.get("earnings_measure") != "CONSOLIDATED_PARENT_NETPROFIT_TTM"):
                raise ValueError("MEMBER_FINANCIAL_BASIS_MISMATCH")
            points = {}
            for point in raw["points"]:
                date.fromisoformat(point["date"])
                if point["date"] in points:
                    raise ValueError("MEMBER_DUPLICATE_DATE")
                points[point["date"]] = point
            components[key] = points
            refs.extend(d.get("source_refs", []))
        except (ValueError, KeyError, TypeError, OSError) as exc:
            failures[key] = str(exc)
    observed = [day for points in components.values() for day in points if day <= as_of]
    calendar = provider.calendar() if observed else dict(dates=[], source_refs=[])
    refs.extend(calendar.get("source_refs", []))
    days = [day for day in calendar["dates"] if observed and min(observed) <= day <= as_of]
    points = []
    all_missing = set(failures)
    for day in days:
        expected = [m for m in rows if m["listed_from"] <= day]
        inputs, missing = [], []
        for member in expected:
            point = components.get(member["entity_id"], {}).get(day)
            if point is None or point.get("market_cap") is None or point.get("earnings_ttm") is None:
                missing.append(member["entity_id"])
                continue
            inputs.append(dict(issuer_id=member["issuer_id"], currency="CNY", scope="CONSOLIDATED",
                earnings_basis="ATTRIBUTABLE_TO_PARENT", accounting_basis="PROVIDER_CURRENT_REVISION_UNVERIFIED_COMPARABILITY",
                capital_basis="A_PRICE_ISSUER_TOTAL_COMMON_SHARES", earnings_measure="TTM",
                market_cap=point["market_cap"], earnings=point["earnings_ttm"]))
        aggregate = serialize(aggregate_group(inputs, expected_issuer_ids=[m["issuer_id"] for m in expected],
            membership_basis="CURRENT_CLASSIFICATION_LISTED_ASOF_BACKCAST"))
        all_missing.update(missing)
        aggregate.update(date=day, earnings_ttm=aggregate["earnings"], missing_members=missing,
            expected_member_count=len(expected), actual_member_count=len(inputs),
            not_yet_listed_count=len(rows)-len(expected),
            coverage_basis="PARTIAL" if missing else aggregate["coverage_basis"],
            pe_reason="MEMBER_COMPONENTS_MISSING" if missing else "NON_POSITIVE_AGGREGATE_EARNINGS" if aggregate["pe"] is None else None)
        points.append(aggregate)
    complete = bool(points) and not failures and all(p["coverage_basis"] == "COMPLETE" for p in points)
    result.update(points=points, source_refs=refs, status="AVAILABLE" if complete else "PARTIAL",
        retryable=not complete, reason=None if complete else "MEMBER_COMPONENTS_OR_DATED_POINTS_MISSING",
        expected_member_count=len(rows), actual_member_count=len(components), missing_members=sorted(all_missing),
        source_failure=failures, gaps=[] if complete else ["MEMBER_COMPONENTS_OR_DATED_POINTS_MISSING"],
        membership=dict(snapshot_date=as_of, complete=True, members=rows, source_refs=snap["source_refs"]))
    result["details"] = dict(membership=result["membership"], aggregation_points=points,
        formula="SUM_ISSUER_MARKET_CAP / SUM_PARENT_TTM_INCLUDING_LOSSES", missing_members=sorted(all_missing))
    result["descriptor"].update(coverage_basis="COMPLETE" if complete else "PARTIAL", source_refs=refs,
        method="SUM_ISSUER_CAP_OVER_SUM_PARENT_TTM_INCLUDING_LOSSES",
        observation_basis="CURRENT_REVISION_RETROSPECTIVE_NOT_PIT", membership_snapshot_date=as_of,
        coverage_start=days[0] if days else None, coverage_end=days[-1] if days else None,
        amount_unit="CNY", earnings_measure="CONSOLIDATED_PARENT_NETPROFIT_TTM",
        capital_basis="A_PRICE_TIMES_ISSUER_TOTAL_SHARES_NOT_AH_COMBINED_MARKET_VALUE",
        earnings_time_basis="NOTICE_DATE_STRICTLY_BEFORE_OBSERVATION_DAY_CURRENT_REVISIONS",
        legal_start_date=None, legal_start_status="UNVERIFIED_CLASSIFICATION_LEGAL_HISTORY_START",
        statistics_limitation="合法历史起点未经原件核实，不以首次取得数据日替代；统计充分性不足。",
        ordinary_share_earnings_verified=False,
        scope_warning="归母利润未核扣优先股/永续债分配；跨公司会计可比性未经独立核实。")
    return result
