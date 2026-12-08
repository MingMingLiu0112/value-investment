"""Successor event semantics for source-verified F2 originals; never approval."""
from copy import deepcopy

from .candidate_event_impact import build_candidate_event_impact

# These are review obligations, not default NO_EFFECT or financing assumptions.
_REVIEW = {
    "REPORTED_SHAREHOLDER_MEETING_PROCEDURAL_LEGAL_OPINION": (
        "MEETING_PROCEDURAL_OPINION_REVIEW_REQUIRED",
        "程序合法性意见文本不证明议案经济内容、材料性、股本或分配实施获批。",
        ["扫描签署页及未消费条款", "同会议议案与独立实施原件", "同候选经济材料性另行复核"]),
    "SHAREHOLDER_MEETING_RESOLUTION": (
        "SHAREHOLDER_RESOLUTION_IMPLEMENTATION_REVIEW_REQUIRED",
        "股东会表决与实际资本行动分别核验，不按批准方案调整股本或现金。",
        ["未消费的表决及法律意见", "同方案实施与注销登记原件", "同候选资金及股本影响"]),
    "REPORTED_ANNUAL_DIVIDEND_PROPOSAL": (
        "PROPOSED_ANNUAL_DISTRIBUTION_REVIEW_REQUIRED",
        "年度分配预案及历史派息勾稽不证明批准、实施或付款；同候选已计分配不得重复扣除。",
        ["同年度有权批准与最终实施原件", "登记股本及除息权益口径", "原候选已包含分配的期次与金额"]),
    "REPORTED_BOARD_RESOLUTION_TERMS": (
        "BOARD_RESOLUTION_EXECUTION_AND_IMPACT_REVIEW_REQUIRED",
        "董事会审议及表决不等于议案执行；融资、分配或资本行动须与对应实施原件关联。",
        ["议案完整正文及相关附件", "需股东会批准事项的后续决议", "实际实施与同候选经济影响"]),
    "HOLDER_PLAN_COMMITTEE_REPLACEMENT": (
        "HOLDER_GOVERNANCE_REVIEW_REQUIRED",
        "持有人管理委员会更换只证明计划治理变化，不能据此认定发行人无影响。",
        ["计划权限及发行人义务变化", "与当前候选相关的经济影响复核"]),
    "HOLDER_PLAN_MEETING_RESOLUTION": (
        "HOLDER_GOVERNANCE_REVIEW_REQUIRED",
        "持有人会议表决与发行人股东会、资本行动分开，未证明资金到账或股数连续。",
        ["计划管理办法与权利变化", "同候选相关义务与实施原件"]),
    "REPORTED_EARNINGS_BRIEFING_NOTICE": (
        "MEETING_SCHEDULE_NOT_RESEARCH_UPDATE",
        "说明会日程不是实际业绩更新；实际问答和新披露需独立核验。",
        ["实际召开及发布的问答原件", "新信息对同候选假设的影响"]),
    "REPORTED_DFI_REGISTRATION_APPLICATION": (
        "FINANCING_REGISTRATION_NOT_FUNDING",
        "申请注册只证明融资计划与待批准上限，不是已获融资、无条件授信或到账。",
        ["注册是否获接受及适用期限", "实际发行、提款及净收现原件", "与候选原借款假设的对应关系"]),
    "REPORTED_DFI_REGISTRATION_ACCEPTANCE": (
        "FINANCING_REGISTRATION_NOT_FUNDING",
        "接受注册只证明允许在有效期内另行发行；不能填补候选尚未获证的融资假设。",
        ["后续逐期发行与提款原件", "净收现、费用及偿付日程", "同一候选是否已包含该笔融资"]),
    "REPORTED_SHAREHOLDER_PLEDGE_MOVEMENTS": (
        "SHAREHOLDER_ENCUMBRANCE_REVIEW_REQUIRED",
        "质押与解质押改变股东所持股份的权利负担，不等于发行人新增股本或收到融资。",
        ["持有人权利限制和潜在控制权风险", "发行人担保或追索义务是否另有原件", "比较区间实际发行、注销与普通股连续性"]),
    "REPORTED_ANNUAL_DIVIDEND_IMPLEMENTATION_SCHEDULE": (
        "DISTRIBUTION_ENTITLEMENT_AND_MODEL_REVIEW_REQUIRED",
        "实施公告列示登记、除息及约定发放日；先核对权益与模型分配避免重复扣除，实际付款单独核验。",
        ["同一候选已计入的期次与分配金额", "估值至报价日股本及权益口径", "实际付款与到账证据（不冒充实施公告）"]),
    "REPORTED_ANNUAL_DIVIDEND_SHAREHOLDER_APPROVAL": (
        "APPROVED_ANNUAL_DISTRIBUTION_AWAITS_IMPLEMENTATION",
        "股东会表决与分配实施分开；精确期次及金额需与提案、实施原件关联，不由议案标题推定已付款。",
        ["同一年度提案和表决关联", "最终实施金额、登记日与除息日", "同候选模型中已包含分配及实际付款"]),
    "PLAN_SECONDARY_MARKET_SHARE_PURCHASE_COMPLETED": (
        "HOLDER_PURCHASE_NOT_ISSUER_CAPITAL_ACTION",
        "持股计划二级市场购买是持有人交易，不是发行人增发、注销或募集资金到账。",
        ["持股计划资金来源与发行人义务是否另有安排", "锁定与持有人权利变化", "期间发行人资本行动独立核验"]),
    "BUYBACK_CAPITAL_REDUCTION_CREDITOR_NOTICE": (
        "CREDITOR_NOTICE_NOT_COMPLETED_CANCELLATION",
        "减资债权人通知不代替登记注销生效证据；拟注销股数不得直接改写比较日股本。",
        ["登记注销完成及精确生效日", "债权人清偿或担保请求及相关现金义务", "候选已计回购现金与股份口径"]),
    "REPORTED_FUND_INVESTMENT_PERIOD_AMENDMENT": (
        "FUND_COMMITMENT_TIMING_REVIEW_REQUIRED",
        "基金投资期调整影响潜在资金占用时点；不等于承诺免除、实缴完成或新增融资。",
        ["同基金修订及登记原件关联", "未缴承诺、实际资金调用和期限", "候选现金路径与终端承诺是否需更新"]),
    "REPORTED_FUND_AMENDMENT_REGISTRATION": (
        "FUND_AMENDMENT_REGISTRATION_REVIEW_REQUIRED",
        "基金变更登记须与原修订配对；登记完成不证明出资付款或未来现金需求已经消失。",
        ["同基金及同修订版本关联", "资金调用、未缴承诺及现金限制", "同一候选期限与资金政策复核"]),
    "REPORTED_PERIOD_OPERATING_BREAKDOWN": (
        "OPERATING_MIX_REVIEW_REQUIRED",
        "收入结构按原件期间和范围核对原预测；分部收入不直接证明量价、利润或股东现金。",
        ["同期间同口径模型基线", "成本和量价传导及持续性", "是否需要经营假设后继版本"]),
}


def build_candidate_event_impact_v2(analysis, events):
    result = build_candidate_event_impact(analysis, events)
    result["event_semantics_version"] = "candidate-event-impact-v2"
    for item in result["items"]:
        rule = _REVIEW.get(item["event_type"])
        if rule is None:
            continue
        item["status"], item["rationale"], required = rule
        item["unresolved_inputs"] = list(required)
        item["event_semantics_version"] = "candidate-event-impact-v2"
    # Partial originals carry usable terms but cannot enter the complete-event
    # calculator. Retain them as candidate-bound review work, without promoting
    # source coverage or computing an effect from incomplete clauses.
    if result["status"] == "CANDIDATE_ECONOMIC_PATH_UNAVAILABLE":
        return result
    candidate = analysis["review_binding"]["candidate_binding"]
    for event in events:
        if (event.get("status") != "PARTIALLY_VERIFIED_SOURCE_TERMS"
                or event.get("candidate_binding") != candidate
                or event.get("input_descriptor_sha256") != analysis["input_descriptor_sha256"]
                or not event.get("unresolved")):
            continue
        for fact in event.get("facts", []):
            parsed = fact["terms"]
            kind = parsed.get("event_type")
            rule = _REVIEW.get(kind)
            required = list(rule[2]) if rule else ["完整条款与本候选的经济影响"]
            required.insert(0, "补齐原件未消费条款后重新核验；当前不是完整公告结论")
            result["items"].append(dict(
                announcement_id=event["announcement_id"], title=event["title"],
                event_type=kind, published_at=event["published_at"],
                evidence_binding=deepcopy(fact["binding"]), source_url=fact["source_url"],
                source_available_at=fact["source_available_at"],
                status="PARTIAL_SOURCE_IMPACT_REVIEW_REQUIRED",
                rationale="已核条款保留供本候选复核；未消费条款可能改变结论，暂不量化模型影响。",
                source_coverage="PARTIAL", all_originals_parsed=False,
                unresolved_source_sections=deepcopy(event["unresolved"]),
                affected_model_fields=list(parsed.get("affected_model_fields") or []),
                unmapped_model_fields=list(parsed.get("affected_model_fields") or []),
                consumed_model_values=[], derived_price_changes=[], derived_financial_changes=[],
                unresolved_inputs=required, quantified_profit_effect=None,
                model_inputs_changed=False, model_recalculation_completed=False,
                formal_decision=False, action="no_order"))
    if result["items"]:
        result["status"] = "UNAPPROVED_RESEARCH_DRAFT"
    return result
