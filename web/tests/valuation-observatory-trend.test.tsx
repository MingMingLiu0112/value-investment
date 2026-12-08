import React from "react";
import { it, expect } from "vitest";
const { renderToStaticMarkup } = require("react-dom/server");
import Trend from "../src/pages/ValuationObservatory/Trend";
import type { Series } from "../src/types/valuationObservatory";
const series: Series = {
  identity: {
    snapshot_id: "s",
    entity_type: "stock",
    entity_id: "SSE:1",
    series_id: "p",
  },
  method: {},
  summary: {},
  coverage: {},
  points: [
    {
      date: "2025-01-03",
      pe: "12",
      market_cap: null,
      earnings_ttm: null,
      point_evidence_id: "ev",
    },
  ],
};
it.each(["market_cap", "earnings_ttm"] as const)(
  "shows compact absence without chart container or controls for %s",
  (field) => {
    const html = renderToStaticMarkup(
      <Trend series={series} field={field} onEvidence={() => {}} />,
    );
    expect(html).toContain("人民币元");
    expect(html).toContain("当前来源未提供该字段的有效数值");
    expect(html).not.toContain("data-valuation-chart");
    expect(html).not.toContain("复位缩放");
    expect(html).not.toContain("均值");
  },
);
it.each(["market_cap", "earnings_ttm"] as const)(
  "retains zero and negative raw financial observations for %s",
  (field) => {
    const data = {
      ...series,
      points: [
        { ...series.points[0], [field]: field === "market_cap" ? "0" : "-10" },
      ],
    };
    const html = renderToStaticMarkup(
      <Trend series={data} field={field} onEvidence={() => {}} />,
    );
    expect(html).toContain(`data-valuation-chart="${field}"`);
    expect(html).toContain("人民币元");
    expect(html).not.toContain("均值");
    expect(html).not.toContain("参考线");
  },
);
it("retains PE controls and unit for valid PE", () => {
  const html = renderToStaticMarkup(
    <Trend series={series} onEvidence={() => {}} />,
  );
  expect(html).toContain("市盈率 PE（倍）");
  expect(html).toContain("参考线");
  expect(html).toContain('data-valuation-chart="pe"');
});
it("rejects nonfinite values and shows field-specific absence", () => {
  const data = {
    ...series,
    coverage: { market_cap_reason: "市值来源缺失" },
    points: [{ ...series.points[0], market_cap: "Infinity" }],
  };
  const html = renderToStaticMarkup(
    <Trend series={data} field="market_cap" onEvidence={() => {}} />,
  );
  expect(html).toContain("市值来源缺失");
  expect(html).not.toContain("data-valuation-chart");
});
