vi.mock("../src/components/Workbench", () => ({
  Workbench: ({ children }: any) => <div>{children}</div>,
}));
vi.mock("../src/services/api", () => ({
  getLocalSessionToken: vi.fn().mockResolvedValue("test-session"),
}));
import React from "react";
import { describe, it, expect, vi, afterEach } from "vitest";
const { renderToStaticMarkup } = require("react-dom/server");
import {
  request,
  valuationObservation,
} from "../src/services/valuationObservation";
import {
  segments,
  numeric,
  clickDate,
} from "../src/pages/ValuationObservatory/Trend";
import { Facts, matches } from "../src/pages/ValuationObservatory";
import type { Series } from "../src/types/valuationObservatory";
afterEach(() => vi.unstubAllGlobals());
describe("VO1 contracts", () => {
  it("rejects unsafe response envelopes", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: true,
        json: async () => ({
          action: "order",
          formal_eligibility: false,
          data: {},
        }),
      }),
    );
    await expect(request("overview")).rejects.toThrow("契约");
  });
  it("preserves server errors", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue({
        ok: false,
        status: 409,
        json: async () => ({
          action: "no_order",
          formal_eligibility: false,
          error: { message: "snapshot conflict" },
        }),
      }),
    );
    await expect(request("overview")).rejects.toThrow("snapshot conflict");
  });
  it("encodes entity identity and pins all query dimensions", async () => {
    const fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async () => ({
        action: "no_order",
        formal_eligibility: false,
        data: {},
      }),
    });
    vi.stubGlobal("fetch", fetch);
    await valuationObservation.series(
      { entity_type: "index", entity_id: "SSE:000001", name: "test" },
      "snap",
      "provider/pe",
      8,
      "ROLLING_ASOF",
    );
    expect(fetch.mock.calls[0][0]).toContain(
      "index/SSE%3A000001/series?snapshot_id=snap&series_id=provider%2Fpe&window_years=8&band_mode=ROLLING_ASOF",
    );
  });
  it("never turns missing values into zero or joins across gaps", () => {
    expect(numeric(null)).toBeNull();
    expect(numeric("Infinity")).toBeNull();
    expect(
      segments(
        [
          { date: "2025-01-01", pe: 12 },
          { date: "2025-01-02", pe: null },
          { date: "2025-01-03", pe: 15 },
        ],
        "pe",
      ).map((x) => x.length),
    ).toEqual([1, 1]);
  });
  it("rejects stock/index collisions and stale windows", () => {
    const s = {
      identity: {
        snapshot_id: "s",
        entity_type: "stock",
        entity_id: "000001",
        series_id: "p",
      },
      method: { window_years: 8, band_mode: "CURRENT_WINDOW_FIXED" },
      coverage: {},
      summary: {},
      points: [],
    } as Series;
    expect(
      matches(
        s,
        { entity_type: "index", entity_id: "000001", name: "x" },
        "s",
        "p",
        8,
        "CURRENT_WINDOW_FIXED",
      ),
    ).toBe(false);
    expect(
      matches(
        s,
        { entity_type: "stock", entity_id: "000001", name: "x" },
        "s",
        "p",
        3,
        "CURRENT_WINDOW_FIXED",
      ),
    ).toBe(false);
  });
  it("renders unknown distinctly from zero and source links safely", () => {
    expect(renderToStaticMarkup(<Facts value={null} />)).toContain("未知");
    expect(renderToStaticMarkup(<Facts value={0} />)).toContain("0");
    expect(
      renderToStaticMarkup(<Facts value="https://example.org/source" />),
    ).toContain('href="https://example.org/source"');
    expect(
      renderToStaticMarkup(<Facts value="javascript:alert(1)" />),
    ).not.toContain("href=");
  });
});

import {
  seriesCsv,
  Dividends,
  SeriesSummary,
} from "../src/pages/ValuationObservatory/Presentation";
import { getLocalSessionToken } from "../src/services/api";
it("uses original shared session helper for tasks", async () => {
  const fetch = vi.fn().mockResolvedValue({
    ok: true,
    json: async () => ({
      action: "no_order",
      formal_eligibility: false,
      data: {},
    }),
  });
  vi.stubGlobal("fetch", fetch);
  await request("tasks/t");
  expect(getLocalSessionToken).toHaveBeenCalled();
  expect(fetch.mock.calls[0][1].headers["X-Local-Session"]).toBe(
    "test-session",
  );
});
it("splits omitted calendar weeks and keeps adjacent ISO weeks", () => {
  expect(
    segments(
      [
        { date: "2025-01-03", pe: 1 },
        { date: "2025-01-17", pe: 2 },
      ],
      "pe",
    ).map((x) => x.length),
  ).toEqual([1, 1]);
  expect(
    segments(
      [
        { date: "2024-12-27", pe: 1 },
        { date: "2025-01-03", pe: 2 },
      ],
      "pe",
    ).map((x) => x.length),
  ).toEqual([2]);
});
it("maps string, business day and timestamp clicks to Shanghai dates", () => {
  expect(clickDate("2025-01-03")).toBe("2025-01-03");
  expect(clickDate({ year: 2025, month: 1, day: 3 })).toBe("2025-01-03");
  expect(clickDate(1735862400 as any)).toBe("2025-01-03");
});
it("exports decimal strings and null gaps without fabricating zeros", () => {
  const csv = seriesCsv({
    identity: {
      snapshot_id: "s",
      entity_type: "stock",
      entity_id: "SSE:1",
      series_id: "p",
    },
    method: { window_years: 8, band_mode: "ROLLING_ASOF" },
    coverage: {},
    summary: {},
    points: [
      { date: "2025-01-03", pe: null, reason_code: "=formula" },
      { date: "2025-01-10", pe: "12.3400" },
    ],
  });
  expect(csv).toContain("12.3400");
  expect(csv).toContain("'=formula");
  expect(csv).toContain('"2025-01-03",""');
});
it("separates reported dividends from absent verified events", () => {
  const html = renderToStaticMarkup(
    <Dividends
      detail={
        {
          implemented_dividend_events: [],
          reported_dividend_events: [
            { ex_date: "2025-01-03", cash_per_share: "0.5" },
          ],
          dividend_reason: "尚未核验",
        } as any
      }
    />,
  );
  expect(html).toContain("不代表零分红");
  expect(html).toContain("未核验，不计排名");
  expect(html).toContain("0.5");
});
