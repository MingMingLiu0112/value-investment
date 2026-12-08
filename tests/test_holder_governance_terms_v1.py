"""TEST_ONLY holder governance layouts; archived PDF replay is opt-in."""

import hashlib
import json
import os
from pathlib import Path

import pytest

from value_investment_agent.infrastructure.filings.holder_governance_terms_v1 import (
    parse_holder_governance_terms as parse,
)
from value_investment_agent.infrastructure.filings.operating_event_terms import _GUARANTEE
from value_investment_agent.infrastructure.filings.pdf_text import extract_pages

ISSUER = "测试实业股份有限公司"
IDS = ("1225547701", "1225547678", "1225436626", "1225436623")


def fixture_pages(kind):
    plan = "2023年持股计划(第三期)"
    base = "2023年持股计划"
    heading = ("证券代码：123456 证券简称：测试 公告编号：临2026-049" + ISSUER)
    if kind == "meeting":
        body = (ISSUER + "（简称“公司”）" + plan + "第二次持有人会议依照《"
                + ISSUER + base + "》《" + ISSUER + base
                + "管理规则》的有关规定，于2026年7月21日以通讯方式召开。"
                "会议应当出席的持有人共10人，实际出席会议的持有人共9人，代表"
                + plan + "份额100.00份。本次持股计划持有人会议由管理委员会负责召集，"
                "会议符合《关于上市公司实施员工持股计划试点的指导意见》等有关规定，合法有效。"
                "会议审议并通过了以下议案，形成如下决议：审议并通过了《公司"
                + base + "持有人日常管理办法》。表决结果：同意份额100.00份，"
                "占出席会议所有持有人所持份额的100%；反对份额0份；弃权份额0份。")
        return ["1\n" + heading + plan + "第二次持有人会议决议公告" + _GUARANTEE
                + body + "特此公告" + ISSUER + "二○二六年七月二十三日"]
    body = (ISSUER + "（简称“公司”）" + base
            + "于2026年7月21日召开了持有人会议，审议并通过了关于补选公司" + base
            + "管理委员会委员的议案。公司" + base
            + "管理委员会委员张甲女士因到龄退休，辞去管理委员会委员职务。"
            "为保障持股计划后续工作的顺利开展，补选李乙先生为持股计划管理委员会委员，"
            "任期与各期持股计划存续期一致。其他管理委员会委员不变。"
            "本次补选符合《关于上市公司实施员工持股计划试点的指导意见》"
            "《上海证券交易所上市公司自律监管指引第1号——规范运作》"
            "及公司持股计划相关文件等规定，审议程序合法合规。"
            "公司将严格按照相关法律法规的要求持续履行信息披露义务。")
    return ["1\n" + heading + "关于补选" + base + "管理委员会委员的公告"
            + _GUARANTEE + body + "特此公告" + ISSUER + "董事会二○二六年七月二十三日"]


@pytest.mark.parametrize("kind", ["meeting", "replacement"])
def test_default_test_only_complete_layout(kind):
    result = parse(fixture_pages(kind), symbol="123456")
    assert result["all_originals_parsed"] is True
    assert result["parsing_scope"] == "COMPLETE_SUPPORTED_ORIGINAL"
    assert result["rights_scope"] == "HOLDER_PLAN_ONLY"
    assert result["issuer_financing_cny"] is None
    assert result["issued_share_change"] is None
    assert result["affected_model_fields"] is None
    assert result["model_impact_assessed"] is False
    assert result["action"] == "no_order"
    if kind == "meeting":
        assert result["terms"]["attended_holders"] == 9
        assert result["terms"]["votes_for"] == "100.00"
    else:
        assert result["terms"]["appointed_member"] == "李乙"


@pytest.mark.parametrize("kind,needle,extra", [
    ("meeting", "表决结果", "另行授予持有人新增投票权。"),
    ("meeting", "特此公告", "公司同期发行新股。"),
    ("replacement", "其他管理委员会委员不变", "另设共同担保安排。"),
    ("replacement", "特此公告", "计划资金限制提取。"),
])
def test_unknown_substantive_prose_rejected(kind, needle, extra):
    pages = fixture_pages(kind)
    pages[0] = pages[0].replace(needle, extra + needle)
    with pytest.raises(ValueError):
        parse(pages, symbol="123456")


@pytest.mark.parametrize("kind", ["meeting", "replacement"])
def test_identity_and_complete_page_required(kind):
    pages = fixture_pages(kind)
    with pytest.raises(ValueError):
        parse(pages, symbol="654321")
    with pytest.raises(ValueError):
        parse([pages[0].replace("特此公告", "")], symbol="123456")


def test_vote_totals_must_reconcile():
    pages = fixture_pages("meeting")
    pages[0] = pages[0].replace("反对份额0份", "反对份额1份")
    with pytest.raises(ValueError, match="HOLDER_GOVERNANCE_VOTE_NOT_RECONCILED"):
        parse(pages, symbol="123456")


@pytest.mark.parametrize("change", [
    ("实际出席会议的持有人共9人", "实际出席会议的持有人共0人"),
    ("应当出席的持有人共10人", "应当出席的持有人共0人"),
    ("代表2023年持股计划(第三期)份额100.00份", "代表2023年持股计划(第三期)份额0份"),
])
def test_zero_quorum_or_represented_units_rejected(change):
    pages = fixture_pages("meeting")
    pages[0] = pages[0].replace(*change)
    with pytest.raises(ValueError, match="HOLDER_GOVERNANCE_VOTE_NOT_RECONCILED"):
        parse(pages, symbol="123456")


@pytest.mark.parametrize("announcement_id", IDS)
def test_optin_archived_pdf_cold_replay(announcement_id):
    root_name = os.environ.get("F2_FINANCING_REAL_ROOT")
    if not root_name:
        pytest.skip("Set F2_FINANCING_REAL_ROOT for retained originals")
    root = Path(root_name)
    observation = json.loads((root / "runtime/f2-yili-complete-window-20261204T011240/observation.json")
                             .read_text(encoding="utf-8"))
    ref = next(x for x in observation["source_bindings"] if x["id"] == "cninfo:" + announcement_id)
    path = root / ref["path"]
    assert hashlib.sha256(path.read_bytes()).hexdigest() == ref["sha256"]
    pages = extract_pages(path)
    result = parse(pages, symbol=observation["symbol"])
    assert result["all_originals_parsed"] is True
    assert result["physical_pages"] == list(range(1, len(pages) + 1))
