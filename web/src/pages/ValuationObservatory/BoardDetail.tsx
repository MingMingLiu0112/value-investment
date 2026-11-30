import React, { useCallback, useEffect, useState } from "react";
import { Drawer } from "antd";
import type { BoardObject, IndustryBoard } from "../../types/industryBoard";
import type { Detail, Series } from "../../types/valuationObservatory";
import { valuationObservation as api } from "../../services/valuationObservation";
import Trend from "./Trend";
import { Dividends, Sources, downloadSeries, show } from "./Presentation";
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
    },
    coverage: {
      actual_start: stats.actual_start,
      actual_end: stats.actual_end,
      valid_positive_pe_points: stats.valid_weeks,
      expected_points: stats.expected_weeks,
    },
    summary: {
      latest_pe: object.current_pe,
      latest_point_date: object.latest_point_date,
      mean: valid ? stats.mean : null,
      lower: valid ? stats.lower : null,
      upper: valid ? stats.upper : null,
      percentile_midrank:
        object.percentile == null ? null : Number(object.percentile) / 100,
    },
    points: (object.points ?? []).map((p) => {
      const extra = byDate.get(p.date);
      return {
        ...p,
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
      .board(years, c.signal)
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
        有效周 {show(stats.valid_weeks)} / 应有周 {show(stats.expected_weeks)} ·
        最新点 {show(view.object.latest_point_date)}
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
      <CurrentBasis object={view.object} />
      <Trend series={s} onEvidence={onEvidence} />
      <Trend series={s} field="market_cap" onEvidence={onEvidence} />
      <Trend series={s} field="earnings_ttm" onEvidence={onEvidence} />
      <button disabled={!s.points.length} onClick={() => downloadSeries(s)}>
        导出当前真实序列 CSV
      </button>
      <details>
        <summary>计算依据与运行步骤</summary>
        <p>
          数据读取 → TTM → PE → 历史参考 →
          关注标识。以下只显示后端已返回的状态，未核验不视为完成。
        </p>
        <p>{(view.object.reasons ?? []).join("；")}</p>
        <p>财报及公告依据在点位证据中；供应商仅PE不能据此反推财报。</p>
        <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
          {JSON.stringify(
            {
              method: view.object.method,
              statistics: stats,
              pit: view.object.pit,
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
