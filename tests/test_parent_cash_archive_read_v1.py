"""Read-only checks against the retained 000568 V3 archive when explicitly available."""

from datetime import datetime, timezone
from hashlib import sha256
import os
from pathlib import Path
import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from value_investment_agent.application.research import parent_cash_archive_read_v1 as archive
from value_investment_agent.presentation.web_api import parent_cash_history_routes as routes


TASK = "rt-b2a07726eee49114693d0afc4a73cca4"


def _real():
    name = os.environ.get("F2_ARCHIVE_REAL_ROOT")
    if not name:
        pytest.skip("explicit archived research root required")
    root = Path(name).resolve()
    receipt = root / "runtime/parent-cash-task-backed-receipts" / TASK / "receipt.json"
    assert receipt.is_file(), f"explicit archive root missing {receipt}"
    return root, dict(path=receipt.relative_to(root).as_posix(),
                      sha256=sha256(receipt.read_bytes()).hexdigest())


@pytest.mark.parametrize("case,expected_status", [
    ("matched", 200),
    ("wrong_symbol", 422),
    ("unsupported_receipt", 422),
    ("recompute_mismatch", 422),
])
def test_offline_archive_valuation_route_contract(tmp_path, monkeypatch, case, expected_status):
    from value_investment_agent.application.research import parent_cash_task_completion_v1 as completion
    from value_investment_agent.application.research import parent_cash_task_alignment_v3 as alignment

    task_id = "rt-" + "a" * 32
    receipt = routes.valuation_receipt_path(tmp_path, task_id)
    receipt.parent.mkdir(parents=True)
    receipt.write_text(json.dumps({"schema_version": "offline-test-receipt"}), encoding="utf-8")
    row = dict(year=2027, direct_operating_cash_cny="100", closing_cash_cny="50",
               closing_debt_cny="10", closing_book_equity_cny="60",
               conditional_distribution_cny="2")
    scenario = dict(per_share_value="10", annual_rows=[row], terminal_method="stationary",
                    terminal_steady_distribution_cny="5")
    result = dict(symbol="600887" if case == "wrong_symbol" else "000568",
                  provenance=dict(task_id=task_id), action="no_order", formal_eligibility=False,
                  main_range_adopted=False, descriptor=dict(point_in_time=dict(valuation_date="2025-12-31")),
                  input_descriptor_sha256="a" * 64,
                  valuation=dict(assumptions=dict(scenario_calculations=dict.fromkeys(
                      ("bear", "base", "bull"), scenario))))

    def old_replay(**kwargs):
        raise ValueError("OTHER_RECEIPT_INVALID" if case == "unsupported_receipt"
                         else "PARENT_TASK_RECEIPT_OR_IMPLEMENTATION_CHANGED")

    def current_recompute(**kwargs):
        assert kwargs["expected_shared_budget_root"] == tmp_path.resolve()
        if case == "recompute_mismatch":
            raise ValueError("PARENT_ARCHIVE_COLD_RECOMPUTE_OR_HEAD_CHANGED")
        return result

    monkeypatch.setattr(completion, "replay_task_receipt", old_replay)
    monkeypatch.setattr(archive, "recompute_archive_with_current_implementation", current_recompute)
    monkeypatch.setattr(alignment, "_align_verified_parent_cash_task", lambda **kwargs: dict(
        status="ALIGNED_FOR_RESEARCH_COMPARISON", currentpricecomparison=True,
        reason_codes=[], quote=dict(status="QUALIFIED", quote_date="2026-11-25",
                                    latest_completed_session="2026-11-25", current_price="33.58")))
    monkeypatch.setattr(routes, "resolve_research_task_root", lambda _: tmp_path)
    monkeypatch.setattr(routes, "authorize", lambda *args, **kwargs: None)
    app = FastAPI()
    routes.register_parent_cash_history_routes(app, project=tmp_path, sessions=None, port=0)
    response = TestClient(app).get(
        f"/api/v1/operating-research/parent-cash-tasks/v3/{task_id}/valuation",
        params=dict(symbol="000568"))
    assert response.status_code == expected_status
    payload = response.json()
    if case == "matched":
        assert payload["status"] == "VERIFIED_CONDITIONAL_VALUATION"
        assert payload["read_mode"] == "CURRENT_IMPLEMENTATION_RECOMPUTE_MATCHES_ARCHIVE"
        assert payload["qualified_close"] == dict(trade_date="2026-11-25", close_cny="33.58")
        assert payload["current_comparable"] is False
        assert payload["comparison_quote"] is None
        assert "ARCHIVE_READ_ONLY_NOT_CURRENT_CANDIDATE" in payload["alignment_reason_codes"]
        assert payload["action"] == "no_order" and payload["formal_eligibility"] is False
    else:
        assert payload["status"] == "PARENT_TASK_VALUATION_UNAVAILABLE"


def _stamp(path):
    stat = path.stat()
    return path.read_bytes(), stat.st_mtime_ns, stat.st_size


def _expected_shared(root):
    return root.parent / "vf1"


def test_offline_archive_rejects_unknown_implementation_before_recompute(tmp_path, monkeypatch):
    from value_investment_agent.application.research import parent_cash_task_receipt_v3 as receipt_v3

    root = tmp_path.resolve()
    sealed = dict(schema_version=receipt_v3.RECEIPT_SCHEMA, action="no_order",
                  formal_eligibility=False, implementation_sha256={
                      **receipt_v3._implementations(),
                      "valuation_models/direct_owner_cash_v2.py": "0" * 64},
                  inputs=dict(task_id="rt-" + "a" * 32))
    pin = receipt_v3._write(root, root / "runtime/receipt.json", sealed)
    monkeypatch.setattr(archive, "_ArchiveService", lambda *_: pytest.fail("unsupported archive was opened"))
    with pytest.raises(ValueError, match="PARENT_ARCHIVE_RECEIPT_UNSUPPORTED"):
        archive.recompute_archive_with_current_implementation(
            root=root, receipt_binding=pin, now=datetime.now(timezone.utc),
            expected_shared_budget_root=tmp_path)


def test_explicit_real_root_missing_receipt_fails(tmp_path, monkeypatch):
    monkeypatch.setenv("F2_ARCHIVE_REAL_ROOT", str(tmp_path))
    with pytest.raises(AssertionError, match="explicit archive root missing"):
        _real()


def test_real_archive_current_recompute_preserves_task_and_budget(tmp_path):
    root, binding = _real()
    directory = root / "runtime/research-task-execution-v1/parent-cash-task-v3" / TASK
    spec = archive._read(root, binding)
    task = archive._ArchiveService(root)
    _, state, head = task._load(TASK)
    paths = [directory / "current.json", directory / "input.json", root / head["path"]]
    shared = _expected_shared(root)
    paths.extend(shared / "runtime/research-task-execution-v1/live-operating-v1/budget" /
                 charge["day"] / "current.json" for charge in state["reservations"].values())
    before = {path: _stamp(path) for path in paths}
    result = archive.recompute_archive_with_current_implementation(
        root=root, receipt_binding=binding, now=datetime.now(timezone.utc),
        expected_shared_budget_root=shared)
    assert result["symbol"] == "000568"
    assert result["provenance"]["task_id"] == TASK
    assert {path: _stamp(path) for path in paths} == before
    assert spec["inputs"]["task_head"] == head


def test_real_archive_full_valuation_get(monkeypatch):
    root, binding = _real()
    shared = _expected_shared(root)
    assert shared.is_dir()
    # Exercise the registered GET and its real archive reader; quote alignment
    # remains read-only and cannot grant current-candidate status to an archive.
    monkeypatch.setattr(routes, "resolve_research_task_root", lambda _: shared)
    monkeypatch.setattr(routes, "authorize", lambda *args, **kwargs: None)
    app = FastAPI()
    routes.register_parent_cash_history_routes(app, project=root, sessions=None, port=0)
    response = TestClient(app).get(
        f"/api/v1/operating-research/parent-cash-tasks/v3/{TASK}/valuation",
        params=dict(symbol="000568"))
    assert response.status_code == 200, response.json()
    payload = response.json()
    assert payload["task_id"] == TASK and payload["symbol"] == "000568"
    assert payload["receipt_sha256"] == binding["sha256"]
    assert payload["read_mode"] == "CURRENT_IMPLEMENTATION_RECOMPUTE_MATCHES_ARCHIVE"
    assert payload["current_comparable"] is False and payload["comparison_quote"] is None
    assert "ARCHIVE_READ_ONLY_NOT_CURRENT_CANDIDATE" in payload["alignment_reason_codes"]
    assert payload["action"] == "no_order" and payload["formal_eligibility"] is False
    assert set(payload["scenarios"]) == {"bear", "base", "bull"}


@pytest.mark.parametrize("damage,reason", [
    ("implementation", "PARENT_ARCHIVE_RECEIPT_UNSUPPORTED"),
    ("task_head", "PARENT_TASK_EXACT_LIVE_SUCCESS_REQUIRED"),
    ("result", "PARENT_ARCHIVE_COLD_RECOMPUTE_OR_HEAD_CHANGED"),
    ("source", "PARENT_SOURCE_CHANGED"),
])
def test_real_archive_rejects_tampered_inputs(monkeypatch, damage, reason):
    root, binding = _real()
    original_read = archive._read
    original_facts = archive.read_parent_cash_agent_facts_v2

    if damage in {"implementation", "task_head", "result"}:
        def damaged_read(root_arg, pin):
            row = original_read(root_arg, pin)
            if pin == binding and damage == "implementation":
                row["implementation_sha256"]["valuation_models/direct_owner_cash_v2.py"] = "0" * 64
            elif pin == binding and damage == "task_head":
                row["inputs"]["task_head"]["sha256"] = "0" * 64
            elif damage == "result" and pin["path"].endswith("/result.json"):
                row["symbol"] = "600887"
            return row
        monkeypatch.setattr(archive, "_read", damaged_read)
    else:
        def damaged_facts(**kwargs):
            row = original_facts(**kwargs)
            row["input_fingerprint"] = "0" * 64
            return row
        monkeypatch.setattr(archive, "read_parent_cash_agent_facts_v2", damaged_facts)
    with pytest.raises(ValueError, match=reason):
        archive.recompute_archive_with_current_implementation(
            root=root, receipt_binding=binding, now=datetime.now(timezone.utc),
            expected_shared_budget_root=_expected_shared(root))


def test_real_archive_rejects_wrong_shared_root_before_budget_read(tmp_path, monkeypatch):
    root, binding = _real()
    monkeypatch.setattr(archive, "LiveOperatingTaskService",
                        lambda *_: pytest.fail("wrong-root budget reader constructed"))
    monkeypatch.setattr(archive, "_budget_heads",
                        lambda *args: pytest.fail("wrong-root budget was read"))
    with pytest.raises(ValueError, match="PARENT_ARCHIVE_SHARED_BUDGET_ROOT_MISMATCH"):
        archive.recompute_archive_with_current_implementation(
            root=root, receipt_binding=binding, now=datetime.now(timezone.utc),
            expected_shared_budget_root=tmp_path)
