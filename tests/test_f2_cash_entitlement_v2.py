"""F2 annual gross-cash wiring; exact inclusion never means settlement."""
from copy import deepcopy
from hashlib import sha256
import os
from pathlib import Path
import socket

import pytest
from pypdf import PdfWriter

from value_investment_agent.application.research.f2_cash_entitlement_v2 import read_f2_cash_entitlement
from value_investment_agent.application.research.value_research_analysis import _bound
from test_pending_candidate_alignment import reconciliation, reconcile, cash


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    def deny(*a, **k): raise AssertionError("Network forbidden")
    monkeypatch.setattr(socket.socket, "connect", deny)
    monkeypatch.setattr(socket, "create_connection", deny)


def pages():
    return ["证券代码：000568 证券简称：样本 2019年度分红派息实施公告"
        "样本股份有限公司。现金分红金额为200.00元（含税）。公司总股本由110股变动至100股。"
        "本次利润分配不送红股，不以资本公积金转增股本。",
        "二、本次实施的利润分配方案公司2019年度利润分配方案以固定总额的方式分配："
        "以公司现有总股本剔除已回购股份0股后的100股为基数，"
        "向全体股东每10股派20.00元人民币现金（含税；其他说明）。"
        "三、分红派息日期1.股权登记日：2020年1月1日。"
        "2.除权除息日：2020年1月2日。四、分红派息对象",
        "五、分配方法1.公司此次委托中国结算深圳分公司代派的A股股东现金红利"
        "将于2020年1月2日通过股东托管证券公司（或其他托管机构）直接划入其资金账户。"
        "2.以下A股股东的现金红利由我公司自行派发：",
        "董事会2020年1月1日"]


@pytest.mark.parametrize("damage", [None, "issuer", "amount", "date", "missing_amount"])
def test_adapter_uses_verified_original_total_and_preserves_payment_uncertainty(damage):
    original = pages()
    if damage == "issuer": original[0] = original[0].replace("000568", "600887")
    if damage == "amount": original[0] = original[0].replace("200.00", "210.00")
    if damage == "date": original[2] = original[2].replace("2020年1月2日", "2019年1月2日")
    if damage == "missing_amount": original[0] = original[0].replace("现金分红金额为200.00元（含税）。", "")
    before = deepcopy(original)
    if damage:
        with pytest.raises(ValueError): read_f2_cash_entitlement(original, symbol="000568")
    else:
        result = read_f2_cash_entitlement(original, symbol="000568")
        assert result["gross_declared_cash_cny"] == "200.00"
        assert result["cash_payment_status"] == "ISSUER_DIRECT_PAYMENT_UNVERIFIED"
        assert result["issuer_direct_payment_date"] is None
        assert "cash_payment_date" not in result
        assert result["gross_declared_cash_evidence"][0]["physical_page"] == 1
    assert original == before


@pytest.mark.parametrize("damage", [None, "closure_amount", "closure_date", "closure_source", "missing_closure"])
def test_real_parsers_feed_both_f2_consumers_without_payment_or_quote_admission(reconciliation, monkeypatch, damage):
    from value_investment_agent.infrastructure.filings import pdf_text
    case = reconciliation
    a = case["analysis"]
    a["symbol"] = a["valuation"]["symbol"] = "000568"
    a["source_catalog"][0]["issuer_identity"]["security_code"] = "000568"
    case["anchor"]["excerpt"] = case["anchor"]["excerpt"].replace("600519", "000568")
    path = case["root"] / "runtime/cash.pdf"
    writer = PdfWriter(); writer.add_blank_page(width=101, height=101)
    with path.open("wb") as stream: writer.write(stream)
    ref = dict(path="runtime/cash.pdf", sha256=sha256(path.read_bytes()).hexdigest())
    # Only PDF decoding is substituted. Both existing parsers and F2 matching run.
    text = "".join(pages())
    monkeypatch.setattr(pdf_text, "extract_pages", lambda p: [text] if p == path else [case["anchor"]["excerpt"]])
    source = dict(binding=ref, source_url="https://static.cninfo.com.cn/finalpage/2020-01-01/124.PDF",
        available_at=case["anchor"]["available_at"], physical_page=1, excerpt=text)
    row = cash(case, in_period=True); row["evidence"] = [source]
    case["ledger"]["distributions"] = [row]
    case["windows"][0].update(source_integrity_verified=True, acquired_at=source["available_at"],
        announcements=[dict(announcement_id="124", title="TEST_ONLY年度分红派息实施公告",
            published_at="2020-01-01T00:00:00+08:00",
            evidence_refs=[dict(**ref, source_url=source["source_url"])])])
    closure = dict(status="PASS", reason_code="IMPLEMENTED_DISTRIBUTION_INCLUDED_IN_MODEL",
        scope="EXACT_IMPLEMENTED_DISTRIBUTION_ONLY_NOT_PERIOD_COMPLETENESS", paid_date="2020-01-02",
        per_share_cny="2", total_cny="200.00", original_binding=ref, formal_eligibility=False, action="no_order")
    if damage == "closure_amount": closure["total_cny"] = "201"
    if damage == "closure_date": closure["paid_date"] = "2020-01-03"
    if damage == "closure_source": closure["original_binding"] = dict(ref, sha256="0" * 64)
    if damage != "missing_closure": a["distribution_model_inclusion"] = lambda start, end: [closure]
    if damage in {"closure_amount", "closure_date", "closure_source"}:
        with pytest.raises(ValueError, match="CONSUMED_IMPLEMENTED_DISTRIBUTION_NOT_UNIQUELY_RECONCILED"):
            reconcile(case)
        return
    result = reconcile(case)
    observed, = result["covered_cash_implementations"]
    assert observed["status"] == "ENTITLEMENT_MATCHED_PAYMENT_UNRESOLVED"
    assert observed["matched_ledger_ids"] == [row["id"]]
    assert observed["terms"]["gross_declared_cash_cny"] == "200.00"
    assert result["unconsumed_period_cash_per_share"] == ("2" if damage else "0")
    assert result["distributions"][0]["price_deduction_applied"] == "0"
    assert not result["implemented_distribution_inclusion_complete"]
    assert not result["period_cash_coverage_complete"] and not result["current_price_basis_compatible"]
    assert "ISSUER_DIRECT_PAYMENT_UNVERIFIED" in result["reason_codes"]


def test_real_annual_original_retains_printed_total_not_rounded_multiplication():
    from decimal import Decimal
    from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
    from value_investment_agent.infrastructure.filings.szse_cash_entitlement import parse_mixed_cash_entitlement
    location = os.environ.get("NATIVE_CAPITAL_REAL_ROOT")
    if location is None: pytest.skip("Explicit retained-original root required")
    ref = dict(path="runtime/f2-000568-window-20261118T233845818123Z/000568-1225481717.pdf",
        sha256="bff4efd3a9aa3d486ffce8143117627aafa4d86dd5d0e1ecb74278ceb3b0980b")
    path = _bound(Path(location), ref)
    before = (path.stat().st_mtime_ns, sha256(path.read_bytes()).hexdigest())
    original = extract_pages(path)
    old = parse_mixed_cash_entitlement(original, symbol="000568")
    assert "gross_declared_cash_cny" not in old
    result = read_f2_cash_entitlement(original, symbol="000568")
    assert all(result[k] == value for k, value in old.items())
    assert result["gross_declared_cash_cny"] == "6501567650.57"
    assert Decimal(result["gross_declared_cash_cny"]) != Decimal(result["cash_per_share"]) * Decimal(result["eligible_distribution_shares"])
    assert result["gross_declared_cash_evidence"][0]["physical_page"] == 1
    assert result["issuer_direct_payment_date"] is None
    assert before == (path.stat().st_mtime_ns, sha256(path.read_bytes()).hexdigest())
