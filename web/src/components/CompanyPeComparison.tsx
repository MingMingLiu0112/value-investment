import { useEffect, useState } from "react";
import { Link } from "@umijs/max";
import { valuationObservation } from "../services/valuationObservation";
import type { IndustryBoard, BoardObject } from "../types/industryBoard";

const amount = (value: unknown) => {
  const n = Number(value);
  return value == null || !Number.isFinite(n)
    ? "未核验"
    : `${(n / 1e8).toFixed(2)}亿元`;
};
const decimal = (value: unknown, digits: number) => {
  const n = Number(value);
  return value == null || !Number.isFinite(n) ? "未核验" : n.toFixed(digits);
};

const label = (status?: string) =>
  (
    ({
      REFERENCE_OK: "可作历史参照",
      CAUTION: "谨慎参照",
      NOT_APPLICABLE: "PE不适用",
      UNKNOWN: "适用性待核",
    }) as Record<string, string>
  )[status ?? ""] ?? "待核";
export function CompanyPeComparison({ symbol }: { symbol: string }) {
  const params = new URLSearchParams(
    typeof window === "undefined" ? "" : window.location.search,
  );
  const pinned = params.get("pe_snapshot");
  const windowYears = Number(params.get("pe_window") ?? "8");
  const years = [3, 5, 8, 10].includes(windowYears) ? windowYears : 8;
  const [board, setBoard] = useState<IndustryBoard>();
  const [error, setError] = useState("");
  useEffect(() => {
    const c = new AbortController();
    valuationObservation
      .board(years, c.signal, pinned ?? undefined)
      .then(setBoard)
      .catch((e) => {
        if (!c.signal.aborted) setError(String(e));
      });
    return () => c.abort();
  }, [years, pinned]);
  const stock: BoardObject | undefined = board?.tiles
    .flatMap((t) => t.representatives)
    .find((x) => x.entity_id === symbol || x.entity_id.endsWith(`:${symbol}`));
  const actual = board?.snapshot_id;
  const matched = !!actual && (!pinned || pinned === actual);
  return (
    <section aria-label="历史PE与公司估值对照" className="workbench-surface">
      <h3>历史PE与公司估值对照</h3>
      {error && (
        <p role="alert">PE快照读取失败：{error}。公司研究仍可独立阅读。</p>
      )}
      {!board && !error && <p>读取已发布PE快照…</p>}
      {board && !matched && (
        <p role="alert">
          选定快照 {pinned} 与当前发布快照 {actual}{" "}
          不同。此处不以新版替代旧判断；请从观察台重新选择，或按旧快照查证。
        </p>
      )}
      {board && matched && !stock && (
        <p>此公司不在固定35股观察范围；原价值研究可继续。</p>
      )}
      {board && matched && stock && (
        <>
          <p>
            观察日 {board.as_of_trade_date ?? "未知"} · 快照 {actual} · {years}
            年窗口
          </p>
          <p>
            PE {decimal(stock.pe_ttm ?? stock.current_pe, 2)} · 历史分位{" "}
            {decimal(stock.percentile, 1)}% ·{" "}
            {label(stock.applicability?.status)}
          </p>
          <p>
            PE点位 {stock.latest_point_date ?? "日期未核验"} · 市值{" "}
            {amount(stock.current_basis?.market_cap)} ÷ 归母TTM{" "}
            {amount(stock.current_basis?.earnings_ttm)}
            。这是历史区间观察所用的市值和利润口径。
          </p>
          <p>
            盈利报告期{" "}
            {String(stock.current_basis?.earnings_report_period ?? "未核验")}
            ；股本 {decimal(stock.current_basis?.total_shares, 0)} 股。
            与下方F1估值日、F2报价日分别核对；不直接拿本PE点位推算当前折价。
          </p>
          <p>
            适用性依据：
            {stock.applicability?.summary ??
              stock.applicability?.reason_codes?.join("；") ??
              "缺来源"}
            。回溯位置：{stock.retrospective_observation?.state ?? "未取得"}
            ；严格历史资格：
            {stock.historical_signal_eligible ? "已核验" : "未核验"}。
          </p>
          <p>
            此PE是研究参照，不改变下方原生三情景、价格资格与人工批准。两者日期或口径不同，应分别复核。
          </p>
        </>
      )}
      <Link to="/strategy/value/valuation">返回行业估值观察</Link>
    </section>
  );
}
