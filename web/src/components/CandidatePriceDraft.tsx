import type {
  CandidatePriceAlignment,
  JointCapitalReview,
} from "../services/valuePolicy";

import { formatMoney } from "../utils/format";

type Review = Readonly<JointCapitalReview>;
const numberText = (value: unknown) =>
  typeof value === "string" &&
  /^\d+(\.\d+)?$/.test(value) &&
  Number.isFinite(Number(value)) &&
  Number(value) > 0;

export function candidatePriceMatches(review: Review): boolean {
  try {
    const price = review.conditional_price;
    if (
      !price ||
      price.status !== "researcher_proposal" ||
      price.schema_version !== "pending-candidate-conditional-price-v1" ||
      price.action !== "no_order" ||
      price.formal_eligibility !== false ||
      price.user_approved !== false ||
      price.formally_prepared !== false ||
      price.quantities !== null ||
      price.sourcebindings?.candidate_sha256 !==
        review.candidate_binding.sha256 ||
      (price.price_comparison?.currentpricecomparison !== undefined &&
        typeof price.price_comparison.currentpricecomparison !== "boolean") ||
      !price.draft ||
      price.draft.basis.symbol !== review.symbol ||
      !price.draft_prices ||
      price.draft_prices.add !== null ||
      price.draft_prices.exit !== null
    )
      return false;
    if (
      !Array.isArray(price.draft.rules) ||
      price.draft.rules.length !== 2 ||
      !Array.isArray(price.reopenconditions) ||
      !price.reopenconditions.every((item) => typeof item === "string") ||
      !price.proposal_validity ||
      typeof price.proposal_validity.current_valid !== "boolean" ||
      ![
        price.draft.rationale,
        price.draft.dividend_coverage_risk,
        price.draft.policy_id,
        price.draft.rule_version,
        price.draft.basis.valuation_date,
        price.proposal_validity.available_at,
        price.proposal_validity.expires_at,
        price.sourcebindings?.policy_artifact_sha256,
      ].every((item) => typeof item === "string" && item.length > 0)
    )
      return false;
    return (
      [
        ["entry", "bear"],
        ["reduce", "bull"],
      ] as const
    ).every(([action, scenario]) => {
      const rows = price.draft!.rules.filter((rule) => rule.action === action);
      const value = review.scenarios.find(
        (row) => row.scenario === scenario,
      )?.valuation_per_share;
      return (
        rows.length === 1 &&
        rows[0].scenario === scenario &&
        rows[0].value_fraction === "1" &&
        rows[0].comparison === (action === "entry" ? "LTE" : "GTE") &&
        typeof rows[0].rationale === "string" &&
        rows[0].rationale.length > 0 &&
        numberText(value) &&
        value === price.draft!.basis[scenario] &&
        value === price.draft_prices![action]
      );
    });
  } catch {
    return false;
  }
}

export function CandidatePriceDraft({
  review,
  showAlignment = true,
}: {
  review: Review;
  showAlignment?: boolean;
}) {
  const price = review.conditional_price;
  if (!price) return null;
  const valid = candidatePriceMatches(review);
  return (
    <section aria-label="本候选条件价格状态">
      <h5>
        {valid
          ? "条件价格草案：未批准的研究复核参考"
          : "条件价格：当前不能给出可靠操作价"}
      </h5>
      {price.alignment && (
        <p>
          以下为草案形成时的说明；最新行情与口径核验结果见下方“当前对齐检查”。
        </p>
      )}
      <p>
        {typeof price.explanation === "string"
          ? price.explanation
          : "条件价格依据缺失"}
      </p>
      {!valid &&
        Array.isArray(price.reason_codes) &&
        price.reason_codes.length > 0 && (
          <details>
            <summary>未形成草案的具体原因</summary>
            <ul>
              {price.reason_codes
                .filter((reason) => typeof reason === "string")
                .map((reason) => (
                  <li key={reason}>{reason}</li>
                ))}
            </ul>
          </details>
        )}
      {valid ? (
        <>
          <p>
            仅对本候选版本成立；不是当前买卖建议。低置信度下，悲观情景也可能高估，不能证明已有足够安全边际。
          </p>
          <dl>
            <dt>研究复核参考价（悲观情景，≤）</dt>
            <dd>{Number(price.draft_prices!.entry).toFixed(2)} 元/股</dd>
            <dt>估值复核参考价（乐观情景，≥）</dt>
            <dd>{Number(price.draft_prices!.reduce).toFixed(2)} 元/股</dd>
          </dl>
          {price.draft!.rules.map((rule) => (
            <p key={rule.action}>
              {rule.action === "entry" ? "关注条件" : "估值风险条件"}：
              {rule.rationale}
            </p>
          ))}
          <p>
            加仓、退出和个人股数：未形成；需原始买入逻辑、持仓与风险条件，不能由参考价代替。
          </p>
          <p>
            估值基准日：{price.draft!.basis.valuation_date}。草案窗口：
            {price.proposal_validity?.available_at} 至{" "}
            {price.proposal_validity?.expires_at}；
            {price.proposal_validity?.current_valid === true
              ? "草案在复核窗口内"
              : "草案不在有效复核窗口内，仅供历史阅读"}
            。
          </p>

          <p>阈值理由：{price.draft!.rationale}</p>
          <p>分配风险：{price.draft!.dividend_coverage_risk}</p>
          <details>
            <summary>版本、来源与重新复核条件</summary>
            <p>
              政策：{price.draft!.policy_id} / {price.draft!.rule_version}
            </p>
            <p>候选 SHA256：{price.sourcebindings?.candidate_sha256}</p>
            <p>政策 SHA256：{price.sourcebindings?.policy_artifact_sha256}</p>
            <ul>
              {(price.reopenconditions || [])
                .filter((x) => typeof x === "string")
                .map((x) => (
                  <li key={x}>{x}</li>
                ))}
            </ul>
          </details>
        </>
      ) : price.status === "researcher_proposal" ? (
        <p role="alert">价格草案与当前候选不一致，不显示参考价。</p>
      ) : null}
      {showAlignment && <CandidateAlignment review={review} />}
      <p>未注册、未批准，不生成正式操作计划；action=no_order。</p>
    </section>
  );
}

const alignmentChecks = {
  quote: "行情资格",
  capital_structure: "股本与公司行动",
  distributions: "期间分配与模型内含",
  material_events: "重大事件",
  financial_updates: "新财报与输入更新",
} as const;
const text = (value: unknown, fallback = "未提供") =>
  typeof value === "string" && value.length > 0 ? value : fallback;
const strings = (value: unknown): string[] =>
  Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
const object = (value: unknown): value is Record<string, unknown> =>
  !!value && typeof value === "object" && !Array.isArray(value);
function Reasons({ value }: { value: unknown }) {
  const rows = strings(value);
  return rows.length ? (
    <ul>
      {rows.map((reason, index) => (
        <li key={index}>{reason}</li>
      ))}
    </ul>
  ) : null;
}
export function FinancialFinancingConflicts({ value }: { value: unknown }) {
  if (!object(value) || !Array.isArray(value.consumed_closure)) return null;
  const rows = value.consumed_closure.flatMap((closure: unknown) => {
    if (!object(closure) || !object(closure.financing_comparison)) return [];
    const financing = closure.financing_comparison;
    return financing.status === "CONFLICT" && Array.isArray(financing.conflicts)
      ? financing.conflicts.filter(object)
      : [];
  });
  const scenarios = { bear: "悲观", base: "基准", bull: "乐观" };
  const fields = { new_borrowing: "借款收现", debt_repayment: "偿债支出" };
  const valid = rows.filter(
    (row) =>
      typeof row.scenario === "string" &&
      Object.prototype.hasOwnProperty.call(scenarios, row.scenario) &&
      typeof row.field === "string" &&
      Object.prototype.hasOwnProperty.call(fields, row.field) &&
      numberText(row.reported_ytd_cny) &&
      (row.modeled_full_year_cny === "0" ||
        numberText(row.modeled_full_year_cny)),
  );
  if (!valid.length) return null;
  return (
    <div>
      <p>
        母公司已披露的借还款超过全年模型金额。更新融资路径后才能完成当前价格核验。
      </p>
      <ul>
        {valid.map((row, index) => (
          <li key={index}>
            {scenarios[row.scenario as keyof typeof scenarios]}情景
            {fields[row.field as keyof typeof fields]}，已发生{" "}
            {formatMoney(String(row.reported_ytd_cny))} 元，全年模型{" "}
            {formatMoney(String(row.modeled_full_year_cny))} 元。
          </li>
        ))}
      </ul>
    </div>
  );
}

export function ParentFinancingSchedule({ value }: { value: unknown }) {
  if (
    !object(value) ||
    value.schema_version !== "parent-financing-schedule-v1" ||
    value.action !== "no_order" ||
    value.actual_later_cash_verified !== false ||
    !object(value.reported_ytd_cny) ||
    !object(value.scheduled_face_principal_by_maturity_cny)
  )
    return null;

  const cash = value.reported_ytd_cny;
  const maturity = Object.entries(
    value.scheduled_face_principal_by_maturity_cny,
  );
  const dateText = (date: unknown): date is string =>
    typeof date === "string" && /^\d{4}-\d{2}-\d{2}$/.test(date);
  const amountText = (amount: unknown): amount is string =>
    typeof amount === "string" && /^\d+(?:\.\d+)?$/.test(amount);
  if (
    !dateText(value.period_end) ||
    !amountText(cash.borrowings_received_cny) ||
    !amountText(cash.debt_repayments_paid_cny) ||
    !amountText(value.later_issuance_proceeds_at_issue_price_cny) ||
    !maturity.every(([date, amount]) => dateText(date) && amountText(amount))
  )
    return null;

  return (
    <section aria-label="母公司融资时间表">
      <p>
        截至 {value.period_end}，借款收现{" "}
        {formatMoney(cash.borrowings_received_cny)} 元， 偿债支出{" "}
        {formatMoney(cash.debt_repayments_paid_cny)} 元。
      </p>
      <p>
        此后披露发行按公告价格折算{" "}
        {formatMoney(value.later_issuance_proceeds_at_issue_price_cny)} 元。
      </p>
      {maturity.length > 0 && (
        <ul>
          {maturity.map(([date, amount]) => (
            <li key={date}>
              {date} 合同到期本金 {formatMoney(String(amount))} 元
            </li>
          ))}
        </ul>
      )}
      {object(value.policy_coverage) &&
        value.policy_coverage.status === "ASSUMPTIONS_REQUIRE_EVIDENCE" &&
        value.policy_coverage.actual_cash_verified === false &&
        Array.isArray(value.policy_coverage.scenarios) && (
          <ul aria-label="融资假设覆盖差额">
            {value.policy_coverage.scenarios
              .filter(
                (row: unknown) =>
                  object(row) &&
                  ["bear", "base", "bull"].includes(String(row.scenario)) &&
                  amountText(row.additional_funding_assumption_cny) &&
                  amountText(row.contractual_principal_shortfall_cny),
              )
              .map((row: Record<string, unknown>) => (
                <li key={String(row.scenario)}>
                  {String(row.scenario)}：超出已披露发行金额的融资假设{" "}
                  {formatMoney(String(row.additional_funding_assumption_cny))}{" "}
                  元； 本年已知到期本金相对剩余偿债预算的缺口{" "}
                  {formatMoney(String(row.contractual_principal_shortfall_cny))}{" "}
                  元。
                </li>
              ))}
          </ul>
        )}
      {object(value.policy_coverage) &&
        object(value.policy_coverage.disclosure_matching) &&
        value.policy_coverage.disclosure_matching.status ===
          "BOUND_DISCLOSURE_COMPARISON_NOT_CASH_ADOPTION" &&
        Array.isArray(value.policy_coverage.disclosure_matching.issues) && (
          <details>
            <summary>已绑定本版研究的发行原件</summary>
            <p>
              下列发行仅核对原预测的披露覆盖，不另加进借款现金，也不证明实际到账。
            </p>
            <ul>
              {value.policy_coverage.disclosure_matching.issues
                .filter(
                  (issue: unknown) =>
                    object(issue) &&
                    typeof issue.code === "string" &&
                    dateText(issue.interest_start) &&
                    dateText(issue.maturity) &&
                    amountText(issue.disclosed_gross_amount_cny),
                )
                .map((issue: Record<string, unknown>) => (
                  <li key={String(issue.code)}>
                    {String(issue.code)}：起息 {String(issue.interest_start)}，
                    到期 {String(issue.maturity)}，披露发行金额
                    {formatMoney(String(issue.disclosed_gross_amount_cny))} 元。
                    <AlignmentEvidence value={issue.sources} />
                  </li>
                ))}
            </ul>
          </details>
        )}
      <p>
        超出披露的部分是待验证融资假设，不是已确定资金缺口。发行金额不是实际到账；差额为零也不证明完整融资或偿债已核验。后续实际收付、剩余债务和续借条件待核验。
      </p>
    </section>
  );
}

function AlignmentEvidence({ value }: { value: unknown }) {
  const rows = Array.isArray(value)
    ? value.filter(
        (item) =>
          object(item) &&
          typeof item.path === "string" &&
          typeof item.sha256 === "string",
      )
    : [];
  return rows.length ? (
    <details>
      <summary>证据路径与 SHA256（{rows.length}）</summary>
      <ul style={{ overflowWrap: "anywhere" }}>
        {rows.map((ref, index) => (
          <li key={index}>
            <code>{ref.path}</code>
            <br />
            <code>{ref.sha256}</code>
          </li>
        ))}
      </ul>
    </details>
  ) : (
    <p>未提供证据绑定。</p>
  );
}

export function EventConsumptionInventory({ value }: { value: unknown }) {
  if (
    !object(value) ||
    value.schema_version !== "f2-event-consumption-inventory-v1" ||
    value.action !== "no_order" ||
    value.materiality_approved !== false ||
    value.current_comparison_granted !== false ||
    !Array.isArray(value.rows)
  )
    return null;
  const rows = value.rows.filter(object);
  if (rows.length !== value.total_announcements) return null;
  const counts = [
    ["已解析原件公告", value.parsed_announcements],
    ["代码尚未支持（CODE_GAP）", value.code_gap_announcements],
    ["原件冲突（EVIDENCE_CONFLICT）", value.evidence_conflict_announcements],
    ["来源或版式待核", value.source_or_layout_review_announcements],
  ] as const;
  if (counts.some(([, count]) => !Number.isInteger(count) || Number(count) < 0))
    return null;
  return (
    <section aria-label="公告原件消费清单">
      <p>
        公告 {rows.length} 份；
        {counts.map(([label, count]) => `${label} ${count}`).join("；")}。
        {Number.isInteger(value.partially_parsed_announcements) && (
          <>
            其中已提取部分条款 {Number(value.partially_parsed_announcements)}{" "}
            份（未计入完整解析）。
          </>
        )}
        已解析不代表整份公告股本影响已核清，也不代替人工重大性复核。
      </p>
      <details>
        <summary>逐份公告分类与来源</summary>
        <ul>
          {rows.map((row, index) => (
            <li key={`${text(row.announcement_id)}-${index}`}>
              {text(row.announcement_id)} · {text(row.title)}：
              {strings(row.gap_categories).length
                ? strings(row.gap_categories).join("、")
                : row.all_originals_parsed === true
                  ? "原件已解析；整公告影响仍待复核"
                  : "待复核"}
              {Array.isArray(row.unresolved_sources) &&
                row.unresolved_sources
                  .filter(object)
                  .map((source, sourceIndex) => (
                    <p key={sourceIndex} style={{ overflowWrap: "anywhere" }}>
                      待核原因：
                      {source.reason ===
                      "SHARE_PLEDGE_TOTAL_SHARE_PERCENT_CONFLICT"
                        ? "披露比例口径待核：合计比例与直接计算不一致，可能来自逐项舍入后求和；不据此认定股数错误。"
                        : source.reason ===
                            "PARENT_GUARANTEE_NARRATIVE_COVERAGE_INCOMPLETE"
                          ? "已核对担保协议上限及累计余额，其他条款尚未完整解析；不能据此确认全部义务或提款。"
                          : text(source.reason)}
                      <AlignmentEvidence value={[source.binding]} />
                    </p>
                  ))}
              <AlignmentEvidence value={row.verified_source_bindings} />
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}

export function InterimDistributionFollowup({ value }: { value: unknown }) {
  if (
    !object(value) ||
    value.action !== "no_order" ||
    value.formal_eligibility !== false ||
    value.actual_payment_verified !== false ||
    !object(value.proposal) ||
    !object(value.approval)
  )
    return null;
  return (
    <section aria-label="中期分红预案后续">
      <p>
        中期分红预案 {text(value.proposal.announcement_id)}：拟每股派现
        {text(value.proposal.proposed_cash_per_share_cny)} 元；股东会决议
        {text(value.approval.announcement_id)}：通过同年度议案。
        决议原件未列预案编号或金额，不能确认拟派金额已获精确批准。
      </p>
      <p>
        {value.status === "IMPLEMENTATION_MISSING"
          ? "实施公告缺失；尚无实施或实付证明。"
          : "实施与方案精确关联仍待复核；尚无实付证明。"}
        不据此确认股本或授予F2资格。
      </p>
      <AlignmentEvidence
        value={[value.proposal.binding, value.approval.binding]}
      />
    </section>
  );
}

export function NativeContinuity({ value }: { value: unknown }) {
  if (
    !object(value) ||
    value.action !== "no_order" ||
    value.formal_eligibility !== false
  )
    return null;
  const segments = Array.isArray(value.verified_segments)
    ? value.verified_segments.filter(object)
    : [];
  const checkpoints = Array.isArray(value.dated_checkpoints)
    ? value.dated_checkpoints.filter(object)
    : [];
  const gaps = Array.isArray(value.uncovered_intervals)
    ? value.uncovered_intervals.filter(object)
    : [];
  const conflicts = Array.isArray(value.conflicts)
    ? value.conflicts.filter(object)
    : [];
  return (
    <section aria-label="原生股本连续性">
      <p>
        原生股本连续性：{text(value.status)}；已核验区间 {segments.length}，
        日期检查点 {checkpoints.length}，未覆盖区间 {gaps.length}，冲突{" "}
        {conflicts.length}。 检查点相同不等于期间连续，也不确认期间分配完整。
      </p>
      {gaps.map((gap, index) => (
        <p key={index}>
          未覆盖：{text(gap.after)} 至 {text(gap.through)}。
        </p>
      ))}
      {conflicts.map((conflict, index) => (
        <p key={index}>证据冲突：{text(conflict.reason)}。</p>
      ))}
      <details>
        <summary>已核验区间和日期检查点</summary>
        <ul>
          {segments.map((segment, index) => (
            <li key={index}>
              {text(segment.period_start)} 至 {text(segment.period_end)}：
              {text(segment.ordinary_shares)} 股。
              <AlignmentEvidence value={[segment.evidence_binding]} />
            </li>
          ))}
          {checkpoints.map((checkpoint, index) => (
            <li key={`checkpoint-${index}`}>
              检查点 {text(checkpoint.as_of)}：{text(checkpoint.issued_shares)}{" "}
              股。
              <AlignmentEvidence value={[checkpoint.source_binding]} />
            </li>
          ))}
        </ul>
      </details>
    </section>
  );
}
export function candidateAlignmentMatches(review: Review): boolean {
  const alignment = review.conditional_price?.alignment;
  return (
    !!alignment &&
    alignment.schema_version === "pending-candidate-alignment-v1" &&
    alignment.action === "no_order" &&
    alignment.formal_eligibility === false &&
    typeof review.candidate_binding?.sha256 === "string" &&
    typeof review.input_descriptor_sha256 === "string" &&
    alignment.candidate_binding?.sha256 === review.candidate_binding.sha256 &&
    alignment.candidate_binding?.path === review.candidate_binding.path &&
    alignment.input_descriptor_sha256 === review.input_descriptor_sha256 &&
    typeof review.conditional_price?.draft?.basis?.valuation_date ===
      "string" &&
    alignment.valuation_date ===
      review.conditional_price.draft.basis.valuation_date
  );
}
function CandidateAlignment({ review }: { review: Review }) {
  return (
    <CandidateAlignmentPanel
      alignment={review.conditional_price?.alignment}
      matches={candidateAlignmentMatches(review)}
      researchComparison={candidateResearchComparisonMatches(review)}
    />
  );
}

const alignmentBlockerLabels = new Map([
  [
    "V3_EXACT_ORDINARY_SHARE_INTERVAL_UNVERIFIED",
    "现有股本原件未覆盖估值日至报价日的完整连续区间。",
  ],
  [
    "V3_OPENING_PENDING_EFFECTIVE_ACTION_CLOSURE_UNVERIFIED",
    "估值日已公告但尚未生效的股本或分配事项尚未核清。",
  ],
  [
    "V3_NON_CASH_ANNOUNCEMENT_NATIVE_CLASSIFICATION_UNSUPPORTED",
    "期间存在非现金分红公告，其股本影响尚未通过原件逐项核验；材料性意见不能代替股数事实。",
  ],
  [
    "V3_COMPLETE_RETAINED_WINDOW_REQUIRED",
    "尚缺完整、可重放的期间公告原件窗口。",
  ],
  [
    "V3_EFFECTIVE_ENTITLEMENT_AND_EXACT_MODEL_INCLUSION_REQUIRED",
    "已生效除息与本次估值中的分红包含关系尚未逐笔对应。",
  ],
  [
    "SHANGHAI_CLEARING_DIVIDEND_PAYMENT_UNVERIFIED",
    "缺少中国结算上海分公司实际划付的凭证。",
  ],
  [
    "ISSUER_DIRECT_DIVIDEND_PAYMENT_UNVERIFIED",
    "缺少发行人自行发放股息的实际付款凭证。",
  ],
  [
    "EXACT_COMPARISON_DATE_NATIVE_CAPITAL_ANCHOR_MISSING",
    "缺少报价日精确股本原件。",
  ],
  [
    "OPENING_PENDING_SCHEMES_AND_EFFECTIVE_ACTION_CHAIN_INCOMPLETE",
    "估值日待生效事项及之后的股本变动尚未核对完整。",
  ],
  [
    "PERIOD_DISTRIBUTIONS_AND_MODEL_INCLUSION_NOT_RECONCILED",
    "尚未核清期间分配及其中哪些已计入估值。",
  ],
  [
    "EXACT_CANDIDATE_MATERIALITY_REVIEW_NOT_BOUND",
    "尚无绑定到这份估值的重大事件影响复核。",
  ],
  [
    "REPORTED_PARENT_FINANCING_EXCEEDS_FULL_YEAR_POLICY",
    "母公司已披露融资超过模型的全年假设，须重验现金路径。",
  ],
  [
    "ISSUER_FINANCING_AFTER_RECOMPUTED_PERIOD_REQUIRES_CASH_RECONCILIATION",
    "重算期间之后的新增融资仍需与母公司现金流核对。",
  ],
]);

export function CandidateAlignmentPanel({
  alignment,
  matches,
  researchComparison = false,
}: {
  alignment?: CandidatePriceAlignment | null;
  matches: boolean;
  researchComparison?: boolean;
}) {
  if (!alignment)
    return (
      <p>
        尚未进行当前行情比较；未提供当前对齐检查，历史草案仍按原估值日阅读。
      </p>
    );
  if (!matches)
    return (
      <section aria-label="当前对齐检查">
        <p role="alert">
          当前对齐证据与候选/输入/估值日期不匹配或字段不完整，不能用于当前比较；历史草案独立保留。
        </p>
      </section>
    );
  const knownBlockers = strings(alignment.reason_codes)
    .map((reason) => alignmentBlockerLabels.get(reason))
    .filter((reason): reason is string => reason !== undefined);
  const distribution = alignment.implemented_distribution_model_inclusion;
  const quote = alignment.quote;
  const checks = Array.isArray(alignment.checks)
    ? alignment.checks.filter(
        (item) => object(item) && typeof item.id === "string",
      )
    : [];
  const qualified =
    quote?.status === "QUALIFIED" &&
    numberText(quote.current_price) &&
    typeof quote.quote_date === "string" &&
    quote.quote_date === quote.latest_completed_session;
  const missing = Object.keys(alignmentChecks).filter(
    (id) => !checks.some((item) => item.id === id),
  );
  return (
    <section aria-label="当前对齐检查">
      <h5>
        当前对齐检查：
        {researchComparison
          ? "当前研究比较口径已核验，仍未批准"
          : "口径待核，不能进行当前价值比较"}
      </h5>
      <p>
        估值日期：{text(alignment.valuation_date)}；核验时点：
        {text(alignment.evaluated_at)}。
      </p>
      {object(alignment.materiality_input_adapter) &&
        alignment.materiality_input_adapter.status ===
          "EXACT_OWNER_DISTRIBUTION_REVIEW_ENVELOPE_BOUND" &&
        alignment.materiality_input_adapter.approval_granted === false &&
        strings(alignment.reason_codes).includes(
          "EXACT_CANDIDATE_MATERIALITY_REVIEW_NOT_BOUND",
        ) && <p>公告复核材料已绑定本次估值回执，等待有权复核人签署。</p>}
      {object(distribution) &&
        distribution.reason_code ===
          "IMPLEMENTED_DISTRIBUTION_INCLUDED_IN_MODEL" &&
        distribution.status === "PASS" &&
        distribution.action === "no_order" && (
          <p>
            已计入当前估值的已实施分配：{text(distribution.paid_date)}，每股{" "}
            {nativeAmount(distribution.per_share_cny, "元")}，合计{" "}
            {nativeAmount(distribution.total_cny, "元")}
            。全期间分配仍须单独核验。
          </p>
        )}
      <details>
        <summary>原始对齐状态与比较标记</summary>
        <p>
          {text(alignment.status)} /{" "}
          {typeof alignment.currentpricecomparison === "boolean"
            ? String(alignment.currentpricecomparison)
            : "未提供"}
        </p>
      </details>
      <p>
        {text(
          alignment.explanation,
          "报价、股本、分配、事件与模型有效性分别核验。",
        )}
      </p>
      {!researchComparison && knownBlockers.length > 0 && (
        <div>
          <p>本次比较还需要核对：</p>
          <Reasons value={knownBlockers} />
        </div>
      )}
      <details>
        <summary>对齐未完成的原因代码</summary>
        <Reasons value={alignment.reason_codes} />
      </details>
      <h6>当前报价 · 独立市场事实</h6>
      <p>
        {qualified
          ? "报价已核验；价值比较口径须另核。"
          : "报价待核验，暂不作为合格当前报价。"}
      </p>
      <details>
        <summary>原始报价状态</summary>
        <p>
          {text(quote?.status)} / {text(quote?.native_status)}
        </p>
        <Reasons value={quote?.reason_codes} />
      </details>
      <p>
        当前价：
        {qualified ? quote!.current_price + " 元/股" : "未提供合格当前报价"}；
        报价日期：{text(quote?.quote_date)}；最近完成交易日：
        {text(quote?.latest_completed_session)}。
      </p>
      <p>
        {researchComparison
          ? "当前比较沿用已核验的估值、股本和分配口径；仍不是正式买卖资格，不确认分红到账。"
          : "报价合格不代表经济口径已对齐。本页不计算当前折价、安全边际或买卖结论，不改变原估值日期。"}
      </p>
      <p>{text(quote?.explanation, "未提供报价说明。")}</p>

      {quote?.bundle_binding && (
        <AlignmentEvidence value={[quote.bundle_binding]} />
      )}
      <ol>
        {checks.map((check, index) => (
          <li key={check.id + index}>
            <strong>
              {alignmentChecks[check.id as keyof typeof alignmentChecks] ||
                check.id}
            </strong>
            {" · "}
            {(
              {
                PASS: "证据检查通过（非批准）",
                BLOCKED: "受阻",
                MISSING: "缺证",
                UNKNOWN: "未知",
              } as Record<string, string>
            )[text(check.status)] || "状态待核"}
            <p>{text(check.explanation, "未提供检查说明。")}</p>
            <CheckReconciliation id={check.id} details={check.details} />
            {check.id === "capital_structure" &&
              object(check.details) &&
              object(check.details.szse_capital_export) && (
                <p>
                  深交所精确 A 股股本{" "}
                  {text(check.details.szse_capital_export.ordinary_a_shares)}{" "}
                  股， 目录日期{" "}
                  {text(check.details.szse_capital_export.comparison_date)}。
                  日期来自配对目录元数据。整体对齐状态见本项检查。
                </p>
              )}
            {check.id === "distributions" && object(check.details) && (
              <>
                <OpeningActionChain
                  value={check.details.opening_action_chain}
                />
                <InterimDistributionFollowup
                  value={check.details.interim_distribution_followup}
                />
              </>
            )}
            {check.id === "capital_structure" && object(check.details) && (
              <OperatingEventResearch
                value={check.details.opening_action_research}
                opening
              />
            )}
            {check.id === "distributions" && object(check.details) && (
              <BasisFollowup value={check.details.basis_followup} />
            )}
            <CheckInputSources id={check.id} details={check.details} />
            {check.id === "material_events" && object(check.details) && (
              <>
                <MissingPublicationWindows
                  value={check.details.missing_publication_windows}
                />
                <UnsignedMaterialitySummary
                  route={check.details.materiality_review_route}
                />
                <EventConsumptionInventory
                  value={check.details.event_consumption_inventory}
                />
              </>
            )}
            {check.id === "financial_updates" && object(check.details) && (
              <>
                <FinancialFinancingConflicts
                  value={check.details.recomputation_closure}
                />
                <ParentFinancingSchedule
                  value={check.details.parent_financing_schedule}
                />
                <OperatingEventResearch
                  value={check.details.financial_update_research}
                />
              </>
            )}
            {check.id === "material_events" && object(check.details) && (
              <OperatingEventResearch
                value={check.details.operating_event_research}
              />
            )}
            {check.id === "material_events" && object(check.details) && (
              <CandidateEventImpact
                value={check.details.candidate_event_impact}
              />
            )}
            <details>
              <summary>检查原因代码</summary>
              <Reasons value={check.reason_codes} />
            </details>
            <AlignmentEvidence value={check.evidence_bindings} />
            {object(check.details) && (
              <details>
                <summary>核验细节 · {check.id}</summary>
                <pre
                  style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}
                >
                  {JSON.stringify(check.details, null, 2)}
                </pre>
              </details>
            )}
          </li>
        ))}
      </ol>
      {missing.length > 0 && (
        <p>
          缺少检查：
          {missing
            .map((id) => alignmentChecks[id as keyof typeof alignmentChecks])
            .join("、")}
          ；未推定通过。
        </p>
      )}
      <p>
        {researchComparison
          ? "模型有效性与价格桥接已核验，仍不代表投资批准。"
          : "模型有效性或价格桥接口径待核，保留历史研究参考价。"}
      </p>
      <details>
        <summary>模型与桥接原始状态及原因</summary>
        <p>
          {text(alignment.model_validity?.status)} /{" "}
          {text(alignment.price_bridge?.bridge_status)}
        </p>
        <Reasons value={alignment.model_validity?.blockers} />
        <Reasons value={alignment.price_bridge?.blockers} />
      </details>
      <p>
        模型/桥接状态是后端核验结果，不能替代G3、策略批准或个人风险复核。跨日是否可比由证据核验结果决定。
      </p>
      <AlignmentEvidence value={alignment.evidence_bindings} />
    </section>
  );
}

const emptyReasons = (value: unknown) =>
  Array.isArray(value) && value.length === 0;
export function candidateResearchComparisonMatches(review: Review): boolean {
  if (!candidatePriceMatches(review) || !candidateAlignmentMatches(review))
    return false;
  const price = review.conditional_price!;
  const alignment = price.alignment!;
  const quote = alignment.quote;
  const bridge = alignment.price_bridge;
  const validity = alignment.model_validity;
  const checks = alignment.checks;
  if (!quote || !bridge || !validity || !Array.isArray(checks)) return false;
  return (
    alignment.status === "ALIGNED_FOR_RESEARCH_COMPARISON" &&
    alignment.currentpricecomparison === true &&
    price.proposal_validity?.current_valid === true &&
    quote.status === "QUALIFIED" &&
    numberText(quote.current_price) &&
    typeof quote.quote_date === "string" &&
    quote.quote_date === quote.latest_completed_session &&
    alignment.quote_date === quote.quote_date &&
    emptyReasons(quote.reason_codes) &&
    checks.length === Object.keys(alignmentChecks).length &&
    Object.keys(alignmentChecks).every((id) => {
      const rows = checks.filter((item) => object(item) && item.id === id);
      return (
        rows.length === 1 &&
        rows[0].status === "PASS" &&
        emptyReasons(rows[0].reason_codes)
      );
    }) &&
    emptyReasons(alignment.reason_codes) &&
    validity.status === "VALID" &&
    emptyReasons(validity.blockers) &&
    validity.symbol === review.symbol &&
    validity.model_as_of === alignment.valuation_date &&
    bridge.bridge_status === "READY" &&
    emptyReasons(bridge.blockers) &&
    bridge.model_validity_status === "VALID" &&
    bridge.quote_status === "verified_close" &&
    bridge.symbol === review.symbol &&
    bridge.quote_symbol === review.symbol &&
    bridge.valuation_date === alignment.valuation_date &&
    bridge.model_as_of === alignment.valuation_date &&
    bridge.quote_date === quote.quote_date &&
    bridge.current_price === quote.current_price &&
    typeof price.sourcebindings?.model_version === "string" &&
    bridge.model_version === price.sourcebindings.model_version &&
    bridge.valuation_bear_value === price.draft!.basis.bear &&
    bridge.valuation_base_value === price.draft!.basis.base
  );
}

function MissingPublicationWindows({ value }: { value: unknown }) {
  if (!Array.isArray(value)) return null;
  const ranges = value.flatMap((row) => {
    if (
      !object(row) ||
      typeof row.from_date !== "string" ||
      typeof row.to_date !== "string"
    ) {
      return [];
    }
    return row.from_date === row.to_date
      ? [row.from_date]
      : [`${row.from_date} 至 ${row.to_date}`];
  });
  return ranges.length > 0 ? (
    <p>尚缺已结束且完整核验的公告窗口：{ranges.join("、")}。</p>
  ) : null;
}

function CheckInputSources({ id, details }: { id: string; details: unknown }) {
  if (!["material_events", "financial_updates"].includes(id)) return null;
  const data = object(details) ? details : {};
  return (
    <section
      aria-label={`${alignmentChecks[id as keyof typeof alignmentChecks]}公告来源`}
    >
      <p>
        原件来源与事件准入分开：事实已消费不代表重大性复核通过，也不授予模型有效或当前比较资格。
      </p>
      {(
        [
          ["matched_input_sources", "已匹配输入的公告"],
          ["unresolved_sources", "尚未绑定复核的公告"],
        ] as const
      ).map(([key, label]) => {
        const value = data[key];
        const rows = Array.isArray(value) ? value.filter(object) : [];
        return (
          <section key={key} aria-label={label}>
            <h6>{label}</h6>
            {rows.length ? (
              <ul>
                {rows.map((row, index) => {
                  const consumed =
                    key === "matched_input_sources" &&
                    row.status ===
                      "EXACT_FACT_SOURCE_ALREADY_CONSUMED_NOT_EVENT_APPROVAL";
                  const refs = Array.isArray(row.evidence_refs)
                    ? row.evidence_refs.filter(object)
                    : [];
                  const sourceUrl = text(row.source_url, "");
                  let safeSourceUrl = false;
                  try {
                    safeSourceUrl = ["https:", "http:"].includes(
                      new URL(sourceUrl).protocol,
                    );
                  } catch {}
                  const fields = strings(row.consumed_fact_fields).filter(
                    (field) => field.trim(),
                  );
                  return (
                    <li key={index}>
                      <strong>{text(row.title, "公告标题未提供")}</strong>
                      <p>
                        披露日期：{text(row.published_at, "未提供披露日期")}
                      </p>
                      {consumed ? (
                        <>
                          <p>
                            原件事实已匹配当前输入（非事件批准）。已消费事实字段：
                          </p>
                          {fields.length ? (
                            <ul>
                              {fields.map((field, i) => (
                                <li key={i}>{field}</li>
                              ))}
                            </ul>
                          ) : (
                            <p>未提供已消费事实字段。</p>
                          )}
                        </>
                      ) : (
                        <p>
                          未复核原因：
                          {row.status ===
                          "NOT_BOUND_TO_CURRENT_CANDIDATE_REVIEW"
                            ? "尚未绑定当前候选的复核，不能据此认定重大性已获批准。"
                            : "未提供可识别的复核结论，仍需核对。"}
                          {typeof row.status === "string" && (
                            <>（{row.status}）</>
                          )}
                        </p>
                      )}
                      {typeof row.original_bytes_in_source_closure ===
                        "boolean" && (
                        <p>
                          原件字节在来源闭包中：
                          {row.original_bytes_in_source_closure
                            ? "是；不代表事实已消费或事件获准。"
                            : "否；尚未纳入当前来源闭包。"}
                        </p>
                      )}
                      <p>
                        原件来源（不代表事件准入）：
                        {safeSourceUrl ? (
                          <a
                            href={sourceUrl}
                            target="_blank"
                            rel="noopener noreferrer"
                          >
                            查看公告原件
                          </a>
                        ) : (
                          "未提供可用公告原件链接"
                        )}
                      </p>
                      <AlignmentEvidence value={refs} />
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p>
                {Array.isArray(value) && value.length === 0
                  ? "未列出公告；不代表无重大事件或已通过复核。"
                  : "公告来源明细缺失或格式异常，未推定通过。"}
              </p>
            )}
          </section>
        );
      })}
    </section>
  );
}

const nativeAmount = (value: unknown, unit: string) =>
  typeof value === "string" && /^-?\d+(?:\.\d+)?$/.test(value)
    ? `${value} ${unit}`
    : "未提供";

function ClosingCapital({ value }: { value: unknown }) {
  if (!object(value)) return null;
  const comparison = object(value.rollforward_comparison)
    ? value.rollforward_comparison
    : null;
  const labels: Record<string, string> = {
    EXACT_CLOSING_REPORT_ANCHOR_MISSING: "缺少比较日精确普通股原件",
    EXACT_CLOSING_REPORT_ANCHORS_CONFLICT: "多份比较日股本原件不一致",
    EXACT_REPORT_DATE_SHARES_VERIFIED: "已取得比较日精确普通股原件",
  };
  const anchors = Array.isArray(value.anchors)
    ? value.anchors.filter(object)
    : [];
  return (
    <section aria-label="比较日股本原件对账">
      <p>
        比较日 {text(value.as_of)}：{labels[text(value.status)] || "待核验"}。
      </p>
      {comparison && (
        <p>
          {comparison.status === "MATCH"
            ? "与台账滚动值一致"
            : "与台账滚动值冲突"}
          ：原件 {text(comparison.observed_ordinary_shares)} 股，台账{" "}
          {text(comparison.calculated_ordinary_shares)} 股。
        </p>
      )}
      {anchors.length > 0 && (
        <AlignmentEvidence value={anchors.map((row) => row.evidence_binding)} />
      )}
    </section>
  );
}

export function NativeSourceConsumption({
  id,
  value,
}: {
  id: string;
  value: unknown;
}) {
  if (!object(value)) return <p>未提供中报原件字段核验结果。</p>;
  const reports = Array.isArray(value.reports)
    ? value.reports.filter(object)
    : [];
  const inclusion = object(value.distribution_inclusion)
    ? value.distribution_inclusion
    : {};
  const comparisons = Array.isArray(inclusion.comparisons)
    ? inclusion.comparisons.filter(object)
    : [];
  return (
    <section
      aria-label={
        id === "capital_structure"
          ? "中报原件股本与注销核验"
          : "中报原件分配与金额核对"
      }
    >
      <h6>
        {id === "capital_structure"
          ? "中报原件股本与回购注销"
          : "中报分配预案与分红金额核对"}
      </h6>
      <p>
        核验状态：
        {value.status === "NATIVE_FIELDS_VERIFIED_CHAIN_INCOMPLETE"
          ? "原件字段已核验，行动链仍不完整"
          : value.status === "NO_SUPPORTED_SOURCE_FIELDS"
            ? "尚无已支持的原件字段"
            : "未提供可识别的核验状态"}
        。
      </p>
      <p>
        以下仅为已列中报披露范围内的事实，非截至当前完整证明；不证明其他待生效方案、后续行动或修订已全部覆盖，不代表重大性批准或当前比较获准。
      </p>
      {id === "capital_structure" && (
        <ClosingCapital value={value.closing_capital} />
      )}
      {reports.length ? (
        <ul>
          {reports.map((report, index) => {
            const terms = object(report.terms) ? report.terms : {};
            const verified = report.status === "NATIVE_REPORT_FIELDS_VERIFIED";
            const checkpoint =
              report.status === "NATIVE_CAPITAL_CHECKPOINT_VERIFIED";
            const url = text(report.source_url, "");
            let safe = false;
            try {
              safe = ["http:", "https:"].includes(new URL(url).protocol);
            } catch {}
            return (
              <li key={index}>
                <p>
                  事实截至：{text(terms.period_end)}；披露日期：
                  {text(report.published_date)}；原件取得时间：
                  {text(report.source_available_at)}。
                </p>
                <p>
                  字段状态：
                  {verified
                    ? "中报原件字段已核验"
                    : checkpoint
                      ? "原件股本检查点已核验"
                      : "尚未确认字段核验通过"}
                  。
                </p>
                {checkpoint ? (
                  <dl>
                    <dt>原件确认范围</dt>
                    <dd>
                      {terms.kind === "H1_REPORT_UNCHANGED"
                        ? "报告期内股份总数及股本结构未变"
                        : terms.kind === "INTERIM_PROPOSAL_DATED_SHARES"
                          ? "分配预案列示截至日的股数，尚非实施结果"
                          : "报告披露口径"}
                    </dd>
                    <dt>普通股检查点</dt>
                    <dd>
                      {nativeAmount(terms.ordinary_shares, "股")}
                      {terms.inherited_opening_class_scope === true
                        ? "；由已消费期初股数与报告期未变声明推导"
                        : "；未建立普通股口径桥"}
                    </dd>
                    {terms.issued_shares != null && (
                      <>
                        <dt>原件列示总股本</dt>
                        <dd>
                          {nativeAmount(terms.issued_shares, "股")}
                          ；不自动等同当前普通股
                        </dd>
                      </>
                    )}
                    {terms.proposal_only === true && (
                      <>
                        <dt>分配预案</dt>
                        <dd>
                          每股 {text(terms.proposed_cash_per_share_cny)}{" "}
                          元；未作为已实施或已付款计入
                        </dd>
                      </>
                    )}
                    <dt>后续连续性</dt>
                    <dd>
                      仅覆盖原件所列日期，不证明比较日股本或期间行动完整。
                    </dd>
                  </dl>
                ) : verified ? (
                  id === "capital_structure" ? (
                    <dl>
                      <dt>H1 期末普通股股数</dt>
                      <dd>
                        {nativeAmount(terms.ordinary_shares, "股")}
                        ；不代表当前股本。
                      </dd>
                      <dt>回购注销股数</dt>
                      <dd>{nativeAmount(terms.cancelled_shares, "股")}</dd>
                      <dt>注销状态</dt>
                      <dd>
                        {terms.cancellation_state ===
                        "DISCLOSED_BUYBACK_COMPLETED_BY_REPORT_END"
                          ? "中报披露截至报告期末已完成回购注销"
                          : "未提供可识别的注销状态"}
                      </dd>
                      <dt>与估值期初已消费事实的匹配</dt>
                      <dd>
                        {report.consumed_opening_fact === true
                          ? "已匹配；不证明后续股本连续性"
                          : report.consumed_opening_fact === false
                            ? "未匹配期初事实"
                            : "未提供匹配结果"}
                      </dd>
                    </dl>
                  ) : (
                    <dl>
                      <dt>半年度利润分配及公积金转增预案</dt>
                      <dd>
                        {terms.interim_proposal_state ===
                        "NO_INTERIM_DISTRIBUTION_OR_CAPITALIZATION_PROPOSED"
                          ? "半年度预案不分配、不转增；不代表截至当前无分配"
                          : "未提供可识别的预案结果"}
                      </dd>
                      <dt>中报披露普通股股利金额</dt>
                      <dd>
                        {nativeAmount(
                          terms.declared_ordinary_dividend_cny,
                          "元",
                        )}
                        ；不代表个人到账或模型已内含。
                      </dd>
                    </dl>
                  )
                ) : (
                  <p>未将未核验字段作为已核验事实展示。</p>
                )}
                {safe && (
                  <p>
                    <a href={url} target="_blank" rel="noopener noreferrer">
                      查看对应原件
                    </a>
                  </p>
                )}
                <AlignmentEvidence value={[report.binding]} />
              </li>
            );
          })}
        </ul>
      ) : (
        <p>未列出可展示的中报字段；不推定无回购注销或无分配。</p>
      )}
      {id === "distributions" && (
        <>
          <h6>中报与分红实施公告金额差异</h6>
          {comparisons.length ? (
            <ul>
              {comparisons.map((row, index) => (
                <li key={index}>
                  <dl>
                    <dt>中报股利金额</dt>
                    <dd>{nativeAmount(row.reported_dividend_cny, "元")}</dd>
                    <dt>实施公告含税总额</dt>
                    <dd>{nativeAmount(row.implementation_total_cny, "元")}</dd>
                    <dt>分红金额差异（中报减实施公告，后端结果）</dt>
                    <dd>{nativeAmount(row.difference_cny, "元")}</dd>
                    <dt>核对结论</dt>
                    <dd>
                      {row.status ===
                      "AMOUNT_DIFFERENCE_REQUIRES_RECONCILIATION"
                        ? "存在金额差异，仍需对账；不能认定模型已内含"
                        : row.status ===
                            "AMOUNT_MATCH_NOT_MODEL_INCLUSION_PROOF"
                          ? "金额一致，仍不证明模型已内含"
                          : "未提供可识别的核对结论"}
                    </dd>
                    <dt>本次价格扣减</dt>
                    <dd>
                      {nativeAmount(row.price_deduction_applied, "元/股")}
                      （后端结果；前端不调整价格）
                    </dd>
                  </dl>
                  <AlignmentEvidence
                    value={[
                      row.report_binding,
                      ...(Array.isArray(row.implementation_evidence)
                        ? row.implementation_evidence
                            .filter(object)
                            .map((ref) => ref.binding)
                        : []),
                    ]}
                  />
                </li>
              ))}
            </ul>
          ) : (
            <p>未提供分红金额比较，不推定差异为零。</p>
          )}
        </>
      )}
    </section>
  );
}

function CrossDateRowProofs({ value }: { value: unknown }) {
  if (!object(value) || value.status === "NO_IN_PERIOD_ROWS") return null;
  const matched = Array.isArray(value.matched_rows)
    ? value.matched_rows.filter(object)
    : [];
  const unmatched = Array.isArray(value.unmatched_ledger_ids)
    ? value.unmatched_ledger_ids
    : [];
  const ambiguous = Array.isArray(value.ambiguous_ledger_ids)
    ? value.ambiguous_ledger_ids
    : [];
  const extra = Array.isArray(value.unmatched_native_proofs)
    ? value.unmatched_native_proofs.length
    : 0;
  const duplicates = Array.isArray(value.duplicate_native_proofs)
    ? value.duplicate_native_proofs.length
    : 0;
  return (
    <div>
      <p>
        账本与原件双向核对：已匹配 {matched.length} 项
        {unmatched.length > 0 && `，未匹配账本 ${unmatched.length} 项`}
        {extra > 0 && `，未匹配原件 ${extra} 项`}
        {ambiguous.length > 0 && `，歧义账本 ${ambiguous.length} 项`}
        {duplicates > 0 && `，重复引用 ${duplicates} 条`}。
      </p>
      {Array.isArray(value.unverified_cash_payment_ledger_ids)
        ? value.unverified_cash_payment_ledger_ids.length > 0 && (
            <p>
              实际付款待核：
              {value.unverified_cash_payment_ledger_ids.join("、")}
            </p>
          )
        : matched.some((row) => row.cash_payment_proven === false) && (
            <p>分派安排已匹配，实际到账仍待核验。</p>
          )}
      {Array.isArray(value.unverified_cash_model_inclusion_ledger_ids) &&
        value.unverified_cash_model_inclusion_ledger_ids.length > 0 && (
          <p>
            估值入账待核：
            {value.unverified_cash_model_inclusion_ledger_ids.join("、")}
          </p>
        )}
    </div>
  );
}

function CrossDateActionFacts({ value }: { value: unknown }) {
  if (
    !object(value) ||
    value.schema_version !== "cross-date-action-facts-v1" ||
    !Array.isArray(value.announcements)
  )
    return null;
  const rows = value.announcements.filter(object);
  const labels: Record<string, string> = {
    NATIVE_TERMINAL_MATCHED: "原件已核对行动终态",
    SCHEDULE_TERMS_ONLY: "已核对分派安排，实际支付待核",
    ANNOUNCEMENT_METADATA_CONFLICT: "公告或原件身份冲突",
    UNRESOLVED: "行动影响待核",
  };
  return (
    <details aria-label="跨日公告逐项核验">
      <summary>跨日公告逐项核验（{rows.length} 份）</summary>
      <p>
        {text(value.valuation_date)} 至 {text(value.comparison_date)}。
        {value.publication_window_covered === true
          ? "披露窗口已覆盖。"
          : "披露窗口尚未完整覆盖。"}
        {value.effective_action_continuity_proven !== true &&
          "股本行动连续性和期间变化的估值重算仍待核验。"}
      </p>
      <CrossDateRowProofs value={value.row_proof_reconciliation} />
      <ul>
        {rows.map((row) => (
          <li key={text(row.announcement_id)}>
            {text(row.published_at).slice(0, 10)} · {text(row.title)} ·{" "}
            {labels[text(row.status)] ?? "核验状态待确认"}
          </li>
        ))}
      </ul>
    </details>
  );
}

function CheckReconciliation({
  id,
  details,
}: {
  id: string;
  details: unknown;
}) {
  if (!object(details) || !object(details.reconciliation)) return null;
  const ledger = details.reconciliation;
  const checkpoint = ledger.native_closing_capital_checkpoint;
  const checkpointStatus = object(checkpoint) ? checkpoint.status : undefined;
  if (id === "capital_structure")
    return (
      <section aria-label="已核验股本与当前缺口">
        <CrossDateActionFacts value={ledger.cross_date_action_facts} />
        <NativeSourceConsumption
          id={id}
          value={ledger.native_source_consumption}
        />
        <dl>
          <dt>估值日股本（已消费口径）</dt>
          <dd>{text(ledger.opening_shares)} 股</dd>
          <dt>当前股本</dt>
          <dd>
            {checkpointStatus === "CONFLICT"
              ? "期末精确股本原件冲突，待复核"
              : checkpointStatus === "UNVERIFIED" ||
                  ledger.closing_shares == null
                ? "尚未核验，不能认定股本未变"
                : text(ledger.closing_shares) + " 股"}
          </dd>
          <dt>仅按已列行动计算的期末股数</dt>
          <dd>
            {text(ledger.calculated_closing_shares)} 股；不是当前股本确认。
          </dd>
        </dl>
        <p>
          核验状态：{text(ledger.status)}
          。期初待生效行动与后续完整实施链仍须分别核验。
        </p>
      </section>
    );
  if (id !== "distributions") return null;
  const rows = Array.isArray(ledger.distributions)
    ? ledger.distributions.filter(object)
    : [];
  const mixedSseSettlements = Array.isArray(ledger.covered_cash_implementations)
    ? ledger.covered_cash_implementations
        .filter(
          (row) =>
            object(row) &&
            row.settlement_scope === "SHANGHAI_CLEARING_AND_ISSUER_DIRECT",
        )
        .filter(object)
    : [];
  const settlementFor = (id: unknown) => {
    if (typeof id !== "string") return undefined;
    const matches = mixedSseSettlements.filter(
      (proof) =>
        Array.isArray(proof.matched_ledger_ids) &&
        proof.matched_ledger_ids.includes(id),
    );
    return matches.length === 1 ? matches[0] : undefined;
  };
  const treatments: Record<string, string> = {
    BEFORE_VALUATION_DATE_ALREADY_OUTSIDE_INTERVAL:
      "公告列示的除息日、现金发放日均在估值日前；不重复扣减，未验证个人实际到账",
    IN_PERIOD_MODEL_INCLUSION_VERIFIED:
      "此笔期间现金分配已核验并进入候选估值，不重复扣减；全期间覆盖仍需独立核验",
    IN_PERIOD_MODEL_INCLUSION_REQUIRES_RECOMPUTATION:
      "区间内分配，是否已内含需重新核验",
    MIXED_PAYMENT_SCOPE_REQUIRES_REVIEW: "代派与自行派发分开核验，实际到账待核",
    PENDING_PAYMENT_REQUIRES_REVIEW: "尚待支付，需要复核",
    OPENING_EX_ENTITLEMENT_PAID_IN_PERIOD_REQUIRES_REVIEW:
      "期初已除息、区间内支付，需复核权利归属",
  };
  return (
    <section aria-label="已核验公告分配条款与期间覆盖边界">
      <NativeSourceConsumption
        id={id}
        value={ledger.native_source_consumption}
      />
      {object(ledger.historical_cash_close_pair) && (
        <section aria-label="历史分红与收盘价复算">
          <h6>历史分红与收盘价复算</h6>
          {ledger.historical_cash_close_pair.status === "REPLAYED" ? (
            <>
              <p>
                登记日 {text(ledger.historical_cash_close_pair.record_date)}{" "}
                收盘 {text(ledger.historical_cash_close_pair.record_close_cny)}{" "}
                元，减去每股含税股息{" "}
                {text(ledger.historical_cash_close_pair.gross_per_share_cny)}{" "}
                元，除息参考价为{" "}
                {text(
                  ledger.historical_cash_close_pair
                    .theoretical_ex_reference_cny,
                )}{" "}
                元。
              </p>
              <p>
                除息日 {text(ledger.historical_cash_close_pair.ex_date)}{" "}
                实际收盘 {text(ledger.historical_cash_close_pair.ex_close_cny)}{" "}
                元，相对除息参考价变动{" "}
                {text(ledger.historical_cash_close_pair.market_move_cny)}{" "}
                元。该复算仅覆盖本次分红。
              </p>
              <AlignmentEvidence
                value={[
                  ledger.historical_cash_close_pair.original_binding,
                  ledger.historical_cash_close_pair.price_binding,
                ]}
              />
            </>
          ) : (
            <p>
              历史收盘与分红无法复算：
              {text(ledger.historical_cash_close_pair.reason)}
            </p>
          )}
        </section>
      )}
      {ledger.comparison_basis === "EX_DIVIDEND_ENTITLEMENT" &&
        object(ledger.cash_only_v3_proof) &&
        ledger.cash_only_v3_proof.schema_version ===
          "cash-only-cross-date-entitlement-v3" &&
        ledger.cash_only_v3_proof.action === "no_order" && (
          <section aria-label="除息权益与实际到账分开核验">
            <h6>比价口径：除息权益</h6>
            <NativeContinuity
              value={ledger.cash_only_v3_proof.native_period_continuity}
            />
            {object(
              ledger.cash_only_v3_proof.native_capital_event_classification,
            ) &&
              Array.isArray(
                ledger.cash_only_v3_proof.native_capital_event_classification
                  .classified,
              ) && (
                <details>
                  <summary>已接入的原生股本事项分类</summary>
                  <p>
                    逐项分类不代表整个期间股本连续性通过；未识别事项仍阻断。
                  </p>
                  <ul>
                    {ledger.cash_only_v3_proof.native_capital_event_classification.classified
                      .filter(
                        (row: unknown) =>
                          object(row) &&
                          typeof row.announcement_id === "string" &&
                          [
                            "EXISTING_SHARE_TRANSACTION_NO_ISSUED_SHARE_CHANGE",
                            "ISSUER_CONFIRMED_RESTRICTED_SHARE_UNLOCK",
                          ].includes(String(row.classification)),
                      )
                      .map((row: Record<string, unknown>) => (
                        <li key={String(row.announcement_id)}>
                          公告 {String(row.announcement_id)}：
                          {row.classification ===
                          "EXISTING_SHARE_TRANSACTION_NO_ISSUED_SHARE_CHANGE"
                            ? "二级市场购买，本事项不发行或注销股份"
                            : "发行人确认解限售，本事项总股数不变"}
                          <AlignmentEvidence value={[row.evidence_binding]} />
                        </li>
                      ))}
                  </ul>
                </details>
              )}
            <p>
              {ledger.cash_only_v3_proof.status === "ENTITLEMENT_BASIS_VERIFIED"
                ? "除息权益与模型内含已核验；当前比较仍须通过股本、事件和模型检查。"
                : "除息权益链仍待核验，不能据此进行当前比较。"}
            </p>
            <p>
              实际到账未核验；本项不确认付款、不计入已收股息，也不授予操作资格。
              已计入模型的分红不重复扣减。
            </p>
          </section>
        )}
      <h6>已列公告分配条款</h6>
      {object(ledger.opening_parent_dividend_payable) &&
        object(
          ledger.opening_parent_dividend_payable.conditional_opening_cash_match,
        ) &&
        ledger.opening_parent_dividend_payable.conditional_opening_cash_match
          .scope === "CONDITIONAL_NET_CASH_MATCH_NOT_PAYMENT_PROOF" && (
          <p>
            三个估值情景的期初现金均按母公司披露现金减去已挂账应付股利后的余额计算。
            这笔股利不应再扣一次；实际付款仍待核验。
          </p>
        )}
      {rows.length ? (
        <ul>
          {rows.map((row, index) => (
            <li key={index}>
              <dl>
                <dt>已核验公告每股现金分配条款</dt>
                <dd>
                  {text(row.verified_cash_per_share)} 元/股
                  {row.amount_basis === "implemented_gross_entitlement"
                    ? "（含税权益口径）"
                    : ""}
                </dd>
                {object(row.native_entitlement_only) ? (
                  <>
                    <dt>登记 / 除息日期</dt>
                    <dd>
                      {text(row.record_date)} / {text(row.ex_date)}
                    </dd>
                    <dt>中国结算计划代派日</dt>
                    <dd>
                      {text(
                        row.native_entitlement_only
                          .clearing_house_scheduled_payment_date,
                      )}
                    </dd>
                    <dt>发行人自行派发</dt>
                    <dd>支付日期及实际到账未核验</dd>
                  </>
                ) : (
                  <>
                    <dt>登记 / 除息 / 支付日期</dt>
                    <dd>
                      {text(row.record_date)} / {text(row.ex_date)} /{" "}
                      {text(row.cash_payment_date)}
                    </dd>
                  </>
                )}
                {settlementFor(row.id) && (
                  <>
                    <dt>中国结算上海分公司代发</dt>
                    <dd>
                      {settlementFor(row.id)
                        ?.clearing_house_payment_verified === true
                        ? "实际划付已核验"
                        : "实际划付待核验"}
                    </dd>
                    <dt>发行人自行发放</dt>
                    <dd>
                      {settlementFor(row.id)?.issuer_direct_payment_verified ===
                      true
                        ? "实际付款已核验"
                        : "实际付款待核验"}
                    </dd>
                  </>
                )}
                <dt>区间处理</dt>
                <dd>
                  {treatments[text(row.period_treatment)] ||
                    "处理方式待核验，不能推定已内含（见核验细节）"}
                </dd>
                <dt>本次已应用价格扣减</dt>
                <dd>
                  {text(row.price_deduction_applied)}{" "}
                  元/股（后端结果；前端不再调整价格）
                </dd>
              </dl>
              <AlignmentEvidence
                value={
                  Array.isArray(row.evidence)
                    ? row.evidence.filter(object).map((item) => item.binding)
                    : []
                }
              />
            </li>
          ))}
        </ul>
      ) : (
        <p>未列出可展示的分配记录；不表示没有分配。</p>
      )}
      <p>
        已列记录中归入本区间的除息权益合计：{text(ledger.period_cash_per_share)}{" "}
        元/股。
      </p>
      <p>
        此合计按除息日期计算，包含尚待支付的权益，不代表现金已到账，也不证明全期间完整覆盖；即使为0，也不能据此认定实际期间无分红。
      </p>
    </section>
  );
}

function UnsignedMaterialitySummary({ route }: { route: unknown }) {
  if (
    object(route) &&
    route.status === "UNSIGNED_TASK_MATERIALITY_REVIEW_REQUIRED"
  ) {
    const handoff = route.unsigned_task_handoff;
    if (
      !object(handoff) ||
      handoff.status !== "UNSIGNED_REVIEW_REQUIRED" ||
      handoff.materiality_approved !== false ||
      handoff.formal_eligibility !== false ||
      handoff.action !== "no_order" ||
      !Array.isArray(handoff.announcements) ||
      !object(handoff.scan_window)
    )
      return null;

    return (
      <section aria-label="候选重大事件待复核">
        <p>
          任务 {text(handoff.task_id)} 已准备 {handoff.announcements.length}{" "}
          条公告供人工复核。扫描范围 {text(handoff.scan_window.scan_from)} 至{" "}
          {text(handoff.scan_window.scan_to)}。目前仍未获得比较资格。
        </p>
        <AlignmentEvidence value={[handoff.scan_binding]} />
      </section>
    );
  }
  if (!object(route) || route.status !== "EXACT_MATERIALITY_REVIEW_NOT_BOUND")
    return null;
  const handoff = route.unsigned_handoff;
  if (
    !object(handoff) ||
    handoff.human_review_required !== true ||
    handoff.action !== "no_order" ||
    typeof handoff.announcement_count !== "number" ||
    !Number.isSafeInteger(handoff.announcement_count) ||
    handoff.announcement_count < 1 ||
    !object(handoff.scan_window)
  )
    return null;

  return (
    <section aria-label="候选重大事件待复核">
      <p>
        当前候选有 {handoff.announcement_count} 条公告待人工复核。 扫描范围{" "}
        {text(handoff.scan_window.scan_from)} 至{" "}
        {text(handoff.scan_window.scan_to)}。
      </p>
      <AlignmentEvidence
        value={[handoff.scan_binding, handoff.package_binding]}
      />
    </section>
  );
}
function OperatingEventResearch({
  value,
  opening = false,
}: {
  value: unknown;
  opening?: boolean;
}) {
  const rows = Array.isArray(value) ? value.filter(object) : [];
  if (!rows.length) return null;
  return (
    <section
      aria-label={opening ? "期初行动与分配授权" : "公告对经营假设的影响"}
    >
      <h6>
        {opening
          ? "期初行动与分配授权 · 已完成与待跟踪分开"
          : "公告对经营假设的影响 · 原件事实与研究结论分开"}
      </h6>
      <p>
        下列金额、日期和事项从公告正文重新提取。已读出事实不等于当前候选已吸收影响，
        不自动修改预测、不代签材料性复核，也不把历史条件参考价升级为当前买价。
      </p>
      {rows.map((row, index) => {
        const facts = Array.isArray(row.facts) ? row.facts.filter(object) : [];
        return (
          <article key={index}>
            <h6>
              {text(row.title)} · {text(row.published_at)}
            </h6>
            {row.status === "PARTIALLY_VERIFIED_SOURCE_TERMS" && (
              <p>
                仅以下条款已核验；未消费正文仍是代码或核验缺口。本公告尚不能作为完整事实进入现金核验。
              </p>
            )}
            {(row.status ===
              "SOURCE_TERMS_VERIFIED_REQUIRES_CANDIDATE_REVIEW" ||
              row.status === "PARTIALLY_VERIFIED_SOURCE_TERMS") &&
            facts.length ? (
              facts.map((fact, i) => {
                const terms = object(fact.terms) ? fact.terms : {};
                const listing = terms.issuer_reported_listing_confirmation;
                return (
                  <div key={i}>
                    <p>
                      {row.status === "PARTIALLY_VERIFIED_SOURCE_TERMS"
                        ? "部分已核条款："
                        : "原件事实："}
                      {text(terms.summary, "原件字段见下方明细。")}
                    </p>
                    <p>
                      候选影响待核：
                      {text(
                        terms.implication,
                        "须复核本候选经营假设及现金路径，尚未认定已吸收。",
                      )}
                    </p>
                    <p>
                      生效日期：
                      {text(
                        terms.effective_date,
                        "未披露明确生效日；不以公告日期代替。",
                      )}
                      ；取得时间：{text(fact.source_available_at)}。
                    </p>
                    {terms.event_type === "REPORTED_SHARE_UNLOCK_NOTICE" &&
                      object(listing) && (
                        <>
                          <p>
                            发行人后续报告确认上市流通：
                            {text(listing.listing_date)}。
                            比较日股本仍需独立核验。
                          </p>
                          <AlignmentEvidence value={[listing.binding]} />
                        </>
                      )}
                    <Reasons value={terms.affected_model_fields} />
                    <Reasons value={terms.limitations} />
                    <details>
                      <summary>原件字段、页码与摘录</summary>
                      <pre
                        style={{
                          whiteSpace: "pre-wrap",
                          overflowWrap: "anywhere",
                        }}
                      >
                        {JSON.stringify(terms, null, 2)}
                      </pre>
                    </details>
                    <AlignmentEvidence value={[fact.binding]} />
                  </div>
                );
              })
            ) : (
              <p>
                {facts.length
                  ? "部分原件已解析，其余来源未核验；本公告尚不能作为完整事实进入现金核验。"
                  : "尚未匹配可核验的正文语义消费者，不能仅凭标题认定无影响。"}
              </p>
            )}
            {Array.isArray(row.unresolved) && row.unresolved.length > 0 && (
              <details>
                <summary>未完成的原件核验</summary>
                {row.unresolved.filter(object).map((item, i) => (
                  <div key={i}>
                    <Reasons value={[item.reason]} />
                    {Array.isArray(item.unparsed_sections) &&
                      item.unparsed_sections.length > 0 && (
                        <pre
                          style={{
                            whiteSpace: "pre-wrap",
                            overflowWrap: "anywhere",
                          }}
                        >
                          {JSON.stringify(item.unparsed_sections, null, 2)}
                        </pre>
                      )}
                    <AlignmentEvidence value={[item.binding]} />
                  </div>
                ))}
              </details>
            )}
            <p>候选输入未自动改写；材料性未获批准。action=no_order。</p>
          </article>
        );
      })}
    </section>
  );
}

function OpeningActionChain({ value }: { value: unknown }) {
  if (!object(value)) return null;
  const confirmations = Array.isArray(value.confirmations)
    ? value.confirmations.filter(object)
    : [];
  const links = Array.isArray(value.distribution_links)
    ? value.distribution_links.filter(object)
    : [];
  const purchases = Array.isArray(value.purchase_links)
    ? value.purchase_links.filter(object)
    : [];
  const pending = Array.isArray(value.outstanding_authorizations)
    ? value.outstanding_authorizations.filter(object)
    : [];
  return (
    <section aria-label="已知期初行动对账">
      <h6>已知期初行动对账</h6>
      {object(value.completed_cancellation_in_opening_basis) &&
        value.completed_cancellation_in_opening_basis.status ===
          "MATCHED_COMPLETED_IN_CONSUMED_OPENING_CAPITAL" && (
          <p>
            已注销{" "}
            {text(
              value.completed_cancellation_in_opening_basis.cancelled_shares,
            )}
            股已计入估值期初的{" "}
            {text(value.completed_cancellation_in_opening_basis.opening_shares)}
            股，本次注销的期间股本变动计零。比较日股本连续性仍需核验。
          </p>
        )}
      {purchases.map((row, i) => (
        <div key={i}>
          <p>
            截至 {text(row.purchase_through)}，累计回购{" "}
            {typeof row.purchased_shares === "number" &&
            Number.isSafeInteger(row.purchased_shares) &&
            row.purchased_shares > 0
              ? String(row.purchased_shares)
              : "未提供"}{" "}
            股，支付 {text(row.paid_cny)} 元。
            {row.status === "MATCHED_COMPLETED_BEFORE_VALUATION"
              ? "已与后续原件核对，确认该笔注销在估值日前完成。"
              : "注销尚未从后续原件唯一确认。"}
          </p>
          <AlignmentEvidence
            value={[row.purchase_binding, row.cancellation_binding]}
          />
        </div>
      ))}
      {confirmations.map((row, i) => (
        <p key={i}>
          原件确认注销日期：{text(row.effective_date)}； 注销{" "}
          {text(row.cancelled_shares)} 股，公告时总股数{" "}
          {text(row.issued_shares)} 股；
          {row.matches_consumed_opening_shares === true
            ? "与估值已消费期初股数一致"
            : "与已消费期初股数未核对一致"}
          。 这不是当前股本证明。
        </p>
      ))}
      {links.map((row, i) => (
        <p key={i}>
          年度分配每股 {text(row.annual_cash_per_share)} 元、总额{" "}
          {text(row.annual_total_cash_cny)} 元：
          {row.status === "MATCHED_PREVALUATION_IMPLEMENTATION_TERMS"
            ? "与估值前实施公告金额及对象股数一致"
            : "尚未匹配实施条款"}
          ； 不重复扣减，不证明个人到账，也未消除中报一分钱差异。
        </p>
      ))}
      {pending.map((row, i) => (
        <div key={i}>
          <p>{text(row.authorization_text)}</p>
          <p>
            仍待后续方案、实施或撤销核验；授权不是已定分红，也不是确定现金义务。
          </p>
        </div>
      ))}
      {!purchases.length &&
        !confirmations.length &&
        !links.length &&
        !pending.length && <p>尚无受支持原件可以完成该项对账。</p>}
    </section>
  );
}

function BasisFollowup({ value }: { value: unknown }) {
  if (
    !object(value) ||
    value.schema_version !== "candidate-basis-followup-v1" ||
    value.action !== "no_order" ||
    value.current_comparison_granted !== false
  )
    return null;
  const listedCheckpoints = Array.isArray(value.capital_checkpoints)
    ? value.capital_checkpoints.filter(object)
    : [];
  const checkpoints = listedCheckpoints.length
    ? listedCheckpoints
    : object(value.latest_capital_checkpoint)
      ? [value.latest_capital_checkpoint]
      : [];
  const interval = object(value.uncovered_capital_interval)
    ? value.uncovered_capital_interval
    : null;
  const reports = Array.isArray(value.interim_report_followups)
    ? value.interim_report_followups.filter(object)
    : [];
  const confirmedUnlocks = Array.isArray(value.capital_event_classifications)
    ? value.capital_event_classifications.filter(
        (row) =>
          object(row) &&
          row.classification === "ISSUER_CONFIRMED_RESTRICTED_SHARE_UNLOCK" &&
          row.net_share_change === "0" &&
          row.action === "no_order" &&
          row.window_completeness_granted === false &&
          object(row.issuer_reported_listing_confirmation),
      )
    : [];
  const buybackDeltas = Array.isArray(value.buyback_checkpoint_deltas)
    ? value.buyback_checkpoint_deltas.filter(
        (row) =>
          object(row) &&
          row.scope === "MATCHING_DISCLOSED_PLAN_WINDOW_RESEARCH_ONLY" &&
          row.action === "no_order" &&
          typeof row.purchase_share_delta === "number" &&
          Number.isSafeInteger(row.purchase_share_delta) &&
          row.purchase_share_delta >= 0 &&
          (row.disclosed_cash_delta_cny === "0" ||
            row.disclosed_cash_delta_cny === "0.00" ||
            numberText(row.disclosed_cash_delta_cny)),
      )
    : [];
  return (
    <section aria-label="股本与中期分配后续核验">
      <h6>已证实到哪一天，后续还缺什么</h6>
      {checkpoints.length ? (
        checkpoints.map((checkpoint, index) => {
          const ordinary = numberText(checkpoint.ordinary_shares);
          const issued = numberText(checkpoint.issued_shares);
          const treasury = numberText(checkpoint.treasury_shares);
          const proposal = checkpoint.proposal_only === true;
          const proposedCash = numberText(
            checkpoint.proposed_cash_per_share_cny,
          );
          const derived = checkpoint.classification === "DERIVED_FACT";
          const verified =
            checkpoint.classification === "FACT" ||
            checkpoint.classification == null;
          return (
            <div
              key={`${text(checkpoint.as_of)}-${text(checkpoint.published_date)}-${index}`}
            >
              <p>
                {proposal ? "预案所述股本检查点" : "股本检查点"}：事实时点{" "}
                {text(checkpoint.as_of)}，披露日期{" "}
                {text(checkpoint.published_date)}。
                {ordinary
                  ? `${proposal ? "预案所述" : derived ? "推导的" : verified ? "已核验" : "待核实"}普通股股数：${checkpoint.ordinary_shares} 股。`
                  : "普通股股数：未核实。"}
                {proposal && proposedCash && (
                  <>
                    每股拟派 {String(checkpoint.proposed_cash_per_share_cny)}{" "}
                    元（含税），此原件仅为预案，未计入已实施分配。
                  </>
                )}
                {derived && ordinary && (
                  <>推导依据：{text(checkpoint.derivation, "未提供")}。</>
                )}
                {issued && (
                  <>
                    {proposal ? "预案所述" : "原件所述"}总股本：
                    {checkpoint.issued_shares} 股；口径：
                    {text(checkpoint.share_scope)}。
                  </>
                )}
                {treasury && (
                  <>
                    回购专户库存股：{checkpoint.treasury_shares}{" "}
                    股，尚不能等同已注销股份。
                  </>
                )}
                {proposal && "预案不是实施或注销证明。"}
                {text(checkpoint.limitation, "")}
              </p>
              <AlignmentEvidence value={[checkpoint.evidence_binding]} />
            </div>
          );
        })
      ) : (
        <p>尚无可消费的原件股本时点。</p>
      )}
      {interval && (
        <p>
          尚未证明连续性的区间：{text(interval.after)} 之后至{" "}
          {text(interval.through)}。 不能把期初股数沿用为当前股数。
        </p>
      )}
      {confirmedUnlocks.map((row) => (
        <div key={text(row.announcement_id)}>
          <p>
            {text(row.effective_date)}：发行人已确认本次解除限售股份上市流通，
            已发行股数净变动 0 股。股本全期间连续性仍需核验。
          </p>
          <AlignmentEvidence
            value={[
              row.source_binding,
              object(row.issuer_reported_listing_confirmation)
                ? row.issuer_reported_listing_confirmation.binding
                : null,
            ]}
          />
        </div>
      ))}
      {buybackDeltas.length > 0 && (
        <div>
          <p>
            披露回购累计差额，仅用于现金与库存股核对，注销及估值调整另行验证。
          </p>
          {buybackDeltas.map((row, i) => (
            <div key={`${text(row.after_date)}-${text(row.through)}-${i}`}>
              <p>
                {text(row.after_date)} 至 {text(row.through)}：累计购回增加
                {String(row.purchase_share_delta)} 股，披露支付增加
                {text(row.disclosed_cash_delta_cny)} 元。
              </p>
              <AlignmentEvidence
                value={[row.before_binding, row.after_binding]}
              />
            </div>
          ))}
        </div>
      )}
      {reports.map((row, i) => (
        <div key={i}>
          <p>
            {text(row.published_date)} 中报后续核验：{text(row.conclusion)}
          </p>
          <AlignmentEvidence value={[row.evidence_binding]} />
        </div>
      ))}
      {value.authorization_followup_required === true && (
        <p>
          中期分红授权仍需跟踪：未确认后续方案、实施或撤销，不填零分红，不认定已经支付。
        </p>
      )}
      <Reasons value={value.next_required_evidence} />
      <p>
        公告检索完成只证明本次取得范围，不证明没有遗漏的有效行动；当前价格比较与人工批准保持原门禁。
      </p>
    </section>
  );
}

function CandidateEventImpact({ value }: { value: unknown }) {
  if (
    !object(value) ||
    value.schema_version !== "candidate-event-impact-draft-v1" ||
    value.materiality_approved !== false ||
    value.action !== "no_order"
  )
    return null;
  const items = Array.isArray(value.items) ? value.items.filter(object) : [];
  if (!items.length) return null;
  return (
    <section aria-label="当前候选事件复核草案">
      <h6>这些公告具体影响本候选的哪些计算？</h6>
      <p>
        未批准复核草案。分别列出可对照的计算与尚待补齐的条款，不改写原预测。
      </p>
      {items.map((item, i) => {
        const changes = Array.isArray(item.derived_price_changes)
          ? item.derived_price_changes.filter(object)
          : [];
        const financialChanges = Array.isArray(item.derived_financial_changes)
          ? item.derived_financial_changes.filter(
              (change) =>
                object(change) &&
                change.classification ===
                  "REPORTED_YTD_COMPARISON_NOT_FORECAST_CHANGE" &&
                ["revenue_cny", "parent_profit_cny"].includes(
                  String(change.field),
                ) &&
                change.unit === "CNY",
            )
          : [];
        const values = Array.isArray(item.consumed_model_values)
          ? item.consumed_model_values.filter(object)
          : [];
        return (
          <article key={i}>
            <strong>{text(item.title)}</strong>
            {item.source_coverage === "PARTIAL" && (
              <p>部分条款已核验；完整公告及模型影响仍待核。</p>
            )}
            <p>{text(item.rationale)}</p>
            {changes.map((change, k) => (
              <p key={k}>
                {change.field === "retail_price"
                  ? "公告平台零售价"
                  : "公告销售合同价"}
                ：{text(change.before)} → {text(change.after)}{" "}
                {text(change.unit)}； 公告价变化{" "}
                {numberText(change.relative_change)
                  ? (Number(change.relative_change) * 100).toFixed(2) + "%"
                  : text(change.relative_change)}
                。 不是整体收入或利润增幅。
              </p>
            ))}
            {financialChanges.map((change, key) => {
              const relative = change.relative_change;
              const percent =
                typeof relative === "string" && /^-?\d+(\.\d+)?$/.test(relative)
                  ? Number(relative) * 100
                  : NaN;
              const page = change.physical_page;
              return (
                <p key={key}>
                  {change.field === "revenue_cny"
                    ? "合并营业收入"
                    : "归母净利润"}
                  ：{text(change.period_start)} 至 {text(change.period_end)}累计
                  {text(change.current)} 元；去年同期（
                  {text(change.comparative_start)}至{" "}
                  {text(change.comparative_end)}）{text(change.comparative)} 元
                  {Number.isFinite(percent)
                    ? `，同比 ${percent.toFixed(2)}%`
                    : ""}
                  。
                  {typeof page === "number" &&
                  Number.isInteger(page) &&
                  page > 0
                    ? `原件第 ${page} 页。`
                    : "原件页码待核。"}
                  累计数据用于复核原预测。
                </p>
              );
            })}
            <p>
              已定位 {values.length}{" "}
              项模型年度字段；未量化盈利影响，不改写原估值。
            </p>
            <Reasons value={item.unresolved_inputs} />
            <details>
              <summary>查看被影响的现有计算与证据</summary>
              <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
                {JSON.stringify(values, null, 2)}
              </pre>
              <Reasons value={item.unmapped_model_fields} />
              <AlignmentEvidence value={[item.evidence_binding]} />
            </details>
          </article>
        );
      })}
    </section>
  );
}
