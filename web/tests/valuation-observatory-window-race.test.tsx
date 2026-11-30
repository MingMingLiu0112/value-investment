import React from "react";
import { beforeEach, expect, it, vi } from "vitest";
const h = vi.hoisted(() => ({
  states: [] as unknown[],
  effects: [] as { deps: unknown[]; cleanup?: () => void }[],
  pending: [] as (() => void)[],
  si: 0,
  ei: 0,
  dirty: false,
}));
vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();
  return {
    ...actual,
    useState: (initial: unknown) => {
      const i = h.si++;
      if (!(i in h.states)) h.states[i] = initial;
      return [
        h.states[i],
        (v: unknown) => {
          const next =
            typeof v === "function"
              ? (v as (old: unknown) => unknown)(h.states[i])
              : v;
          if (!Object.is(next, h.states[i])) {
            h.states[i] = next;
            h.dirty = true;
          }
        },
      ];
    },
    useCallback: (fn: unknown) => fn,
    useEffect: (fn: () => void | (() => void), deps: unknown[]) => {
      const i = h.ei++;
      const old = h.effects[i];
      if (!old || deps.some((d, j) => !Object.is(d, old.deps[j]))) {
        h.pending.push(() => {
          old?.cleanup?.();
          h.effects[i] = { deps, cleanup: fn() || undefined };
        });
      }
    },
  };
});
vi.mock("../src/services/valuationObservation", () => ({
  valuationObservation: {
    board: vi.fn(),
    entity: vi.fn(),
    series: vi.fn(),
    evidence: vi.fn(),
  },
}));
import BoardDetail from "../src/pages/ValuationObservatory/BoardDetail";
import { valuationObservation as api } from "../src/services/valuationObservation";
import type { BoardObject } from "../src/types/industryBoard";
const object: BoardObject = {
  entity_type: "stock",
  entity_id: "SSE:600036",
  name: "测试对象",
  points: [],
  statistics: {},
  data_status: "DATA_MISSING",
};
let tree: React.ReactNode;
function render() {
  for (let tries = 0; tries < 20; tries++) {
    h.dirty = false;
    h.si = 0;
    h.ei = 0;
    tree = BoardDetail({ object, snapshot: "original", years: 8 });
    h.pending.splice(0).forEach((fn) => fn());
    if (!h.dirty) return;
  }
  throw Error("render did not settle");
}
function nodes(n: React.ReactNode): React.ReactElement[] {
  if (Array.isArray(n)) return n.flatMap(nodes);
  if (!React.isValidElement(n)) return [];
  return [n, ...nodes((n.props as any).children)];
}
function text(n: React.ReactNode): string {
  if (Array.isArray(n)) return n.map(text).join("");
  if (React.isValidElement(n)) return text((n.props as any).children);
  return typeof n === "string" || typeof n === "number" ? String(n) : "";
}
function windowTo(years: number) {
  const select = nodes(tree).find((n) => n.type === "select")!;
  (select.props as any).onChange({ target: { value: String(years) } });
  render();
}
async function settle() {
  await Promise.resolve();
  await Promise.resolve();
  await Promise.resolve();
  render();
}
beforeEach(() => {
  h.effects.forEach((e) => e.cleanup?.());
  h.states = [];
  h.effects = [];
  h.pending = [];
  vi.clearAllMocks();
});
it("8 -> pending 3 -> 8 aborts the request and clears loading before it settles", async () => {
  let resolve!: (v: any) => void;
  vi.mocked(api.board).mockImplementation(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  render();
  windowTo(3);
  expect(text(tree)).toContain("正在读取新窗口");
  const signal = vi.mocked(api.board).mock.calls[0][1]!;
  windowTo(8);
  expect(signal.aborted).toBe(true);
  expect(text(tree)).not.toContain("正在读取新窗口");
  expect(api.board).toHaveBeenCalledTimes(1);
  resolve({
    snapshot_id: "late",
    years: 3,
    tiles: [{ industry: object, representatives: [] }],
    indices: [],
  });
  await settle();
  expect(text(tree)).not.toContain("正在读取新窗口");
  expect(
    (nodes(tree).find((n) => n.type === "select")!.props as any).value,
  ).toBe(8);
});
it("returning to cached 8 clears the failed 3-year error without another request", async () => {
  vi.mocked(api.board).mockRejectedValue(new Error("three-year failed"));
  render();
  windowTo(3);
  await settle();
  expect(text(tree)).toContain("three-year failed");
  windowTo(8);
  expect(text(tree)).not.toContain("three-year failed");
  expect(text(tree)).not.toContain("正在读取新窗口");
  expect(api.board).toHaveBeenCalledTimes(1);
});
