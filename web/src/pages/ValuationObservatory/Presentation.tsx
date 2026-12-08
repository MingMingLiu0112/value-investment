import React from "react";
import type { Detail, Series } from "../../types/valuationObservatory";
export const show = (v: unknown) =>
  v === null || v === undefined || v === "" ? "未知" : String(v);
export const statusLabel = (v: unknown) =>
  ({
    AVAILABLE: "已有曲线",
    UNAVAILABLE: "暂不可用",
    SNAPSHOT_ONLY: "仅有快照",
    PARTIAL: "部分完成",
    EMPTY: "尚无数据",
    CURRENT: "与比较日一致",
    HISTORICAL_OR_UNVERIFIED: "历史值或时效未核验",
    QUEUED: "排队中",
    RUNNING: "运行中",
    SUCCESS: "完成",
    FAILED: "失败",
    CANCELLED: "已取消",
    BLOCKED: "受阻",
  })[String(v)] ?? show(v);
export function Sources({ value }: { value: unknown }) {
  const urls = new Set<string>();
  const scan = (v: unknown) => {
    if (typeof v === "string" && /^https?:\/\//.test(v)) urls.add(v);
    else if (Array.isArray(v)) v.forEach(scan);
    else if (v && typeof v === "object") Object.values(v).forEach(scan);
  };
  scan(value);
  return (
    <span>
      {urls.size
        ? [...urls].map((url, i) => (
            <a key={url} href={url} target="_blank" rel="noreferrer">
              原始来源 {i + 1}{" "}
            </a>
          ))
        : "来源链接未提供，可查看点位证据"}
    </span>
  );
}
export function CoverageSummary({
  coverage,
}: {
  coverage?: Record<string, unknown>;
}) {
  const c = coverage ?? {};
  return (
    <div className="vo-metrics">
      {[
        ["股票曲线", "stock"],
        ["行业曲线", "industry"],
        ["指数曲线", "index"],
      ].map(([label, k]) => (
        <div key={k}>
          <span>{label}</span>
          <strong>
            {show(c[k + "_curves_ready"])} / {show(c[k + "_curves_target"])}
          </strong>
        </div>
      ))}
      <div>
        <span>正股息可排名 / 未判定</span>
        <strong>
          {show(c.rankable_positive_count)} / {show(c.unresolved_count)}
        </strong>
        <small>排名候选范围：{show(c.ranking_candidate_count)}</small>
      </div>
    </div>
  );
}
export function SeriesSummary({ series: s }: { series: Series }) {
  return (
    <>
      <div className="vo-metrics">
        <div>
          <span>最近一次 PE</span>
          <strong>{show(s.summary.latest_pe)}</strong>
        </div>
        <div>
          <span>有效正 PE 周</span>
          <strong>{show(s.coverage.valid_positive_pe_points)}</strong>
        </div>
        <div>
          <span>历史分位（不是上涨概率）</span>
          <strong>
            {s.summary.percentile_midrank == null
              ? "不可用"
              : (Number(s.summary.percentile_midrank) * 100).toFixed(1) + "%"}
          </strong>
        </div>
      </div>
      <p>
        实际数据：{show(s.coverage.actual_start)} 至{" "}
        {show(s.coverage.actual_end)}；最新点：
        {show(s.summary.latest_point_date)}；比较交易日：
        {show(s.summary.comparison_trade_date)}。
      </p>
      <p>
        时效：{statusLabel(s.summary.freshness_status)}；滞后交易日：
        {show(s.summary.lag_trading_sessions)}。盈利期间：
        {show(s.method.earnings_measure)}。
      </p>
      <p>
        供应商报告值须按原方法解释，不代表历史 PIT 已核验。
        <Sources value={s.method.source_refs} />
      </p>
      {s.summary.mean == null && (
        <p>
          参考线暂不可用：有效样本、交易日历或覆盖门槛尚未满足；已取得原始点仍可查看。
        </p>
      )}
    </>
  );
}
export function Dividends({ detail: d }: { detail: Detail }) {
  const table = (events: unknown[] | undefined, empty: string) =>
    !events?.length ? (
      <p>{empty}</p>
    ) : (
      <div className="vo-table">
        <table>
          <thead>
            <tr>
              <th>除息日</th>
              <th>税前每股现金（元）</th>
              <th>实施状态</th>
              <th>类别</th>
              <th>来源</th>
            </tr>
          </thead>
          <tbody>
            {events.map((x, i) => {
              const e = x as Record<string, unknown>;
              return (
                <tr key={i}>
                  <td>{show(e.ex_date)}</td>
                  <td>{show(e.gross_cash_per_share ?? e.cash_per_share)}</td>
                  <td>{show(e.status ?? e.implementation_status)}</td>
                  <td>{show(e.distribution_kind)}</td>
                  <td>
                    <Sources value={e.source_refs} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    );
  return (
    <section>
      <h3>已核验实施分红</h3>
      {table(d.implemented_dividend_events, "暂无已核验事件，不代表零分红。")}
      <h3>供应商报告分红 · 未核验，不计排名</h3>
      <p>{d.dividend_reason ?? "实施原件、股份转换与完整性待核验。"}</p>
      {table(d.reported_dividend_events?.slice(0, 5), "暂无供应商事件。")}
      {(d.reported_dividend_events?.length ?? 0) > 5 && (
        <details>
          <summary>
            展开其余 {d.reported_dividend_events!.length - 5} 条（共{" "}
            {d.reported_dividend_events!.length} 条）
          </summary>
          {table(d.reported_dividend_events!.slice(5), "")}
        </details>
      )}
      <h3>未来计划 · 不计主股息率</h3>
      {table(d.planned_dividend_events, "暂无已知计划；不代表未来不分红。")}
    </section>
  );
}
export function seriesCsv(s: Series) {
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
  const cell = (v: unknown) => {
    let text = v == null ? "" : String(v);
    if (/^[=+@\t\r]/.test(text) || (/^-/.test(text) && !/^-[\d.]+$/.test(text)))
      text = "'" + text;
    return '"' + text.replace(/"/g, '""') + '"';
  };
  return (
    "\ufeff" +
    [
      [
        "snapshot_id",
        "entity_type",
        "entity_id",
        "series_id",
        "window_years",
        "band_mode",
        ...columns,
      ],
      ...s.points.map((p) => [
        s.identity.snapshot_id,
        s.identity.entity_type,
        s.identity.entity_id,
        s.identity.series_id,
        s.method.window_years,
        s.method.band_mode,
        ...columns.map((k) => p[k]),
      ]),
    ]
      .map((row) => row.map(cell).join(","))
      .join("\r\n")
  );
}
export function downloadSeries(s: Series) {
  const url = URL.createObjectURL(
    new Blob([seriesCsv(s)], { type: "text/csv;charset=utf-8" }),
  );
  const a = document.createElement("a");
  a.href = url;
  a.download = `valuation-${s.identity.entity_type}-${s.identity.entity_id.replace(/[^\w-]/g, "_")}.csv`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}
