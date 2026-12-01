import React from "react";
import { it, expect, vi } from "vitest";
const { renderToStaticMarkup } = require("react-dom/server");
vi.mock("../src/services/api", () => ({
  getLocalSessionToken: vi.fn().mockResolvedValue("session"),
}));
import seed from "../src/pages/ValuationObservatory/industry-identities.json";
import {
  IndustryCard,
  filteredTiles,
  percent,
} from "../src/pages/ValuationObservatory/Board";
import { boardSeries } from "../src/pages/ValuationObservatory/BoardDetail";
import type { IndustryTile, BoardObject } from "../src/types/industryBoard";
import { valuationObservation as api } from "../src/services/valuationObservation";
const tiles = seed as IndustryTile[];
it("preserves exactly 31 industries and 35 identities, four duals and no placeholder slots", () => {
  expect(tiles).toHaveLength(31);
  expect(tiles.flatMap((t) => t.representatives)).toHaveLength(35);
  expect(
    tiles
      .filter((t) => t.representatives.length === 2)
      .map((t) => t.industry_name),
  ).toEqual(["食品饮料", "公用事业", "银行", "电力设备"]);
  expect(tiles.filter((t) => t.representatives.length === 1)).toHaveLength(27);
  expect(
    tiles.find((t) => t.industry_name === "家用电器")!.representatives[0]
      .stock_code,
  ).toBe("000333");
  const html = renderToStaticMarkup(
    <IndustryCard
      tile={tiles[0]}
      favorites={[]}
      onStar={() => {}}
      onOpen={() => {}}
      onReason={() => {}}
      starBusy={false}
      years={8}
    />,
  );
  expect(html).toContain("海大集团");
  expect(html).not.toContain("第二只");
  expect(html).not.toContain("加载中");
});
it("does not treat missing data or static research mode as focus", () => {
  expect(filteredTiles(tiles, "", "focus", "stable", [])).toHaveLength(0);
  expect(filteredTiles(tiles, "", "data", "stable", [])).toHaveLength(31);
  expect(
    filteredTiles(tiles, "", "mine", "stable", [
      tiles[0].representatives[0].entity_id,
    ]),
  ).toHaveLength(1);
});
it("keeps industry result separate from representative valuation and supports coexisting alerts", () => {
  const stock = {
    ...tiles[0].representatives[0],
    current_pe: "10",
    percentile: "8",
    observation_state: "NOT_APPLICABLE",
    applicability: { status: "REFERENCE_OK", reason_codes: [] },
    retrospective_observation: {
      eligible: true,
      state: "BELOW_REFERENCE",
      basis: "CURRENT_REVISION_RETROSPECTIVE",
      attention_level: "REFERENCE_OK",
      reason_codes: [],
    },
    tags: [
      { code: "LOW", category: "VALUATION", label: "低位待研究" },
      { code: "CASH", category: "FUNDAMENTAL", label: "现金流待核" },
    ],
  } as BoardObject;
  const tile = { ...tiles[0], representatives: [stock] };
  const html = renderToStaticMarkup(
    <IndustryCard
      tile={tile}
      favorites={[]}
      onStar={() => {}}
      onOpen={() => {}}
      onReason={() => {}}
      starBusy={false}
      years={8}
    />,
  );
  expect(html).toContain("数据待补齐");
  expect(html).toContain("回溯低位观察");
  expect(html).toContain("现金流待核");
  expect(filteredTiles([tile], "", "low", "stable", [])).toHaveLength(1);
});
it("sorts percentile explicitly with missing values last and stable default", () => {
  const data = [
    { ...tiles[0], industry: { ...tiles[0].industry, percentile: null } },
    {
      ...tiles[1],
      industry: {
        ...tiles[1].industry,
        percentile: "20",
        data_status: "VALID",
      },
    },
  ];
  expect(filteredTiles(data, "", "all", "industry", [])[0].industry_id).toBe(
    tiles[1].industry_id,
  );
  expect(filteredTiles(data, "", "all", "stable", [])[0].industry_id).toBe(
    tiles[0].industry_id,
  );
  expect(percent("20")).toBe("20.0%");
});
it("uses board statistics not old raw-series bands and rejects other snapshot extras", () => {
  const object = {
    ...tiles[0].representatives[0],
    default_series_id: "p",
    statistics: { reference_valid: true, mean: "10", lower: "8", upper: "12" },
    points: [{ date: "2026-01-02", pe: "9" }],
  };
  const raw = {
    identity: {
      snapshot_id: "other",
      entity_id: object.entity_id,
      entity_type: "stock",
      series_id: "p",
    },
    summary: { mean: 999 },
    points: [{ date: "2026-01-02", pe: 999, market_cap: 123 }],
  } as any;
  const s = boardSeries(object, "s", 8, raw);
  expect(s.summary.mean).toBe("10");
  expect(s.points[0].pe).toBe("9");
  expect(s.points[0].market_cap).toBeNull();
  expect(s.points[0].mean).toBeNull();
});
it("hides invalid reference lines but retains real raw points", () => {
  const s = boardSeries(
    {
      ...tiles[0].representatives[0],
      statistics: { reference_valid: false, mean: "10" },
      points: [{ date: "2026-01-02", pe: "9" }],
    },
    "s",
    3,
  );
  expect(s.summary.mean).toBeNull();
  expect(s.points).toHaveLength(1);
});
it("reads board with selected window and persists exact favorite identity", async () => {
  const fetch = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      action: "no_order",
      formal_eligibility: false,
      data: { favorites: ["SW2021:L1:110000"] },
    }),
  });
  vi.stubGlobal("fetch", fetch);
  try {
    await api.board(5);
    expect(fetch.mock.calls[0][0]).toContain("board?window_years=5");
    await api.favorite("SW2021:L1:110000", true);
    expect(JSON.parse(fetch.mock.calls[1][1].body)).toEqual({
      entity_id: "SW2021:L1:110000",
      starred: true,
    });
    expect(fetch.mock.calls[1][1].headers["X-Local-Session"]).toBe("session");
  } finally {
    vi.unstubAllGlobals();
  }
});
import { taskRefreshSignal } from "../src/pages/ValuationObservatory/Board";
it("refresh signals are stable across heartbeats but change on publication and terminal transition", () => {
  const t = {
    task_id: "task",
    status: "RUNNING",
    operation: "REFRESH_ALL",
    allowed_actions: [],
  } as any;
  expect(taskRefreshSignal(t)).toBeNull();
  const published = { ...t, latest_published_snapshot_id: "a" };
  expect(taskRefreshSignal(published)).toBe(
    taskRefreshSignal({ ...published, current_step: "new step" }),
  );
  expect(
    taskRefreshSignal({ ...published, latest_published_snapshot_id: "b" }),
  ).not.toBe(taskRefreshSignal(published));
  expect(taskRefreshSignal({ ...published, status: "PARTIAL" })).not.toBe(
    taskRefreshSignal(published),
  );
  expect(taskRefreshSignal({ ...t, status: "FAILED" })).not.toBeNull();
});

import { readFileSync } from "node:fs";
import { CurrentBasis } from "../src/pages/ValuationObservatory/BoardDetail";
it("identity cache exactly matches canonical V2 config without any valuation data", () => {
  const config = JSON.parse(
    readFileSync(
      new URL("../../config/industry-representatives-v2.json", import.meta.url),
      "utf8",
    ).replace(/^\uFEFF/, ""),
  );
  const canonical = config.industries.map((t: any) => ({
    id: t.industry_id,
    name: t.industry_name,
    code: t.industry_code,
    index: t.industry_index_code,
    count: t.representatives.length,
    stocks: t.representatives.map((s: any) => ({
      id: s.stock_id,
      name: s.name,
      code: s.stock_code,
    })),
  }));
  expect(
    tiles.map((t) => ({
      id: t.industry_id,
      name: t.industry_name,
      code: t.industry_code,
      index: t.industry_index_code,
      count: t.representatives.length,
      stocks: t.representatives.map((s) => ({
        id: s.entity_id,
        name: s.name,
        code: s.stock_code,
      })),
    })),
  ).toEqual(canonical);
  const inspect = (o: any) => {
    if (!o || typeof o !== "object") return;
    for (const [k, v] of Object.entries(o)) {
      expect([
        "pe",
        "pe_ttm",
        "current_pe",
        "latest_pe",
        "percentile",
        "latest_price",
        "points",
        "mean",
        "lower",
        "upper",
      ]).not.toContain(k);
      inspect(v);
    }
  };
  inspect(seed);
});
it("shows current-basis three-report bridge and ex-post warning without fabricated arithmetic", () => {
  const o = {
    ...tiles[0].representatives[0],
    pit: false,
    current_pe: "12",
    current_basis: {
      market_cap: "1200",
      close_price: "12",
      total_shares: "100",
      earnings_ttm: "100",
      earnings_report_period: "2026-09-30",
      earnings_inputs: [
        {
          report_period: "2026-09-30",
          notice_date: "2026-10-28",
          parent_netprofit_cny: "80",
        },
        {
          report_period: "2025-12-31",
          notice_date: "2026-04-20",
          parent_netprofit_cny: "90",
        },
        {
          report_period: "2025-09-30",
          notice_date: "2025-10-29",
          parent_netprofit_cny: "70",
        },
      ],
    },
  };
  const html = renderToStaticMarkup(<CurrentBasis object={o} />);
  expect(html).toContain("不可用于历史信号验证");
  expect(html).toContain("2026-10-28");
  expect(html).toContain("2026-04-20");
  expect(html).toContain("2025-10-29");
  expect(html).toContain("－上年同期累计归母利润");
  expect(html).toContain("收盘价（元/股）");
  expect(html).toContain("1200");
});
it("annual current basis uses one report and does not invent missing statements", () => {
  const o = {
    ...tiles[0].representatives[0],
    current_basis: {
      earnings_report_period: "2025-12-31",
      earnings_inputs: [
        {
          report_period: "2025-12-31",
          notice_date: "2026-04-20",
          parent_netprofit_cny: "90",
        },
      ],
    },
  };
  const html = renderToStaticMarkup(<CurrentBasis object={o} />);
  expect(html).toContain("采用已披露全年归母利润");
  expect(html).not.toContain("－上年同期累计归母利润");
  expect((html.match(/<tr>/g) ?? []).length).toBe(2);
});
import {
  IndexMetrics,
  peDisplay,
} from "../src/pages/ValuationObservatory/Board";
it("renders actual cached long Decimal PE to two places on stock tiles and index strip while preserving raw inputs", () => {
  const raw = "25.86962614759822602846845774";
  const object = {
    ...tiles[0].representatives[0],
    current_pe: raw,
    pe_ttm: raw,
    percentile: "42.12",
    pit: false,
  };
  const html = renderToStaticMarkup(
    <IndustryCard
      tile={{ ...tiles[0], representatives: [object] }}
      favorites={[]}
      onStar={() => {}}
      onOpen={() => {}}
      onReason={() => {}}
      starBusy={false}
      years={8}
    />,
  );
  expect(html).toContain("25.87");
  expect(html).not.toContain(raw);
  expect(html).toContain("回溯分位");
  const index = renderToStaticMarkup(
    <IndexMetrics object={{ ...object, entity_type: "index" }} />,
  );
  expect(index).toContain("25.87");
  expect(index).not.toContain(raw);
  expect(index).toContain("回溯分位");
  expect(object.current_pe).toBe(raw);
  expect(boardSeries(object, "s", 8).summary.latest_pe).toBe(raw);
});
it("keeps missing or nonfinite card PE unavailable and rounds finite values for display only", () => {
  expect(peDisplay(null)).toBe("—");
  expect(peDisplay("Infinity")).toBe("—");
  expect(peDisplay("11.38314961881268416618107722")).toBe("11.38");
  expect(peDisplay("9.268149953350676455932924592")).toBe("9.27");
});
