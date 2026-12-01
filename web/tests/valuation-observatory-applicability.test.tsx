import React from "react";
import { it, expect, vi } from "vitest";
const { renderToStaticMarkup } = require("react-dom/server");
vi.mock("../src/services/api", () => ({ getLocalSessionToken: vi.fn() }));
import seed from "../src/pages/ValuationObservatory/industry-identities.json";
import {
  IndustryCard,
  filteredTiles,
  observationTone,
  retrospectiveState,
} from "../src/pages/ValuationObservatory/Board";
import {
  ApplicabilityDetails,
  boardSeries,
  boardCsv,
} from "../src/pages/ValuationObservatory/BoardDetail";
import Trend, {
  referenceStyles,
} from "../src/pages/ValuationObservatory/Trend";
import type { BoardObject, IndustryTile } from "../src/types/industryBoard";
const tile = (seed as IndustryTile[])[0];
const stock: BoardObject = {
  ...tile.representatives[0],
  current_pe: "9.123456789",
  percentile: "5",
  pit: false,
  observation_state: "NOT_APPLICABLE",
  historical_signal_eligible: false,
  applicability: {
    status: "REFERENCE_OK",
    reason_codes: [],
    diagnostics: {
      unique_profit_periods: 12,
      current_ttm: "1",
      earnings_percentile: "99",
      warning_policy: { near_zero_to_median: "0.05" },
    },
  },
  retrospective_observation: {
    eligible: true,
    state: "BELOW_REFERENCE",
    basis: "CURRENT_REVISION_RETROSPECTIVE",
    attention_level: "REFERENCE_OK",
    reason_codes: [],
  },
  statistics: {
    reference_valid: true,
    mean: "10",
    lower: "8",
    upper: "12",
    coverage: "0.95",
  },
  latest_point_date: "2026-11-30",
  points: [{ date: "2026-11-30", pe: "9.123456789", earnings_ttm: "1" }],
};
const card = (s: BoardObject, industry = tile.industry) =>
  renderToStaticMarkup(
    <IndustryCard
      tile={{ ...tile, industry, representatives: [s] }}
      favorites={[]}
      onOpen={() => {}}
      onStar={() => {}}
      onReason={() => {}}
      starBusy={false}
      years={8}
    />,
  );
it("separates retrospective low from strict historical qualification without mutating inputs", () => {
  expect(retrospectiveState(stock)).toBe("BELOW_REFERENCE");
  expect(observationTone(stock)).toBe("low");
  expect(
    filteredTiles(
      [{ ...tile, representatives: [stock] }],
      "",
      "low",
      "stable",
      [],
    ),
  ).toHaveLength(1);
  expect(stock.observation_state).toBe("NOT_APPLICABLE");
  const html = renderToStaticMarkup(<ApplicabilityDetails object={stock} />);
  expect(html).toContain("不具备");
  expect(html).toContain("回溯低位观察");
  expect(html).toContain("利润高分位不等于周期见顶");
});
it.each(["CAUTION", "UNKNOWN", "NOT_APPLICABLE"] as const)(
  "never paints %s low as blue opportunity",
  (status) => {
    const s = { ...stock, applicability: { ...stock.applicability!, status } };
    expect(observationTone(s)).not.toBe("low");
    expect(card(s)).not.toContain("tag-low");
    if (status === "NOT_APPLICABLE")
      expect(retrospectiveState(s)).toBeUndefined();
  },
);
it("keeps fundamental warnings visible even with reference-ok low, and absent new eligibility fails closed", () => {
  const s = {
    ...stock,
    tags: [
      { category: "FUNDAMENTAL" as const, code: "CASH", label: "现金流待核" },
    ],
  };
  expect(card(s)).toContain("现金流待核");
  expect(observationTone(s)).toBe("caution");
  expect(
    retrospectiveState({
      ...stock,
      retrospective_observation: undefined,
      observation_state: "BELOW_REFERENCE",
    }),
  ).toBeUndefined();
});
it("combines applicability and location on the same object, not different members", () => {
  const caution = {
    ...stock,
    entity_id: "other",
    applicability: { ...stock.applicability!, status: "CAUTION" as const },
    retrospective_observation: {
      ...stock.retrospective_observation!,
      state: "ABOVE_REFERENCE",
    },
  };
  const tiles = [{ ...tile, representatives: [stock, caution] }];
  expect(filteredTiles(tiles, "", "low", "stable", [], "CAUTION")).toHaveLength(
    0,
  );
  expect(
    filteredTiles(tiles, "", "high", "stable", [], "CAUTION"),
  ).toHaveLength(1);
});
it.each([
  ["PE_NOT_APPLICABLE", "亏损 / PE不适用"],
  ["DATA_STALE", "数据过期"],
  ["REQUEST_FAILED", "请求失败"],
  ["METHOD_UNVERIFIED", "供应商口径待核"],
  ["DATA_MISSING", "数据待补齐"],
])("distinguishes industry state %s", (data_status, label) => {
  expect(card(stock, { ...tile.industry, data_status })).toContain(label);
});
it("shows static research use in a compact expandable element and explains diagnostics", () => {
  expect(card({ ...stock, research_mode_label: "盈利周期观察" })).toContain(
    "静态研究用途：盈利周期观察</summary>",
  );
  const html = renderToStaticMarkup(
    <ApplicabilityDetails
      object={{
        ...stock,
        applicability: {
          ...stock.applicability!,
          status: "CAUTION",
          reason_codes: ["NEAR_BREAKEVEN_EARNINGS", "WINDOW_POSITION_CONFLICT"],
        },
      }}
    />,
  );
  expect(html).toContain("利润接近盈亏平衡");
  expect(html).toContain("不同合格窗口出现高低位判断冲突");
  expect(html).toContain("0.05");
});
it("exports authoritative top-level purpose, evidence, exact raw values, same snapshot and window", () => {
  const s = boardSeries(stock, "same-snapshot", 5);
  expect(s.historical_signal_eligible).toBe(false);
  expect(s.retrospective_observation).toEqual(stock.retrospective_observation);
  const csv = boardCsv(s);
  for (const value of [
    "same-snapshot",
    '"5"',
    "9.123456789",
    "REFERENCE_OK",
    "CURRENT_REVISION_RETROSPECTIVE",
    "historical_signal_eligible",
    "false",
    "no_order",
    "当前修订口径",
    "0.95",
  ])
    expect(csv).toContain(value);
  expect(
    boardCsv({
      ...s,
      points: [{ date: "2026-11-30", pe: null, reason_code: "=formula" }],
    }),
  ).toContain("'=formula");
});
it("uses the shared Chinese names, color and dash style for actual reference legends", () => {
  const html = renderToStaticMarkup(
    <Trend series={boardSeries(stock, "s", 8)} onEvidence={() => {}} />,
  );
  for (const style of Object.values(referenceStyles)) {
    expect(html).toContain(style.label);
  }
  expect(html).toContain("dashed");
  const absent = renderToStaticMarkup(
    <Trend
      series={boardSeries(
        { ...stock, statistics: { reference_valid: false } },
        "s",
        8,
      )}
      onEvidence={() => {}}
    />,
  );
  expect(absent).not.toContain("下参考线</span>");
});

it("exports missing-data explanations without inventing a dated zero point", () => {
  const s = boardSeries(
    {
      ...stock,
      points: [],
      current_pe: null,
      applicability: {
        status: "UNKNOWN",
        reason_codes: ["SOURCE_OR_SERIES_MISSING"],
      },
      retrospective_observation: {
        ...stock.retrospective_observation!,
        eligible: false,
        state: "NOT_APPLICABLE",
      },
    },
    "gap-snapshot",
    8,
  );
  const csv = boardCsv(s);
  expect(csv).toContain("gap-snapshot");
  expect(csv).toContain("缺少来源或估值序列");
  expect(csv.split("\r\n")).toHaveLength(2);
  expect(s.points).toHaveLength(0);
});

import { IndustryMembership } from "../src/pages/ValuationObservatory/BoardDetail";
it("distinguishes empty warnings, missing evidence and statistical vs retrospective window eligibility", () => {
  const object: BoardObject = {
    ...stock,
    applicability: {
      ...stock.applicability!,
      reason_codes: [],
      risk_factors: [],
      missing_evidence: [],
      satisfied_conditions: [],
      diagnostics: {
        windows: {
          "5": {
            reference_valid: true,
            eligible: false,
            state: "NOT_APPLICABLE",
          },
          "8": { eligible: true, state: "WITHIN_REFERENCE" },
        },
      },
    },
  };
  const html = renderToStaticMarkup(<ApplicabilityDetails object={object} />);
  expect(html).toContain("无触发警示");
  expect(html).toContain("当前未列缺口（不代表未来确定）");
  expect(html).toContain("未返回已满足条件");
  expect(html).toContain("<td>达标</td><td>不可用</td>");
  expect(html).toContain("<td>待核验</td><td>可用</td>");
  expect(html).not.toContain("未返回具体条目，不视为核验通过");
});
it("shows industry membership, raw aggregate counts and partial source failures without fabricating totals", () => {
  const object: BoardObject = {
    ...tile.industry,
    default_series_id: "group",
    membership: {
      snapshot_date: "2026-11-30",
      complete: true,
      members: [
        {
          entity_id: "SSE:1",
          issuer_id: "issuer-1",
          listed_from: "2010-01-01",
        },
      ],
      source_refs: ["https://example.org/members"],
    },
    expected_member_count: 2,
    actual_member_count: 1,
    missing_members: ["SSE:2"],
    gaps: [{ entity_id: "SSE:2", reason: "利润缺失" }],
    source_failure: {
      reason: "供应商超时",
      source_url: "https://example.org/failure",
    },
    points: [{ date: "2026-11-30", pe: null }],
  };
  const raw = {
    identity: {
      snapshot_id: "same",
      entity_id: object.entity_id,
      entity_type: "industry" as const,
      series_id: "group",
    },
    method: {},
    coverage: {},
    summary: {},
    points: [
      {
        date: "2026-11-30",
        pe: null,
        market_cap: "123.456",
        earnings_ttm: "-7",
        member_count: 2,
        profitable_count: 0,
        loss_count: 1,
        unknown_count: 1,
        missing_members: ["SSE:2"],
      },
    ],
  };
  const series = boardSeries(object, "same", 8, raw);
  const html = renderToStaticMarkup(
    <IndustryMembership object={object} series={series} />,
  );
  for (const value of [
    "issuer-1",
    "2010-01-01",
    "123.456",
    "-7",
    "SSE:2",
    "利润缺失",
    "供应商超时",
    "https://example.org/failure",
    "ΣTTM利润",
  ])
    expect(html).toContain(value);
  expect(series.points[0].unknown_count).toBe(1);
  expect(
    boardSeries(object, "different", 8, raw).points[0].unknown_count,
  ).toBeUndefined();
});
