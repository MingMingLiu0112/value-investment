import { chartTime, formatShanghaiChartTime } from "../../utils/chartTime";
import React, { useEffect, useRef, useState } from "react";
import {
  createChart,
  LineSeries,
  LineStyle,
  type Time,
} from "lightweight-charts";
import type { Point, Series } from "../../types/valuationObservatory";
export function numeric(value: unknown): number | null {
  if (value === null || value === undefined || value === "") return null;
  const n = Number(value);
  return Number.isFinite(n) ? n : null;
}
export const clickDate = (time: Time) =>
  formatShanghaiChartTime(time).slice(0, 10);
export function segments(points: Point[], field: keyof Point) {
  const sorted = [
    ...new Map(
      points
        .filter(
          (p) =>
            /^\d{4}-\d{2}-\d{2}$/.test(p.date) &&
            !Number.isNaN(Date.parse(p.date)),
        )
        .map((p) => [p.date, p]),
    ).values(),
  ].sort((a, b) => a.date.localeCompare(b.date));
  const groups: { time: Time; value: number }[][] = [];
  let current: { time: Time; value: number }[] = [];
  let priorWeek: number | undefined;
  for (const p of sorted) {
    const day = Date.parse(p.date + "T00:00:00Z") / 86400000;
    const week = Math.floor((day + 3) / 7);
    if (priorWeek !== undefined && week - priorWeek > 1) {
      if (current.length) groups.push(current);
      current = [];
    }
    priorWeek = week;
    const value = numeric(p[field]);
    if (value === null) {
      if (current.length) groups.push(current);
      current = [];
    } else current.push({ time: chartTime(p.date, "daily") as Time, value });
  }
  if (current.length) groups.push(current);
  return groups;
}
export const referenceStyles = {
  mean: { label: "历史均值", color: "#956328", lineStyle: LineStyle.Solid },
  lower: { label: "下参考线", color: "#397ca4", lineStyle: LineStyle.Dashed },
  upper: { label: "上参考线", color: "#8657a3", lineStyle: LineStyle.Dashed },
};
export default function Trend({
  series,
  onEvidence,
  field = "pe",
}: {
  series: Series;
  onEvidence: (id: string) => void;
  field?: "pe" | "market_cap" | "earnings_ttm";
}) {
  const hasData = segments(series.points, field).length > 0;
  const title = {
    pe: "市盈率 PE（倍）",
    market_cap: "市值（人民币元）",
    earnings_ttm: "TTM 归母利润（人民币元）",
  }[field];
  const ref = useRef<HTMLDivElement>(null);
  const [bands, setBands] = useState(true);
  const [reset, setReset] = useState(0);
  useEffect(() => {
    if (!hasData || !ref.current) return;
    const chart = createChart(ref.current, {
      height: 300,
      width: ref.current.clientWidth,
      layout: { textColor: "#71343b", background: { color: "#fffaf9" } },
      timeScale: { timeVisible: false },
    });
    const draw = (
      key: keyof Point,
      color: string,
      lineStyle: LineStyle = LineStyle.Solid,
    ) => {
      const groups = segments(series.points, key);
      for (const [index, group] of groups.entries()) {
        const line = chart.addSeries(LineSeries, {
          color,
          lineStyle,
          lineWidth: 2,
          pointMarkersVisible: group.length === 1,
          priceLineVisible: false,
          lastValueVisible: index === groups.length - 1,
          ...(field !== "pe"
            ? {
                priceFormat: {
                  type: "custom" as const,
                  minMove: 0.01,
                  formatter: (value: number) =>
                    `${(value / 100000000).toFixed(2)}亿`,
                },
              }
            : {}),
        });
        line.setData(group);
      }
    };
    draw(field, "#b4233a");
    if (field === "pe" && bands) {
      if (series.method.band_mode === "ROLLING_ASOF") {
        for (const key of ["mean", "lower", "upper"] as const) {
          const style = referenceStyles[key];
          draw(key, style.color, style.lineStyle);
        }
      } else {
        const line = chart.addSeries(LineSeries, {
          color: "transparent",
          lastValueVisible: false,
          priceLineVisible: false,
        });
        line.setData(segments(series.points, "pe").flat());
        for (const key of ["mean", "lower", "upper"] as const) {
          const price = numeric(series.summary[key]);
          if (price !== null)
            line.createPriceLine({
              price,
              color: referenceStyles[key].color,
              lineStyle: referenceStyles[key].lineStyle,
              lineWidth: 1,
              title: referenceStyles[key].label,
            });
        }
      }
    }
    const click = (p: { time?: Time }) => {
      const point = series.points.find(
        (x) => p.time !== undefined && x.date === clickDate(p.time),
      );
      if (point?.point_evidence_id) onEvidence(point.point_evidence_id);
    };
    chart.subscribeClick(click);
    const observer = new ResizeObserver(() =>
      chart.applyOptions({ width: ref.current?.clientWidth ?? 300 }),
    );
    observer.observe(ref.current);
    chart.timeScale().fitContent();
    return () => {
      observer.disconnect();
      chart.unsubscribeClick(click);
      chart.remove();
    };
  }, [series, field, bands, reset, onEvidence, hasData]);
  if (!hasData) {
    const reason =
      series.coverage[`${field}_reason`] ??
      series.summary[`${field}_reason`] ??
      (field === "pe"
        ? (series.summary.reason_code ??
          series.coverage.reason ??
          series.points.find((p) => p.reason_code)?.reason_code)
        : undefined) ??
      "当前来源未提供该字段的有效数值";
    return (
      <section aria-label={title}>
        <h3>{title}</h3>
        <p>暂无可核验数据：{String(reason)}。不填零、不插值。</p>
      </section>
    );
  }
  return (
    <section aria-label={title}>
      <h3>{title}</h3>
      <button onClick={() => setReset((x) => x + 1)}>复位缩放</button>
      {field === "pe" && (
        <label>
          <input
            type="checkbox"
            checked={bands}
            onChange={(e) => setBands(e.target.checked)}
          />
          参考线
        </label>
      )}
      <p>
        {field === "pe"
          ? "红色实线为 PE 原值。参考线为描述统计，不代表必然回归。"
          : "红线为对应金额，TTM 利润为报表累计值桥接结果。"}
        缺少整周观测时断线；不据此判定交易日历缺失。
      </p>
      {field === "pe" && bands && (
        <div className="vo-reference-legend" aria-label="参考线图例">
          {(Object.keys(referenceStyles) as (keyof typeof referenceStyles)[])
            .filter((key) =>
              series.method.band_mode === "ROLLING_ASOF"
                ? segments(series.points, key).length > 0
                : numeric(series.summary[key]) !== null,
            )
            .map((key) => (
              <span key={key}>
                <i
                  style={{
                    borderTop: `2px ${referenceStyles[key].lineStyle === LineStyle.Solid ? "solid" : "dashed"} ${referenceStyles[key].color}`,
                  }}
                />
                {referenceStyles[key].label}
              </span>
            ))}
        </div>
      )}
      <div ref={ref} data-valuation-chart={field} />
    </section>
  );
}
