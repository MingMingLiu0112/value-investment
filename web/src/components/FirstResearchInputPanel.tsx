import { useCallback } from "react";
import { Alert, Button } from "antd";
import {
  api,
  type FirstResearchInputResponse,
  type FirstResearchScenarioKey,
  type FirstResearchAnnualLedger,
} from "../services/api";
import { useApi } from "../hooks/useApi";
import { DetailSection } from "./DetailSection";
import { CandidateAlignmentPanel } from "./CandidatePriceDraft";

const SCENARIOS = [
  ["bear", "渠道压力持续"],
  ["base", "逐步稳定"],
  ["bull", "有条件修复"],
] as const;

function record(value: unknown): Record<string, unknown> {
  return value !== null && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}
function text(value: unknown): string | undefined {
  if (typeof value === "string" && value.trim()) return value;
  const row = record(value);
  for (const key of ["text", "statement", "reason", "claim"]) {
    const candidate = row[key];
    if (typeof candidate === "string" && candidate.trim()) return candidate;
  }
  return undefined;
}
export function amount(value: unknown): string {
  const numeric =
    typeof value === "number"
      ? value
      : typeof value === "string" &&
          /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value.trim())
        ? Number(value)
        : NaN;
  return Number.isFinite(numeric)
    ? numeric.toLocaleString("en-US", {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2,
      })
    : "未提供";
}
function annualRows(ledger?: FirstResearchAnnualLedger) {
  return ledger?.rows10 ?? ledger?.rows;
}
function PartialParentCashView({ data }: { data: FirstResearchInputResponse }) {
  const observation = data.parent_cash_observation;
  if (
    observation?.status !== "SOURCE_REPLAYED_PARTIAL_PARENT_CASH_OBSERVATIONS"
  )
    return null;
  if (
    observation.action !== "no_order" ||
    observation.future_cash_proven !== false ||
    observation.whole_statement_reconciled !== false
  ) {
    return <Alert type="warning" message="部分现金观察边界不符，停止展示" />;
  }
  return (
    <section aria-label="母公司已核实部分现金事实">
      <h4>母公司已核实部分现金事实</h4>
      <p>
        以下金额来自原件明确列示的母公司现金流量表。空白或列归属不明确的金额仍为未知；未完成全表勾稽，不计算完整TTM，也不据此认定未来可分配现金。
      </p>
      {observation.periods?.map((item, index) => {
        const period = record(item);
        const rows = record(period.rows);
        return (
          <div key={index} style={{ overflowX: "auto" }}>
            <table>
              <caption>
                报告期：{text(period.report_period) || "未提供"}；单位：人民币元
              </caption>
              <thead>
                <tr>
                  <th>现金科目</th>
                  <th>原件期间与金额</th>
                  <th>原件页码</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(rows).map(([key, value]) => {
                  const row = record(value);
                  const valid =
                    row.statement_scope === "listed_parent_only" &&
                    row.currency === "CNY" &&
                    row.unit === "CNY";
                  const columns = Array.isArray(row.columns) ? row.columns : [];
                  return (
                    <tr key={key}>
                      <td>{text(row.label) || key}</td>
                      <td>
                        {valid && columns.length
                          ? columns.map((entry, i) => {
                              const column = record(entry);
                              return (
                                <div key={i}>
                                  {text(column.period) || "期间未知"}：
                                  {amount(column.value)}
                                </div>
                              );
                            })
                          : "口径或金额未核验"}
                      </td>
                      <td>
                        {typeof row.physical_page === "number"
                          ? row.physical_page
                          : "未提供"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
            <details>
              <summary>未能核实的字段及原因</summary>
              <DetailSection title="未知字段" value={period.unknown_fields} />
            </details>
          </div>
        );
      })}
      <details>
        <summary>原件来源与核验记录</summary>
        <DetailSection title="部分现金观察原稿" value={observation} />
      </details>
    </section>
  );
}
function scenarioReason(
  data: FirstResearchInputResponse,
  name: FirstResearchScenarioKey,
) {
  const assumptions = record(data.operating_assumptions);
  const own = record(record(assumptions.scenarios)[name]);
  const direct = text(own.economic_rationale) || text(own.rationale);
  return {
    direct,
    terminal: text(record(own.terminal_policy).rationale),
    shared:
      text(record(assumptions.choice).rationale) ||
      text(assumptions.rationale) ||
      data.research_case?.thesis,
  };
}
function Claims({ title, items }: { title: string; items?: unknown[] }) {
  return (
    <section>
      <h4>{title}</h4>
      {items?.length ? (
        <ul>
          {items.map((item, index) => (
            <li key={index}>{text(item) || "原稿未提供可读说明"}</li>
          ))}
        </ul>
      ) : (
        <p>原稿尚未提供，不能推定已满足。</p>
      )}
    </section>
  );
}
function officialUrl(value: unknown) {
  if (typeof value !== "string") return undefined;
  try {
    return new URL(value).protocol === "https:" ? value : undefined;
  } catch {
    return undefined;
  }
}

// Preserve backend decimal strings and unknown price structures without arithmetic.
function supplied(value: unknown): string {
  if (value === undefined || value === null || value === "") return "未提供";
  return typeof value === "string" ? value : JSON.stringify(value);
}

function ResearchSuccessorView({
  data,
  symbol,
}: {
  data: FirstResearchInputResponse;
  symbol: string;
}) {
  return (
    <>
      {data.successor_update?.status === "SOURCE_BOUND_CONDITIONAL_SUCCESSOR" &&
        data.successor_update.symbol === symbol &&
        data.successor_update.action === "no_order" &&
        data.successor_update.formal_eligibility === false &&
        data.successor_update.main_range_adopted === false &&
        data.successor_update.price_admitted === false && (
          <section aria-label="研究版本更新">
            <h4>E1 研究版本更新</h4>
            {data.successor_update.displayed_version_role === "SUCCESSOR" && (
              <p>
                本页当前研究已是下方新版；此处展示其修订来历，不代表又产生一份后续研究。
              </p>
            )}
            <p>
              新增来源或假设后，旧版与新版均已按各自绑定输入冷重算。新版仍是未批准的条件压力研究，不是当前可比较的主估值或买价。
            </p>
            <p>
              新版研究截止：{data.successor_update.research_as_of || "未提供"} ·
              财务依据：{data.successor_update.financial_basis || "未提供"}
            </p>
            <p>
              变化输入：
              {data.successor_update.changed_input_fields?.join("、") ||
                "未提供"}
            </p>
            {data.successor_update.change_rationale && (
              <p>
                <strong>变更依据与性质：</strong>
                {data.successor_update.change_rationale}
              </p>
            )}
            {data.successor_update.countercase && (
              <p>
                <strong>需要重开的反证：</strong>
                {data.successor_update.countercase}
              </p>
            )}
            <ul>
              {SCENARIOS.map(([name, label]) => {
                const key =
                  name === "bear"
                    ? "bear_value"
                    : name === "base"
                      ? "base_value"
                      : "bull_value";
                return (
                  <li key={name}>
                    {label}：旧版{" "}
                    {amount(
                      data.successor_update?.predecessor_valuation?.[key],
                    )}{" "}
                    元 → 新版{" "}
                    {amount(data.successor_update?.successor_valuation?.[key])}{" "}
                    元
                  </li>
                );
              })}
            </ul>
            <details>
              <summary>新旧输入指纹</summary>
              <p>旧版：{data.successor_update.predecessor_input_fingerprint}</p>
              <p>新版：{data.successor_update.successor_input_fingerprint}</p>
            </details>
            {data.successor_update.yearly_changes && (
              <details>
                <summary>逐年经营现金与股东分配变化（元）</summary>
                {SCENARIOS.map(([name, label]) => {
                  const change = data.successor_update?.yearly_changes?.[name];
                  if (!change) return null;
                  return (
                    <section key={name}>
                      <h5>{label}</h5>
                      <table>
                        <thead>
                          <tr>
                            <th>年度</th>
                            <th>经营现金：旧 → 新</th>
                            <th>股东分配：旧 → 新</th>
                          </tr>
                        </thead>
                        <tbody>
                          {change.successor.map((row, index) => {
                            const old = change.predecessor.find(
                              (item) => item.year === row.year,
                            );
                            return (
                              <tr key={String(row.year ?? index)}>
                                <td>{supplied(row.year)}</td>
                                <td>
                                  {amount(old?.direct_operating_cash_cny)} →{" "}
                                  {amount(row.direct_operating_cash_cny)}
                                </td>
                                <td>
                                  {amount(old?.conditional_distribution_cny)} →{" "}
                                  {amount(row.conditional_distribution_cny)}
                                </td>
                              </tr>
                            );
                          })}
                        </tbody>
                      </table>
                    </section>
                  );
                })}
              </details>
            )}
            {!!data.successor_update.changed_assumptions?.length && (
              <details>
                <summary>修改的假设及对应事实锚点</summary>
                <p>来源与计算已重放；未来假设及修订理由仍需经济复核。</p>
                {data.successor_update.changed_assumptions.map((change) => (
                  <details key={change.spec_path}>
                    <summary>{change.spec_path}</summary>
                    <p>{supplied(change.successor.rationale)}</p>
                    <p>反证：{supplied(change.successor.counter_evidence)}</p>
                    <ul>
                      {Object.entries(change.evidence_anchors).map(
                        ([id, anchor]) => (
                          <li key={id}>
                            {id}：{supplied(anchor.period_end)} ·{" "}
                            {supplied(anchor.section)} ·{" "}
                            {supplied(anchor.field)} · {supplied(anchor.column)}
                          </li>
                        ),
                      )}
                    </ul>
                  </details>
                ))}
              </details>
            )}
          </section>
        )}
      {data.successor_update?.status === "UNASSESSABLE" && (
        <Alert
          type="warning"
          message={
            data.historical_successor_update
              ? "当前候选没有对应的后继研究"
              : "后继研究版本无法核验"
          }
          description={
            data.historical_successor_update
              ? "下方可查看另一份旧研究输入的历史版本链；其结论不适用于本页当前候选。"
              : data.successor_update.reason || "来源或版本校验失败"
          }
        />
      )}
      {data.historical_successor_update?.status ===
        "SOURCE_BOUND_CONDITIONAL_SUCCESSOR" &&
        data.historical_successor_update.symbol === symbol &&
        data.historical_successor_update.action === "no_order" && (
          <section aria-label="历史研究版本">
            <h4>E1 历史研究版本</h4>
            <p>
              该版本链已按原来源冷重算，但它接续的是另一份旧研究输入，不改变本页当前候选或条件价格。
            </p>
            <p>
              研究截止：
              {data.historical_successor_update.research_as_of || "未提供"} ·
              财务依据：
              {data.historical_successor_update.financial_basis || "未提供"}
            </p>
            <p>
              变化输入：
              {data.historical_successor_update.changed_input_fields?.join(
                "、",
              ) || "未提供"}
            </p>
            {data.historical_successor_update.change_rationale && (
              <p>
                修订理由：{data.historical_successor_update.change_rationale}
              </p>
            )}
          </section>
        )}
    </>
  );
}

function successorBound(data: FirstResearchInputResponse): boolean {
  const review = data.direct_owner_cash?.remaining_year_review;
  if (review?.schema_version !== "parent-remaining-year-successor-receipt-v1")
    return false;
  const candidate = review.candidate_binding;
  const prior = review.predecessor_binding;
  const displayed = data.receipt_binding;
  return (
    data.receipt_schema_version === review.schema_version &&
    review.status === "SOURCE_BOUND_CONDITIONAL_SUCCESSOR" &&
    review.symbol === data.symbol &&
    review.action === "no_order" &&
    review.formal_eligibility === false &&
    review.successor_adopted === false &&
    review.current_price_qualified === false &&
    data.formal_eligibility === false &&
    data.main_range_adopted === false &&
    data.current_price == null &&
    data.condition_price == null &&
    data.direct_owner_cash?.conditional_price == null &&
    !!displayed?.path &&
    !!displayed.sha256 &&
    candidate.path === displayed.path &&
    candidate.sha256 === displayed.sha256 &&
    !!prior?.path &&
    !!prior.sha256 &&
    prior.path === data.predecessor_binding?.path &&
    prior.sha256 === data.predecessor_binding?.sha256 &&
    !!review.input_descriptor_sha256 &&
    review.input_descriptor_sha256 === data.input_descriptor_sha256
  );
}

function RemainingYearSuccessor({
  data,
}: {
  data: FirstResearchInputResponse;
}) {
  const review = data.direct_owner_cash?.remaining_year_review;
  if (review?.schema_version !== "parent-remaining-year-successor-receipt-v1")
    return null;
  if (!successorBound(data))
    return <Alert type="warning" message="年度现金更新身份不符，停止展示" />;
  const complete = SCENARIOS.every(([name]) => {
    const annual = review.annual_recalculations?.[name];
    const cfo = annual?.full_year?.cfo;
    return (
      annual?.symbol === data.symbol &&
      annual.action === "no_order" &&
      annual.formal_eligibility === false &&
      annual.scope === "ISSUER_PARENT_STANDALONE" &&
      annual.currency === "CNY" &&
      annual.current_nine_months?.classification === "FACT" &&
      annual.conditional_q4?.classification === "FORECAST_ASSUMPTION" &&
      annual.annualized_nine_months === false &&
      cfo?.fact_classification === "FACT" &&
      cfo.forecast_classification === "FORECAST_ASSUMPTION" &&
      cfo.fact_9m === annual.current_nine_months.cfo &&
      cfo.forecast_q4 === annual.conditional_q4.cfo &&
      !!cfo.total &&
      Array.isArray(data.direct_owner_cash?.annual_rows?.[name])
    );
  });
  if (!complete)
    return (
      <Alert
        type="warning"
        message="年度现金更新事实或预测分类不符，停止展示"
      />
    );
  const f2Reasons = data.direct_cash_alignment?.reason_codes ?? [];
  const f2Reason = f2Reasons.length
    ? f2Reasons.join("、")
    : "F2 对齐配置或精确回执绑定未提供";
  return (
    <section aria-label="九个月事实与条件全年现金后继研究">
      <h4>九个月事实＋条件第四季度：全年现金后继研究</h4>
      <p>新研究未采纳；不是当前买价，不据此比较报价或授予正式资格。</p>
      <p>F2 精确配置缺失：{f2Reason}。</p>
      {SCENARIOS.map(([name, label]) => {
        const annual = review.annual_recalculations[name];
        const cfo = annual.full_year.cfo;
        const rows = data.direct_owner_cash!.annual_rows[name];
        return (
          <article key={name} aria-label={`${label}全年现金后继研究`}>
            <h5>{label}（沿用旧情景名称，未采纳）</h5>
            <p>
              {annual.current_nine_months.period_start} 至{" "}
              {annual.current_nine_months.period_end}
              九个月经营现金事实 {amount(cfo.fact_9m)} 元 ＋
              {annual.conditional_q4.period_start} 至{" "}
              {annual.conditional_q4.period_end}
              第四季度条件预测 {amount(cfo.forecast_q4)} 元 ＝ 全年条件经营现金{" "}
              {amount(cfo.total)} 元。
            </p>
            <p>
              逐年现金账 {rows.length} 年；条件估值{" "}
              {amount(data.valuation?.[`${name}_value`])}{" "}
              元/股，均未采纳，不是买价。
            </p>
            <details>
              <summary>{label}：后端逐年现金与事实预测分量原稿</summary>
              <DetailSection title="逐年现金账" value={rows} />
              <DetailSection
                title="九个月事实及第四季度条件预测"
                value={annual}
              />
            </details>
          </article>
        );
      })}
    </section>
  );
}

function RemainingYearReview({ data }: { data: FirstResearchInputResponse }) {
  const review = data.direct_owner_cash?.remaining_year_review;
  if (!review) return null;
  if (review.schema_version === "parent-remaining-year-successor-receipt-v1")
    return <RemainingYearSuccessor data={data} />;
  if (
    review.schema_version !== "parent-remaining-year-review-v1" ||
    review.symbol !== data.symbol ||
    review.action !== "no_order" ||
    review.formal_eligibility !== false ||
    review.successor_adopted !== false ||
    review.current_price_qualified !== false ||
    !data.receipt_binding ||
    review.candidate_binding?.path !== data.receipt_binding.path ||
    review.candidate_binding?.sha256 !== data.receipt_binding.sha256 ||
    review.input_descriptor_sha256 !== data.input_descriptor_sha256
  )
    return <Alert type="warning" message="年度现金更新身份不符，停止展示" />;

  if (review.status === "SOURCE_OR_RESEARCH_REJECTED")
    return (
      <section aria-label="年度现金更新来源或研究拒绝">
        <Alert
          type="warning"
          message="年度现金更新来源或研究未通过核验"
          description={review.reason || "未提供具体拒绝原因"}
        />
        <p>原首次研究回执保持独立；不展示本次全年重算、条件价或资格。</p>
      </section>
    );

  const facts = review.reported_facts;
  return (
    <section aria-label="九个月事实与条件全年现金更新">
      <h4>九个月事实＋条件第四季度：全年经营现金</h4>
      <p>
        当前九个月母公司经营现金为已报告事实；第四季度为条件预测，全年仅为同口径条件重算。
        不是已采纳 E1、主估值区间或当前买价，不自动生成分红。
      </p>
      <p>
        报告期间：{supplied(facts?.period_start)} 至{" "}
        {supplied(facts?.period_end)}； 口径：{supplied(facts?.period_basis)} /{" "}
        {supplied(facts?.scope)} / {supplied(facts?.currency)}。
        九个月经营现金事实：{amount(facts?.cash_fields?.cfo?.current)} 元。
      </p>
      <p>
        资本政策模式：{supplied(review.capital_policy_mode)}。
        {review.capital_policy_mode === "REPORTED_9M_PLUS_PRIOR_Q4"
          ? "资本支出采用“当年九个月事实＋上年第四季度金额”的条件假设，不能把上年第四季度当作当年已发生支出。"
          : "资本支出模式尚未核实，不推断第四季度支出。"}
      </p>
      <ul>
        {SCENARIOS.map(([name, label]) => {
          const scenario = review.scenarios?.[name];
          const cfo = scenario?.annual?.full_year?.cfo;
          const capex = scenario?.capital_policy_changes?.gross_capex;
          const economics = scenario?.economic_review;
          const retainedStress =
            economics?.classification ===
              "RETAINED_PLAN_STRESS_NOT_NEW_EARNINGS_FORECAST" &&
            economics.adopted === false;
          const ready =
            scenario?.status === "CONDITIONAL_RECALCULATION_NOT_ADOPTED" &&
            facts?.period_basis === "YTD_9M" &&
            facts.scope === "ISSUER_PARENT_STANDALONE" &&
            facts.currency === "CNY" &&
            cfo?.fact_classification === "FACT" &&
            cfo?.forecast_classification === "FORECAST_ASSUMPTION" &&
            cfo.fact_9m === facts.cash_fields?.cfo?.current &&
            cfo.forecast_q4 != null &&
            cfo.total != null;
          return (
            <li key={name}>
              <strong>{label}：</strong>
              {ready ? (
                <>
                  九个月事实 {amount(cfo.fact_9m)} 元 ＋ 第四季度条件预测{" "}
                  {amount(cfo.forecast_q4)} 元 ＝ 全年条件 CFO{" "}
                  {amount(cfo.total)} 元。
                  {Number.isFinite(Number(cfo.forecast_q4)) &&
                    Number(cfo.forecast_q4) < 0 && (
                      <strong>
                        {" "}
                        第四季度条件 CFO 为负，需复核收付节奏与现金压力。
                      </strong>
                    )}
                  原 owner 年度现金账
                  {scenario?.calculation ? "已条件重算" : "未提供"}，未采纳。
                  {retainedStress &&
                    scenario?.reported_9m_parent_profit != null &&
                    scenario.retained_annual_parent_profit != null &&
                    scenario.implied_q4_parent_profit != null && (
                      <>
                        <p>
                          旧全年母公司净利目标{" "}
                          {amount(scenario.retained_annual_parent_profit)} 元 －
                          已报九个月母公司净利{" "}
                          {amount(scenario.reported_9m_parent_profit)} 元 ＝
                          隐含第四季度净利{" "}
                          {amount(scenario.implied_q4_parent_profit)} 元。
                        </p>
                        <p>
                          仅为保留计划压力重算，不是新的盈利预测，亦不是已认可的
                          Base； bear/base/bull 只沿用旧情景分组。
                        </p>
                        {economics.explanation && (
                          <p>{economics.explanation}</p>
                        )}
                        {economics.warnings?.length ? (
                          <ul>
                            {economics.warnings.map((warning, index) => (
                              <li key={index}>{warning}</li>
                            ))}
                          </ul>
                        ) : null}
                        {economics.next_evidence && (
                          <p>下一步证据：{economics.next_evidence}</p>
                        )}
                      </>
                    )}
                  {review.capital_policy_mode === "REPORTED_9M_PLUS_PRIOR_Q4" &&
                    capex?.classification === "FORECAST_ASSUMPTION" && (
                      <>
                        资本支出：九个月事实 {amount(capex.fact_9m)} 元 ＋
                        上年第四季度金额条件假设 {amount(capex.assumed_q4)} 元；
                        {supplied(capex.rationale)}
                      </>
                    )}
                </>
              ) : (
                <>
                  未形成可展示的全年条件现金：
                  {supplied(scenario?.reason || scenario?.status)}。
                </>
              )}
            </li>
          );
        })}
      </ul>
      {review.limitation && <p>研究限制：{review.limitation}</p>}
    </section>
  );
}

function alignedPriceMatches(data: FirstResearchInputResponse): boolean {
  const price = data.condition_price;
  const nested = data.direct_owner_cash?.conditional_price;
  const alignment = data.direct_cash_alignment;
  const sameBinding = (left: unknown, right: unknown) => {
    const a = record(left),
      b = record(right);
    return (
      typeof a.path === "string" &&
      a.path.length > 0 &&
      typeof a.sha256 === "string" &&
      /^[a-f0-9]{64}$/.test(a.sha256) &&
      a.path === b.path &&
      a.sha256 === b.sha256
    );
  };
  if (!price || !nested || !alignment) return false;
  const expiry = price.expires_at;
  if (typeof expiry !== "string" || !/^\d{4}-\d{2}-\d{2}$/.test(expiry))
    return false;
  const expiryDay = Date.parse(`${expiry}T00:00:00Z`);
  const evaluated = Date.parse(alignment.evaluated_at ?? "");
  if (
    !Number.isFinite(expiryDay) ||
    new Date(expiryDay).toISOString().slice(0, 10) !== expiry ||
    !Number.isFinite(evaluated) ||
    evaluated > Date.now() ||
    Date.now() > Date.parse(`${expiry}T23:59:59.999+08:00`)
  )
    return false;
  const alignmentChecks = alignment.checks;
  const checks = [
    "quote",
    "capital_structure",
    "distributions",
    "material_events",
    "financial_updates",
  ];
  return (
    data.receipt_schema_version ===
      "parent-owner-distribution-successor-receipt-v2" &&
    data.main_range_adopted === false &&
    data.main_valuation_range === null &&
    price.status === "UNAPPROVED_ALIGNED_CONDITIONAL_DRAFT" &&
    price.scope === "CURRENT_ALIGNMENT_RESEARCH_DRAFT_NOT_FORMAL_ACTION" &&
    price.action === "no_order" &&
    price.approved === false &&
    price.registered === false &&
    price.currentpricecomparison === false &&
    alignment.schema_version === "parent-owner-distribution-alignment-v2" &&
    alignment.research_artifact_kind ===
      "PARENT_OWNER_DISTRIBUTION_SUCCESSOR_RECEIPT" &&
    alignment.status === "ALIGNED_FOR_RESEARCH_COMPARISON" &&
    alignment.action === "no_order" &&
    alignment.formal_eligibility === false &&
    alignment.currentpricecomparison === true &&
    record(record(alignment).price_bridge).bridge_status === "READY" &&
    typeof data.financial_basis === "string" &&
    alignment.valuation_date === data.financial_basis &&
    typeof price.quote_date === "string" &&
    price.quote_date === alignment.quote_date &&
    !!data.input_descriptor_sha256 &&
    price.input_descriptor_sha256 === data.input_descriptor_sha256 &&
    alignment.input_descriptor_sha256 === data.input_descriptor_sha256 &&
    sameBinding(price.candidate_binding, data.receipt_binding) &&
    sameBinding(alignment.candidate_binding, data.receipt_binding) &&
    sameBinding(alignment.receipt_binding, data.receipt_binding) &&
    sameBinding(price.policy_binding, nested.policy_binding) &&
    sameBinding(price.candidate_binding, nested.candidate_binding) &&
    [
      "status",
      "scope",
      "action",
      "approved",
      "registered",
      "currentpricecomparison",
      "input_descriptor_sha256",
      "quote_date",
      "expires_at",
    ].every((key) => record(price)[key] === record(nested)[key]) &&
    ["entry", "add", "reduce", "exit"].every(
      (key) =>
        record(price.draft_prices)[key] === record(nested.draft_prices)[key],
    ) &&
    Array.isArray(alignmentChecks) &&
    alignmentChecks.length === checks.length &&
    checks.every(
      (id, index) =>
        record(alignmentChecks[index]).id === id &&
        record(alignmentChecks[index]).status === "PASS",
    )
  );
}

function scenarioRatePath(value: unknown): string {
  if (!Array.isArray(value) || value.length === 0) return "未提供";
  const values = value.map((v) =>
    typeof v === "string" || typeof v === "number" ? Number(v) : NaN,
  );
  if (!values.every(Number.isFinite)) return "原稿格式待核，见明细";
  return `${values.length}年：首年 ${(values[0] * 100).toFixed(2)}%，末年 ${(values[values.length - 1] * 100).toFixed(2)}%`;
}

function DirectOwnerCashView({ data }: { data: FirstResearchInputResponse }) {
  const cash = data.direct_owner_cash!;
  const scenarioAssumptions = record(data.operating_assumptions);
  const boundScenarios = record(scenarioAssumptions.scenarios);
  const scenarios = Object.keys(boundScenarios).length
    ? boundScenarios
    : scenarioAssumptions;
  const price = cash.conditional_price;
  const alignedDraft = price?.status === "UNAPPROVED_ALIGNED_CONDITIONAL_DRAFT";
  const draftMismatch = alignedDraft && !alignedPriceMatches(data);

  if (
    cash.remaining_year_review?.schema_version ===
      "parent-remaining-year-successor-receipt-v1" &&
    !successorBound(data)
  )
    return <Alert type="warning" message="年度现金更新身份不符，停止展示" />;
  if (
    price &&
    (price.action !== "no_order" ||
      price.currentpricecomparison !== false ||
      draftMismatch)
  )
    return (
      <Alert type="warning" message="直接经营现金条件价边界不符，停止展示" />
    );

  return (
    <section
      aria-label="直接母公司经营现金研究"
      style={{ overflowWrap: "anywhere" }}
    >
      <h3>直接母公司经营现金→资本/债务支付→约束分配→RI/DDM</h3>
      <p>
        历史估值时点：{supplied(data.valuation?.valuation_date)} · 研究截止：
        {supplied(data.research_as_of)}
      </p>
      <p>
        {alignedDraft
          ? "当前口径已核对，价格仅供未批准研究复核。action=no_order。"
          : "条件研究 / 未批准 / 不比较当前报价；action=no_order。"}
      </p>
      <p>
        方法：{supplied(cash.method)} · 估值依据：
        {supplied(cash.valuation_basis)} · 范围：{supplied(cash.scope)}
      </p>
      <p>
        主区间采用状态：
        {data.main_range_adopted === true
          ? "已采用（研究字段，不代表批准）"
          : data.main_range_adopted === false
            ? "未采用"
            : "未提供"}
      </p>
      <RemainingYearReview data={data} />
      {data.main_range_adopted === true && (
        <p>主估值区间（原稿）：{supplied(data.main_valuation_range)}</p>
      )}
      {cash.financing_review && (
        <Alert
          type="warning"
          message="融资条件仍待核实"
          description={
            <span>
              {cash.financing_review.basis_date}之后披露的融资发行额：
              {amount(cash.financing_review.post_basis_issuance_cny)}元。
              这不能证明基准日母公司期初债务、当前未偿余额或未来续借能力；
              未核实前，三情景仅为条件研究。
              {cash.financing_review.opening_debt_evidence_comparison && (
                <span>
                  {" "}
                  基准日母公司报表已识别借款及租赁相关列示额
                  {amount(
                    cash.financing_review.opening_debt_evidence_comparison
                      .identified_parent_balance_lines_cny,
                  )}
                  元；模型期初债务假设
                  {amount(
                    cash.financing_review.opening_debt_evidence_comparison
                      .forecast_opening_debt_cny,
                  )}
                  元，两者差额
                  {amount(
                    cash.financing_review.opening_debt_evidence_comparison
                      .unexplained_difference_cny,
                  )}
                  元。列示额并非完整有息负债，差额不能直接认作不存在的债务；
                  仍需附注明细及到期安排核对。
                </span>
              )}
              {cash.financing_review.parent_financing_followup
                ?.reconciliation_status ===
                "PARTIAL_MISSING_COMPARABLE_BALANCE_LINES" && (
                <span>
                  {" "}
                  母公司融资对账只覆盖两期均有明确金额的科目。缺少完整余额，
                  暂无法计算完整对账差额或判断续借能力。
                </span>
              )}
              {cash.financing_review.parent_financing_followup &&
                cash.financing_review.parent_financing_followup
                  .reconciliation_status !==
                  "PARTIAL_MISSING_COMPARABLE_BALANCE_LINES" && (
                  <span>
                    {" "}
                    后续母公司半年报（
                    {cash.financing_review.parent_financing_followup.period_end}
                    ）列示的同四项余额为
                    {amount(
                      cash.financing_review.parent_financing_followup
                        .closing_identified_balance_cny,
                    )}
                    元。其相对年末变动与半年内借还现金净额相差
                    {amount(
                      cash.financing_review.parent_financing_followup
                        .unallocated_reconciliation_difference_cny,
                    )}
                    元；此为尚未分解的对账差异，不认作已核债务或可续借额度。
                  </span>
                )}
              {cash.financing_review.followup_unavailable_reason && (
                <span>
                  {" "}
                  后续母公司融资对账来源未通过核验，保持历史条件研究。
                </span>
              )}
              {cash.financing_review.first_year_no_new_borrowing_stress
                ?.base && (
                <span>
                  {" "}
                  若
                  {
                    cash.financing_review.first_year_no_new_borrowing_stress
                      .base.year
                  }
                  年 完全没有假设中的新增借款，且不分红，Base 路径维持现金底线
                  至少仍需
                  {amount(
                    cash.financing_review.first_year_no_new_borrowing_stress
                      .base.minimum_funding_gap_to_cash_floor_cny,
                  )}
                  元。
                  这是同一年度现金账的条件压力测试，不证明全部债务当年到期。
                </span>
              )}
              {cash.financing_review.annual_financing_dependency?.scenarios
                .base?.[0] && (
                <span>
                  {" "}
                  按共享模型逐年账，Base首年若维持原条件分配，至少需要当年融资
                  {amount(
                    cash.financing_review.annual_financing_dependency.scenarios
                      .base[0]
                      .minimum_borrowing_to_preserve_modeled_distribution_cny,
                  )}
                  元；模型原假设借入
                  {amount(
                    cash.financing_review.annual_financing_dependency.scenarios
                      .base[0].assumed_new_borrowing_cny,
                  )}
                  元。这是固定该年期初状态的条件计算，不证明融资可得，亦未据半年报重算历史估值。
                </span>
              )}
            </span>
          }
        />
      )}
      <h4>三情景历史条件估值（元/股）</h4>
      <ul>
        {(["bear", "base", "bull"] as const).map((name) => (
          <li key={name}>
            {name}：{amount(data.valuation?.[`${name}_value`])}
          </li>
        ))}
      </ul>
      {cash.remaining_year_review?.schema_version !==
        "parent-remaining-year-successor-receipt-v1" && (
        <>
          <h4>条件价草稿（不是当前买价）</h4>
          <p>状态：{supplied(price?.status ?? data.condition_price_status)}</p>
          <ul>
            {(
              [
                ["entry", "建仓条件价"],
                ["add", "加仓条件价"],
                ["reduce", "减仓条件价"],
                ["exit", "退出条件价"],
              ] as const
            ).map(([key, label]) => {
              const value = record(price?.draft_prices)[key];
              return (
                <li key={key}>
                  {label}：{value == null ? "未形成" : amount(value)}
                </li>
              );
            })}
          </ul>
          <p>
            原因代码：
            {price?.reason_codes?.length
              ? price.reason_codes.join("、")
              : supplied(data.condition_price_blockers?.join("、"))}
          </p>
          <p>有效期至：{supplied(price?.expires_at)}</p>
        </>
      )}
      <h4>经营与留存假设、反证</h4>
      {Array.isArray(cash.assumptions) && cash.assumptions.length ? (
        <ul>
          {cash.assumptions.map((item, index) => (
            <li key={index}>
              假设{index + 1}
              {item.name && !/^假设\s*\d+$/.test(item.name)
                ? `（${item.name}）`
                : ""}
              ：{supplied(item.rationale)}；反证：
              {supplied(item.counter_evidence)}
            </li>
          ))}
        </ul>
      ) : (
        <p>逐项假设说明未提供；三情景原稿见下方。</p>
      )}
      {(["bear", "base", "bull"] as const).map((name) => {
        const scenario = record(scenarios[name]);
        if (!Object.keys(scenario).length) return null;
        return (
          <section key={name} aria-label={`${name}经营与留存假设`}>
            <h5>{name} 经营与留存假设（条件预测）</h5>
            <p>
              经营现金及支付路径见年度现金账；留存率：
              {scenarioRatePath(scenario.forecast_retentions)}
            </p>
            <p>
              权益回报率：{scenarioRatePath(scenario.forecast_roes)}
              ；终端条件理由：
              {supplied(record(scenario.terminal).rationale)}
            </p>
            <details>
              <summary>{name} 完整年度假设与来源</summary>
              <DetailSection
                title={`${name}来源绑定情景原稿`}
                value={scenario}
              />
            </details>
          </section>
        );
      })}
      <Claims title="关键反证" items={data.research_case?.counter_evidence} />
      <details>
        <summary>估值、条件价与假设原稿（保留精确值）</summary>
        <pre>
          {supplied({
            valuation: data.valuation,
            conditional_price: price,
            assumptions: cash.assumptions,
            operating_assumptions: data.operating_assumptions,
          })}
        </pre>
      </details>
      <details>
        <summary>三情景年度现金账（元，原值；条件分配不是分红承诺）</summary>
        <p>资本/债务支付仅按后端原稿解释；本组件不由余额倒算支付或分配。</p>
        {(["bear", "base", "bull"] as const).map((name) => (
          <div key={name} style={{ overflowX: "auto" }}>
            <table>
              <caption>{name} 年度现金账</caption>
              <thead>
                <tr>
                  {[
                    "年度",
                    "直接经营现金",
                    "约束条件分配",
                    "期末现金",
                    "期末账面权益",
                    "期末债务",
                    "留存假设",
                  ].map((label) => (
                    <th key={label}>{label}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {cash.annual_rows?.[name]?.map((row, index) => (
                  <tr key={index}>
                    {[
                      row.year,
                      row.direct_operating_cash_cny,
                      row.conditional_distribution_cny,
                      row.closing_cash_cny,
                      row.closing_book_equity_cny,
                      row.closing_debt_cny,
                      row.retention_assumption,
                    ].map((value, column) => (
                      <td key={column}>{supplied(value)}</td>
                    ))}
                  </tr>
                ))}
              </tbody>
            </table>
            {!cash.annual_rows?.[name]?.length && <p>年度现金账未提供</p>}
          </div>
        ))}
      </details>
      <details>
        <summary>来源引用与输入绑定原稿</summary>
        <p>输入描述符 SHA-256：{supplied(data.input_descriptor_sha256)}</p>
        <p>研究回执路径：{supplied(data.receipt_binding?.path)}</p>
        <p>研究回执 SHA-256：{supplied(data.receipt_binding?.sha256)}</p>
        <p>旧版输入指纹：{supplied(data.input_fingerprint)}</p>
        <pre>{supplied(cash.source_refs)}</pre>
        <DetailSection title="输入来源绑定" value={data.source_bindings} />
        <ul>
          {data.sources?.map((source, index) => {
            const url = officialUrl(
              source.official_url ||
                source.officialURL ||
                source.source_url ||
                source.location ||
                source.url,
            );
            return (
              <li key={index}>
                {url ? (
                  <a href={url} target="_blank" rel="noreferrer">
                    {source.title || source.id || "官方来源"}
                  </a>
                ) : (
                  source.title || source.id || "来源链接尚未提供"
                )}
                {source.sha256 ? ` · SHA-256 ${source.sha256}` : ""}
              </li>
            );
          })}
        </ul>
      </details>
    </section>
  );
}

export function FirstResearchInputView({
  data,
  symbol,
}: {
  data: FirstResearchInputResponse;
  symbol: string;
}) {
  if (data.status === "NOT_STARTED") return null;
  if (
    data.symbol !== symbol ||
    data.action !== "no_order" ||
    data.formal_eligibility !== false ||
    (!data.direct_owner_cash &&
      (data.scope !== "CONDITIONAL_STRESS_RESEARCH_NOT_ADOPTED_MAIN_RANGE" ||
        data.main_range_adopted !== false ||
        data.main_valuation_range !== null)) ||
    data.current_price !== null ||
    (data.condition_price !== null && !alignedPriceMatches(data)) ||
    data.personal_quantity !== null
  )
    return (
      <Alert
        type="warning"
        message="首次研究输入身份或压力研究边界不符，停止展示"
      />
    );

  if (data.status !== "SOURCE_BOUND_FIRST_INPUT_COMPILED")
    return (
      <section aria-label="首次条件压力研究">
        <h3>首次条件压力研究</h3>
        <Alert
          type="info"
          message="已登记首次研究输入暂不可核验"
          description="现有来源或输入未能完成冷重放，不能据此显示场景结果。此状态不代表未开始，也不代表零结果。"
        />
        <details>
          <summary>核验失败原因</summary>
          <p>{data.reason || "尚未提供具体失败原因"}</p>
        </details>
      </section>
    );

  if (data.direct_owner_cash)
    return (
      <>
        <DirectOwnerCashView data={data} />
        <CandidateAlignmentPanel
          alignment={data.direct_cash_alignment}
          researchComparison={alignedPriceMatches(data)}
          matches={
            ((data.direct_cash_alignment?.schema_version ===
              "direct-owner-cash-alignment-v1" &&
              data.direct_cash_alignment.research_artifact_kind ===
                "DIRECT_OWNER_CASH_RECEIPT") ||
              (data.receipt_schema_version ===
                "parent-owner-distribution-successor-receipt-v2" &&
                data.direct_cash_alignment?.schema_version ===
                  "parent-owner-distribution-alignment-v2" &&
                data.direct_cash_alignment.research_artifact_kind ===
                  "PARENT_OWNER_DISTRIBUTION_SUCCESSOR_RECEIPT")) &&
            data.direct_cash_alignment.action === "no_order" &&
            data.direct_cash_alignment.formal_eligibility === false &&
            !!data.receipt_binding &&
            data.direct_cash_alignment.receipt_binding?.path ===
              data.receipt_binding.path &&
            data.direct_cash_alignment.receipt_binding?.sha256 ===
              data.receipt_binding.sha256 &&
            data.direct_cash_alignment.candidate_binding?.path ===
              data.receipt_binding.path &&
            data.direct_cash_alignment.candidate_binding?.sha256 ===
              data.receipt_binding.sha256 &&
            data.direct_cash_alignment.input_descriptor_sha256 ===
              data.input_descriptor_sha256 &&
            data.direct_cash_alignment.valuation_date === data.financial_basis
          }
        />
        <ResearchSuccessorView data={data} symbol={symbol} />
        <PartialParentCashView data={data} />
      </>
    );

  if (
    !data.research_case ||
    (data.research_case.symbol && data.research_case.symbol !== symbol) ||
    !data.input_fingerprint ||
    !data.source_bindings?.length ||
    SCENARIOS.some(([name]) => {
      const rows = annualRows(data.annual_ledgers?.[name]);
      return !Array.isArray(rows) || rows.length !== 10;
    })
  )
    return (
      <Alert
        type="warning"
        message="首次研究输入或年度来源绑定不完整，停止展示压力结果"
      />
    );

  return (
    <section
      aria-label="首次条件压力研究"
      style={{ marginBlock: 20, overflowWrap: "anywhere" }}
    >
      <h3>
        首次条件压力研究 ·{" "}
        {data.company_name || data.research_case.name || symbol}（{symbol}）
      </h3>
      <Alert
        type="warning"
        message="经济主区间：拒绝采用（REJECTED）"
        description="仅为条件压力研究首编，不是已采用的主估值区间或买价，不比较当前报价，不提供个人数量，不审批。"
      />
      <p>
        财务依据期间：{data.financial_basis || "未提供"} · 研究截止：
        {data.research_as_of || "未提供"}
        {data.available_at ? " · 输入可用时间：" + data.available_at : ""}
      </p>
      <PartialParentCashView data={data} />
      {data.parent_cash_observation &&
        data.parent_cash_observation.status !==
          "SOURCE_REPLAYED_PARTIAL_PARENT_CASH_OBSERVATIONS" && (
          <section aria-label="母公司历史现金观察">
            <h4>母公司历史现金观察</h4>
            {data.parent_cash_observation.status === "OBSERVED" &&
            data.parent_cash_observation.whole_statement_reconciled === true &&
            data.parent_cash_observation.action === "no_order" &&
            data.parent_cash_observation.future_cash_proven === false &&
            data.parent_cash_observation.periods?.length ? (
              <>
                <p>
                  母公司现金表各期间余额与现金变动已完整勾稽。以下仅是历史观察，
                  只核对历史母公司现金流量表。经营现金和投资收付会受结算、借还款影响，
                  不能据此推定未来可分配现金；“股利、利润或利息支付”是混合科目，不等于股息。
                </p>
                <div style={{ overflowX: "auto" }}>
                  <table>
                    <caption>
                      历史原件金额（亿元；四舍五入显示，原值保留在来源记录）
                    </caption>
                    <thead>
                      <tr>
                        <th>期间</th>
                        <th>经营现金净额</th>
                        <th>购建长期资产付现</th>
                        <th>借款取得</th>
                        <th>偿还债务</th>
                        <th>股利、利润或利息支付</th>
                        <th>期末现金等价物</th>
                      </tr>
                    </thead>
                    <tbody>
                      {data.parent_cash_observation.periods.map((row) => (
                        <tr key={row.period}>
                          <td>{row.period}</td>
                          {[
                            "cfo_cny",
                            "gross_capex_cny",
                            "borrowings_received_cny",
                            "debt_repaid_cny",
                            "mixed_distribution_interest_paid_cny",
                          ].map((field) => (
                            <td key={field}>
                              {amount(Number(row.flows?.[field]) / 1e8)}
                            </td>
                          ))}
                          <td>
                            {amount(
                              Number(row.closing_cash_and_equivalents_cny) /
                                1e8,
                            )}
                          </td>
                        </tr>
                      ))}
                      {data.parent_cash_observation.ttm_flows && (
                        <tr>
                          <th>TTM流量（FY＋当期H1－同期H1）</th>
                          {[
                            "cfo_cny",
                            "gross_capex_cny",
                            "borrowings_received_cny",
                            "debt_repaid_cny",
                            "mixed_distribution_interest_paid_cny",
                          ].map((field) => (
                            <td key={field}>
                              {amount(
                                Number(
                                  data.parent_cash_observation!.ttm_flows![
                                    field
                                  ],
                                ) / 1e8,
                              )}
                            </td>
                          ))}
                          <td>不适用（期末存量）</td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
                <details>
                  <summary>原件页码、来源Hash与现金观察限制</summary>
                  <DetailSection
                    title="现金观察原稿"
                    value={data.parent_cash_observation}
                  />
                </details>
              </>
            ) : (
              <Alert
                type="info"
                message="母公司现金原件尚未完成独立核验"
                description={
                  data.parent_cash_observation.reason ||
                  "现金观察来源或期间不完整"
                }
              />
            )}
          </section>
        )}
      {data.opening_capital && (
        <p aria-label="已消费的估值基准股本">
          估值基准股本：{data.opening_capital.shares} 股（
          {data.opening_capital.period_end}）。此股数用于复算历史条件估值。
          当前股本连续性仍需核验。
          {officialUrl(data.opening_capital.source_url) && (
            <>
              {" "}
              <a
                href={officialUrl(data.opening_capital.source_url)}
                target="_blank"
                rel="noreferrer"
              >
                原件第 {data.opening_capital.physical_page} 页
              </a>
            </>
          )}
        </p>
      )}
      {data.pending_candidate_alignment && (
        <CandidateAlignmentPanel
          alignment={data.pending_candidate_alignment}
          matches={
            data.pending_candidate_alignment.schema_version ===
              "pending-candidate-alignment-v1" &&
            data.pending_candidate_alignment.action === "no_order" &&
            data.pending_candidate_alignment.formal_eligibility === false &&
            !!data.receipt_binding &&
            data.pending_candidate_alignment.candidate_binding?.path ===
              data.receipt_binding.path &&
            data.pending_candidate_alignment.candidate_binding?.sha256 ===
              data.receipt_binding.sha256 &&
            data.pending_candidate_alignment.input_descriptor_sha256 ===
              data.input_descriptor_sha256 &&
            data.pending_candidate_alignment.valuation_date ===
              data.financial_basis
          }
        />
      )}
      {data.quote_observation && (
        <p aria-label="独立行情观察">
          行情观察：{data.quote_observation.quote_date || "未登记日期"}
          {data.quote_observation.display_price !== null
            ? ` · 收盘价 ${data.quote_observation.display_price} 元`
            : " · 无可核验报价"}
          {` · ${data.quote_observation.status}`}
          {data.quote_observation.comparison_eligible
            ? " · 行情比较资格须以正式研究和F2复核为准"
            : " · 尚无价格比较资格，不得据此认定低估或生成买价"}
          {!data.quote_observation.comparison_eligible &&
          data.quote_observation.reason
            ? ` · 原因：${data.quote_observation.reason}`
            : ""}
        </p>
      )}
      {data.parent_financing_evidence && (
        <p aria-label="历史母公司融资对账">
          历史母公司融资对账：
          {data.parent_financing_evidence.reconciliation_status ===
          "SOURCE_NOT_VERIFIED"
            ? "来源暂未通过复核。"
            : `${data.parent_financing_evidence.period_start} 至 ${data.parent_financing_evidence.period_end}，可比余额变动 ${amount(data.parent_financing_evidence.identified_balance_change_cny)} 元，借还现金净额 ${amount(data.parent_financing_evidence.reported_net_borrowing_cash_cny)} 元。`}
          {data.parent_financing_evidence.reconciliation_status ===
            "PARTIAL_MISSING_COMPARABLE_BALANCE_LINES" &&
            "部分科目缺少两期金额，完整对账差额暂不可算。"}
          历史对账未进入估值输入，也未确认续借或分配能力。
        </p>
      )}
      {data.e2_quote_alignment && (
        <p aria-label="E2研究版本报价核验">
          E2研究版本报价核验：
          {data.e2_quote_alignment.quote_date || "未登记日期"}
          {data.e2_quote_alignment.display_price !== null
            ? ` · 收盘价 ${data.e2_quote_alignment.display_price} 元`
            : " · 无可核验报价"}
          {` · ${data.e2_quote_alignment.status}`}
          {data.e2_quote_alignment.quote_source_verified
            ? " · 双源行情原件已核验"
            : ""}
          {data.e2_quote_alignment.quote_usable_for_e2_research
            ? " · 行情可供该研究版本复核；尚不能比较当前估值或生成买价"
            : " · 行情与该研究版本尚未对齐"}
          {data.e2_quote_alignment.reason
            ? ` · ${data.e2_quote_alignment.reason}`
            : ""}
        </p>
      )}
      {data.financial_update_observation?.status ===
        "SOURCE_BOUND_NEW_FINANCIAL_FACT_REQUIRES_E1_RECOMPILE" && (
        <Alert
          type="warning"
          showIcon
          message="三季报已有新事实，当前估值仍以半年报为基础"
          description={`三季报期间 ${data.financial_update_observation.reported_period}；由已核验的9个月与半年累计数相减，第三季度营业收入 ${amount(data.financial_update_observation.derived_q3_quarter_cny?.revenue)} 元、归母利润 ${amount(data.financial_update_observation.derived_q3_quarter_cny?.attributable_profit)} 元。须重新研究股东现金及估值；此处没有重算当前价值或生成买价。`}
        />
      )}
      {data.financial_update_observation?.e1_recompile_requirements && (
        <p>
          E1 重算仍需：三季报其余年度现金模型财务字段的来源核验、上年同期对照、
          新基准日普通股股数与母公司可达现金的连续性，以及股东现金政策复核。
          当前季度收入和利润不能直接替代完整股东现金路径。
        </p>
      )}
      {data.financial_update_observation?.verified_income_observation && (
        <section aria-label="已核验季度利润表">
          <h4>已核验季度利润表（合并口径，人民币元）</h4>
          <p>
            原件行列、同期列及利润勾稽已核验；这些历史金额尚未转成未来现金预测。
          </p>
          {officialUrl(
            data.financial_update_observation.verified_income_observation
              .source_bindings?.original?.source_url,
          ) && (
            <a
              href={officialUrl(
                data.financial_update_observation.verified_income_observation
                  .source_bindings?.original?.source_url,
              )}
              target="_blank"
              rel="noreferrer"
            >
              查看三季报原件
            </a>
          )}
          {Object.entries(
            data.financial_update_observation.verified_income_observation.facts,
          ).map(([year, facts]) => (
            <div key={year}>
              <strong>{year} 年前九个月</strong>
              <ul>
                {Object.entries({
                  revenue: "营业收入",
                  cost: "营业成本",
                  surcharges: "税金及附加",
                  selling: "销售费用",
                  admin: "管理费用",
                  research: "研发费用",
                  finance: "财务费用",
                  pre_tax_profit: "税前利润",
                  tax: "所得税",
                  group_profit: "合并净利润",
                  nci: "少数股东损益",
                  parent_profit: "归母利润",
                })
                  .filter(([field]) => facts[field] != null)
                  .map(([field, label]) => (
                    <li key={field}>
                      {label}：{amount(facts[field])}
                      {data.financial_update_observation
                        ?.verified_income_observation?.original_rows?.[field]
                        ?.physical_page && (
                        <>
                          {" "}
                          · 原件第{" "}
                          {
                            data.financial_update_observation
                              .verified_income_observation.original_rows[field]
                              .physical_page
                          }{" "}
                          页
                        </>
                      )}
                    </li>
                  ))}
              </ul>
            </div>
          ))}
        </section>
      )}
      <p>
        本页只读重放已登记输入，不发起新LLM或自动任务；不新增C第六家验收，也不授予正式画像准入或交易资格。
      </p>
      <ResearchSuccessorView data={data} symbol={symbol} />
      <h4>条件研究论点</h4>
      <p>{data.research_case.thesis}</p>
      {SCENARIOS.map(([name, label]) => {
        const ledger = data.annual_ledgers![name];
        const rows = annualRows(ledger)!;
        const reason = scenarioReason(data, name);
        return (
          <article key={name} aria-label={label}>
            <h4>{label}（条件假设）</h4>
            <p>
              <strong>
                {reason.direct ? "本情景理由：" : "共用研究理由："}
              </strong>
              {reason.direct ||
                reason.shared ||
                "响应尚未提供该情景理由，不能自行补成结论。"}
            </p>
            {reason.terminal && (
              <p>
                <strong>终端条件理由（假设）：</strong>
                {reason.terminal}
              </p>
            )}
            <p>
              资金约束：
              {ledger.funding_status === "SHORTFALL"
                ? "假设路径内存在资金缺口"
                : ledger.funding_status === "FUNDED"
                  ? "假设路径内资金节点平衡，合法可分配能力仍待核验"
                  : "状态未提供"}
            </p>
            <div style={{ overflowX: "auto" }}>
              <table>
                <caption>
                  年度利润、分配与留存摘要（元；展示四舍五入至两位小数，原值见完整年度账本；均为条件假设，非分红承诺）
                </caption>
                <thead>
                  <tr>
                    <th>研究年度</th>
                    <th>利润</th>
                    <th>分配</th>
                    <th>留存</th>
                  </tr>
                </thead>
                <tbody>
                  {rows.map((row, index) => (
                    <tr key={index}>
                      <td>{String(row.year)}</td>
                      <td>{amount(row.profit)}</td>
                      <td>{amount(row.distribution)}</td>
                      <td>{amount(row.retained)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            <details>
              <summary>{label}：完整年度账本与假设原稿</summary>
              <DetailSection
                title="后端年度重算原稿（不新增计算）"
                value={ledger}
              />
              <DetailSection
                title="来源绑定经营假设"
                value={
                  record(record(data.operating_assumptions).scenarios)[name]
                }
              />
            </details>
          </article>
        );
      })}
      <Claims title="关键反证" items={data.research_case.counter_evidence} />
      <Claims
        title="失效与重审条件"
        items={data.research_case.thesis_breakers}
      />
      <Claims title="后续核验事件" items={data.research_case.next_events} />
      <details>
        <summary>数学压力结果（非主估值区间、非买价）</summary>
        <p>
          仅保留数学压力结果；中间条件场景未被采用为经济主区间，不与当前报价比较。
        </p>
        {data.valuation ? (
          <>
            <p>
              计算时点：{data.valuation.valuation_date} · 原稿置信度：
              {data.valuation.confidence}
            </p>
            <ul>
              {SCENARIOS.map(([name, label]) => (
                <li key={name}>
                  {label}：
                  {amount(
                    data.valuation![
                      name === "bear"
                        ? "bear_value"
                        : name === "base"
                          ? "base_value"
                          : "bull_value"
                    ],
                  )}
                </li>
              ))}
            </ul>
          </>
        ) : (
          <p>本响应未提供可核验数学压力结果。</p>
        )}
      </details>
      <details>
        <summary>官方来源、输入指纹与技术明细</summary>
        <p>
          原生来源行数：{data.native_fact_count ?? "未提供"}
          ；不等于正式事实准入。
        </p>
        <p>
          输入指纹：<code>{data.input_fingerprint}</code>
        </p>
        <p>bear / base / bull仅为接口兼容键，不代表主区间选择。</p>
        <ul>
          {data.sources?.map((source, index) => {
            const url = officialUrl(
              source.official_url ||
                source.officialURL ||
                source.source_url ||
                source.location ||
                source.url,
            );
            return (
              <li key={index}>
                {url ? (
                  <a href={url} target="_blank" rel="noreferrer">
                    {source.title || source.id || "官方来源"}
                  </a>
                ) : (
                  source.title || source.id || "来源链接尚未提供"
                )}
                {source.sha256 ? " · SHA-256 " + source.sha256 : ""}
              </li>
            );
          })}
        </ul>
        <DetailSection title="输入来源绑定" value={data.source_bindings} />
        <DetailSection
          title="经营假设原稿（不作新推导）"
          value={data.operating_assumptions}
        />
        <DetailSection title="尚未通过的研究条件" value={data.blockers} />
      </details>
    </section>
  );
}

export function FirstResearchInputPanel({
  symbol,
  expectedReceiptSha,
}: {
  symbol: string;
  expectedReceiptSha?: string;
}) {
  const load = useCallback(
    (signal: AbortSignal) => api.firstResearchInput(symbol, signal),
    [symbol],
  );
  const result = useApi(load);
  if (result.loading)
    return <p role="status">正在核验估值、季度财务及原始证据…</p>;
  if (result.error || !result.data)
    return (
      <Alert
        type="info"
        message="首次研究输入读取失败，尚不能核验"
        description={
          <Button onClick={result.retry}>重新读取首次研究输入</Button>
        }
      />
    );
  if (
    expectedReceiptSha &&
    result.data.receipt_binding?.sha256 !== expectedReceiptSha
  )
    return (
      <Alert
        type="warning"
        message="研究登记已变化，请重新读取公开研究后再核验价格。"
      />
    );
  if (result.data.status === "NOT_STARTED") return null;
  return (
    <>
      <p>
        <Button onClick={result.retry}>重新核验研究与当前价格</Button>
        <small> 仅读取已登记结果与封存证据，不启动模型或产生研究费用。</small>
      </p>
      <FirstResearchInputView data={result.data} symbol={symbol} />
    </>
  );
}
