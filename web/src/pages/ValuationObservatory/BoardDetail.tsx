import React, { useCallback, useEffect, useState } from "react";
import { Drawer } from "antd";
import type { BoardObject, IndustryBoard } from "../../types/industryBoard";
import type { Detail, Series } from "../../types/valuationObservatory";
import { valuationObservation as api } from "../../services/valuationObservation";
import Trend from "./Trend";
import { applicabilityLabel, retrospectiveLabel, percent } from "./Board";
import { Dividends, Sources, show } from "./Presentation";
export function findObject(board: IndustryBoard, id: string, type: string) {
  return [
    ...board.indices,
    ...board.tiles.flatMap((t) => [t.industry, ...t.representatives]),
  ].find((o) => o.entity_id === id && o.entity_type === type);
}
export function boardSeries(
  object: BoardObject,
  snapshot: string,
  years: number,
  raw?: Series,
): Series {
  const stats = object.statistics ?? {};
  const valid = stats.reference_valid === true;
  const rawMatches =
    raw?.identity.snapshot_id === snapshot &&
    raw.identity.entity_id === object.entity_id &&
    raw.identity.entity_type === object.entity_type &&
    raw.identity.series_id === object.default_series_id;
  const byDate = new Map(
    (rawMatches ? raw!.points : []).map((p) => [p.date, p]),
  );
  return {
    applicability: object.applicability,
    retrospective_observation: object.retrospective_observation,
    historical_signal_eligible: object.historical_signal_eligible,
    identity: {
      snapshot_id: snapshot,
      entity_id: object.entity_id,
      entity_type: object.entity_type,
      series_id: object.default_series_id,
    },
    method: {
      ...object.method,
      window_years: years,
      band_mode: "CURRENT_WINDOW_FIXED",
      statistics_contract_version: stats.contract_version,
      research_mode_label: object.research_mode_label,
      research_scope: "静态研究用途，非动态风险结论",
      purpose: "当前修订口径下的回溯参照，不代表历史当时可得信号",
      action: "no_order",
    },
    coverage: {
      actual_start: stats.actual_start,
      actual_end: stats.actual_end,
      valid_positive_pe_points: stats.valid_weeks,
      expected_points: stats.expected_weeks,
      time_coverage: stats.coverage,
      reference_valid: stats.reference_valid,
    },
    summary: {
      latest_pe: object.current_pe,
      latest_point_date: object.latest_point_date,
      mean: valid ? stats.mean : null,
      stddev: valid ? stats.stddev : null,
      observed_band_coverage: stats.observed_band_coverage,
      comparison_trade_date: object.comparison_trade_date,
      observation_state: object.observation_state,
      lower: valid ? stats.lower : null,
      upper: valid ? stats.upper : null,
      percentile_midrank:
        object.percentile == null ? null : Number(object.percentile) / 100,
    },
    points: (object.points ?? []).map((p) => {
      const extra = byDate.get(p.date);
      return {
        ...p,
        member_count: p.member_count ?? extra?.member_count,
        profitable_count: p.profitable_count ?? extra?.profitable_count,
        loss_count: p.loss_count ?? extra?.loss_count,
        unknown_count: p.unknown_count ?? extra?.unknown_count,
        expected_member_count:
          p.expected_member_count ?? extra?.expected_member_count,
        actual_member_count:
          p.actual_member_count ?? extra?.actual_member_count,
        missing_members: p.missing_members ?? extra?.missing_members,
        market_cap: p.market_cap ?? extra?.market_cap ?? null,
        earnings_ttm: p.earnings_ttm ?? extra?.earnings_ttm ?? null,
        point_evidence_id: p.point_evidence_id ?? extra?.point_evidence_id,
        reason_code:
          p.reason_code ?? (p as unknown as { reason?: string }).reason,
        mean: null,
        lower: null,
        upper: null,
      };
    }),
  };
}
export const reasonLabels: Record<string, string> = {
  ADJUSTED_EARNINGS_REVIEW: "扣非盈利下降或转亏，需核查持续性",
  CASH_FLOW_REVIEW: "经营现金流与盈利表现需对照核查",
  PROFIT_BASIS_REVIEW: "归母与扣非利润方向背离，需核查一次性损益",
  RESTRUCTURING_REVIEW: "重大重组影响历史可比性",
  INVALID_CAPITAL_INPUT: "价格、市值或股本输入无效",
  INVALID_EARNINGS_INPUT: "利润输入无效",
  MISSING_OR_INVALID_PE: "PE缺失或数值无效",
  FULL_INDUSTRY_SERIES_MISSING: "完整行业序列缺失，代表股不能替代",
  ENTITY_NOT_IN_SNAPSHOT: "当前快照缺少该对象",
  SERIES_NOT_AVAILABLE: "当前对象序列不可用",
  CALENDAR_COVERAGE_UNVERIFIED: "交易日历覆盖尚未核验",
  LEGAL_HISTORY_START_UNKNOWN: "合法历史起点待核验",
  HISTORY_LESS_THAN_THREE_YEARS: "合法历史不足三年",
  EARNINGS_MEASURE_UNVERIFIED: "利润计算口径待核验",
  INVALID_PROFIT_PERIOD_EXCLUDED: "非法/未来利润期间已排除",
  SAME_DATE_PROFIT_CONFLICT: "同日同期间利润冲突待核",
  CURRENCY_OR_UNIT_CONFLICT: "币种/单位冲突",
  CURRENCY_OR_UNIT_UNVERIFIED: "币种或金额单位尚未核验",
  ORDINARY_SHARE_EARNINGS_UNVERIFIED: "普通股利润权益范围尚未核验",
  PIT_UNVERIFIED: "历史当时可得的数据版本尚未核验",
  EARNINGS_TIME_BASIS_UNVERIFIED: "利润可用时间口径尚未核验",
  CURRENT_POINT_STALE_OR_UNVERIFIED: "当前点已过期或时效未核验",
  REFERENCE_DISTORTED: "历史参考区间存在严重失真",
  DATA_QUALITY_UNVERIFIED: "数据质量尚未核验",
  FULL_HISTORICAL_INDUSTRY_UNVERIFIED: "完整历史行业成员口径尚未核验",
  FULL_INDUSTRY_COVERAGE_UNVERIFIED: "完整行业覆盖尚未核验",
  ZERO_OR_MISSING_STANDARD_DEVIATION: "标准差为零或缺失",
  NON_POSITIVE_LOWER_REFERENCE: "下参考线非正",
  NON_POSITIVE_EARNINGS: "当前 TTM 利润非正，PE 比较不适用",
  CAPITAL_OR_EARNINGS_SCOPE_CONFLICT: "资本或盈利口径冲突",
  CURRENT_TTM_PERIOD_OR_VALUE_MISSING: "当前 TTM 数值或对应财报期间缺失",
  SOURCE_REFS_MISSING: "缺少原始来源证据",
  SOURCE_OR_SERIES_MISSING: "缺少来源或估值序列",
  INSUFFICIENT_UNIQUE_PROFIT_PERIODS: "去重后的独立盈利期间不足",
  BUSINESS_COMPARABILITY_POLICY_UNAVAILABLE: "缺少有来源的经营可比性研究依据",
  FINANCIAL_CONTEXT_UNAVAILABLE: "财务背景尚未完成核验",
  CYCLICAL_OR_CAPITAL_INTENSIVE_REVIEW_REQUIRED:
    "静态政策提示：需核查盈利周期或资本密集特征及盈利持续性",
  CYCLICAL_EARNINGS_REVIEW_REQUIRED: "需核查盈利周期及盈利持续性",
  SPECIAL_RESEARCH_POLICY_REVIEW_REQUIRED:
    "静态政策提示：需核查特殊财务或业务口径",
  HISTORICAL_NON_POSITIVE_EARNINGS: "历史存在非正盈利期间",
  NEAR_BREAKEVEN_EARNINGS: "利润接近盈亏平衡，参考区间可能失真",
  LARGE_HISTORICAL_EARNINGS_RANGE: "历史正利润波动范围较大",
  PROFIT_PERIOD_REVISION_CONFLICT: "同一财报期存在利润修订差异",
  KNOWN_BUSINESS_CHANGE: "已有业务变化证据，需核查变化前后可比性",
  WINDOW_POSITION_CONFLICT: "不同合格窗口出现高低位判断冲突",
  SOURCE_BOUND_CURRENT_TTM: "当前 TTM 已绑定来源",
  UNIQUE_PERIOD_EARNINGS_HISTORY: "历史盈利按唯一财报期取样",
  SOURCED_RESEARCH_POLICY: "研究政策有来源依据",
  NON_PIT_SERIES: "非历史当时可得的数据版本",
  DATA_STALE: "数据过期，当前提醒停止",
  MISSING_CURRENT_PE: "缺少当前 PE",
  INSUFFICIENT_HISTORY: "历史样本不足",
  INSUFFICIENT_VALID_WEEKS: "有效周数不足",
  INSUFFICIENT_TIME_COVERAGE: "历史时间覆盖不足",
  NON_POSITIVE_LOWER_BOUND: "下参考线非正，参考区间不可用",
  ZERO_STDDEV: "标准差为零，参考区间不可用",
};
export const reasonText = (code: string) =>
  reasonLabels[code] ??
  (/^[A-Z][A-Z0-9_ :.-]+$/.test(code) ? `待核验原因（${code}）` : code);
export function ApplicabilityDetails({ object: o }: { object: BoardObject }) {
  const a = o.applicability;
  const d = a?.diagnostics ?? {};
  const windows =
    d.windows && typeof d.windows === "object"
      ? (d.windows as Record<string, Record<string, unknown>>)
      : {};
  const policy =
    d.warning_policy && typeof d.warning_policy === "object"
      ? (d.warning_policy as Record<string, unknown>)
      : {};
  const reasons = (codes: string[] | undefined, emptyLabel: string) =>
    codes?.length ? (
      <ul>
        {codes.map((code) => (
          <li key={code}>{reasonText(code)}</li>
        ))}
      </ul>
    ) : (
      <p>{codes ? emptyLabel : "尚未返回该项诊断"}</p>
    );
  return (
    <section aria-label="适用性与研究用途">
      <h3>
        {applicabilityLabel(o)} · {retrospectiveLabel(o)}
      </h3>
      <p>{a?.summary ?? "尚未返回适用性依据"}</p>
      {reasons(a?.reason_codes, "无触发警示")}
      <p>
        当前修订口径下的回溯参照，不代表历史当时可得信号。历史信号数据资格：
        {o.historical_signal_eligible === true
          ? "具备（不代表策略有效或胜率已验证）"
          : o.historical_signal_eligible === false
            ? "不具备"
            : "待核验"}
        。action=no_order。
      </p>
      <p>
        当前 PE {show(o.current_pe)} · 回溯分位 {percent(o.percentile)}；TTM
        利润历史位置 {percent(d.earnings_percentile)}
        （利润高分位不等于周期见顶）。
      </p>
      <p>
        当前 TTM {show(d.current_ttm)}；独立财报期{" "}
        {show(d.unique_profit_periods)}；非正盈利期{" "}
        {show(d.non_positive_periods)}；当前利润 / 历史正利润中位数{" "}
        {show(d.current_to_positive_median)}。
      </p>
      <details>
        <summary>已满足条件、风险因素和缺失证据</summary>
        <h4>已满足条件</h4>
        {reasons(a?.satisfied_conditions, "未返回已满足条件")}
        <h4>风险与政策提示</h4>
        {reasons(a?.risk_factors, "无触发警示")}
        <h4>缺失证据</h4>
        {reasons(a?.missing_evidence, "当前未列缺口（不代表未来确定）")}
        <h4>回溯观察限制</h4>
        {reasons(
          o.retrospective_observation?.reason_codes,
          "当前未列回溯限制（不代表历史信号资格）",
        )}
        <p>
          口径 {show(o.retrospective_observation?.basis)}；规则版本{" "}
          {show(a?.rule_version)}。
        </p>
        <Sources value={a?.evidence_refs} />
        <p>
          静态政策依据：{JSON.stringify(a?.policy_evidence_refs ?? [])}
          ；静态研究政策不构成当前风险事实。
        </p>
      </details>
      <details>
        <summary>窗口敏感性与工程警示参数</summary>
        {Object.keys(windows).length ? (
          <div className="vo-table">
            <table>
              <thead>
                <tr>
                  <th>窗口</th>
                  <th>统计达标</th>
                  <th>回溯可用</th>
                  <th>历史位置</th>
                  <th>详情</th>
                </tr>
              </thead>
              <tbody>
                {Object.entries(windows).map(([year, w]) => (
                  <tr key={year}>
                    <td>{year}年</td>
                    <td>
                      {w.reference_valid === true
                        ? "达标"
                        : w.reference_valid === false
                          ? "未达标"
                          : "待核验"}
                    </td>
                    <td>
                      {w.eligible === true
                        ? "可用"
                        : w.eligible === false
                          ? "不可用"
                          : "待核验"}
                    </td>
                    <td>
                      {(
                        {
                          BELOW_REFERENCE: "回溯低位",
                          ABOVE_REFERENCE: "回溯高位",
                          WITHIN_REFERENCE: "区间内",
                        } as Record<string, string>
                      )[String(w.state)] ?? "未形成有效位置"}
                    </td>
                    <td>{JSON.stringify(w)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <p>各窗口诊断尚未返回，不自动选择有利窗口。</p>
        )}
        <p>
          工程警示参数（不是黄阳原文公式或行业标准）：版本{" "}
          {show(policy.version)}；近零利润 / 正利润中位数阈值{" "}
          {show(policy.near_zero_to_median)}；最少独立财报期{" "}
          {show(policy.min_unique_profit_periods)}；正利润极值比阈值{" "}
          {show(policy.positive_profit_range_warning)}。
        </p>
        <p>
          已知业务变化（日期和来源按原始证据）：
          {JSON.stringify(d.business_changes ?? [])}
        </p>
        <Sources value={d.business_changes} />
        <details>
          <summary>原始诊断与证据引用</summary>
          <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {JSON.stringify(a, null, 2)}
          </pre>
        </details>
      </details>
    </section>
  );
}
export function boardCsv(s: Series) {
  const metadata = {
    ...s.identity,
    window_years: s.method.window_years,
    band_mode: s.method.band_mode,
    data_date: s.summary.latest_point_date,
    purpose: s.method.purpose,
    action: "no_order",
    applicability: s.applicability?.status ?? "UNKNOWN",
    applicability_summary: s.applicability?.summary,
    applicability_reasons: s.applicability?.reason_codes
      .map(reasonText)
      .join("；"),
    applicability_evidence: s.applicability?.evidence_refs,
    applicability_diagnostics: s.applicability?.diagnostics,
    applicability_rule_version: s.applicability?.rule_version,
    retrospective_observation: s.retrospective_observation,
    historical_signal_eligible: s.historical_signal_eligible,
    statistics: s.summary,
    coverage: s.coverage,
    method: s.method,
  };
  const columns = [
    "date",
    "pe",
    "market_cap",
    "earnings_ttm",
    "mean",
    "lower",
    "upper",
    "reason_code",
    "point_evidence_id",
  ] as const;
  const cell = (value: unknown) => {
    let text =
      value == null
        ? ""
        : typeof value === "object"
          ? JSON.stringify(value)
          : String(value);
    if (/^[=+@\t\r]/.test(text) || (/^-/.test(text) && !/^-[\d.]+$/.test(text)))
      text = "'" + text;
    return '"' + text.replace(/"/g, '""') + '"';
  };
  return (
    "\ufeff" +
    [
      [...Object.keys(metadata), ...columns],
      ...s.points.map((p) => [
        ...Object.values(metadata),
        ...columns.map((k) => p[k]),
      ]),
      ...(s.points.length
        ? []
        : [[...Object.values(metadata), ...columns.map(() => "")]]),
    ]
      .map((row) => row.map(cell).join(","))
      .join("\r\n")
  );
}
function downloadBoardSeries(s: Series) {
  const url = URL.createObjectURL(
    new Blob([boardCsv(s)], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = `valuation-${s.identity.entity_id.replace(/[^\w-]/g, "_")}-${s.method.window_years}y.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
export function IndustryMembership({
  object: o,
  series,
}: {
  object: BoardObject;
  series: Series;
}) {
  const m = o.membership;
  const b = o.current_basis ?? {};
  const json = (value: unknown) => (
    <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
      {value == null
        ? "未返回，不能视为无缺口"
        : JSON.stringify(value, null, 2)}
    </pre>
  );
  return (
    <details>
      <summary>展开行业成员、整体法输入与具体缺口</summary>
      <p>
        成员确定日期：{show(m?.snapshot_date)}；成员名单完整性：
        {m?.complete === true
          ? "完整（不等于各日数据覆盖完整）"
          : m?.complete === false
            ? "不完整"
            : "待核验"}
        。
      </p>
      <p>
        预期成员 {show(o.expected_member_count)}；实际取得成员{" "}
        {show(o.actual_member_count)}
        。当前成分回溯时，各历史点仅纳入当时已上市对象，不补造上市前行情。
      </p>
      <Sources value={m?.source_refs} />
      {m?.members?.length ? (
        <div className="vo-table">
          <table>
            <thead>
              <tr>
                <th>证券标识</th>
                <th>发行人标识</th>
                <th>上市起点</th>
              </tr>
            </thead>
            <tbody>
              {m.members.map((member, i) => (
                <tr key={`${member.entity_id}-${i}`}>
                  <td>{member.entity_id}</td>
                  <td>{show(member.issuer_id)}</td>
                  <td>{show(member.listed_from)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>成员名单尚未返回，不能将代表股视为完整行业。</p>
      )}
      <h4>整体法：PE = Σ市值 / ΣTTM利润</h4>
      <p>
        最新点 {show(o.latest_point_date)}：Σ市值 {show(b.market_cap)}；ΣTTM利润{" "}
        {show(b.earnings_ttm)}；后端 PE {show(o.current_pe)}
        。金额单位以来源方法为准，前端不重新计算。
      </p>
      <p>
        当前成员 {show(b.member_count)}；盈利 {show(b.profitable_count)}；亏损{" "}
        {show(b.loss_count)}；未知 {show(b.unknown_count)}
        。净额法计入亏损；剔亏法须单独注明范围，缺失利润不当作零。
      </p>
      <details>
        <summary>逐日聚合数值与覆盖</summary>
        <div className="vo-table">
          <table>
            <thead>
              <tr>
                <th>日期</th>
                <th>Σ市值</th>
                <th>ΣTTM利润</th>
                <th>PE</th>
                <th>成员</th>
                <th>盈利</th>
                <th>亏损</th>
                <th>未知</th>
                <th>实际/预期</th>
                <th>缺失成员/原因</th>
              </tr>
            </thead>
            <tbody>
              {series.points.map((p) => (
                <tr key={p.date}>
                  <td>{p.date}</td>
                  <td>{show(p.market_cap)}</td>
                  <td>{show(p.earnings_ttm)}</td>
                  <td>{show(p.pe)}</td>
                  <td>{show(p.member_count)}</td>
                  <td>{show(p.profitable_count)}</td>
                  <td>{show(p.loss_count)}</td>
                  <td>{show(p.unknown_count)}</td>
                  <td>
                    {show(p.actual_member_count)}/
                    {show(p.expected_member_count)}
                  </td>
                  <td>
                    {p.missing_members == null
                      ? "未返回"
                      : JSON.stringify(p.missing_members)}{" "}
                    {p.reason_code ? reasonText(p.reason_code) : ""}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {!series.points.length && <p>尚无聚合点，保留以下失败与缺口说明。</p>}
      </details>
      <h4>缺失成员</h4>
      {json(o.missing_members)}
      <h4>具体缺口 / 部分完成原因</h4>
      {json(o.gaps)}
      <h4>来源失败与恢复条件</h4>
      {json(o.source_failure)}
      <Sources value={o.source_failure} />
      {json(o.recovery_action)}
    </details>
  );
}
export function CurrentBasis({ object: o }: { object: BoardObject }) {
  const b = o.current_basis ?? {};
  const reports = Array.isArray(b.earnings_inputs)
    ? (b.earnings_inputs as Record<string, unknown>[])
    : [];
  const end = String(b.earnings_report_period ?? "");
  const annual = end.endsWith("12-31");
  const role = (r: Record<string, unknown>) =>
    r.report_period === end
      ? annual
        ? "全年归母利润"
        : "＋本年累计归母利润"
      : String(r.report_period).endsWith("12-31")
        ? "＋上年全年归母利润"
        : "－上年同期累计归母利润";
  return (
    <section>
      <h3>当前估值依据</h3>
      {o.pit === false && (
        <p
          role="note"
          style={{
            background: "#fff1d6",
            borderLeft: "4px solid #b86b18",
            padding: 12,
            fontWeight: 600,
          }}
        >
          当前修订的事后口径：使用供应商当前修订报表计算，不代表历史当时可得，不可用于历史信号验证。
        </p>
      )}
      <p>
        估值日期：{show(o.latest_point_date)}；比较交易日：
        {show(o.comparison_trade_date)}。
      </p>
      <dl>
        <dt>市值（人民币元）</dt>
        <dd>{show(b.market_cap)}</dd>
        <dt>收盘价（元/股）</dt>
        <dd>{show(b.close_price)}</dd>
        <dt>总股本（股）</dt>
        <dd>{show(b.total_shares)}</dd>
        <dt>归母 TTM 利润（人民币元）</dt>
        <dd>{show(b.earnings_ttm)}</dd>
        <dt>PE（倍）</dt>
        <dd>{show(o.current_pe)}</dd>
      </dl>
      <p>
        PE = 同口径市值 ÷
        归母TTM利润。金额与PE均直接读取后端；普通股权益及A/H资本口径以来源说明为准。
      </p>
      <h4>归母 TTM 桥接</h4>
      <p>
        {annual
          ? "采用已披露全年归母利润。"
          : "本年累计归母利润 ＋ 上年全年归母利润 － 上年同期累计归母利润。"}
      </p>
      {reports.length ? (
        <div className="vo-table">
          <table>
            <thead>
              <tr>
                <th>桥接角色</th>
                <th>报告期</th>
                <th>公告日</th>
                <th>归母利润（元）</th>
              </tr>
            </thead>
            <tbody>
              {reports.map((r, i) => (
                <tr key={i}>
                  <td>{role(r)}</td>
                  <td>{show(r.report_period)}</td>
                  <td>{show(r.notice_date)}</td>
                  <td>{show(r.parent_netprofit_cny)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p>当前来源未提供采用的财报明细，不能补造三份报告。</p>
      )}
      <p>
        公告日期不等于报告期末；只有日期时采用公告日之后的可用规则。财务质量：
        {o.financial_quality_status === "NOT_EVALUATED"
          ? "未完成评估"
          : show(o.financial_quality_status)}
        。
      </p>
      <Sources value={o.sources} />
    </section>
  );
}
export default function BoardDetail({
  object,
  snapshot,
  years: initialYears,
}: {
  object: BoardObject;
  snapshot: string;
  years: number;
}) {
  const [years, setYears] = useState(initialYears);
  const [view, setView] = useState({ object, snapshot, years: initialYears });
  const [raw, setRaw] = useState<Series>();
  const [detail, setDetail] = useState<Detail>();
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [evidence, setEvidence] = useState<Record<string, unknown>>();
  const [evidenceId, setEvidenceId] = useState("");
  useEffect(() => {
    if (years === initialYears) {
      setBusy(false);
      setError("");
      setView({ object, snapshot, years });
      return;
    }
    const c = new AbortController();
    setBusy(true);
    setError("");
    api
      .board(years, c.signal, snapshot)
      .then((b) => {
        if (c.signal.aborted) return;
        const o = findObject(b, object.entity_id, object.entity_type);
        if (!o || !b.snapshot_id || b.years !== years)
          throw Error("目标对象或窗口结果尚不可用");
        setView({ object: o, snapshot: b.snapshot_id, years });
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      })
      .finally(() => {
        if (!c.signal.aborted) setBusy(false);
      });
    return () => c.abort();
  }, [years, initialYears, object, snapshot]);
  useEffect(() => {
    setRaw(undefined);
    setDetail(undefined);
    if (!view.object.default_series_id) return;
    const c = new AbortController();
    api
      .entity(view.object, view.snapshot, c.signal)
      .then((d) => {
        if (
          !c.signal.aborted &&
          d.identity.snapshot_id === view.snapshot &&
          d.identity.entity_id === view.object.entity_id &&
          d.identity.entity_type === view.object.entity_type
        )
          setDetail(d);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    api
      .series(
        view.object,
        view.snapshot,
        view.object.default_series_id,
        view.years,
        "CURRENT_WINDOW_FIXED",
        c.signal,
      )
      .then((s) => {
        if (!c.signal.aborted) setRaw(s);
      })
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    return () => c.abort();
  }, [view]);
  useEffect(() => {
    setEvidence(undefined);
    if (!evidenceId) return;
    const c = new AbortController();
    api
      .evidence(evidenceId, c.signal)
      .then((e) => {
        if (!c.signal.aborted) setEvidence(e);
      })
      .catch((e) => {
        if (!c.signal.aborted) setEvidence({ error: String(e) });
      });
    return () => c.abort();
  }, [evidenceId]);
  const onEvidence = useCallback((id: string) => setEvidenceId(id), []);
  const s = boardSeries(view.object, view.snapshot, view.years, raw);
  const stats = view.object.statistics ?? {};
  return (
    <div className="vo">
      <label>
        历史窗口{" "}
        <select
          value={years}
          onChange={(e) => setYears(Number(e.target.value))}
        >
          {[3, 5, 8, 10].map((y) => (
            <option key={y} value={y}>
              {y}年
            </option>
          ))}
        </select>
      </label>
      {busy && <p>正在读取新窗口，当前仍显示 {view.years} 年结果。</p>}
      {error && <p role="alert">{error}</p>}
      <p>
        实际历史：{show(stats.actual_start)} 至 {show(stats.actual_end)} ·
        时间覆盖 {show(stats.coverage)} · 有效周 {show(stats.valid_weeks)} /
        应有周 {show(stats.expected_weeks)} · 最新点{" "}
        {show(view.object.latest_point_date)}
      </p>
      <p>
        截至当前的历史参考，当前点不计入样本。均值 {show(stats.mean)}；标准差{" "}
        {show(stats.stddev)}；分位 {show(view.object.percentile)}
        %。不代表历史当时信号或上涨概率。
      </p>
      {stats.reference_valid !== true && (
        <p>
          参考线未启用：
          {(view.object.reasons ?? []).join("；") || "统计门槛或输入口径待核"}。
        </p>
      )}
      <ApplicabilityDetails object={view.object} />
      {view.object.entity_type === "stock" ? (
        <CurrentBasis object={view.object} />
      ) : (
        <section>
          <h3>
            {view.object.entity_type === "industry"
              ? "行业独立估值与成员口径"
              : "指数来源与方法"}
          </h3>
          <p>{(view.object.reasons ?? []).map(reasonText).join("；")}</p>
          <p>
            成员方法：
            {view.object.method?.membership_basis ===
            "FIXED_AS_OF_RETROSPECTIVE"
              ? "当前成分回溯组合，非历史行业信号"
              : view.object.method?.membership_basis ===
                  "HISTORICAL_EFFECTIVE_MEMBERS"
                ? "历史生效成分，仍需独立核查 PIT"
                : show(view.object.method?.membership_basis)}
            ；覆盖 {show(view.object.method?.coverage_basis)}。
          </p>
          <p>
            整体法为 Σ市值 /
            ΣTTM利润，代表股不能代替完整行业；缺成员利润不能按零处理。供应商指标按自身公式解释，未核验不改名
            PE_TTM。
          </p>
          <Sources value={view.object.sources} />
          {view.object.entity_type === "industry" && (
            <IndustryMembership object={view.object} series={s} />
          )}
          <details>
            <summary>来源、成员、亏损处理及缺口原始说明</summary>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {JSON.stringify(
                {
                  method: view.object.method,
                  source_failure: view.object.source_failure,
                  coverage: view.object.coverage,
                },
                null,
                2,
              )}
            </pre>
          </details>
        </section>
      )}
      <Trend series={s} onEvidence={onEvidence} />
      <Trend series={s} field="market_cap" onEvidence={onEvidence} />
      <Trend series={s} field="earnings_ttm" onEvidence={onEvidence} />
      <button onClick={() => downloadBoardSeries(s)}>
        导出当前窗口数据与说明 CSV
      </button>
      <details>
        <summary>计算依据与运行步骤</summary>
        <p>
          行情与财报 → TTM桥接和PE → 计算与覆盖检查 → 历史位置与适用性 →
          回溯研究提醒；历史当时可得性另行检查，满足才可开展历史信号研究，否则保留回溯用途。以下只显示后端已返回的状态，未核验不视为完成。
        </p>
        <p>{(view.object.reasons ?? []).join("；")}</p>
        <p>财报及公告依据在点位证据中；供应商仅PE不能据此反推财报。</p>
        <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
          {JSON.stringify(
            {
              method: view.object.method,
              statistics: stats,
              pit: view.object.pit,
              applicability: view.object.applicability,
              retrospective_observation: view.object.retrospective_observation,
              historical_signal_eligible:
                view.object.historical_signal_eligible,
            },
            null,
            2,
          )}
        </pre>
      </details>
      {detail && view.object.entity_type === "stock" && (
        <Dividends detail={detail} />
      )}
      <details>
        <summary>逐点数据与证据</summary>
        <table>
          <tbody>
            {s.points.map((p) => (
              <tr key={p.date}>
                <td>{p.date}</td>
                <td>{p.pe ?? "不适用"}</td>
                <td>{p.reason_code}</td>
                <td>
                  {p.point_evidence_id && (
                    <button onClick={() => setEvidenceId(p.point_evidence_id!)}>
                      查看依据
                    </button>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </details>
      <Drawer
        open={!!evidenceId}
        onClose={() => setEvidenceId("")}
        title="点位证据"
        width={520}
      >
        <Sources value={evidence} />
        <p>{String(evidence?.explanation ?? "读取中或解释未提供")}</p>
        <details>
          <summary>原始事实与来源版本</summary>
          <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
            {JSON.stringify(evidence, null, 2)}
          </pre>
        </details>
      </Drawer>
    </div>
  );
}
