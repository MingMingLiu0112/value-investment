import { afterEach, expect, it, vi } from "vitest";
vi.mock("../src/services/api", async (original) => ({
  ...(await original<typeof import("../src/services/api")>()),
  getLocalSessionToken: vi.fn(async () => "TEST_ONLY_SESSION"),
}));
import { longTermResearch } from "../src/services/longTermResearch";
afterEach(() => vi.unstubAllGlobals());
it("posts exact review and apply contracts with local authorization and preserves history fields", async () => {
  const fetcher = vi.fn(
    async () =>
      new Response(
        JSON.stringify({
          action: "no_order",
          items: [
            {
              update_plan: { status: "E1_READY" },
              e1_execution: { task_id: "TEST_ONLY" },
            },
          ],
        }),
        { status: 200 },
      ),
  );
  vi.stubGlobal("fetch", fetcher);
  await longTermResearch.reviewUpdate("000568");
  await longTermResearch.applyUpdate("000568", "TEST_ONLY_CHECK");
  const history = await longTermResearch.history("000568");
  expect(fetcher.mock.calls.map((call: any) => call[0])).toEqual([
    "/api/v1/value/long-term-research/000568/review-update",
    "/api/v1/value/long-term-research/000568/apply-update",
    "/api/v1/value/long-term-research/000568/history",
  ]);
  const calls = fetcher.mock.calls as unknown as [string, RequestInit][];
  expect(JSON.parse(calls[0][1].body as string)).toEqual({});
  expect(JSON.parse(calls[1][1].body as string)).toEqual({
    check_id: "TEST_ONLY_CHECK",
  });
  expect(new Headers(calls[1][1].headers).get("X-Local-Session")).toBe(
    "TEST_ONLY_SESSION",
  );
  expect(history.items[0].e1_execution?.task_id).toBe("TEST_ONLY");
});
