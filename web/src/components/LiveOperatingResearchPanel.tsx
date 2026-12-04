import { MainValuationRevalidationPanel } from "./MainValuationRevalidationPanel";
import { ParentFundingResearchPanel } from "./ParentFundingResearchPanel";
import { useEffect, useRef, useState } from "react";
import { Alert, Button, Popconfirm, Space, Table } from "antd";
import {
  api,
  ApiError,
  type LiveOperatingResearchTask,
  type OperatingResearchModelStatus,
  type PublicOperatingResearchResult,
  type PublicOperatingResearchSuccess,
  type PublicOperatingResearchPartial,
  type OperatingResearchRoleKey,
  type OperatingDriverBridge,
  type OperatingDriverKey,
  type OperatingDriverScenario,
  type OperatingDriverRange,
  type CurrentCapitalObservation,
  type FiscalDistributionReview,
  type FiscalDistributionScenario,
  type ParentCashTaskHistory,
  type ParentCashFundingRevisions,
  type ParentCashH1Sensitivity,
  type ParentCashTaskValuation,
} from "../services/api";

import { FundingContinuationPanel } from "./FundingContinuationPanel";

const CASH_ALIGNMENT_REASONS: Record<string, string> = {
  EXACT_CANDIDATE_ALIGNMENT_BINDING_MISSING: "这份估值尚未绑定专属核验资料。",
  CURRENT_SHARE_COUNT_AND_EFFECTIVE_ACTION_CHAIN_NOT_RECONCILED:
    "估值日至报价日的股本及已生效股本变动尚未完成对账。",
  SOURCE_BOUND_RECONCILIATION_MISSING: "缺少逐项引用原件的对账记录。",
  PERIOD_DISTRIBUTIONS_AND_MODEL_INCLUSION_NOT_RECONCILED:
    "期间分配及其是否已计入估值尚未完成核对。",
  EVENT_WINDOW_DOES_NOT_COVER_VALUATION_TO_QUOTE:
    "公告核验未覆盖从估值日至报价日的完整区间。",
  EXACT_CANDIDATE_MATERIALITY_REVIEW_NOT_BOUND:
    "这份估值尚未绑定重大事件影响复核。",
  FINANCIAL_UPDATES_NOT_RECONCILED_TO_EXACT_CANDIDATE:
    "期间新增财务披露尚未与这份估值逐项核对。",
};

function cashFundingYear(reason: string): string | undefined {
  return /^DIRECT_OWNER_UNFUNDED_CASH_REQUIREMENT:([0-9]{4})$/.exec(
    reason,
  )?.[1];
}

function publicationBlockageLabel(reason: string): string {
  const year = cashFundingYear(reason);
  return year ? `${year} 年现金低于模型底线` : reason;
}

const CASH_VALUATION_SCENARIOS = [
  ["bear", "压力"],
  ["base", "基准"],
  ["bull", "乐观"],
] as const;

const revisionErrors: Record<string, string> = {
  RECEIPT_HASH: "回执文件或其哈希校验失败",
  SPEC_HASH: "修订规格文件校验失败",
  DESCRIPTOR_HASH: "输入描述符文件校验失败",
  VALUATION_HASH: "估值文件校验失败",
  DESCRIPTOR_IDENTITY: "输入描述符指纹不一致",
  TASK_IDENTITY: "原任务、任务版本或登记规格不匹配",
  REVISION_SCOPE: "回执的条件研究范围不符",
  "FINANCING-EVIDENCE_HASH": "融资证据包文件或哈希校验失败",
  REASSESSMENT_SPEC: "经营现金重验规格的文件或来源校验失败",
  REASSESSMENT_FORMAT: "经营现金重验记录格式无效",
  SOURCE_IDENTITY: "修订来源与原任务绑定不一致",
  SOURCE_BINDING: "来源文件缺失或绑定校验失败",
  VALUATION_IDENTITY: "公司、估值日期或结果状态不匹配",
  SCENARIO_CASH: "三情景或逐年现金校验失败",
  REVISION_DATE: "研究完成时间或估值日期无效",
  REVISION_FORMAT: "回执结构无效",
};

export function ParentCashFundingRevisionRead({
  taskId,
  symbol,
}: {
  taskId: string;
  symbol: string;
}) {
  const [result, setResult] = useState<ParentCashFundingRevisions>();
  const [error, setError] = useState("");
  const active = useRef<AbortController | null>(null);
  useEffect(() => () => active.current?.abort(), [taskId, symbol]);
  async function toggle(open: boolean) {
    active.current?.abort();
    if (!open) return;
    const controller = new AbortController();
    active.current = controller;
    setResult(undefined);
    setError("");
    try {
      const data = await api.parentCashFundingRevisions(
        taskId,
        symbol,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      if (
        data.task_id !== taskId ||
        data.symbol !== symbol ||
        data.action !== "no_order" ||
        data.current_comparable !== false ||
        !Array.isArray(data.revisions)
      )
        throw new Error();
      setResult(data);
    } catch (cause) {
      if (!controller.signal.aborted)
        setError(
          cause instanceof ApiError && cause.status === 401
            ? "本机研究会话需重新解锁。"
            : "修订目录读取失败，收起后可重新读取。",
        );
    }
  }
  return (
    <details
      onToggle={(event) => {
        if (event.target === event.currentTarget)
          void toggle(event.currentTarget.open);
      }}
    >
      <summary>历史基准条件估值 · 沿用注册经营假设</summary>
      {error ? (
        <p role="alert">{error}</p>
      ) : !result ? (
        <p>正在核对修订来源…</p>
      ) : (
        <>
          <p>
            原 V3 任务
            {result.original_task_status === "FAILED"
              ? "运行失败（FAILED）"
              : "状态为 " + result.original_task_status}
            。修订按期初普通股计算整体股东分配，尚未批准。F2
            尚未对齐此版本，不能与当前收盘价比较。核验须使用本回执的输入版本，逐项确认比较日股本、期间每笔分配的模型处理和重大事件影响。
          </p>
          {!result.revisions.length && <p>此任务暂无已登记修订。</p>}
          {result.revisions.map((version) => (
            <section key={version.receipt_sha256}>
              <h5>修订版本 {version.receipt_sha256.slice(0, 12)}</h5>
              {version.status === "UNAVAILABLE" ? (
                <p role="alert">
                  {revisionErrors[version.reason] ?? "版本校验失败"}
                </p>
              ) : (
                <>
                  {version.current_reassessment ? (
                    <section aria-label="当前经营假设重验">
                      <p>
                        <strong>
                          {version.current_reassessment.status === "REJECTED"
                            ? "当前经营假设重验被拒"
                            : "当前经营假设重验不可用"}
                        </strong>
                        {" · "}
                        {revisionErrors[version.current_reassessment.reason] ??
                          version.current_reassessment.reason}
                        {" · 当前研究区间未采用"}
                      </p>
                      <ul>
                        {CASH_VALUATION_SCENARIOS.map(([key, label]) => {
                          const row =
                            version.current_reassessment?.scenario_rows[key];
                          return (
                            row && (
                              <li key={key}>
                                {label} ·{" "}
                                {row.status === "REJECTED"
                                  ? "未通过"
                                  : row.status === "CALCULATED"
                                    ? "单项已计算"
                                    : row.status}
                                {row.reason &&
                                  " · " + publicationBlockageLabel(row.reason)}
                                {row.year && " · " + row.year + " 年"}
                                {row.before !== undefined &&
                                  " · 分配前现金 " + row.before + " 元"}
                                {row.floor !== undefined &&
                                  " · 现金底线 " + row.floor + " 元"}
                                {row.status === "REJECTED" &&
                                  row.floor !== undefined &&
                                  row.before !== undefined &&
                                  Number(row.floor) - Number(row.before) >=
                                    1e8 &&
                                  " · 资金缺口约 " +
                                    (
                                      (Number(row.floor) - Number(row.before)) /
                                      1e8
                                    ).toFixed(2) +
                                    " 亿元"}
                                {row.per_share_value !== undefined &&
                                  " · 此情景单项结果 " +
                                    Number(row.per_share_value).toFixed(2) +
                                    " 元/期初普通股"}
                              </li>
                            )
                          );
                        })}
                      </ul>
                    </section>
                  ) : (
                    <p>此回执缺少当前经营假设重验记录，当前研究区间未采用。</p>
                  )}
                  {version.current_reassessment?.status === "REJECTED" &&
                    version.financing_terms?.status === "VERIFIED" && (
                      <FundingContinuationPanel
                        task={taskId}
                        receipt={version.receipt_sha256}
                        symbol={symbol}
                      />
                    )}
                  <p>历史基准条件估值 · 沿用注册经营假设</p>
                  <p>
                    估值基准日 {version.valuation_date} · 完成时间{" "}
                    {version.completed_at} · 技术回执绑定已核验
                  </p>
                  {CASH_VALUATION_SCENARIOS.map(([key, label]) => {
                    const scenario = version.scenarios[key];
                    return (
                      <details key={key}>
                        <summary>
                          {label}（{key}） ·{" "}
                          {Number(scenario.per_share_value).toFixed(2)}{" "}
                          元/期初普通股
                        </summary>
                        <table>
                          <caption>{label}情景逐年现金（元）</caption>
                          <thead>
                            <tr>
                              {[
                                "年度",
                                "期初现金",
                                "经营现金流",
                                "股东总分配",
                                "期末现金",
                                "期末债务",
                              ].map((name) => (
                                <th key={name} scope="col">
                                  {name}
                                </th>
                              ))}
                            </tr>
                          </thead>
                          <tbody>
                            {scenario.annual_rows.map((row) => (
                              <tr key={row.year}>
                                <th scope="row">{row.year}</th>
                                <td>{row.opening_cash_cny}</td>
                                <td>{row.direct_operating_cash_cny}</td>
                                <td>{row.total_owner_distribution_cny}</td>
                                <td>{row.closing_cash_cny}</td>
                                <td>{row.closing_debt_cny}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </details>
                    );
                  })}
                  {version.financing_terms?.status === "VERIFIED" ? (
                    <details>
                      <summary>已知到期本金、期限未知本金与利息口径</summary>
                      <table>
                        <caption>已披露的合同到期本金（元）</caption>
                        <thead>
                          <tr>
                            <th>债券代码</th>
                            <th>合同到期日</th>
                            <th>本金</th>
                          </tr>
                        </thead>
                        <tbody>
                          {version.financing_terms.known_maturities.map(
                            (issue) => (
                              <tr key={issue.code}>
                                <td>{issue.code}</td>
                                <td>{issue.maturity}</td>
                                <td>{issue.principal_cny}</td>
                              </tr>
                            ),
                          )}
                        </tbody>
                      </table>
                      <p>
                        期限未知本金{" "}
                        {version.financing_terms.residual_principal_cny}{" "}
                        元，为历史基准情景测算余额，实际到期日待核。
                      </p>
                      <p>
                        前三季度可核实已付票息下限{" "}
                        {
                          version.financing_terms
                            .cash_interest_9m_verified_floor
                        }{" "}
                        元。 混合付现扣除已实施股利后的余额{" "}
                        {version.financing_terms.mixed_less_dividend_cny}{" "}
                        元，仍含未逐笔归类支出。
                      </p>
                      <p>
                        期限未知本金的年利率假设：
                        {Object.entries(
                          version.financing_terms.unknown_rate_assumptions,
                        )
                          .map(
                            ([key, rate]) =>
                              (CASH_VALUATION_SCENARIOS.find(
                                ([name]) => name === key,
                              )?.[1] ?? key) +
                              " " +
                              (Number(rate) * 100).toFixed(2) +
                              "%",
                          )
                          .join("、")}
                        。基准采用历史利息费用率代理。
                      </p>
                      {version.financing_terms
                        .five_scp_conditional_coupon_2026Q4 && (
                        <p>
                          2026 年四季度五笔短融条件票息{" "}
                          {
                            version.financing_terms
                              .five_scp_conditional_coupon_2026Q4
                          }{" "}
                          元。
                        </p>
                      )}
                      {version.financing_terms.mtn_conditional_coupon_2027 && (
                        <p>
                          2027 年已知中票条件票息{" "}
                          {version.financing_terms.mtn_conditional_coupon_2027}{" "}
                          元；全年母公司付息总额待核。
                        </p>
                      )}
                    </details>
                  ) : (
                    <p>此版本的本金与利息明细暂不可核验。</p>
                  )}
                  <p>
                    输入指纹 <code>{version.input_descriptor_sha256}</code>
                  </p>
                </>
              )}
              <p>
                回执 SHA-256 <code>{version.receipt_sha256}</code>
              </p>
            </section>
          ))}
        </>
      )}
    </details>
  );
}

function ParentCashH1SensitivityRead({
  symbol,
  taskId,
}: {
  symbol: string;
  taskId: string;
}) {
  const [result, setResult] = useState<ParentCashH1Sensitivity>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>();
  const request = useRef<AbortController>();
  useEffect(() => () => request.current?.abort(), []);

  async function read() {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError(undefined);
    setResult(undefined);
    try {
      const data = await api.parentCashH1Sensitivity(
        taskId,
        symbol,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      if (
        data?.status !== "RESEARCH_SENSITIVITY_NOT_ADOPTED" ||
        data.symbol !== symbol ||
        data.task_id !== taskId ||
        !/^\d{4}-06-30$/.test(data.period_end) ||
        data.action !== "no_order" ||
        data.condition_price !== null ||
        data.formal_eligibility !== false ||
        !CASH_VALUATION_SCENARIOS.every(([key]) => {
          const row = data.scenarios?.[key];
          return row?.status === "SCENARIO_REJECTED"
            ? typeof row.reason === "string" && row.reason.length > 0
            : row?.status === "CONDITIONAL_SENSITIVITY_COMPUTED" &&
                /^-?\d+(?:\.\d+)?$/.test(row.per_share_value);
        })
      )
        throw new Error("Invalid H1 sensitivity");
      setResult(data);
    } catch (cause) {
      if (!controller.signal.aborted) {
        setError(
          cause instanceof ApiError && cause.status === 404
            ? "此任务尚未登记半年期重估。"
            : "半年期重估结果无法读取或核验，请重试。",
        );
      }
    } finally {
      request.current = undefined;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <div>
      <Button onClick={read} loading={loading}>
        读取半年期敏感性结果
      </Button>
      {error && <p role="status">{error}</p>}
      {result && (
        <section aria-label="未采纳的半年期敏感性">
          <p>
            估值基准 {result.period_end} ·
            敏感性研究，未形成可采用的估值区间或条件价格。
          </p>
          <ul>
            {CASH_VALUATION_SCENARIOS.map(([key, label]) => {
              const row = result.scenarios[key];
              if (row.status === "CONDITIONAL_SENSITIVITY_COMPUTED") {
                return (
                  <li key={key}>
                    {label} · {row.per_share_value} 元/股
                  </li>
                );
              }
              const fundingYear = cashFundingYear(row.reason);
              return (
                <li key={key}>
                  {label} ·{" "}
                  {fundingYear
                    ? `${fundingYear} 年资金不足，未出值`
                    : `未出值（${row.reason}）`}
                </li>
              );
            })}
          </ul>
        </section>
      )}
    </div>
  );
}

export function ParentCashTaskValuationRead({
  symbol,
  taskId,
}: {
  symbol: string;
  taskId: string;
}) {
  const request = useRef<AbortController>();
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string>();
  const [valuation, setValuation] = useState<ParentCashTaskValuation>();

  useEffect(() => () => request.current?.abort(), []);

  async function readValuation() {
    if (request.current) return;
    const controller = new AbortController();
    request.current = controller;
    setLoading(true);
    setError(undefined);
    setValuation(undefined);
    try {
      const value = await api.parentCashTaskValuation(
        taskId,
        symbol,
        controller.signal,
      );
      if (controller.signal.aborted) return;
      if (
        value?.status !== "VERIFIED_CONDITIONAL_VALUATION" ||
        value.task_id !== taskId ||
        value.symbol !== symbol ||
        value.action !== "no_order" ||
        value.formal_eligibility !== false ||
        typeof value.current_comparable !== "boolean" ||
        (value.adoptable_valuation === false && value.current_comparable) ||
        (value.current_comparable
          ? value.alignment_status !== "ALIGNED_FOR_RESEARCH_COMPARISON" ||
            !value.comparison_quote ||
            !/^\d{4}-\d{2}-\d{2}$/.test(value.comparison_quote.trade_date) ||
            !Number.isFinite(Number(value.comparison_quote.close_cny)) ||
            Number(value.comparison_quote.close_cny) <= 0
          : value.comparison_quote != null) ||
        value.condition_price !== null ||
        typeof value.valuation_date !== "string" ||
        !/^\d{4}-\d{2}-\d{2}$/.test(value.valuation_date) ||
        ![value.input_descriptor_sha256, value.receipt_sha256].every(
          (hash) => typeof hash === "string" && /^[a-f0-9]{64}$/.test(hash),
        ) ||
        !CASH_VALUATION_SCENARIOS.every(([key]) => {
          const row = value.scenarios?.[key];
          return (
            row &&
            typeof row.per_share_value === "string" &&
            /^-?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$/.test(row.per_share_value) &&
            Number.isSafeInteger(row.annual_years) &&
            row.annual_years > 0 &&
            typeof row.terminal_method === "string" &&
            row.terminal_method.trim()
          );
        })
      )
        throw new Error("Invalid conditional valuation receipt");
      setValuation(value);
    } catch (cause) {
      if (controller.signal.aborted) return;
      const apiError = cause instanceof ApiError ? cause : undefined;
      const status = apiError?.status;
      if (
        status === 409 &&
        apiError?.code === "PARENT_TASK_VALUATION_BLOCKED"
      ) {
        const reason = apiError.detail;
        setError(
          typeof reason === "string" &&
            (/^[A-Z0-9_]{3,120}$/.test(reason) ||
              cashFundingYear(reason) !== undefined)
            ? `此任务的估值封存受阻（${publicationBlockageLabel(reason)}）。请在任务历史查看封存状态。`
            : "此任务的估值封存受阻，请在任务历史查看封存状态。",
        );
        return;
      }
      if (
        status === 404 &&
        apiError?.code === "PARENT_TASK_VALUATION_NOT_SEALED" &&
        typeof apiError.detail === "string" &&
        /^[A-Z0-9_]{3,120}$/.test(apiError.detail)
      ) {
        const reason = apiError.detail;
        setError(
          reason === "BASE_TERMINAL_PARENT_DRAFT_TERM_SOURCE_INVALID"
            ? "Base 情景终值的来源引用未通过核验，研究未完成，尚无估值回执。"
            : `研究未完成（${reason}），尚无估值回执。`,
        );
        return;
      }
      setError(
        status === 404
          ? "研究执行已结束，但还没有封存条件估值回执。请先查看该任务的研究结论与缺项；重新读取不会再次调用模型。"
          : status === 422
            ? apiError?.code &&
              /^(?:PARENT_TASK_[A-Z0-9_]{3,100}|ARCHIVED_TASK_READ_ONLY)$/.test(
                apiError.code,
              )
              ? `此任务的条件估值无法通过核验（错误码：${apiError.code}）。请查看任务历史或稍后重试。`
              : "此任务的条件估值无法通过核验。"
            : "条件估值暂不可读取或响应无法核验，请手动重试。",
      );
    } finally {
      request.current = undefined;
      if (!controller.signal.aborted) setLoading(false);
    }
  }

  return (
    <div>
      <Button onClick={readValuation} loading={loading}>
        读取条件估值
      </Button>
      {error && <p role="status">{error}</p>}
      {valuation && (
        <section aria-label="已核验的条件估值">
          {(valuation.read_mode ===
            "CURRENT_IMPLEMENTATION_RECOMPUTE_MATCHES_ARCHIVE" ||
            valuation.archive_read_mode ===
              "CURRENT_IMPLEMENTATION_RECOMPUTE_MATCHES_ARCHIVE") && (
            <p>
              使用当前实现重新计算，与历史封存结果逐项一致；原始回执未改写。
            </p>
          )}
          {valuation.adoptable_valuation === false && (
            <p>
              该研究区间尚未采用，不能与现价判断高低。
              {valuation.annual_input_limitations?.map((row) => (
                <span key={row.field}>
                  {" "}
                  {row.field === "total_capex" ? "资本开支" : "投资收现"}在{" "}
                  {row.first_year}–{row.through_year} 年沿用同一年度假设
                  {row.observed_through
                    ? `，观察依据截至 ${row.observed_through}`
                    : ""}
                  。
                </span>
              ))}
            </p>
          )}
          <p>
            估值日期 {valuation.valuation_date} ·
            {valuation.current_comparable
              ? "已完成当前价格研究对齐，仍待正式准入。"
              : "当前价格比较待核验，估值仅供历史条件研究。"}
          </p>
          <ul>
            {CASH_VALUATION_SCENARIOS.map(([key, label]) => {
              const row = valuation.scenarios[key];
              return (
                <li key={key}>
                  {label} · {row.per_share_value} 元/股 · {row.annual_years} 年
                  · 终值方法 {row.terminal_method}
                  {!!row.annual_cash_path?.length && (
                    <details>
                      <summary>{label} · 年度股东现金路径</summary>
                      <p>
                        终值稳态年度分配 {row.terminal_steady_distribution_cny}{" "}
                        元
                      </p>
                      <div style={{ overflowX: "auto" }}>
                        <table>
                          <caption>现金与权益预测（元）</caption>
                          <thead>
                            <tr>
                              <th scope="col">年度</th>
                              <th scope="col">母公司经营现金</th>
                              <th scope="col">股东分配</th>
                              <th scope="col">期末现金</th>
                              <th scope="col">期末债务</th>
                              <th scope="col">期末权益</th>
                            </tr>
                          </thead>
                          <tbody>
                            {row.annual_cash_path.map((year) => (
                              <tr key={year.year}>
                                <th scope="row">{year.year}</th>
                                <td>{year.direct_operating_cash_cny}</td>
                                <td>{year.total_owner_distribution_cny}</td>
                                <td>{year.closing_cash_cny}</td>
                                <td>{year.closing_debt_cny}</td>
                                <td>{year.closing_book_equity_cny}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </details>
                  )}
                </li>
              );
            })}
          </ul>
          {valuation.comparison_quote && (
            <p>
              同口径收盘 {valuation.comparison_quote.close_cny} 元/股 ·{" "}
              {valuation.comparison_quote.trade_date}
            </p>
          )}
          {!valuation.comparison_quote && valuation.qualified_close && (
            <p>
              已核验收盘 {valuation.qualified_close.close_cny} 元/股 ·{" "}
              {valuation.qualified_close.trade_date} · 估值口径待核验
            </p>
          )}
          {valuation.alignment_status === "BLOCKED" && (
            <details open>
              <summary>当期价格核验待补证</summary>
              <ul>
                {valuation.alignment_reason_codes?.map((reason) => (
                  <li key={reason}>
                    {CASH_ALIGNMENT_REASONS[reason] ?? reason}
                  </li>
                ))}
              </ul>
            </details>
          )}
          <ParentCashH1SensitivityRead
            key={taskId + ":" + symbol}
            symbol={symbol}
            taskId={taskId}
          />
          <details>
            <summary>核验证据 SHA-256</summary>
            <p>
              输入描述符 <code>{valuation.input_descriptor_sha256}</code>
            </p>
            <p>
              回执 <code>{valuation.receipt_sha256}</code>
            </p>
          </details>
        </section>
      )}
    </div>
  );
}

function ParentCashTerminalFailure({
  taskId,
  investingOnly = false,
}: {
  taskId: string;
  investingOnly?: boolean;
}) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");

  type TerminalIssue = NonNullable<
    NonNullable<
      Awaited<
        ReturnType<typeof api.parentCashTaskTerminalFailure>
      >["terminal_cash_failure"]
    >["issues"]
  >[number];
  const [issues, setIssues] = useState<TerminalIssue[]>([]);
  const [investing, setInvesting] =
    useState<
      Awaited<
        ReturnType<typeof api.parentCashTaskTerminalFailure>
      >["observed_investing_cash"]
    >();

  async function read() {
    setBusy(true);
    try {
      const task = await api.parentCashTaskTerminalFailure(taskId);
      setInvesting(
        task.task_id === taskId ? task.observed_investing_cash : undefined,
      );
      const diagnostic = task.terminal_cash_failure;
      setIssues(
        task.task_id === taskId &&
          diagnostic?.action === "no_order" &&
          diagnostic.classification === "REJECTED_FORECAST_EVIDENCE_DIAGNOSTIC"
          ? (diagnostic.issues ?? [])
          : [],
      );
      if (investingOnly) {
        setMessage(
          task.task_id === taskId && task.observed_investing_cash
            ? ""
            : "该任务没有可读取的母公司投资现金原件。",
        );
        return;
      }
      const bridge = task.terminal_cash_failure;
      if (task.task_id !== taskId || bridge?.action !== "no_order") {
        setMessage("暂时无法核验这份终值拆解。");
        return;
      }
      const amounts = [
        bridge.net_cash_cny,
        bridge.net_cash_minus_profit_cny,
        bridge.net_cash_excluding_investment_receipts_minus_profit_cny,
      ].map(Number);
      if (!amounts.every(Number.isFinite)) {
        setMessage("终值拆解金额无法核验。");
        return;
      }
      const [net, gap, withoutReceipts] = amounts.map((value) =>
        (value / 100_000_000).toFixed(2),
      );
      if (
        bridge.rejection_code?.endsWith(
          "_NO_POSITIVE_SUPPORTED_TERMINAL_DISTRIBUTION",
        )
      ) {
        const operating = Number(
          bridge.net_cash_excluding_financing_and_investment_cny,
        );
        if (!Number.isFinite(operating)) {
          setMessage("无法核验剔除投资和融资收支后的终值现金。");
          return;
        }
        setMessage(
          `草案终值净现金 ${net} 亿元，剔除投资和融资收支后为 ${(operating / 100_000_000).toFixed(2)} 亿元。草案未形成有依据的正分配，估值未生成。该金额仍需核对持续投入、法定分配能力及储备约束。`,
        );
        return;
      }
      setMessage(
        `终值净现金 ${net} 亿元，净现金减利润 ${gap} 亿元。剔除投资收现后，差额为 ${withoutReceipts} 亿元。请核对持续性投资收现、资本投入和经营现金转换。`,
      );
    } catch {
      setInvesting(undefined);
      setIssues([]);
      setMessage("无法读取终值拆解，请检查本机研究授权后重试。");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Button loading={busy} onClick={() => void read()}>
        {investingOnly ? "查看母公司投资现金" : "查看终值现金拆解"}
      </Button>
      {busy && (
        <p role="status">正在核对封存的原件和任务输入，完成后显示现金拆解。</p>
      )}
      {message && <p role="status">{message}</p>}
      {!!issues.length && (
        <section aria-label="终值假设与原件核对">
          <h5>Base 终值假设与原件核对</h5>
          <ul>
            {issues.map((issue) => (
              <li key={issue.field}>
                {(
                  {
                    growth_capex: "增长投入",
                    maintenance_capex: "维护投入",
                    interest_outside_cfo: "经营现金外的利息",
                  } as Record<string, string>
                )[issue.field] ?? issue.field}
                ：草案填入 {issue.submitted_value} 元。{issue.source_period_end}{" "}
                截至当期累计数为 {issue.source_supported_value_cny} 元 （原件第{" "}
                {issue.source_binding.physical_page} 页）。
                {issue.source_support === "HISTORICAL_PARENT_GROSS_CAPEX_ONLY"
                  ? "该行仅披露母公司购建总额。须说明稳态总投入依据，单列增长或维护还须说明拆分依据。"
                  : "该行合列股息、利润和利息。纯利息须以独立付款证据或适用债务条款推算。"}
              </li>
            ))}
          </ul>
        </section>
      )}
      {investing?.classification === "SOURCE_NOT_REPLAYABLE" && (
        <p role="status">母公司投资现金原件暂无法重放。</p>
      )}
      {investing?.classification === "HISTORICAL_STANDALONE_NOT_FORECAST" && (
        <section aria-label="母公司投资现金">
          <p>截至 {investing.period_end} 的母公司累计投资现金（元）</p>
          <dl>
            <dt>收回投资</dt>
            <dd>{investing.recovered_cny}</dd>
            <dt>投资支付</dt>
            <dd>{investing.invested_cny}</dd>
            <dt>本金收付净额</dt>
            <dd>{investing.net_principal_cash_cny}</dd>
            <dt>投资收益收现</dt>
            <dd>{investing.cash_investment_income_cny}</dd>
          </dl>
          {investing.reconciled_ytd_cash && (
            <details>
              <summary>期初至期末现金对账</summary>
              <dl>
                <dt>期初现金及现金等价物</dt>
                <dd>
                  {
                    investing.reconciled_ytd_cash
                      .opening_cash_and_equivalents_cny
                  }
                </dd>
                <dt>经营现金净额</dt>
                <dd>{investing.reconciled_ytd_cash.cfo_cny}</dd>
                <dt>投资现金净额</dt>
                <dd>{investing.reconciled_ytd_cash.cfi_cny}</dd>
                <dt>筹资现金净额</dt>
                <dd>{investing.reconciled_ytd_cash.cff_cny}</dd>
                <dt>汇率影响</dt>
                <dd>{investing.reconciled_ytd_cash.fx_cny}</dd>
                <dt>期末现金及现金等价物</dt>
                <dd>
                  {
                    investing.reconciled_ytd_cash
                      .closing_cash_and_equivalents_cny
                  }
                </dd>
              </dl>
              <p>从期末余额推算下一期时，已发生的现金流不再计入。</p>
            </details>
          )}
          <p>以上为历史收付。未来可回收金额和现金分配能力仍须核验。</p>
          <details>
            <summary>原件页码与校验值</summary>
            <p>
              第 {investing.physical_pages.join("、")} 页 · SHA-256{" "}
              <code>{investing.source_binding.sha256}</code>
            </p>
          </details>
        </section>
      )}
    </>
  );
}

export function ParentCashTaskHistoryView({
  symbol,
  onContinue,
  busy,
}: {
  symbol: string;
  onContinue?: (
    taskId: string,
    correctionReceipt?: string,
    retryTerminal?: boolean,
  ) => Promise<void>;
  busy?: boolean;
}) {
  const [history, setHistory] = useState<ParentCashTaskHistory>();
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [error, setError] = useState<"authorization" | "history">();
  const [sealing, setSealing] = useState<string>();
  const [sealMessage, setSealMessage] = useState("");
  const [revision, setRevision] = useState(0);

  async function seal(taskId: string) {
    setSealing(taskId);
    setSealMessage("");
    try {
      const result = await api.sealParentCashTaskValuation(taskId);
      if (
        result.task_id !== taskId ||
        result.action !== "no_order" ||
        result.status !== "VALUATION_SEAL_REQUESTED"
      )
        throw new Error("Invalid seal receipt");
      setSealMessage("已请求重新封存同一任务。刷新任务历史查看结果。");
    } catch {
      setSealMessage("封存请求未受理，请检查本机授权及任务状态。");
    } finally {
      setSealing(undefined);
    }
  }
  useEffect(() => {
    let active = true;
    setHistory(undefined);
    setError(undefined);
    setLoadingHistory(true);
    void api.parentCashTaskHistory(symbol).then(
      (value) => {
        if (active) {
          setHistory(value);
          setLoadingHistory(false);
        }
      },
      (failure: unknown) => {
        if (!active) return;
        setLoadingHistory(false);
        setError(
          failure instanceof ApiError && failure.status === 401
            ? "authorization"
            : "history",
        );
      },
    );
    return () => {
      active = false;
    };
  }, [symbol, revision]);
  return (
    <section aria-label="母公司现金任务历史">
      <h4>母公司现金任务历史 · 非正式研究</h4>
      <p>
        展示已留存的 V2 与 V3 母公司现金任务；V3
        成功只表示条件现金候选完成编译。 费用为任务记录，E2
        实际使用仍需核验，不构成正式结论或下单依据。
      </p>
      {error === "authorization" && (
        <p role="alert">
          本机研究会话未解锁或已过期。请在此浏览器打开本机启动时生成的授权链接，再返回公司研究页刷新任务历史。
        </p>
      )}
      {error === "history" && <p role="alert">任务历史暂不可读取。</p>}
      {loadingHistory && <p role="status">正在核验母公司现金任务历史…</p>}
      {sealMessage && <p role="status">{sealMessage}</p>}
      <Button onClick={() => setRevision((value) => value + 1)}>
        刷新现金任务历史
      </Button>
      {history?.items.length === 0 && <p>暂无相关记录。</p>}
      {history?.items.map((item) => {
        const rebuildInterest =
          item.base_operating_wire === "MATCHED_QUARTER_V2" &&
          !item.base_interest_wire &&
          (item.error_code ===
            "BASE_POLICY_PARENT_DRAFT_REJECTED_OR_UNPUBLISHED" ||
            item.error_code ===
              "BASE_POLICY_PARENT_FINANCING_ABOVE_DISCLOSED_PROCEEDS:2026");
        const rebuildPayout =
          item.terminal_cash_review === "RESEARCH_PAYOUT_V3" &&
          item.error_code ===
            "BASE_TERMINAL_PARENT_V3_NO_POSITIVE_SUPPORTED_TERMINAL_DISTRIBUTION" &&
          item.completed_stages.includes("base.policy") &&
          (item.charges || []).every((charge) => charge.status === "SETTLED");
        const rebuildAnnualCash =
          item.terminal_cash_review === "RESEARCH_PAYOUT_V4" &&
          item.error_code ===
            "BASE_TERMINAL_PARENT_V3_NO_POSITIVE_SUPPORTED_TERMINAL_DISTRIBUTION" &&
          item.completed_stages.includes("base.policy") &&
          (item.charges || []).every((charge) => charge.status === "SETTLED");
        const rebuildGrossCapex =
          item.terminal_cash_review === "RESEARCH_PAYOUT_V4" &&
          item.error_code ===
            "BASE_TERMINAL_PARENT_DRAFT_TERM_SOURCE_INVALID" &&
          item.completed_stages.includes("base.policy") &&
          (item.charges || []).every((charge) => charge.status === "SETTLED");
        const resumeLabel = rebuildGrossCapex
          ? "核验总额投入计划并续跑"
          : rebuildAnnualCash
            ? "从 Base 年度现金政策重建"
            : rebuildPayout || item.terminal_cohort_continuation
              ? "用新增证据从 Base 终值续跑"
              : rebuildInterest
                ? "从 Base 付息政策续跑"
                : item.base_policy_wire === "ANNUAL_EARNINGS_BRIDGE_V2"
                  ? "从 Base 经营重建"
                  : "从 Base 现金政策续跑";
        return (
          <div key={item.task_id}>
            <strong>{item.task_id}</strong> · {item.task_contract || "历史任务"}{" "}
            · {item.status}
            {item.read_only_archive && " · 只读历史归档（不可续跑或重封存）"}
            {item.candidate_status === "COMPILED_CONDITIONAL_NOT_MAIN" &&
              " · 条件现金候选已编译，主估值未采用"}{" "}
            · 当前阶段：
            {item.stage || "未记录"}· 来源年份：
            {item.source_years.join("、") || "未记录"}· 错误：
            {item.error_code || "无"}· 完成阶段：
            {item.completed_stages.join("、") || "无"}· 预留 ¥
            {item.reserved_cost_cny} · 已结算 ¥{item.settled_cost_cny}· E2
            实际使用：未核实
            {onContinue &&
              !item.read_only_archive &&
              ((item.terminal_debt_reconciliation &&
                item.terminal_debt_reconciliation
                  .legacy_terminal_review_available !== false) ||
                item.bear_terminal_v3_retry) && (
                <>
                  {item.terminal_debt_reconciliation && (
                    <Button
                      disabled={busy}
                      onClick={() => onContinue(item.task_id)}
                    >
                      重验封存终值与融资口径（免费）
                    </Button>
                  )}
                  {item.bear_terminal_v3_retry && (
                    <Popconfirm
                      title="复用已通过的两个阶段，请求新的悲观终值？"
                      description="按当日预算计费。上界情景单独核算；母公司融资口径未核实时不能进入基准估值。"
                      onConfirm={() =>
                        onContinue(item.task_id, undefined, true)
                      }
                    >
                      <Button disabled={busy}>
                        续跑悲观终值（deepseek-flash）
                      </Button>
                    </Popconfirm>
                  )}
                </>
              )}
            {item.terminal_debt_reconciliation && (
              <details>
                <summary>终值融资待核 · 查看压力余额的年度推导</summary>
                <p>
                  期初使用母公司总负债作压力上界。按年度假设滚算的期末上界为
                  {item.terminal_debt_reconciliation.stress_closing_cny} 元。
                  实际融资余额、偿付及续借仍需母公司同口径证据。
                </p>
                {Boolean(
                  item.terminal_debt_reconciliation.unbound_policy_terms
                    ?.length,
                ) && (
                  <p>
                    缺少可核验输入的政策项：
                    {item.terminal_debt_reconciliation.unbound_policy_terms?.join(
                      "、",
                    )}
                  </p>
                )}
                {item.terminal_debt_reconciliation.operating_cash_bridge && (
                  <p>
                    {
                      item.terminal_debt_reconciliation.operating_cash_bridge
                        .forecast_year
                    }{" "}
                    年经营现金按已通过的路径复算为
                    {
                      item.terminal_debt_reconciliation.operating_cash_bridge
                        .continuity_cash_cny
                    }{" "}
                    元。 被拒草案的经营现金与该路径相差
                    {
                      item.terminal_debt_reconciliation.operating_cash_bridge
                        .gap_cny
                    }{" "}
                    元，终值持续性待核。
                  </p>
                )}
                {item.terminal_debt_reconciliation.terminal_arithmetic && (
                  <p>
                    依据被拒草案的付息金额复算，压力情景隐含年息
                    {Number(
                      item.terminal_debt_reconciliation.terminal_arithmetic
                        .implied_annual_interest_percent,
                    ).toFixed(4)}
                    %。
                  </p>
                )}
                <ul>
                  {item.terminal_debt_reconciliation.annual_path.map((row) => (
                    <li key={row.year}>
                      {row.year} 年（元）：期初 {row.opening_debt_cny} ＋ 新借{" "}
                      {row.new_borrowing_cny}－ 假设偿还{" "}
                      {row.debt_repayment_cny} ＝ 期末 {row.closing_debt_cny}
                    </li>
                  ))}
                </ul>
              </details>
            )}
            {item.error_code ===
              "PARENT_V3_BASE_OPENING_FINANCING_BALANCE_UNVERIFIED" && (
              <p>
                悲观终值已封存。基准情景缺母公司期初融资余额，本次在 Base
                调用前停止计费。 三情景尚未编齐，F2 无本次估值可与收盘价比较。
              </p>
            )}
            {history.symbol === symbol && item.has_funding_revisions && (
              <ParentCashFundingRevisionRead
                key={symbol + item.task_id}
                taskId={item.task_id}
                symbol={symbol}
              />
            )}
            {item.debt_timing_sensitivity?.status ===
              "VERIFIED_CONDITIONAL_SENSITIVITY" && (
              <section aria-label="债务期限条件试算">
                <h5>债务期限条件试算 · 未批准</h5>
                <p>
                  以 2026 年情景年末为基准。已证本金按披露日期偿还，
                  其余本金按假设分期。仅供压力复核，当前价格不可比较。
                </p>
                <ul>
                  {Object.entries(item.debt_timing_sensitivity.cases ?? {}).map(
                    ([name, result]) => (
                      <li key={name}>
                        {name === "FADE_TO_HISTORICAL_FY25"
                          ? "资本开支回落"
                          : name === "PERSIST_AT_CONDITIONAL_FY26"
                            ? "资本开支持续偏高"
                            : name}
                        {" · "}
                        {result.status === "CALCULATED"
                          ? `条件值 ${result.per_share_value} 元/股`
                          : `未形成条件值（${result.reason}）`}
                        {!!result.annual_cash?.length && (
                          <details>
                            <summary>逐年现金、偿债与分配（元）</summary>
                            <ul>
                              {result.annual_cash.map((row) => (
                                <li key={row.year}>
                                  {row.year} 年 · 偿还本金{" "}
                                  {row.debt_repayment_cny} · 现金分配上限{" "}
                                  {row.cash_distribution_limit_cny} · 情景分配{" "}
                                  {row.total_owner_distribution_cny} · 期末现金{" "}
                                  {row.closing_cash_cny} · 期末债务{" "}
                                  {row.closing_debt_cny}
                                </li>
                              ))}
                            </ul>
                          </details>
                        )}
                      </li>
                    ),
                  )}
                </ul>
                {item.debt_timing_sensitivity.payout_stress?.status ===
                  "VERIFIED" && (
                  <section aria-label="中期分红对现金底线的影响">
                    <h6>中期分红对现金底线的影响</h6>
                    <p>
                      假设在 {item.debt_timing_sensitivity.payout_stress.year}{" "}
                      年按预案参考股数支付
                      {
                        item.debt_timing_sensitivity.payout_stress.amount_cny
                      }{" "}
                      元。实际付款日与最终金额待核。
                    </p>
                    <ul>
                      {Object.entries(
                        item.debt_timing_sensitivity.payout_stress
                          .rejected_years,
                      ).map(([name, year]) => (
                        <li key={name}>
                          {name === "FADE_TO_HISTORICAL_FY25"
                            ? "资本开支回落"
                            : name === "PERSIST_AT_CONDITIONAL_FY26"
                              ? "资本开支持续偏高"
                              : name}
                          ：{year} 年首次低于现金底线。
                        </li>
                      ))}
                    </ul>
                    <details>
                      <summary>查看压力重算版本</summary>
                      {
                        item.debt_timing_sensitivity.payout_stress
                          .receipt_sha256
                      }
                    </details>
                  </section>
                )}
                {item.debt_timing_sensitivity.payout_stress?.status ===
                  "UNAVAILABLE" && (
                  <p>中期付款压力回执未通过核验，原偿债情景仍可查看。</p>
                )}
                <p>
                  回执 SHA-256：{item.debt_timing_sensitivity.receipt_sha256}
                </p>
                <p>
                  正式 V3 仍须封存；跨日股本、分配和重大事件按 F2 结果复核。
                </p>
              </section>
            )}
            {item.debt_timing_sensitivity?.status ===
              "SENSITIVITY_UNAVAILABLE" && (
              <p role="alert">债务期限试算回执暂无法核验。</p>
            )}
            {onContinue &&
              !item.read_only_archive &&
              item.financing_policy_terminal_continuation_available &&
              item.financing_policy_correction_receipt_sha256 && (
                <Popconfirm
                  title="从已核验年度政策继续研究？"
                  description="仅作条件研究。年度投资收现和资本支出沿用期中金额，长期可重复性待核，结果不能采用为当前公允价值。将从悲观终值开始调用模型，计入当日总预算。"
                  onConfirm={() =>
                    onContinue(
                      item.task_id,
                      item.financing_policy_correction_receipt_sha256,
                    )
                  }
                >
                  <Button disabled={busy}>从政策回执继续终值研究</Button>
                </Popconfirm>
              )}
            {item.financing_policy_correction_source_sha256 && (
              <PolicyCorrectionReceipt
                taskId={item.task_id}
                source={item.financing_policy_correction_source_sha256}
              />
            )}
            {onContinue &&
              !item.read_only_archive &&
              item.financing_policy_correction_available && (
                <Popconfirm
                  title="核对封存原文并纠正年度政策结构？"
                  description="仅允许一次模型调用。所有逐年数值、依据和说明必须与原件相同，终值意见单独保留。费用计入当日预算。"
                  onConfirm={() => onContinue(item.task_id)}
                >
                  <Button disabled={busy}>纠正年度政策结构</Button>
                </Popconfirm>
              )}
            {onContinue &&
              !item.read_only_archive &&
              item.error_code === "BEAR_TERMINAL_PARENT_V3_INVALID_JSON" &&
              item.completed_stages.includes("bear.operating") &&
              item.completed_stages.includes("bear.policy") && (
                <Popconfirm
                  title="复用经营和现金政策，从悲观终值续跑？"
                  description="已完成的两阶段沿用原响应。后续模型调用计入当日预算。"
                  onConfirm={() => onContinue(item.task_id)}
                >
                  <Button disabled={busy}>从悲观终值续跑</Button>
                </Popconfirm>
              )}
            {onContinue &&
              !item.read_only_archive &&
              item.bear_quarter_continuation && (
                <Popconfirm
                  title="用可比季度原件重建悲观经营预测？"
                  description="创建关联任务，重新核验经营与终值。可能产生模型费用，计入每日总预算。"
                  onConfirm={() => onContinue(item.task_id)}
                >
                  <Button disabled={busy}>按可比季度重建悲观情景</Button>
                </Popconfirm>
              )}
            {onContinue &&
              !item.read_only_archive &&
              item.status === "FAILED" &&
              ((item.completed_stages.length === 9 &&
                (item.error_code ===
                  "PARENT_V3_ECONOMIC_DIRECT_INPUT_DATED_SHARE_FACT_REQUIRED" ||
                  item.error_code ===
                    "PARENT_V3_ECONOMIC_DIRECT_OWNER_NO_POSITIVE_SUPPORTED_TERMINAL_DISTRIBUTION")) ||
                item.terminal_cohort_continuation ||
                rebuildAnnualCash ||
                rebuildGrossCapex ||
                rebuildPayout ||
                rebuildInterest ||
                (item.base_operating_wire !== "MATCHED_QUARTER_V2" &&
                  (item.error_code ===
                    "BASE_POLICY_PARENT_PROVIDER_OR_SETTLEMENT_AMBIGUOUS" ||
                    (item.error_code ===
                      "BASE_POLICY_PARENT_V3_FORECAST_DEBT_NEGATIVE" &&
                      item.base_policy_wire === "ANNUAL_EARNINGS_BRIDGE_V1") ||
                    (item.error_code ===
                      "BASE_TERMINAL_PARENT_V3_UNSUPPORTED_STATIONARY_CASH_CONVERSION" &&
                      item.completed_stages.includes("base.policy") &&
                      item.reused_stages?.includes("base.operating") &&
                      !item.reused_stages.includes("base.policy"))))) &&
              item.completed_stages.includes("base.operating") && (
                <Popconfirm
                  title={`${resumeLabel}？`}
                  description="将复用已核验阶段并保留原调用的未结算预留。本次可能产生新费用，仍计入每日总预算。"
                  onConfirm={() => onContinue(item.task_id)}
                >
                  <Button disabled={busy}>{resumeLabel}</Button>
                </Popconfirm>
              )}
            {item.task_contract === "parent-cash-task-v3" &&
              item.status === "FAILED" &&
              (item.error_code?.endsWith(
                "_TERMINAL_PARENT_V3_UNSUPPORTED_STATIONARY_CASH_CONVERSION",
              ) ||
                item.error_code?.endsWith(
                  "_TERMINAL_PARENT_V3_NO_POSITIVE_SUPPORTED_TERMINAL_DISTRIBUTION",
                )) && <ParentCashTerminalFailure taskId={item.task_id} />}
            {item.error_code ===
              "BASE_TERMINAL_PARENT_DRAFT_TERM_SOURCE_INVALID" && (
              <ParentCashTerminalFailure taskId={item.task_id} investingOnly />
            )}
            {item.status === "SUCCEEDED" &&
              item.valuation_receipt_status === "BLOCKED" && (
                <p>
                  估值封存受阻：
                  {publicationBlockageLabel(
                    item.valuation_blockage?.reason_code || "未记录原因",
                  )}
                </p>
              )}
            {item.status === "SUCCEEDED" &&
              item.valuation_receipt_status === "NOT_SEALED" && (
                <p>研究已执行完成，估值回执尚未封存。</p>
              )}
            {item.task_contract === "parent-cash-task-v3" &&
              !item.read_only_archive &&
              item.status === "SUCCEEDED" &&
              (item.valuation_receipt_status === "BLOCKED" ||
                item.valuation_receipt_status === "NOT_SEALED") && (
                <Button
                  loading={sealing === item.task_id}
                  disabled={Boolean(sealing)}
                  onClick={() => void seal(item.task_id)}
                >
                  重试封存估值
                </Button>
              )}
            {history.symbol === symbol &&
              item.task_contract === "parent-cash-task-v3" &&
              (item.status === "SUCCEEDED" ||
                (item.status === "FAILED" &&
                  item.error_code ===
                    "BASE_TERMINAL_PARENT_DRAFT_TERM_SOURCE_INVALID")) && (
                <ParentCashTaskValuationRead
                  key={symbol}
                  symbol={symbol}
                  taskId={item.task_id}
                />
              )}
            <ul>
              {item.charges.map((charge, index) => (
                <li key={index}>
                  {charge.stage} {charge.status} · 预留 ¥{charge.reserved_cny}
                  {charge.settled_cny != null &&
                    ` · 已结算 ¥${charge.settled_cny}`}
                </li>
              ))}
            </ul>
          </div>
        );
      })}
    </section>
  );
}

const LABELS: Record<string, string> = {
  PROJECTED_YOY_SAME_PERIOD: "与历史基线相邻年份的同期间投影同比",
  CUMULATIVE_RELATIVE_TO_BASELINE_NOT_YOY:
    "相对历史基线的累计变化，不是逐年同比",
  REOPEN_RESEARCH_ONLY_NOT_AUTOMATIC_REVISION:
    "仅重开研究，不自动修订假设或批准",
  COMPARABLE: "同期间可比较",
  NONPOSITIVE_BASE_NOT_ASSESSABLE: "历史基数非正，变化率不可评估",
  H1: "半年口径",
  FY: "全年口径",
  consolidated: "合并口径",
  business_drivers: "经营驱动",
  scenarios: "条件情景",
  bear: "压力条件情景",
  base: "中间条件情景（未采用主区间）",
  bull: "修复条件情景",
  counterevidence: "反证",
  invalidation: "失效条件",
  seen_events: "已见事件",
  uncovered: "未覆盖事项",
  dimension: "经济维度",
  growth: "增长",
  profit: "盈利",
  investment: "再投资",
  funding_access: "资金可达性",
  terminal: "终端持续性",
  period_start: "期间起点",
  period_end: "期间终点",
  classification: "性质",
  lower: "下界",
  upper: "上界",
  unit: "单位",
  evidence_ids: "证据编号",
  FORECAST: "条件经营假设",
  UNKNOWN: "未知，未证明",
  ratio: "比率",
  not_quantified: "未量化",
  CNY: "人民币元",
  FUNDAMENTAL: "经营基本面",
  COUNTER_EVIDENCE: "反证与失效",
  EVENT: "事件研究",
  PARTIAL: "部分研究可读，任务未全部完成",
  QUEUED: "已排队",
  RUNNING: "研究中",
  SUCCEEDED: "任务完成",
  FAILED: "任务失败",
  CANCELLED: "已取消",
  WAITING_EVIDENCE: "等待证据",
  thesis: "研究判断",
  summary: "摘要",
  rationale: "理由",
  text: "说明",
  counter_evidence: "反证",
  thesis_breakers: "失效条件",
  next_events: "后续事件",
  findings: "研究发现",
  evidence_refs: "证据引用",
  unknowns: "未知与待补证",
};
export function Readable({ value }: { value: unknown }) {
  if (value == null) return <p>未提供，不补零</p>;
  if (Array.isArray(value))
    return (
      <ul>
        {value.map((item, i) => (
          <li key={i}>
            <Readable value={item} />
          </li>
        ))}
      </ul>
    );
  if (typeof value === "object")
    return (
      <dl>
        {Object.entries(value).map(([key, item]) => (
          <div key={key}>
            <dt>{LABELS[key] || key}</dt>
            <dd>
              <Readable value={item} />
            </dd>
          </div>
        ))}
      </dl>
    );
  return <span>{LABELS[String(value)] || String(value)}</span>;
}
const DRIVER_LABELS: Record<OperatingDriverKey, string> = {
  volume_change: "活动量指数变化",
  realization_mix_change: "实现价与产品组合变化",
  unit_cost_change: "整体营业成本水平变化（假设）",
  fixed_cogs_share: "基期营业成本的非活动量敏感份额（假设）",
  opex_change: "期间费用变化",
  surcharge_ratio: "税金及附加占收入比率",
  other_pretax_cny: "其他税前残差（元）",
};
const FIELD_LABELS: Record<string, string> = {
  revenue: "营业收入",
  cost: "营业成本",
  surcharges: "税金及附加",
  selling: "销售费用",
  admin: "管理费用",
  research: "研发费用",
  pre_tax_profit: "税前利润",
  revenue_growth: "收入增长率",
  growth: "收入增长率",
  margin: "税前利润率",
  pretax_margin: "税前利润率",
};
function driverNumber(value: unknown, digits = 4) {
  const number =
    typeof value === "number"
      ? value
      : typeof value === "string" &&
          /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value.trim())
        ? Number(value)
        : NaN;
  return Number.isFinite(number)
    ? number.toLocaleString("en-US", {
        maximumFractionDigits: digits,
        minimumFractionDigits: digits,
      })
    : "未提供，不补零";
}
function driverRange(value?: OperatingDriverRange, digits = 4) {
  return value
    ? driverNumber(value.lower, digits) +
        " ～ " +
        driverNumber(value.upper, digits)
    : "未提供，不补区间";
}
const DRIVER_SCENARIOS: OperatingDriverScenario[] = ["bear", "base", "bull"];
const EXTREMA = [
  ["growth_lower", "收入增长下界角点"],
  ["growth_upper", "收入增长上界角点"],
  ["margin_lower", "税前利润率下界角点"],
  ["margin_upper", "税前利润率上界角点"],
] as const;
export function OperatingDriverBridgeView({
  bridge,
}: {
  bridge: OperatingDriverBridge;
}) {
  if (
    !bridge.version ||
    !bridge.basis?.baselines ||
    !Array.isArray(bridge.basis.comparisons) ||
    !Array.isArray(bridge.thresholds) ||
    DRIVER_SCENARIOS.some((name) => {
      const input = bridge.inputs?.[name],
        path = bridge.paths?.[name];
      return (
        !input?.drivers ||
        !bridge.basis.baselines[input.baseline_period] ||
        !path?.growth_range ||
        !path.margin_range ||
        !path.extrema ||
        !Array.isArray(path.limitations)
      );
    })
  )
    return (
      <Alert
        type="warning"
        message="经营驱动桥字段不完整，停止展示计算摘要，不推定已有完整driver链"
      />
    );
  return (
    <section aria-label="经营驱动与成本传导桥">
      <h3>经营驱动与成本传导桥（条件研究）</h3>
      <p>
        本区只展示后端同口径计算，不在页面重算。活动量指数不是酒吨数；实现价包含产品组合mix，不是纯涨价；固定份额仅为敏感性假设，不是已证实的会计固定成本拆分；成本水平变化作用于固定与活动量敏感份额组成的全部营业成本。
      </p>
      <p>
        128角点压力包络不是概率分布；其他税前残差不等于经常性盈利。结果不是正式净利、股东现金或估值，也不代表经济批准。
      </p>
      <p>
        金额单位为人民币元，比率为小数而非百分数；摘要仅作展示四舍五入，完整原值见折叠明细。
      </p>
      <h4>同期间历史比较</h4>
      <div style={{ overflowX: "auto" }}>
        <table>
          <caption>
            仅按后端明确列出的期间与比较状态展示；不将全年与半年拼成同比
          </caption>
          <thead>
            <tr>
              <th>指标</th>
              <th>本期</th>
              <th>对比期</th>
              <th>期间口径</th>
              <th>本期值</th>
              <th>对比值</th>
              <th>变化比率</th>
              <th>比较状态</th>
            </tr>
          </thead>
          <tbody>
            {bridge.basis.comparisons.map((row, i) => (
              <tr key={i}>
                <td>{FIELD_LABELS[row.field] || row.field}</td>
                <td>{row.current_period}</td>
                <td>{row.prior_period}</td>
                <td>{row.period_basis}</td>
                <td>{driverNumber(row.current_value, 2)}</td>
                <td>{driverNumber(row.prior_value, 2)}</td>
                <td>{driverNumber(row.change_ratio)}</td>
                <td>{LABELS[row.status] || row.status}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {bridge.basis.comparisons.length === 0 && (
        <p>尚无可显示的同期间比较，不自行生成同比。</p>
      )}
      <details>
        <summary>历史基线、证据编号与缺口</summary>
        <Readable value={bridge.basis} />
      </details>
      {DRIVER_SCENARIOS.map((name) => {
        const input = bridge.inputs[name],
          path = bridge.paths[name];
        const baseline = bridge.basis.baselines[input.baseline_period];
        return (
          <section key={name} aria-label={LABELS[name] + "经营驱动"}>
            <h4>{LABELS[name]}：输入假设与计算摘要</h4>
            <p>
              历史基线：{input.baseline_period}（{baseline.period_basis}，
              {baseline.scope}，{baseline.currency}）； 条件期间：
              {input.period_start} ～ {input.period_end}； 结果期间：
              {path.period_start} ～ {path.period_end}（{path.period_basis}，
              {path.scope}）。
            </p>
            <div>
              结果比较口径：
              <Readable value={path.comparison_basis} />
            </div>
            <p>
              后端收入增长区间：{driverRange(path.growth_range)}；
              税前利润率区间：{driverRange(path.margin_range)}（比率）。
            </p>
            <div style={{ overflowX: "auto" }}>
              <table>
                <caption>
                  输入bounds与理由：条件假设，不是已验证经营事实
                </caption>
                <thead>
                  <tr>
                    <th>驱动</th>
                    <th>下界 ～ 上界</th>
                    <th>理由</th>
                    <th>证据编号</th>
                  </tr>
                </thead>
                <tbody>
                  {(Object.keys(DRIVER_LABELS) as OperatingDriverKey[]).map(
                    (key) => {
                      const value = input.drivers[key];
                      return (
                        <tr key={key}>
                          <th>{DRIVER_LABELS[key]}</th>
                          <td>
                            {driverRange(
                              value,
                              key === "other_pretax_cny" ? 2 : 4,
                            )}
                          </td>
                          <td>{value?.rationale || "尚未提供理由"}</td>
                          <td>
                            {value?.evidence_ids?.join("、") ||
                              "尚无证据编号，不推定有据"}
                          </td>
                        </tr>
                      );
                    },
                  )}
                </tbody>
              </table>
            </div>
            <p>
              成本传导：以下为后端包络角点的收入、营业成本、期间费用、税金及附加、其他税前残差与税前利润；各指标极值可能来自不同角点，不拼成一个实际情景。
            </p>
            <div style={{ overflowX: "auto" }}>
              <table>
                <caption>
                  计算结果（元；各自极值角点，不代表概率或净利预测）
                </caption>
                <thead>
                  <tr>
                    <th>极值角点</th>
                    <th>收入</th>
                    <th>营业成本</th>
                    <th>期间费用</th>
                    <th>税金及附加</th>
                    <th>其他税前残差</th>
                    <th>税前利润</th>
                  </tr>
                </thead>
                <tbody>
                  {EXTREMA.map(([key, title]) => {
                    const row = path.extrema[key];
                    return (
                      <tr key={key}>
                        <th>{title}</th>
                        {(
                          [
                            "revenue_cny",
                            "cogs_cny",
                            "opex_cny",
                            "surcharges_cny",
                            "other_pretax_cny",
                            "pretax_profit_cny",
                          ] as const
                        ).map((field) => (
                          <td key={field}>{driverNumber(row?.[field], 2)}</td>
                        ))}
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <ul>
              {path.limitations.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
            <details>
              <summary>
                {LABELS[name]}：角点驱动、资本假设与完整路径原值
              </summary>
              <Readable value={{ inputs: input, path }} />
            </details>
          </section>
        );
      })}
      <h4>同一bounds生成的重审阈值（不是自动批准或触发交易）</h4>
      <p>
        仅在同一期间、范围和比较基准下严格越界才满足重审条件；等于阈值不触发，跨历史基线不等于越界。阈值摘要四舍五入，仅原始精确值可用于判断。本页不读取当前经营值或报价，也不判断已触发。
      </p>
      {bridge.thresholds.map((row, i) => (
        <section key={i}>
          <p>
            {LABELS[row.scenario]} · {FIELD_LABELS[row.metric] || row.metric}：
            {row.direction === "below" ||
            row.direction === "lt" ||
            row.direction === "LOWER" ||
            row.direction === "BELOW"
              ? "严格低于"
              : row.direction === "above" ||
                  row.direction === "gt" ||
                  row.direction === "UPPER" ||
                  row.direction === "ABOVE"
                ? "严格高于"
                : row.direction}{" "}
            {driverNumber(row.threshold)}（比率）；期间 {row.period_start} ～{" "}
            {row.period_end}； 历史基线 {row.baseline_period} ·{" "}
            {row.period_basis} · {row.scope}。
          </p>
          <div>
            阈值比较口径：
            <Readable value={row.comparison_basis} />
          </div>
          <p>{LABELS[row.meaning] || row.meaning}</p>
        </section>
      ))}
      {bridge.thresholds.length === 0 && (
        <p>尚无后端重审阈值，不由页面补造。</p>
      )}
      <details>
        <summary>经营驱动桥完整原稿与版本</summary>
        <Readable value={bridge} />
      </details>
    </section>
  );
}
const CAPITAL_KIND_LABELS: Record<string, string> = {
  interim: "半年度报告",
  annual: "年度报告",
  q1: "第一季度报告",
  q3: "第三季度报告",
  dividend_implementation: "分红派息实施公告",
  share_unlock_notice: "解除限售股份上市流通公告",
};
const CAPITAL_STATE_LABELS: Record<string, string> = {
  SCHEME_ADJUSTMENT_RECALL_NOT_ADDITIONAL_CANCELLATION:
    "方案回溯说明，不是新增注销",
  HISTORICAL_RECALL_NOT_NEW_SHARE_REDUCTION:
    "历史注销回溯，不是本次新增股数减少",
  SCHEDULED_CLASS_TRANSFER_SUBJECT_TO_CSDC_STRUCTURE:
    "拟解除限售的股份类别转移，须以中国结算股本结构表为准",
};
function observationText(value: unknown) {
  return typeof value === "string" && value.trim() && value !== "UNKNOWN"
    ? value
    : "未知，不能推定";
}
function observationMoney(value: unknown) {
  const n =
    typeof value === "string" &&
    /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:[eE][+-]?\d+)?$/.test(value.trim())
      ? Number(value)
      : NaN;
  return Number.isFinite(n) ? driverNumber(n / 100000000, 4) : "未知，不补零";
}
function observationHash(value: unknown) {
  return typeof value === "string" && /^[a-f0-9]{64}$/.test(value);
}
function observationLink(value: string) {
  return /^https:\/\/static\.cninfo\.com\.cn\/finalpage\/\d{4}-\d{2}-\d{2}\/\d+\.PDF$/.test(
    value,
  )
    ? value
    : undefined;
}
export function CurrentCapitalObservationView({
  value,
  symbol,
}: {
  value: CurrentCapitalObservation;
  symbol: string;
}) {
  if (
    value.action !== "no_order" ||
    value.formal_eligibility !== false ||
    (value.symbol !== undefined && value.symbol !== symbol) ||
    (value.current_capital_continuity !== undefined &&
      value.current_capital_continuity !== "NOT_PROVEN")
  )
    return (
      <Alert
        type="warning"
        message="公开资本观察身份或边界不符，本区停止展示；其他研究保留"
      />
    );
  const quarter = value.quarter_financial_observation;
  const h1Shares = value.h1_share_observation;
  const q3Bridge = value.q3_h1_capital_bridge;
  const rows = Array.isArray(value.source_bound_observations)
    ? value.source_bound_observations
    : [];
  const results = Array.isArray(value.source_results)
    ? value.source_results
    : [];
  return (
    <section aria-label="来源绑定的公开资本观察">
      <h3>公开资本与分配观察（登记原件范围）</h3>
      <p>
        报告期股数与股利方案是原件观察，不证明当前股本连续性；股利计划、财政年度归属、宣告和实际付款必须分开。当前资本连续性：尚未证明。
      </p>
      {h1Shares?.status === "VERIFIED" &&
        h1Shares.action === "no_order" &&
        h1Shares.formal_eligibility === false &&
        h1Shares.current_continuity === "UNPROVEN" &&
        h1Shares.report_period_end === "2026-06-30" &&
        typeof h1Shares.ordinary_shares === "number" &&
        observationHash(h1Shares.source?.original_sha256) && (
          <section aria-label="半年报历史股本观察">
            <h4>半年报历史普通股股数</h4>
            <p>
              截至 {h1Shares.report_period_end}：
              {h1Shares.ordinary_shares.toLocaleString("zh-CN")} 股。
              来源为半年报与回购注销公告交叉复核；尚未证明此后股本连续性，不能据此形成当前每股估值或操作价格。
            </p>
            <p>
              原件 SHA-256：<code>{h1Shares.source?.original_sha256}</code>
            </p>
          </section>
        )}
      {h1Shares?.status === "UNASSESSABLE" && (
        <p>
          半年报股本观察暂不可核验：{h1Shares.error_code ?? "来源或版本不一致"}
          。
        </p>
      )}
      {q3Bridge?.status === "MONETARY_CAPITAL_VERIFIED_SHARES_UNKNOWN" &&
        q3Bridge.symbol === symbol &&
        q3Bridge.action === "no_order" &&
        q3Bridge.formal_eligibility === false &&
        q3Bridge.q3_ordinary_shares === "UNKNOWN" &&
        q3Bridge.current_continuity === "UNPROVEN" &&
        observationHash(q3Bridge.q3_source?.original_sha256) && (
          <section aria-label="三季报股本金额与股数边界">
            <h4>三季报股本金额：尚不能换算当前股数</h4>
            <p>
              三季报合并资产负债表核验到股本金额
              {observationMoney(q3Bridge.q3_monetary_capital_cny)} 亿元；
              半年报普通股数为{" "}
              {typeof q3Bridge.h1_ordinary_shares === "number"
                ? q3Bridge.h1_ordinary_shares.toLocaleString("zh-CN")
                : "未知"}{" "}
              股。
              缺少三季报每股面值及股数结构的来源绑定证明，当前股本连续性未证明，不能据此生成当前每股价值或买入价。
            </p>
            <p>
              三季报原件 SHA-256：
              <code>{q3Bridge.q3_source?.original_sha256}</code>
            </p>
          </section>
        )}
      {q3Bridge?.status === "UNASSESSABLE" && (
        <p>三季报股本金额暂不可核验：{q3Bridge.error_code ?? "来源未绑定"}。</p>
      )}
      {quarter?.status === "VERIFIED_OBSERVATION_ONLY" &&
        quarter.action === "no_order" &&
        quarter.formal_eligibility === false &&
        quarter.valuation_admitted === false &&
        quarter.supported_scope === "FIXED_SOURCE_600519_Q3_2026" &&
        quarter.ytd_9m_observation?.symbol === symbol &&
        quarter.ytd_9m_observation.report_period === "2026-09-30" &&
        quarter.ytd_9m_observation.period_basis === "YTD_9M" &&
        quarter.ytd_9m_observation.currency === "CNY" &&
        observationHash(quarter.ytd_9m_observation.source_sha256) && (
          <section aria-label="三季报未审计财务观察">
            <h4>2026年三季报：年初累计九个月观察</h4>
            <p>
              营业收入：
              {observationMoney(
                quarter.ytd_9m_observation.facts.revenue_ytd_cny,
              )}
              亿元；归母净利润：
              {observationMoney(
                quarter.ytd_9m_observation.facts.attributable_profit_ytd_cny,
              )}
              亿元。来源为固定原件的OCR复核；财报未经审计。
            </p>
            <p>
              原件SHA-256：
              <code>{quarter.ytd_9m_observation.source_sha256}</code>。
              该观察未进入当前估值，仍须独立复核模型、股本连续性及重大事件。
            </p>
          </section>
        )}
      {quarter?.status === "UNASSESSABLE" && (
        <Alert
          type="info"
          message="三季报财务观察暂不可核验"
          description={quarter.reason}
        />
      )}
      {value.status === "NOT_STARTED" && (
        <p>尚无已登记资本原件观察，不推定没有分配或股本变化。</p>
      )}
      {value.status === "UNASSESSABLE" && (
        <Alert
          type="info"
          message="资本原件暂不可核验，不能据此显示观察值；其他D2/现金结果保留"
          description={value.reason || value.error_code}
        />
      )}
      {value.status === "PARTIAL" && (
        <Alert
          type="warning"
          message="资本观察仅部分原件通过，未通过来源不参与展示"
        />
      )}
      {value.status !== "UNASSESSABLE" &&
        value.status !== "NOT_STARTED" &&
        rows.map((row, i) => {
          const source = row.source,
            native = row.observation;
          if (
            row.status !== "VERIFIED" ||
            !source ||
            !observationHash(source.sha256) ||
            typeof source.source_url !== "string" ||
            !native ||
            native.status !== "VERIFIED" ||
            native.symbol !== symbol ||
            native.report_period !== source.report_period
          )
            return (
              <Alert
                key={i}
                type="warning"
                message="该条原件身份或Hash绑定不符，观察值不展示"
              />
            );
          const url = observationLink(source.source_url);
          return (
            <section key={i}>
              <h4>
                {source.report_period} · {native.issuer_name || symbol} ·{" "}
                {CAPITAL_KIND_LABELS[native.kind || native.report_kind || ""] ||
                  native.kind ||
                  native.report_kind ||
                  source.kind}
              </h4>
              <p>
                原件报告期：{source.report_period}；原件链接日期：
                {source.source_url.match(
                  /finalpage\/(\d{4}-\d{2}-\d{2})\//,
                )?.[1] || "未知"}
                ； 登记可用时间：{source.available_at}；董事会批准报出日：
                {observationText(native.report_approved_date)}。
                这些日期不是股本变化生效日或付款日。
              </p>
              {url && (
                <p>
                  <a href={url} target="_blank" rel="noreferrer">
                    查看官方原件
                  </a>
                </p>
              )}
              <table>
                <caption>
                  报告期末股数（股；不使用人民币股本金额换算股数）
                </caption>
                <thead>
                  <tr>
                    <th>变动前股数</th>
                    <th>期末普通股数</th>
                    <th>注销股数</th>
                    <th>注销日期与状态</th>
                  </tr>
                </thead>
                <tbody>
                  <tr>
                    <td>{driverNumber(native.shares_before, 0)}</td>
                    <td>{driverNumber(native.ordinary_shares, 0)}</td>
                    <td>{driverNumber(native.cancelled_shares, 0)}</td>
                    <td>
                      {observationText(native.cancellation_date)} ·{" "}
                      {native.cancellation_state ===
                      "REPORTED_RESTRICTED_SHARE_CANCELLATION_COMPLETED_BY_PERIOD_END"
                        ? "原件称报告期末前已完成限制性股票注销"
                        : CAPITAL_STATE_LABELS[
                            native.cancellation_state || ""
                          ] || observationText(native.cancellation_state)}
                    </td>
                  </tr>
                </tbody>
              </table>
              {native.observation_date && (
                <p>公告署期：{native.observation_date}；不等于实际付款日。</p>
              )}
              {(native.record_date ||
                native.ex_date ||
                native.agency_payment_date) && (
                <section>
                  <h5>分红实施安排（不是到账证明）</h5>
                  <p>
                    股权登记日：{observationText(native.record_date)}
                    ；除权除息日：{observationText(native.ex_date)}；
                    公告计划委托代派日：
                    {observationText(native.agency_payment_date)}。
                  </p>
                  <p>
                    派息基数：{driverNumber(native.distribution_base_shares, 0)}
                    股； 排除的回购股份：
                    {driverNumber(native.excluded_repurchase_shares, 0)}股；
                    每10股派息：
                    {driverNumber(native.dividend_per_10_shares_cny, 2)}元。
                    委托代派与公司自行派发安排不等于账户到账；该付款安排归属原财政年度，不能算入另一年度政策目标。
                  </p>
                </section>
              )}
              {native.share_effective_date && (
                <p>
                  限售股拟上市流通日：{native.share_effective_date}；
                  {CAPITAL_STATE_LABELS[native.share_observation_state || ""] ||
                    observationText(native.share_observation_state)}
                  。 历史注销回溯：
                  {driverNumber(native.historical_cancelled_shares, 0)}股（
                  {observationText(native.historical_cancellation_date)}
                  ），不是新增注销；不证明当前股本连续性。
                </p>
              )}
              {native.share_table_qualification && (
                <p>{native.share_table_qualification}</p>
              )}
              {native.equity_distribution_implementation && (
                <section>
                  <h5>原件实施观察（非付款完成结论）</h5>
                  <Readable value={native.equity_distribution_implementation} />
                </section>
              )}
              {native.financial_update?.status === "VERIFIED" && (
                <section>
                  <h5>后续财报实际观察（不回写冻结模型输入）</h5>
                  <p>
                    {native.financial_update.period_start} ～{" "}
                    {native.financial_update.period_end}；
                    {native.financial_update.period_basis ===
                    "YEAR_TO_DATE_9M_NOT_SINGLE_QUARTER"
                      ? "年初累计九个月，不是第三季度单季，也不是全年"
                      : native.financial_update.period_basis}
                    。
                  </p>
                  <p>
                    营业收入：
                    {observationMoney(
                      native.financial_update.fields?.revenue_cny?.value,
                    )}
                    亿元； 归母利润：
                    {observationMoney(
                      native.financial_update.fields?.parent_profit_cny?.value,
                    )}
                    亿元。
                    后续财报需触发当前模型重验，不自动覆盖原研究或授予当前价格资格。
                  </p>
                </section>
              )}
              <p>
                股利方案归属财政年度：
                {observationText(native.dividend_fiscal_year)}；
                已披露方案总额（含税，亿元）：
                {observationMoney(native.declared_ordinary_dividend_cny)}。
                这是方案金额，不是已付款金额。
              </p>
              <p>
                中期分配计划：
                {native.interim_proposal_state ===
                "REPORTED_NO_INTERIM_DIVIDEND_OR_CAPITALIZATION_PLANNED"
                  ? "报告称拟不进行中期现金分红、送股或转增；不等于全年政策取消"
                  : observationText(native.interim_proposal_state)}
                。
              </p>
              <p>
                实际付款完成：{observationText(native.payment_completion_state)}
                ；不能把方案或历史付款当作当年已支付。
              </p>
              {native.dividend_policy?.status === "VERIFIED" &&
                Array.isArray(native.dividend_policy.policies) && (
                  <ul>
                    {native.dividend_policy.policies.map((policy, j) => (
                      <li key={j}>
                        {policy.fiscal_year}财政年度：最低派息比率{" "}
                        {driverNumber(policy.minimum_payout_ratio)}
                        （小数比率），最低政策总额{" "}
                        {observationMoney(policy.minimum_distribution_cny)}
                        亿元；条件性政策意向，不是已宣告负债或付款完成证明。
                      </li>
                    ))}
                  </ul>
                )}
              <details>
                <summary>该原件Hash与逐字段原文证据</summary>
                <p>
                  SHA-256：<code>{source.sha256}</code>
                </p>
                <ul>
                  {(Array.isArray(native.evidence_refs)
                    ? native.evidence_refs
                    : []
                  ).map((ref, j) => (
                    <li key={j}>
                      <code>{ref.field}</code> · 物理页 {ref.physical_page}
                      <blockquote>{ref.excerpt}</blockquote>
                    </li>
                  ))}
                </ul>
              </details>
            </section>
          );
        })}
      {results.some((row) => row.status !== "VERIFIED") && (
        <ul>
          {results
            .filter((row) => row.status !== "VERIFIED")
            .map((row, i) => (
              <li key={i}>
                原件 {row.source_index} 未通过：{row.error_code || row.status}
                ；报告期 {row.source?.report_period || "未知"}。
              </li>
            ))}
        </ul>
      )}
      {value.current_financial_coverage && (
        <p>
          仅已登记财报覆盖：
          {(Array.isArray(value.current_financial_coverage.report_periods)
            ? value.current_financial_coverage.report_periods
            : []
          ).join("、") || "未知"}
          ； 最新登记报告期：
          {value.current_financial_coverage.latest_report_period || "未知"}
          。不代表当前财务/事件完整覆盖，不授予当前价格资格。
        </p>
      )}
    </section>
  );
}
const FISCAL_MONEY_FIELDS: [keyof FiscalDistributionScenario, string][] = [
  ["reported_h1_parent_profit_cny", "H1实际归母利润"],
  ["assumed_h2_parent_profit_cny", "H2条件归母利润（派生）"],
  ["conditional_fy_parent_profit_cny", "同一财政年度条件归母利润"],
  ["ratio_target_cny", "比例政策目标"],
  ["disclosed_floor_cny", "披露的年度绝对政策下限"],
  ["policy_target_cny", "当年政策目标"],
  [
    "target_above_current_year_positive_earnings_cny",
    "政策目标超过当年正利润金额（非资金缺口）",
  ],
];
export function FiscalDistributionReviewView({
  value,
  symbol,
}: {
  value: FiscalDistributionReview;
  symbol: string;
}) {
  if (
    value.action !== "no_order" ||
    value.formal_eligibility !== false ||
    (value.symbol !== undefined && value.symbol !== symbol) ||
    (value.main_range_adopted !== undefined &&
      value.main_range_adopted !== false) ||
    value.condition_price != null ||
    value.personal_quantity != null
  )
    return (
      <Alert
        type="warning"
        message="财政年度诊断身份或边界不符，本区停止展示；其他研究保留"
      />
    );
  const update = value.financial_update_review;
  const sources = Array.isArray(value.source_binding)
    ? value.source_binding
    : [];
  const names = DRIVER_SCENARIOS.filter((name) => value.scenarios?.[name]);
  const valid =
    value.status === "SOURCE_BOUND_FISCAL_POLICY_REVIEW" &&
    names.length > 0 &&
    sources.length > 0 &&
    sources.every((row) => observationHash(row.sha256)) &&
    names.every((name) => {
      const row = value.scenarios![name]!;
      return (
        Number.isInteger(row.fiscal_year) &&
        value.financial_basis === String(row.fiscal_year) + "-06-30" &&
        row.funding_status === "NOT_ASSESSED" &&
        row.payment_status === "NOT_ASSESSED" &&
        row.policy_compliance === "NOT_ASSESSED"
      );
    });
  const q3Names = DRIVER_SCENARIOS.filter(
    (name) => update?.comparisons?.[name],
  );
  const q3Source = update?.comparison_source;
  const q3Verified =
    !!q3Source &&
    observationHash(q3Source.sha256) &&
    q3Names.every((name) => {
      const row = update!.comparisons![name]!;
      return (
        row.status === "ACTUAL_UPDATE_COMPARED_WITH_FROZEN_CONDITIONAL_PATH" &&
        row.model_revalidated === false &&
        row.action === "no_order" &&
        row.formal_eligibility === false &&
        row.condition_price === null &&
        row.fiscal_year === value.scenarios?.[name]?.fiscal_year &&
        row.source_anchor?.unit === "CNY" &&
        row.source_anchor.scope === "consolidated_parent" &&
        row.implied_q4_start === row.fiscal_year + "-10-01" &&
        row.implied_q4_end === row.fiscal_year + "-12-31" &&
        q3Source.report_period === row.fiscal_year + "-09-30"
      );
    });
  const q3Rows = q3Names.map((name) => {
    const row = update!.comparisons![name]!;
    return [
      LABELS[name],
      observationMoney(row.reported_ytd_parent_profit_cny),
      observationMoney(row.unchanged_conditional_fy_parent_profit_cny),
      observationMoney(row.implied_q4_parent_profit_cny),
      row.implied_q4_start + " ～ " + row.implied_q4_end,
      row.implication === "IMPLIED_Q4_LOSS_REQUIRES_EXPLICIT_REVIEW"
        ? "隐含Q4亏损要求，须显式复核"
        : "隐含Q4非负利润要求，仍须复核",
    ];
  });
  return (
    <section aria-label="财政年度分配政策诊断">
      <h3>财政年度政策目标与利润诊断（非资金能力评估）</h3>
      {update && (
        <Alert
          type="warning"
          message={
            update.status === "NEWER_REPORT_REQUIRES_MODEL_REVALIDATION"
              ? "已登记更新财报，模型当前使用需重验"
              : "仅登记来源覆盖，当前模型资格未授予"
          }
          description={
            "模型财务基准：" +
            update.model_financial_basis +
            "；最新登记报告期：" +
            (update.latest_registered_report_period || "未知") +
            "。新财报不回写冻结研究输入；不能据旧模型直接输出当前买价。"
          }
        />
      )}
      {valid && q3Names.length > 0 && (
        <section aria-label="Q3实际与原全年条件情景比较">
          <h4>Q3累计实际对原条件全年值的隐含要求</h4>
          <p>
            原全年条件值保持不变；隐含Q4是维持该情景所需的剩余归母利润，不是已发生亏损或新预测，不自动拒绝或改值。模型尚未重验，无投资批准。
          </p>
          {!q3Verified ? (
            <Alert
              type="info"
              message="Q3比较来源或期间未核验，仅本表不展示，原财政诊断保留"
            />
          ) : (
            <>
              <p>
                金额单位亿元；Q3为年初累计九个月，负数仅是原情景的隐含要求。
              </p>
              <Table
                size="small"
                pagination={false}
                scroll={{ x: true }}
                rowKey={(row) => row[0]}
                columns={[
                  "情景",
                  "累计实际归母",
                  "原条件全年归母（未改）",
                  "隐含Q4归母要求",
                  "Q4期间",
                  "需复核事项",
                ].map((title, index) => ({
                  title,
                  dataIndex: index,
                  key: title,
                }))}
                dataSource={q3Rows}
              />
              <p>
                Q3原件报告期：{q3Source!.report_period}；登记可用：
                {q3Source!.available_at}；
                {observationLink(q3Source!.source_url) && (
                  <a
                    href={q3Source!.source_url}
                    target="_blank"
                    rel="noreferrer"
                  >
                    查看Q3官方原件
                  </a>
                )}
              </p>
            </>
          )}
        </section>
      )}
      {valid && update?.comparison_status && q3Names.length === 0 && (
        <p>暂无唯一可核验的同年Q3实际对比；不推定Q4结果或模型已重验。</p>
      )}
      {!valid ? (
        <Alert
          type="info"
          message="财政年度政策诊断暂不可核验，其他D2/现金结果保留"
          description={value.reason || value.error_code || value.status}
        />
      ) : (
        <>
          <p>
            同一财政年度H1实际归母利润 +
            H2条件归母利润。H2来自滚动首年减同一2027H1
            witness，不是另设一份利润预测；不把2026H2+2027H1滚动年度套用财政年度政策下限。
          </p>
          <p>
            金额单位亿元，仅单位换算与展示四舍五入；原始元值在折叠明细。政策目标高于当年正利润的金额不是资金缺口，不证明违约，也不证明已支付；历史留存和可达现金须另行验证。
          </p>
          <div style={{ overflowX: "auto" }}>
            <table>
              <caption>
                财政年度归属：H1实际与H2条件派生；未评估资金、付款或政策履约
              </caption>
              <thead>
                <tr>
                  <th>情景</th>
                  <th>财政年度</th>
                  {FISCAL_MONEY_FIELDS.map(([key, title]) => (
                    <th key={key}>{title}</th>
                  ))}
                  <th>主导政策约束</th>
                </tr>
              </thead>
              <tbody>
                {names.map((name) => {
                  const row = value.scenarios![name]!;
                  return (
                    <tr key={name}>
                      <th>{LABELS[name]}</th>
                      <td>{row.fiscal_year}</td>
                      {FISCAL_MONEY_FIELDS.map(([key]) => (
                        <td key={key}>{observationMoney(row[key])}</td>
                      ))}
                      <td>
                        {row.dominant_constraint === "ABSOLUTE_FLOOR"
                          ? "绝对政策下限"
                          : "派息比例"}
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p>
            资金能力：未评估；实际付款：未评估；政策履约：未评估；财政年度付款归属对齐：
            {value.fiscal_payment_alignment === "NOT_ASSESSED"
              ? "未评估"
              : "尚未提供，不推定完成"}
            。无投资批准，主研究区间未采用，不生成条件价。
          </p>
          <ul>
            {sources.map((source, i) => (
              <li key={i}>
                政策来源报告期：{source.report_period}；登记可用：
                {source.available_at}；
                {observationLink(source.source_url) && (
                  <a href={source.source_url} target="_blank" rel="noreferrer">
                    官方政策原件
                  </a>
                )}
              </li>
            ))}
          </ul>
          <details>
            <summary>政策绑定与财政年度精确元值</summary>
            {q3Verified && q3Names.length > 0 && (
              <>
                <p>
                  Q3来源SHA-256：<code>{q3Source!.sha256}</code>
                </p>
                {q3Names.map((name) => (
                  <p key={name}>
                    {LABELS[name]} · 物理页{" "}
                    {update!.comparisons![name]!.source_anchor.physical_page}：
                    {update!.comparisons![name]!.source_anchor.excerpt}
                  </p>
                ))}
              </>
            )}
            <p>
              复核指纹：<code>{value.review_fingerprint || "未提供"}</code>
            </p>
            {sources.map((source, i) => (
              <p key={i}>
                来源SHA-256：<code>{source.sha256}</code>
              </p>
            ))}
            {names.map((name) => (
              <section key={name}>
                <h4>{LABELS[name]}（元；原始值）</h4>
                <dl>
                  {FISCAL_MONEY_FIELDS.map(([key, title]) => (
                    <div key={key}>
                      <dt>{title}</dt>
                      <dd>{value.scenarios![name]![key]}</dd>
                    </div>
                  ))}
                </dl>
              </section>
            ))}
            <ul>
              {value.limitations?.map((item, i) => (
                <li key={i}>{item}</li>
              ))}
            </ul>
          </details>
        </>
      )}
    </section>
  );
}
export function validLiveTask(
  value: unknown,
  symbol: string,
): value is LiveOperatingResearchTask {
  if (!value || typeof value !== "object") return false;
  const row = value as LiveOperatingResearchTask;
  return (
    row.symbol === symbol &&
    typeof row.task_id === "string" &&
    !!row.task_id &&
    typeof row.status === "string" &&
    row.currency === "CNY" &&
    (row.scope === "LIVE_LLM_OPERATING_RESEARCH_NOT_ADMITTED" ||
      row.scope === "TEST_ONLY_LIVE_CONTRACT_NOT_REAL_RESEARCH") &&
    row.main_range_adopted === false &&
    row.approval_changed === false &&
    row.formal_fact_count === 0 &&
    row.condition_price === null &&
    row.personal_quantity === null &&
    Number.isInteger(row.new_llm_calls) &&
    row.new_llm_calls >= 0
  );
}
export function OperatingCashConsumptionView({
  value,
}: {
  value: Record<string, unknown>;
}) {
  if (value.status === "UNASSESSABLE")
    return (
      <Alert
        type="warning"
        message="股东现金消费来源尚未核验"
        description={String(
          value.reason || "来源或映射失败；原经营研究仍可阅读",
        )}
      />
    );
  const annual =
    value.annual_followup && typeof value.annual_followup === "object"
      ? (value.annual_followup as Record<string, unknown>)
      : null;
  const history = Array.isArray(value.historical_parent_cash)
    ? (value.historical_parent_cash as Record<string, unknown>[])
    : [];
  const paths =
    value.scenarios && typeof value.scenarios === "object"
      ? (value.scenarios as Record<string, Record<string, unknown>>)
      : {};
  const blockers = Array.isArray(value.current_blockers)
    ? (value.current_blockers as Record<string, unknown>[])
    : [];
  const supplement = value.annual_research_supplement as
    | {
        status: string;
        reason?: string;
        task_id?: string;
        research_as_of?: string;
        transport_status?: string;
        scope_decomposition_status?: string;
        years?: Record<
          string,
          {
            estimate_kind: string;
            counter_evidence: string;
            reopen_condition: string;
            unit_cost_mechanisms?: Record<string, string>;
            quantification_status?: string;
            earnings: Record<
              string,
              { witnesses: Record<string, { parent_profit_cny: string }> }
            >;
          }
        >;
      }
    | undefined;
  const compilation = value.earnings_input_compilation as
    | {
        status?: string;
        reason?: string;
        scenarios?: Record<
          string,
          {
            period_start: string;
            period_end: string;
            model_year: number;
            candidates: Record<string, unknown>;
            missing_calendar_years: number[];
          }
        >;
      }
    | undefined;
  return (
    <section aria-label="经营利润到股东现金的实际消费">
      <h3>经营利润 → 股东现金 → 估值 → 条件价格</h3>
      <Alert
        type="info"
        message={
          annual?.status === "CONDITIONAL_STRESS_CONSUMED"
            ? "条件压力经营 → 股东现金 → 共享估值已接通；尚非主估值或买价"
            : "税后归属已实际计算；未来现金、年度估值与条件价格尚未形成完整链路"
        }
        description="这里消费同一D2角点，保留实际年度或半年期间。归母利润不等于可分配现金，历史母公司现金代理不等于未来自由现金；不将旧年度估值冒充本次D2结果。"
      />
      <p>
        研究任务：{String(value.task_id || "未提供")}；消费版本：
        {String(value.consumption_fingerprint || "未核验")}；action=no_order。
      </p>
      {supplement && supplement.status !== "NOT_STARTED" && (
        <section aria-label="逐年经营研究补充">
          <h4>逐年经营研究补充</h4>
          <p>
            任务：{supplement.task_id || "未形成"}；状态：
            {(
              {
                QUEUED: "等待执行",
                RUNNING: "研究中",
                FAILED: "研究未通过校验",
                CANCELLED: "已取消",
                UNASSESSABLE: "当前不能核验",
                ANNUAL_SUPPLEMENT_COMPILED_NOT_CASH_POLICY:
                  "年度利润已编译，现金路径尚未完成",
                ANNUAL_SUPPLEMENT_TRANSPORT_NORMALIZED_ECONOMIC_REVIEW_REQUIRED:
                  "传输格式已严格归一化；经济复核尚未通过",
              } as Record<string, string>
            )[supplement.status] || supplement.status}
            ；研究时点：
            {supplement.research_as_of || "未形成"}。
          </p>
          <p>
            独立年度假设，尚未通过独立经济复核；不覆盖原研究、不自动连接成主预测。
          </p>
          {Object.entries(supplement.years || {}).map(([year, row]) => (
            <section key={year}>
              <h5>
                {year}：
                {row.estimate_kind === "CURRENT_FY_ESTIMATE"
                  ? "当年全年估计（包含已过月份，非实际财报）"
                  : "未来全年条件假设"}
              </h5>
              {row.quantification_status && (
                <p>参数区间属于条件敏感性假设，尚未证明是可信预测边界。</p>
              )}
              <p>反证：{row.counter_evidence}</p>
              <p>重开研究条件：{row.reopen_condition}</p>
              {Object.entries(row.earnings).map(([scenario, path]) => (
                <p key={scenario}>
                  {LABELS[scenario] || scenario}：
                  {row.unit_cost_mechanisms &&
                    `独立成本依据：${({ INPUT_PRICE: "投入品价格", INDEPENDENT_EFFICIENCY: "独立运营效率", UNRESOLVED_SENSITIVITY: "尚未论证的敏感性假设" } as Record<string, string>)[row.unit_cost_mechanisms[scenario]] || "未核验"}；`}
                  {Object.entries(path.witnesses)
                    .map(
                      ([point, value]) =>
                        `${EXTREMA.find(([key]) => key === point)?.[1] || point}归母利润 ${driverNumber(value.parent_profit_cny, 2)} 元`,
                    )
                    .join("；")}
                  。 完整角点分别保留，不等同可分配现金或主估值。
                </p>
              ))}
            </section>
          ))}
          {supplement.reason && (
            <Alert
              type="warning"
              message="年度补充尚不可消费"
              description={
                supplement.reason ===
                "HORIZON_STRUCTURED_RESPONSE_OR_SOURCE_REJECTED"
                  ? "模型响应格式、引用或来源未通过严格校验；本次结果未进入估值。原始响应已保留供定位，不代表公司不值得研究。"
                  : supplement.reason
              }
            />
          )}
          {supplement.transport_status && (
            <Alert
              type="warning"
              message="供应商传输格式已归一化"
              description="只接受完整JSON对象后恰好一个多余右花括号；原始响应、修复响应和哈希均保留。此处理不认可任何经营假设，也不改变未批准状态。"
            />
          )}
        </section>
      )}
      {compilation?.scenarios && (
        <section aria-label="年度模型输入编译">
          <h4>D2 到年度模型输入</h4>
          <p>
            每个完整情景保留自己的税前利润、税费和少数股东损益，经共享年度编译器核账；不拼接不同角点，不补齐未知年份。
          </p>
          {Object.entries(compilation.scenarios).map(([name, row]) => (
            <p key={name}>
              {LABELS[name] || name}：{row.period_start} ～ {row.period_end}，第
              {row.model_year}模型年；
              {Object.keys(row.candidates).length > 0
                ? "完整年度输入已编译，尚未选择主预测"
                : "不是完整年度，尚不能编译成年输入"}
              。 尚缺年份：{row.missing_calendar_years.join("、")}
              。现金政策和终值仍须独立验证。
            </p>
          ))}
        </section>
      )}
      {compilation?.status === "UNASSESSABLE" && (
        <Alert
          type="warning"
          message="年度输入编译未通过"
          description={
            compilation.reason || "年度编译未返回可核验结果；原经营研究仍可阅读"
          }
        />
      )}
      {compilation?.status === "DELEGATED_TO_EXISTING_PERIOD_ADAPTER" && (
        <p>{compilation.reason}</p>
      )}
      {history.length > 0 && (
        <table>
          <caption>母公司历史现金勾稽（元；不同期间分别列示，非FCFE）</caption>
          <thead>
            <tr>
              <th>期间</th>
              <th>经营现金流</th>
              <th>投资收益收现</th>
              <th>购建资产现金</th>
              <th>前三项合计：经营＋投资收现－购建</th>
            </tr>
          </thead>
          <tbody>
            {history.map((row) => (
              <tr key={String(row.period)}>
                <td>
                  {String(row.period)} · {String(row.period_basis)}
                </td>
                <td>{driverNumber(row.parent_cfo, 2)}</td>
                <td>{driverNumber(row.investment_cash, 2)}</td>
                <td>{driverNumber(row.gross_cash_capex, 2)}</td>
                <td>{driverNumber(row.cash_proxy_cny, 2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <p>
        历史经营现金流已包含营运资本变动，不再扣一次WC；投资收益收现不能直接视为经常性分红，集团现金不与母公司现金相加。
      </p>
      {Object.entries(paths).map(([name, path]) => {
        const points =
          path.witnesses && typeof path.witnesses === "object"
            ? (path.witnesses as Record<string, Record<string, unknown>>)
            : {};
        return (
          <section key={name}>
            <h4>{LABELS[name] || name}：税后及归母勾稽（非现金预测）</h4>
            <p>
              {String(path.period_start)} ～ {String(path.period_end)}；
              {String(path.period_basis)}
              。沿用历史有效税率和带符号少数损益关系只是显式条件假设，不是已知未来事实。
            </p>
            <table>
              <thead>
                <tr>
                  <th>原经营角点</th>
                  <th>税前利润（元）</th>
                  <th>所得税（元）</th>
                  <th>少数损益（元）</th>
                  <th>归母利润（元）</th>
                  <th>可分配现金</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(points).map(([key, point]) => (
                  <tr key={key}>
                    <td>{key}</td>
                    <td>{driverNumber(point.group_pbt_cny, 2)}</td>
                    <td>{driverNumber(point.income_tax_cny, 2)}</td>
                    <td>{driverNumber(point.signed_nci_cny, 2)}</td>
                    <td>{driverNumber(point.parent_profit_cny, 2)}</td>
                    <td>未形成，不补零</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </section>
        );
      })}
      {annual && <AnnualCashFollowup value={annual} />}
      <h4>当前必需缺口（阻断本条业务链）</h4>
      <ul>
        {blockers.map((row) => (
          <li key={String(row.code)}>
            {CASH_BLOCKERS[String(row.code)] ||
              String(row.explanation || row.code)}
          </li>
        ))}
      </ul>
      <p>
        {annual?.status === "CONDITIONAL_STRESS_CONSUMED"
          ? "已调用原ResearchApplicationService和v4共享模型；新结果绑定本次D2、年度传递假设和现金政策，非旧估值改名。主研究区间未采纳，条件价格与个人股数仍为空。"
          : "尚未完成年度估值消费，不生成条件买价或个人股数；旧年度研究有独立版本，不能冒充本次D2结果。"}
      </p>
      <details>
        <summary>税后归属来源与精确数值</summary>
        <Readable value={value} />
      </details>
    </section>
  );
}

function ParentCashFollowupView({ value }: { value: Record<string, unknown> }) {
  const status =
    typeof value.status === "string" ? value.status : "UNASSESSABLE";
  const blockers = Array.isArray(value.current_blockers)
    ? value.current_blockers
    : [];
  const observation = value.observations as Record<string, unknown> | undefined;
  const sourceCount = Array.isArray(observation?.source_bindings)
    ? observation.source_bindings.length
    : 0;
  return (
    <section aria-label="母公司现金观察准备">
      <h4>母公司现金观察（E2 准备）</h4>
      <p>
        状态：{status} · 已绑定报告：{sourceCount} 份
      </p>
      <Alert
        type={
          status === "SOURCE_BOUND_PARENT_CASH_OBSERVATIONS_READY_FOR_POLICY"
            ? "info"
            : "warning"
        }
        message={
          status === "SOURCE_BOUND_PARENT_CASH_OBSERVATIONS_READY_FOR_POLICY"
            ? "已重放官方母公司现金表；这只是估值输入准备，不是可分配现金或买卖结论"
            : "尚未形成可消费的母公司现金观察"
        }
        description={
          blockers.length > 0
            ? "仍需：" +
              blockers
                .map((row) =>
                  typeof row === "object" && row !== null && "code" in row
                    ? String(row.code)
                    : String(row),
                )
                .join("；")
            : typeof value.reason === "string"
              ? value.reason
              : "未提供可核验的来源绑定"
        }
      />
    </section>
  );
}
function AnnualCashFollowup({ value }: { value: Record<string, unknown> }) {
  if (value.status !== "CONDITIONAL_STRESS_CONSUMED")
    return (
      <Alert
        type="warning"
        message="年度现金/估值消费未通过"
        description={String(value.reason || value.status)}
      />
    );
  const valuation =
    value.valuation && typeof value.valuation === "object"
      ? (value.valuation as Record<string, unknown>)
      : {};
  const ledgers =
    value.annual_ledgers && typeof value.annual_ledgers === "object"
      ? (value.annual_ledgers as Record<string, Record<string, unknown>>)
      : {};
  return (
    <section aria-label="D2实际消费的条件现金与估值">
      <h4>新增滚动年度条件研究：现金约束与估值实际消费</h4>
      <p>
        财务及估值基准：{String(value.financial_basis)}
        ；低置信度，仅未采用的压力路径，不是当前合理价值或买价。首年由下半年条件估计和原D2上半年完整角点组成，不将半年乘二。
      </p>
      <p>{String(value.rationale)}</p>
      <table>
        <caption>
          共享v4模型计算的三条条件路径（元/股，不是已采纳Bear/Base/Bull）
        </caption>
        <thead>
          <tr>
            <th>条件路径</th>
            <th>条件值</th>
            <th>价格资格</th>
          </tr>
        </thead>
        <tbody>
          {["bear", "base", "bull"].map((name) => (
            <tr key={name}>
              <td>{LABELS[name]}</td>
              <td>{driverNumber(valuation[name + "_value"], 2)}</td>
              <td>未采用主区间；未形成买价</td>
            </tr>
          ))}
        </tbody>
      </table>
      {Object.entries(ledgers).map(([name, ledger]) => {
        const rows = Array.isArray(ledger.rows)
          ? (ledger.rows as Record<string, unknown>[])
          : [];
        return (
          <details key={name}>
            <summary>{LABELS[name]}：逐年股东现金、分配和权益账</summary>
            <p>
              现金约束导致分配低于目标的模型年：
              {Array.isArray(ledger.distribution_constraint_years)
                ? ledger.distribution_constraint_years.length
                  ? ledger.distribution_constraint_years.join("、")
                  : "本条件路径未发生"
                : "未提供"}
              。目标派息不是保证兑现。
            </p>
            <table>
              <thead>
                <tr>
                  <th>模型期间</th>
                  <th>归母利润</th>
                  <th>可达利润</th>
                  <th>维护/WC/承诺合计</th>
                  <th>现金约束后的假设分配</th>
                  <th>期末现金</th>
                  <th>期末权益</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={String(row.year)}>
                    <td>
                      {String(row.period_start)} ～ {String(row.period_end)}
                    </td>
                    <td>{driverNumber(row.profit, 2)}</td>
                    <td>{driverNumber(row.accessible_profit, 2)}</td>
                    <td>{driverNumber(row.mandatory_cash, 2)}</td>
                    <td>{driverNumber(row.distribution, 2)}</td>
                    <td>{driverNumber(row.closing_cash, 2)}</td>
                    <td>{driverNumber(row.closing_book, 2)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </details>
        );
      })}
      <p>最强反证与失效依据：{String(value.countercase)}</p>
      <details>
        <summary>既有条件价格政策的实际检查结果（无买价、未批准）</summary>
        <p>
          未采用压力值不具备操作价格基础；没有阈值理由，不创建默认安全边际。空规则预览不是待批准的买入计划。
        </p>
        <Readable value={value.price_policy} />
      </details>
      <p>
        完整利润→现金→权益输入指纹：{String(value.input_descriptor_sha256)}
        。现金政策是另行绑定的原条件研究，不是把Agent的UNKNOWN填零或取得G3。
      </p>
    </section>
  );
}
const CASH_BLOCKERS: Record<string, string> = {
  ANNUAL_TRANSPORT_AND_CASH_POLICY_NOT_ECONOMICALLY_ADOPTED:
    "年度压力传递、利润持续性及资金政策还未获得经济采纳；原D2资本未知项没有因此变成已知事实。",
  COMPLETE_ANNUAL_OPERATING_PATH_REQUIRED:
    "完整年度经营路径缺失：已有期间尚未覆盖全年，不能乘二、默认其余期间或让旧年度模型改写费用。",
  COMPLETE_TEN_YEAR_OPERATING_PATH_REQUIRED:
    "已有完整年度输入，但十年路径仍不连续：缺失年份、主预测选择及现金政策必须显式补齐，不能把一年复制十次。",
  EXPLICIT_SAME_PERIOD_CASH_POLICY_REQUIRED:
    "同期间现金政策缺失：需绑定期初现金、维护/营运资本、上划和分配假设；既有UNKNOWN不能填零。",
  MAIN_ECONOMIC_RANGE_NOT_ADOPTED:
    "尚未选定有经济依据的主研究区间；利润和现金代理不能直接变成买价。",
  CURRENT_CAPITAL_DISTRIBUTION_EVENT_QUOTE_ALIGNMENT_REQUIRED:
    "当前股本、期间分配、重大事件和合格报价仍需同版本对齐；历史现金不是今日余额。",
};
export function LiveOperatingResearchDraft({
  task,
}: {
  task:
    | LiveOperatingResearchTask
    | PublicOperatingResearchSuccess
    | PublicOperatingResearchPartial;
}) {
  return (
    <section aria-label="新Agent经营研究结果">
      {task.scope === "TEST_ONLY_LIVE_CONTRACT_NOT_REAL_RESEARCH" && (
        <Alert type="warning" message="仅测试合同结果，不是真实模型研究" />
      )}
      <p>
        任务：{task.task_id} · {LABELS[task.status] || task.status} · 模型：
        {task.model_id}
      </p>
      {"controller_finalization" in task && task.controller_finalization && (
        <Alert
          type="warning"
          message="工作进程已停止，原记录的状态写入尚未完成"
          description="这是落盘待恢复，不是模型仍在运行。点击完成状态写入，不重新研究或释放预留费用。"
        />
      )}
      {"live_controller" in task && task.live_controller && (
        <p>
          后台总时限：{task.live_controller.timeout_seconds}秒； 开始：
          {task.live_controller.started_at}； 截止：
          {task.live_controller.deadline_at}； 监督结果：
          {task.live_controller.result}。
          取消或到期会停止本次自建工作进程；未结算费用不会自动记零。
        </p>
      )}
      {"reserved_cost" in task ? (
        <p>
          新增模型调用：{task.new_llm_calls} · 预留费用（人民币元）：
          {task.reserved_cost} · 估算结算费用（人民币元）：{task.settled_cost}
          （用量与费用按配置费率估算，非服务商账单）
        </p>
      ) : (
        <p>
          已记录模型调用：{task.new_llm_calls}
          ；此处仅读取已生成研究，不发起新调用。
        </p>
      )}
      {task.main_valuation_revalidation && (
        <MainValuationRevalidationPanel
          value={task.main_valuation_revalidation}
          symbol={task.symbol}
        />
      )}
      <p>
        研究截止：{task.research_as_of || "未提供"} ·
        经济主区间未采用；审批未改变，正式事实新增 0。
      </p>
      {task.status === "PARTIAL" && "completed_roles" in task ? (
        <Alert
          type="warning"
          message="仅部分角色研究可读，三角色未全部完成，执行状态为失败"
          description={
            <>
              <p>
                已完成：
                {task.completed_roles.map((role) => LABELS[role]).join("、")}
                ；待完成：
                {task.pending_roles.map((role) => LABELS[role]).join("、")}。
              </p>
              <p>
                {task.reason === "DAILY_BUDGET_EXHAUSTED_BEFORE_CALL"
                  ? "事件研究待预算：调用前预算预留被拒，未完成事件模型研究；本轮已停止于每日预算预留，事件待继续。"
                  : "最新执行未完成，待完成角色不能视为已有研究结果。"}
              </p>
              <p>部分草案不代表经营或估值研究充分，经济主区间仍未采用。</p>
            </>
          }
        />
      ) : (
        <p>任务完成仅表示流程完成，不代表经营或估值研究充分。</p>
      )}
      <p>任务成功不等于研究可信；反证本身也可能存在误述，需逐条核验。</p>
      {task.independent_review_status === "REVIEW_BINDING_INVALID" ? (
        <Alert
          type="warning"
          message="独立经济复核绑定失效，旧复核内容不予展示"
          description="复核与当前来源或角色结果的绑定未通过核验，不能作为当前研究的独立复核依据。"
        />
      ) : task.independent_review ? (
        <Alert
          type="warning"
          message="独立复核待处理，不代表批准；反证也可能有误述"
          description={
            <ul>
              {task.independent_review.findings.map((finding, index) => (
                <li key={index}>
                  {finding.priority} · {LABELS[finding.role] || finding.role} ·
                  原始条目索引 {finding.claim_index}：{finding.reason}
                </li>
              ))}
            </ul>
          }
        />
      ) : task.status === "SUCCEEDED" ? (
        <Alert
          type="info"
          message="尚无独立经济复核"
          description="任务成功不代表已完成独立经济复核，不能推定研究可信或经济有效性通过。"
        />
      ) : null}
      {task.research_completeness ? (
        <section aria-label="研究完整度">
          <p>
            情景数：{task.research_completeness.scenario_count} ·{" "}
            {task.operating_driver_bridge &&
            task.research_completeness.numeric_basis ===
              "GROWTH_AND_PROFIT_ARE_CODE_DERIVED_NOT_MODEL_ENTERED" &&
            Number.isInteger(
              task.research_completeness.structured_driver_range_count,
            ) &&
            Number.isInteger(
              task.research_completeness.derived_scenario_metric_count,
            ) ? (
              <>
                {task.research_completeness.structured_driver_range_count}
                项经营驱动范围，
                {task.research_completeness.derived_scenario_metric_count}
                项增长/税前利润率由代码派生，不是模型直接填值
              </>
            ) : (
              <>
                数值假设数：
                {task.research_completeness.numeric_assumption_count}
              </>
            )}{" "}
            · 未知假设数：{task.research_completeness.unknown_assumption_count}
          </p>
          <Alert
            type="info"
            message={
              task.research_completeness.status ===
              "INSUFFICIENT_FOR_NUMERIC_SCENARIOS"
                ? "数值情景依据不足，不能视为完整数值研究"
                : "研究完整度仍需复核"
            }
            description="经济有效性尚未批准；情景与假设数量不代表经济质量或估值有效性通过。"
          />
        </section>
      ) : (
        <p>尚未提供研究完整度统计，不推定研究充分。</p>
      )}
      {task.operating_driver_bridge && (
        <OperatingDriverBridgeView bridge={task.operating_driver_bridge} />
      )}
      {task.cash_consumption && (
        <OperatingCashConsumptionView value={task.cash_consumption} />
      )}
      {task.parent_cash_followup && (
        <ParentCashFollowupView value={task.parent_cash_followup} />
      )}
      {(task.current_capital_observation ||
        task.fiscal_distribution_review?.current_observations) && (
        <CurrentCapitalObservationView
          value={
            (task.current_capital_observation ||
              task.fiscal_distribution_review!.current_observations)!
          }
          symbol={task.symbol}
        />
      )}

      {task.parent_funding_review && (
        <ParentFundingResearchPanel
          value={task.parent_funding_review}
          symbol={task.symbol}
        />
      )}
      {task.fiscal_distribution_review && (
        <FiscalDistributionReviewView
          value={task.fiscal_distribution_review}
          symbol={task.symbol}
        />
      )}
      {"error_code" in task && task.error_code && (
        <Alert type="info" message={"任务错误：" + task.error_code} />
      )}
      {task.research_draft ? (
        (
          [
            ["FUNDAMENTAL", "经营基本面草案"],
            ["COUNTER_EVIDENCE", "反证与失效草案"],
            ["EVENT", "事件与后续核验草案"],
          ] as const
        )
          .filter(
            ([key]) =>
              task.status !== "PARTIAL" ||
              ("completed_roles" in task && task.completed_roles.includes(key)),
          )
          .map(([key, title]) => (
            <section key={key}>
              <h4>{title}</h4>
              <Readable
                value={
                  task.research_draft?.[key] &&
                  typeof task.research_draft[key] === "object" &&
                  "draft" in task.research_draft[key]
                    ? (task.research_draft[key] as { draft: unknown }).draft
                    : task.research_draft?.[key]
                }
              />
            </section>
          ))
      ) : (
        <p>尚无可读研究草案，不据此补成研究结论。</p>
      )}
      <details>
        <summary>来源、上下文指纹与用量</summary>
        <Readable
          value={{
            source_binding: task.source_binding,
            context_fingerprint: task.context_fingerprint,
            usage: "usage" in task ? task.usage : undefined,
          }}
        />
      </details>
    </section>
  );
}
export function PublicOperatingResearchView({
  value,
  symbol,
}: {
  value: PublicOperatingResearchResult;
  symbol: string;
}) {
  if (
    value.symbol !== symbol ||
    value.action !== "no_order" ||
    value.formal_eligibility !== false
  )
    return (
      <Alert type="warning" message="公开经营研究身份或边界不符，停止展示" />
    );
  const independentRevalidation = value.main_valuation_revalidation ? (
    <MainValuationRevalidationPanel
      value={value.main_valuation_revalidation}
      symbol={symbol}
    />
  ) : null;
  const independentCapital =
    value.status !== "SUCCEEDED" &&
    value.status !== "PARTIAL" &&
    value.current_capital_observation &&
    value.current_capital_observation.status !== "NOT_STARTED" ? (
      <CurrentCapitalObservationView
        value={value.current_capital_observation}
        symbol={symbol}
      />
    ) : null;
  if (value.status === "NOT_STARTED")
    return (
      <>
        <p>尚无已生成的公开经营研究。</p>
        {independentCapital}
        {independentRevalidation}
      </>
    );
  if (value.status === "UNASSESSABLE")
    return (
      <>
        {" "}
        <Alert
          type="info"
          message="最新经营研究暂不可核验，不回退展示旧成功结果"
          description={value.reason}
        />
        {independentCapital}
        {independentRevalidation}
      </>
    );
  if (value.status !== "SUCCEEDED" && value.status !== "PARTIAL")
    return <Alert type="warning" message="公开经营研究状态不符，停止展示" />;
  const allRoles: OperatingResearchRoleKey[] = [
    "FUNDAMENTAL",
    "COUNTER_EVIDENCE",
    "EVENT",
  ];
  const partial = value.status === "PARTIAL";
  const completed = partial ? value.completed_roles : allRoles;
  const rolePartitionValid =
    !partial ||
    (value.execution_status === "FAILED" &&
      Array.isArray(value.completed_roles) &&
      value.completed_roles.length > 0 &&
      value.completed_roles.length < allRoles.length &&
      Array.isArray(value.pending_roles) &&
      value.pending_roles.length > 0 &&
      [...value.completed_roles, ...value.pending_roles].length ===
        allRoles.length &&
      new Set([...value.completed_roles, ...value.pending_roles]).size ===
        allRoles.length &&
      [...value.completed_roles, ...value.pending_roles].every((role) =>
        allRoles.includes(role),
      ) &&
      typeof value.reason === "string" &&
      !!value.reason &&
      Object.keys(value.research_draft || {}).length ===
        value.completed_roles.length &&
      Object.keys(value.research_draft || {}).every((role) =>
        value.completed_roles.includes(role as OperatingResearchRoleKey),
      ));
  const source = value.source_binding as { sha256?: unknown } | null;
  const hash = (item: unknown) =>
    typeof item === "string" && /^[a-f0-9]{64}$/.test(item);
  if (
    (value.status !== "SUCCEEDED" && value.status !== "PARTIAL") ||
    !rolePartitionValid ||
    (value.research_completeness != null &&
      value.research_completeness.economic_validation !== "NOT_APPROVED") ||
    value.scope !== "LIVE_LLM_OPERATING_RESEARCH_NOT_ADMITTED" ||
    value.main_range_adopted !== false ||
    value.approval_changed !== false ||
    value.formal_fact_count !== 0 ||
    value.condition_price !== null ||
    value.personal_quantity !== null ||
    !value.task_id ||
    !hash(value.context_fingerprint) ||
    !hash(source?.sha256) ||
    !Number.isInteger(value.new_llm_calls) ||
    value.new_llm_calls < 1 ||
    (Array.isArray(completed) ? completed : allRoles).some((role) => {
      const row = value.research_draft?.[role];
      return (
        !row ||
        !row.model_id ||
        !row.generated_at ||
        !Array.isArray(row.source_bindings) ||
        !row.source_bindings.length ||
        row.source_bindings.some(
          (ref) =>
            !ref ||
            typeof ref !== "object" ||
            !hash((ref as { pdf_sha256?: unknown }).pdf_sha256),
        ) ||
        !row.draft ||
        typeof row.draft !== "object" ||
        Array.isArray(row.draft)
      );
    })
  )
    return (
      <>
        {" "}
        <Alert
          type="warning"
          message="公开经营研究来源、角色草案或准入边界不完整，停止展示"
        />
        {independentRevalidation}
      </>
    );
  return <LiveOperatingResearchDraft task={value} />;
}
function PolicyCorrectionReceipt({
  taskId,
  source,
}: {
  taskId: string;
  source: string;
}) {
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  async function read() {
    setBusy(true);
    try {
      const row = await api.parentCashPolicyCorrection(taskId, source);
      if (
        row.task_id !== taskId ||
        row.stage !== "bear.policy" ||
        row.action !== "no_order"
      ) {
        throw new Error("unexpected receipt");
      }
      const states: Record<string, string> = {
        CORRECTION_NOT_STARTED: "尚未执行年度政策结构纠正。",
        CORRECTION_PENDING: "纠正结果尚未封存。",
        CORRECTION_VERIFIED: "年度政策已按原值复核，下一阶段为悲观终值。",
        CORRECTION_REJECTED: "年度政策纠正未通过。",
      };
      setText(
        [
          states[row.status] || row.status,
          row.reason,
          row.receipt_sha256,
          row.settled_cost_cny && `结算 ¥${row.settled_cost_cny}`,
        ]
          .filter(Boolean)
          .join(" · "),
      );
    } catch {
      setText("纠正回执无法核验，请检查研究会话并重新读取。");
    } finally {
      setBusy(false);
    }
  }
  return (
    <>
      <Button loading={busy} onClick={() => void read()}>
        查看年度政策纠正记录
      </Button>
      {text && <p role="status">{text}</p>}
    </>
  );
}
function CompanyParentCashLaunch({ symbol }: { symbol: string }) {
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState("");
  const [revision, setRevision] = useState(0);
  const pending = useRef(false);

  async function start(
    continueFrom?: string,
    fresh = false,
    correctionReceipt?: string,
    retryTerminal = false,
  ) {
    if (pending.current) return;
    pending.current = true;
    setBusy(true);
    setMessage("");
    try {
      const slot = "parent-cash-fresh-intent:" + symbol;
      let intent = fresh ? sessionStorage.getItem(slot) : null;
      if (fresh && !intent) {
        intent = crypto.randomUUID().replace(/-/g, "");
        sessionStorage.setItem(slot, intent);
      }
      const task = intent
        ? await api.newCompanyParentCashTask(symbol, intent)
        : await api.startCompanyParentCashTask(
            symbol,
            continueFrom,
            correctionReceipt,
            retryTerminal,
          );
      if (task.action !== "no_order" || !/^rt-[a-f0-9]{32}$/.test(task.task_id))
        throw new Error("Invalid task");
      if (intent) sessionStorage.removeItem(slot);
      setMessage(
        `任务 ${task.task_id} · ${task.status}。在下方刷新历史查看进度与估值。`,
      );
      setRevision((value) => value + 1);
    } catch (cause) {
      if (
        cause instanceof ApiError &&
        cause.status === 409 &&
        cause.detail === "NOTE_GRID_FINANCING_BALANCE_UNVERIFIED"
      ) {
        setMessage(
          "封存终值的单值格式已重放。期末使用总负债压力上界，缺母公司融资余额及到期勾稽，无法生成可采用的三情景。未重复调用模型。",
        );
        return;
      }
      if (
        cause instanceof ApiError &&
        cause.status === 409 &&
        cause.detail === "PARENT_V3_GROSS_CAPEX_PLAN_REQUIRED"
      ) {
        setMessage(
          "缺少已核验的母公司资本开支总额计划，需补齐逐年投入与终值依据。未启动现金任务。",
        );
        return;
      }
      if (
        cause instanceof ApiError &&
        cause.status === 422 &&
        typeof cause.detail === "string"
      ) {
        const reasons: Record<string, string> = {
          GROSS_CAPEX_BASE_OPERATING_REPLAY_REQUIRED:
            "已封存的 Base 经营响应无法按当前研究输入重放。未创建任务，也未发起模型调用。",
          GROSS_CAPEX_PLAN_HORIZON_MISMATCH:
            "母公司资本开支计划未覆盖 Base 情景的全部预测年度。未创建任务。",
          GROSS_CAPEX_BELOW_FIRST_YEAR_REALIZED:
            "资本开支计划首年金额低于已核验的实际支出。未创建任务。",
        };
        const reason = reasons[cause.detail];
        if (reason) {
          setMessage(reason);
          return;
        }
      }
      setMessage(
        cause instanceof ApiError && cause.status === 409
          ? "缺少已绑定的连续年度、母公司现金原件或公司估值输入包；未启动现金任务。"
          : cause instanceof ApiError && [401, 403].includes(cause.status)
            ? "请先解锁本机研究会话。"
            : "现金任务未启动或响应无法核验，请查看研究输入状态。",
      );
    } finally {
      pending.current = false;
      setBusy(false);
    }
  }

  return (
    <>
      <Button onClick={() => void start()} loading={busy}>
        启动股东现金估值研究
      </Button>
      <Button onClick={() => void start(undefined, true)} loading={busy}>
        从零新建研究（使用当日模型预算）
      </Button>
      {message && <p role="status">{message}</p>}
      <ParentCashTaskHistoryView
        key={revision}
        symbol={symbol}
        onContinue={(taskId, receipt, retryTerminal) =>
          start(taskId, false, receipt, retryTerminal)
        }
        busy={busy}
      />
    </>
  );
}

type Operation =
  "status" | "start" | "history" | "refresh" | "cancel" | "resume" | "finalize";
export function LiveOperatingResearchPanel({ symbol }: { symbol: string }) {
  const [opened, setOpened] = useState(false);
  const [publicResult, setPublicResult] =
    useState<PublicOperatingResearchResult>();
  const [publicError, setPublicError] = useState<string>();
  const [model, setModel] = useState<OperatingResearchModelStatus>();
  const [task, setTask] = useState<LiveOperatingResearchTask>();
  const [items, setItems] = useState<LiveOperatingResearchTask[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const lock = useRef(false);
  const generation = useRef(0);
  const publicReadEpoch = useRef(0);
  const [tracking, setTracking] = useState(true);
  useEffect(() => {
    generation.current += 1;
    setOpened(false);
    setTask(undefined);
    setItems([]);
    setPublicResult(undefined);
    setModel(undefined);
    setError(undefined);
    setTracking(true);
  }, [symbol]);
  // Poll only a task explicitly selected by the user. GET never starts research.
  useEffect(() => {
    if (
      !opened ||
      !tracking ||
      !task ||
      !["QUEUED", "RUNNING"].includes(task.status)
    )
      return;
    let disposed = false;
    const id = task.task_id;
    const timer = setTimeout(async () => {
      if (lock.current) return;
      try {
        const value = await api.operatingResearchTask(id);
        if (disposed) return;
        if (!validLiveTask(value, symbol) || value.task_id !== id)
          throw new Error("Invalid task identity");
        setTask(value);
      } catch (cause) {
        if (!disposed) {
          if (cause instanceof ApiError && cause.code === "LIVE_STATE_BUSY") {
            // Keep the last observed state; a publishing lock is not failure.
            setTask((current) =>
              current?.task_id === id ? { ...current } : current,
            );
            return;
          }
          setTracking(false);
          setError(
            "自动读取已暂停，后台任务状态未知；请刷新当前任务，不会重新调用模型。",
          );
        }
      }
    }, 3000);
    return () => {
      disposed = true;
      clearTimeout(timer);
    };
  }, [opened, tracking, task, symbol, busy]);
  async function perform(operation: Operation) {
    if (lock.current) return;
    if (
      (operation === "start" || operation === "resume") &&
      model?.status !== "READY"
    )
      return;
    if (
      ["refresh", "cancel", "resume", "finalize"].includes(operation) &&
      !task
    )
      return;
    lock.current = true;
    const requestGeneration = generation.current;
    setBusy(true);
    setError(undefined);
    try {
      if (operation === "status") {
        const publicEpoch = ++publicReadEpoch.current;
        setOpened(true);
        setPublicResult(undefined);
        setPublicError(undefined);
        // Economic replay can be slow; it must not lock task controls. Both
        // reads remain source-validated, and neither can start a model call.
        void api.operatingResearchCompany(symbol).then(
          (value) => {
            if (
              generation.current === requestGeneration &&
              publicReadEpoch.current === publicEpoch
            )
              setPublicResult(value);
          },
          () => {
            if (
              generation.current === requestGeneration &&
              publicReadEpoch.current === publicEpoch
            )
              setPublicError(
                "公开经营研究暂不可读取，不回退展示旧结果；可手动刷新重试。",
              );
          },
        );
        const result = await api.operatingResearchModelStatus();
        if (generation.current !== requestGeneration) return;
        if (
          ![
            "READY",
            "MODEL_AUTHORIZATION_REQUIRED",
            "MODEL_CREDENTIAL_REQUIRED",
          ].includes(result.status)
        )
          throw new Error("Invalid model status");
        if (
          result.status !== "MODEL_AUTHORIZATION_REQUIRED" &&
          (result.currency !== "CNY" ||
            !result.model_id ||
            result.max_run_cost == null ||
            !Number.isFinite(Number(result.max_run_cost)) ||
            result.daily_cost_limit == null ||
            !Number.isFinite(Number(result.daily_cost_limit)))
        )
          throw new Error("Invalid model cost configuration");
        setModel(result);
      } else if (operation === "history") {
        const result = await api.operatingResearchTasks(symbol);
        if (generation.current !== requestGeneration) return;
        if (
          !Array.isArray(result.items) ||
          (result.symbol && result.symbol !== symbol)
        )
          throw new Error("Invalid task history");
        setItems(result.items);
        const latest = result.items.find((row) => validLiveTask(row, symbol));
        if (latest) {
          setTask(latest);
          setTracking(true);
        }
      } else {
        const result =
          operation === "start"
            ? await api.createOperatingResearchTask({
                symbol,
                request_key:
                  "live_" +
                  Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) =>
                    x.toString(16).padStart(2, "0"),
                  ).join(""),
              })
            : operation === "refresh"
              ? await api.operatingResearchTask(task!.task_id)
              : operation === "cancel"
                ? await api.cancelOperatingResearchTask(task!.task_id)
                : operation === "finalize"
                  ? await api.finalizeOperatingResearchTask(task!.task_id)
                  : await api.resumeOperatingResearchTask(task!.task_id);
        if (generation.current !== requestGeneration) return;
        if (
          !validLiveTask(result, symbol) ||
          (operation !== "start" && result.task_id !== task!.task_id)
        )
          throw new Error("Invalid research task boundary");
        setTask(result);
        setTracking(true);
      }
    } catch (cause) {
      if (generation.current !== requestGeneration) return;
      setError(
        cause instanceof ApiError && cause.status === 401
          ? "任务操作需要本机授权；公开研究仍可查看，请解锁后手动重试。"
          : cause instanceof ApiError && cause.code === "FINALIZATION_PENDING"
            ? "工作进程已停止，状态落盘尚待完成；点击完成状态写入，不会调用模型。"
            : cause instanceof ApiError &&
                cause.code === "LIVE_EXECUTION_STILL_ACTIVE"
              ? "任务仍在运行，未启动重复调用；请继续读取状态。"
              : "经营研究操作未完成或响应边界无法核验，请手动重试。",
      );
      if (operation === "status") setModel(undefined);
    } finally {
      lock.current = false;
      setBusy(false);
    }
  }
  if (!opened)
    return <Button onClick={() => perform("status")}>新Agent经营研究</Button>;
  const ready = model?.status === "READY";
  const active = task?.status === "QUEUED" || task?.status === "RUNNING";
  return (
    <section aria-label="新Agent经营研究" style={{ marginBlock: 20 }}>
      <CompanyParentCashLaunch key={symbol} symbol={symbol} />
      <h3>新Agent经营研究 · {symbol}</h3>
      <p>
        打开此区仅读取模型状态与已生成公开研究，不发起模型调用；点击启动才可能产生新调用费用。运行中每3秒读取一次真实任务状态，失败时暂停读取；刷新页面后点击读取已有任务即可恢复跟踪，不重复启动研究。研究结果仍需复核，不审批、不下单。
      </p>
      <section aria-label="已生成的公开经营研究">
        <h4>已生成的公开经营研究</h4>
        {publicError && <Alert type="info" message={publicError} />}
        {publicResult && (
          <PublicOperatingResearchView value={publicResult} symbol={symbol} />
        )}
      </section>
      {error && <Alert type="info" message={error} />}
      <p>
        {ready
          ? "模型已就绪"
          : model?.status === "MODEL_AUTHORIZATION_REQUIRED"
            ? "模型接口、模型或调用配置尚未齐备，不能启动"
            : model?.status === "MODEL_CREDENTIAL_REQUIRED"
              ? "缺少模型凭据，不能启动"
              : "模型状态尚未核验，不能启动"}{" "}
        · 模型：{model?.model_id || "未提供"} · 单次预留上限（人民币元）：
        {model?.max_run_cost ?? "未提供"} · 每日费用上限（人民币元）：
        {model?.daily_cost_limit ?? "未提供"}
        （已授权每日人民币10元；费用按配置费率估算，非账单）
      </p>
      <Space wrap>
        <Button disabled={busy} onClick={() => perform("status")}>
          刷新模型状态
        </Button>
        <Button
          disabled={busy || !ready || active}
          onClick={() => perform("start")}
        >
          启动新研究
        </Button>
        <Button disabled={busy} onClick={() => perform("history")}>
          读取已有经营研究任务
        </Button>
        <Button disabled={busy || !task} onClick={() => perform("refresh")}>
          刷新当前任务
        </Button>
        <Button
          disabled={busy || !task || !active}
          onClick={() => perform("cancel")}
        >
          取消当前任务
        </Button>
        <Button
          disabled={
            busy ||
            !ready ||
            !task ||
            ["SUCCEEDED", "CANCELLED"].includes(task.status)
          }
          onClick={() => perform("resume")}
        >
          恢复当前任务
        </Button>
        <Button disabled={busy || !task} onClick={() => perform("finalize")}>
          完成状态写入（不调用模型）
        </Button>
      </Space>
      <ul>
        {items.map((row, i) => (
          <li key={i}>
            {validLiveTask(row, symbol) ? (
              <Button
                disabled={busy}
                onClick={() => {
                  setTask(row);
                  setTracking(true);
                  setError(undefined);
                }}
              >
                选择任务 {row.task_id} · {LABELS[row.status] || row.status}
              </Button>
            ) : (
              "任务身份或研究边界不符，不能选择"
            )}
          </li>
        ))}
      </ul>
      {task && <LiveOperatingResearchDraft task={task} />}
    </section>
  );
}
