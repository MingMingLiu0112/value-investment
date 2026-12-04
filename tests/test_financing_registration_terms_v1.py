"""Offline DFI layout contract; archived originals run only with explicit root."""

from copy import deepcopy
from pathlib import Path
import hashlib
import json
import os

import pytest

from value_investment_agent.infrastructure.filings.financing_registration_terms_v1 import (
    parse_financing_registration_terms,
)
from value_investment_agent.infrastructure.filings.pdf_text import extract_pages
from value_investment_agent.infrastructure.filings.operating_event_terms import _Original


ISSUER = "测试实业集团股份有限公司"
HEADER = "证券代码：123456 证券简称：测试 公告编号：临2026-025\n"
FOOTER = "特此公告\n" + ISSUER + "\n董 事 会\n二〇二六年四月三十日"
APPLICATION = (HEADER + ISSUER + "关于申请注册发行多品种债务融资工具（DFI）的公告\n"
    "公司拟申请注册发行多品种债务融资工具（DFI）。\n"
    "多品种债务融资工具（DFI）项下所有债务融资工具的余额合计不超过450亿元人民币。\n"
    "发行期限均最长不超过10年。\n"
    "（九）募集资金用途\n募集资金将用于补充公司营运资金、偿还金融机构借款及法律法规允许的其他用途。\n"
    "（十）增信措施\n尚需提交公司2025年年度股东会审议批准，并获得有关监管部门的发行批准、许可、备案或登记后实施。\n"
    + FOOTER)
ACCEPTANCE = (HEADER + ISSUER + "关于收到中国银行间市场交易商协会《接受注册通知书》的公告\n"
    "公司近日收到编号为“中市协注〔2026〕DFI57号”《接受注册通知书》，交易商协会接受公司债务融资工具注册。\n"
    "注册自本通知书落款之日起2年内有效。每期发行时应确定当期主承销商、发行产品、发行规模、发行期限等要素。\n"
    "公司将择机发行。\n" + FOOTER)


@pytest.mark.parametrize("body,kind", [
    (APPLICATION, "REPORTED_DFI_REGISTRATION_APPLICATION"),
    (ACCEPTANCE, "REPORTED_DFI_REGISTRATION_ACCEPTANCE")])
def test_offline_incomplete_layouts_never_claim_full_parse(body, kind):
    pages = [body]
    before = deepcopy(pages)
    with pytest.raises(ValueError, match="FINANCING_REGISTRATION_FULL_BODY_UNSUPPORTED"):
        parse_financing_registration_terms(pages, symbol="123456")
    assert pages == before


@pytest.mark.parametrize("damage", ["symbol", "missing_purpose", "unknown_purpose", "unknown_term", "duplicate_cap", "unsupported", "completion_claim", "extra_section", "extra_cash_claim"])
def test_offline_rejects_unknown_or_conflicting_terms(damage):
    body = APPLICATION
    if damage == "symbol":
        with pytest.raises(ValueError, match="SYMBOL_MISMATCH"):
            parse_financing_registration_terms([body], symbol="654321")
        return
    if damage == "missing_purpose":
        body = body.replace("募集资金将用于", "资金可能用于")
    elif damage == "unknown_purpose":
        body = body.replace("补充公司营运资金", "购买高风险资产")
    elif damage == "unknown_term":
        body = body.replace("最长不超过10年", "最长不超过101年")
    elif damage == "duplicate_cap":
        body = body.replace("发行期限均", "余额合计不超过80亿元人民币。发行期限均")
    elif damage == "completion_claim":
        body = body.replace("发行期限均", "募集资金已到账。发行期限均")
    elif damage == "extra_section":
        body = body.replace("特此公告", "四、新增融资义务\n特此公告")
    elif damage == "extra_cash_claim":
        body = body.replace("发行期限均", "募集资金已经划入账户。发行期限均")
    else:
        body = body.replace("申请注册发行", "已经完成发行")
    with pytest.raises(ValueError, match="FINANCING_REGISTRATION_"):
        parse_financing_registration_terms([body], symbol="123456")


def test_unrecognized_non_section_prose_rejected():
    body = APPLICATION.replace("特此公告", "另有未解释的约束条款。\n特此公告")
    with pytest.raises(ValueError, match="FINANCING_REGISTRATION_FULL_BODY_UNSUPPORTED"):
        parse_financing_registration_terms([body], symbol="123456")


def test_real_124_window_originals_only_with_explicit_root():
    root_text = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_text:
        pytest.skip("F2_FINANCING_REAL_ROOT not set; real PDF verification not run")
    root = Path(root_text).resolve(strict=True)
    observation = json.loads((root / "runtime/f2-yili-complete-window-20261204T011240/observation.json").read_text(encoding="utf-8"))
    cases = (
        ("1225259552", 3, "dc818313007ddab9b27528720cd3a17aebf7c758808d045ac814cc188dbf628c", "REPORTED_DFI_REGISTRATION_APPLICATION", "2026-04-30"),
        ("1225496541", 2, "67e97a323a9cde855100237a15e8847252371b6e056fd59332d2e399397102af", "REPORTED_DFI_REGISTRATION_ACCEPTANCE", "2026-08-25"),
    )
    for ident, page_count, digest, kind, signed in cases:
        source, = (item for item in observation["source_bindings"] if item["id"] == "cninfo:" + ident)
        path = root / source["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest == source["sha256"]
        pages = extract_pages(path)
        assert len(pages) == page_count
        result = parse_financing_registration_terms(pages, symbol="600887")
        assert result["event_type"] == kind and result["document_signed_date"] == signed
        assert result["physical_pages"] == list(range(1, page_count + 1))
        assert result["cash_received_cny"] is None and result["issued_amount_cny"] is None
        assert result["action"] == "no_order" and result["model_inputs_changed"] is False
        assert result["all_originals_parsed"] is True
        assert result["parsing_scope"] == "FULL_RECOGNIZED_ORIGINAL"
        if kind.endswith("APPLICATION"):
            assert result["proposed_outstanding_cap_cny"] == "45000000000"
            assert result["proposed_max_product_term_years"] == 10
            compact = _Original(pages).text
            variant = compact.replace("450亿元人民币", "320亿元人民币").replace(
                "最长不超过10年", "最长不超过8年").replace(
                "补充公司营运资金、偿还金融机构借款及法律法规允许的其他用途",
                "偿还金融机构借款")
            changed = parse_financing_registration_terms([variant], symbol="600887")
            assert changed["proposed_outstanding_cap_cny"] == "32000000000"
            assert changed["proposed_max_product_term_years"] == 8
            assert changed["proposed_use"] == "偿还金融机构借款"
        else:
            assert result["registration_notice_number"] == "中市协注〔2026〕DFI57号"
            assert result["registration_validity_years"] == 2
            assert result["accepted_registration_amount_cny"] is None
            compact = _Original(pages).text
            changed = parse_financing_registration_terms(
                [compact.replace("日起2年内有效", "日起3年内有效")], symbol="600887")
            assert changed["registration_validity_years"] == 3
        compact = _Original(pages).text
        with pytest.raises(ValueError, match="FINANCING_REGISTRATION_"):
            parse_financing_registration_terms(
                [compact.replace("特此公告", "新增资金约束事项。特此公告")], symbol="600887")
        with pytest.raises(ValueError, match="FINANCING_REGISTRATION_"):
            parse_financing_registration_terms(
                [compact.replace("关于", "新增融资承诺关于", 1)], symbol="600887")
