import React from "react";
import { beforeEach, expect, it, vi } from "vitest";
const { renderToStaticMarkup } = require("react-dom/server");

const hooks = vi.hoisted(() => ({
  values: [] as any[],
  cursor: 0,
  effects: [] as unknown[][],
}));
const calls = vi.hoisted(() => ({
  members: vi.fn(),
  membership: vi.fn(),
  check: vi.fn(),
  reviewUpdate: vi.fn(),
  applyUpdate: vi.fn(),
  history: vi.fn(),
  token: vi.fn(),
}));

vi.mock("react", async (importOriginal) => {
  const actual = await importOriginal<typeof import("react")>();
  return {
    ...actual,
    useState(initial: any) {
      const index = hooks.cursor++;
      if (!(index in hooks.values)) hooks.values[index] = initial;
      return [
        hooks.values[index],
        (next: any) => {
          hooks.values[index] =
            typeof next === "function" ? next(hooks.values[index]) : next;
        },
      ];
    },
    useRef(initial: any) {
      const index = hooks.cursor++;
      if (!(index in hooks.values)) hooks.values[index] = { current: initial };
      return hooks.values[index];
    },
    useEffect(effect: () => void, deps: unknown[]) {
      const index = hooks.cursor++;
      if (!hooks.effects[index]) {
        hooks.effects[index] = deps;
        effect();
      }
    },
  };
});
vi.mock("../src/services/api", async (importOriginal) => ({
  ...(await importOriginal<typeof import("../src/services/api")>()),
  getLocalSessionToken: calls.token,
}));
vi.mock("../src/services/longTermResearch", async (importOriginal) => ({
  ...(await importOriginal<
    typeof import("../src/services/longTermResearch")
  >()),
  longTermResearch: calls,
}));
vi.mock("../src/components/TransparentTaskControls", async (original) => ({
  ...(await original<
    typeof import("../src/components/TransparentTaskControls")
  >()),
  TransparentTaskControls: ({ symbol }: { symbol: string }) =>
    React.createElement(
      "div",
      { "data-task-controls": symbol },
      "既有任务控制",
    ),
}));

import { ApiError } from "../src/services/api";
import { LongTermResearchPanel } from "../src/components/LongTermResearchPanel";

const member = {
  symbol: "600887",
  name: "TEST_ONLY公司",
  status: "NOT_JOINED",
  reason: "",
  priority: 2,
  revision: 0,
  updated_at: null,
  action: "no_order",
};
const check = {
  check_id: "check-TEST_ONLY",
  symbol: member.symbol,
  checked_at: "2026-12-04T00:00:00Z",
  classification: "INITIAL_REVIEW",
  scope: "REGISTERED_EVIDENCE_ONLY",
  model_cost_cny: 0,
  modules: [
    {
      module_id: "E1",
      activity: "REPLAY_REGISTERED_SUCCESSOR",
      status: "NOT_STARTED",
    },
  ],
  research: {
    status: "SOURCE_BOUND_FIRST_INPUT_COMPILED",
    valuation: {
      bear_value: "11.123456",
      base_value: "22.2",
      bull_value: "33.3",
    },
    research_case: {
      thesis: "TEST_ONLY论点",
      counter_evidence: [{ text: "TEST_ONLY反证" }],
      next_events: [{ text: "TEST_ONLY下一事件" }],
    },
    research_as_of: "2026-12-04",
    financial_basis: "2025-12-31",
  },
  e1: {
    status: "SOURCE_BOUND_CONDITIONAL_SUCCESSOR",
    change_rationale: "TEST_ONLY修订",
    predecessor_valuation: { base_value: "20.0" },
    successor_valuation: { base_value: "22.2" },
  },
  historical_e1: {
    status: "TEST_ONLY_HISTORICAL",
    change_rationale: "TEST_ONLY旧理由",
  },
  price_review: {
    status: "BLOCKED",
    reason_codes: ["TEST_ONLY_F2_BLOCKED"],
    currentpricecomparison: false,
    conditional_draft: {
      condition_price_status: "TEST_ONLY_DRAFT",
      condition_price: "12.345678",
    },
  },
  previous_check_id: null,
  action: "no_order",
};

function panel(symbol?: string) {
  hooks.cursor = 0;
  return LongTermResearchPanel({ symbol });
}
function html(symbol?: string) {
  return renderToStaticMarkup(panel(symbol));
}
function nodes(value: any): any[] {
  if (Array.isArray(value)) return value.flatMap(nodes);
  if (!React.isValidElement(value)) return [];
  return [value, ...nodes((value as any).props.children)];
}
function button(label: string) {
  const found = nodes(panel()).find(
    (node) => node.type === "button" && node.props.children === label,
  );
  expect(found, label).toBeDefined();
  return found;
}

beforeEach(() => {
  hooks.values = [];
  hooks.cursor = 0;
  hooks.effects = [];
  for (const call of Object.values(calls)) call.mockReset();
  calls.members.mockResolvedValue({ action: "no_order", members: [member] });
  calls.history.mockResolvedValue({ action: "no_order", items: [] });
  calls.token.mockResolvedValue("TEST_ONLY_TOKEN");
});

it("loads the backend catalog and mounts existing task controls only when expanded", async () => {
  panel();
  expect(html()).toContain("正在读取长期跟踪目录");
  await Promise.resolve();
  expect(html()).toContain("TEST_ONLY公司");
  expect(html()).toContain("/decisions/600887?strategy=value");
  expect(html()).toContain("未加入");
  expect(html()).not.toContain("data-task-controls");
  button("重算已有修订／查看任务").props.onClick();
  expect(html()).toContain('data-task-controls="600887"');
  const controls = nodes(panel()).find(
    (node) => node.props.initialOperation === "RECOMPILE_REGISTERED_E1",
  );
  expect(controls).toBeDefined();
});

it("filters a company page from the backend catalog without a local symbol list", async () => {
  calls.members.mockResolvedValue({
    action: "no_order",
    members: [
      member,
      { ...member, symbol: "000568", name: "TEST_ONLY另一家公司" },
    ],
  });
  panel("600887");
  await Promise.resolve();
  expect(html("600887")).toContain("TEST_ONLY公司");
  expect(html("600887")).not.toContain("TEST_ONLY另一家公司");
  expect(html()).toContain("TEST_ONLY另一家公司");
  expect(calls.history).toHaveBeenCalledTimes(2);
});

it("submits membership with reason and revision once, then checks registered evidence", async () => {
  panel();
  await Promise.resolve();
  const reason = nodes(panel()).find(
    (node) => node.props["aria-label"] === "600887变更理由",
  );
  reason.props.onChange({ target: { value: "TEST_ONLY长期跟踪" } });
  calls.membership.mockResolvedValue({
    ...member,
    status: "ACTIVE",
    reason: "TEST_ONLY长期跟踪",
    revision: 1,
  });
  const join = button("加入跟踪");
  const first = join.props.onClick();
  join.props.onClick();
  expect(calls.membership).toHaveBeenCalledTimes(1);
  expect(button("加入跟踪").props.disabled).toBe(true);
  await first;
  expect(html()).toContain("持续跟踪");
  calls.check.mockResolvedValue(check);
  await button("核对已登记证据（¥0）").props.onClick();
  const shown = html();
  expect(shown).toContain("悲观 11.12 · 基准 22.20 · 乐观 33.30");
  expect(shown).toContain("11.123456");
  expect(shown).toContain("TEST_ONLY反证");
  expect(shown).toContain("TEST_ONLY修订");
  expect(shown).toContain("修订前：");
  expect(shown).toContain("TEST_ONLY旧理由");
  expect(shown).toContain("TEST_ONLY_F2_BLOCKED");
  expect(shown).toContain("仅重放已登记证据");
});

it("keeps catalog visible after one authorization warning", async () => {
  panel();
  await Promise.resolve();
  const reason = nodes(panel()).find(
    (node) => node.props["aria-label"] === "600887变更理由",
  );
  reason.props.onChange({ target: { value: "TEST_ONLY理由" } });
  calls.membership.mockRejectedValue(new ApiError(401, "AUTH_REQUIRED", null));
  await button("加入跟踪").props.onClick();
  expect(html()).toContain("本机研究会话未解锁或已过期");
  expect(html()).toContain("TEST_ONLY公司");
});

it("shows a long cold replay and marks failure without claiming an old check succeeded", async () => {
  calls.members.mockResolvedValue({
    action: "no_order",
    members: [{ ...member, status: "ACTIVE" }],
  });
  panel();
  await Promise.resolve();
  let rejectCheck!: (reason: unknown) => void;
  calls.check.mockReturnValue(
    new Promise((_, reject) => {
      rejectCheck = reject;
    }),
  );
  const pending = button("核对已登记证据（¥0）").props.onClick();
  expect(html()).toContain("正在冷重放已登记证据，可能超过一分钟");
  expect(button("核对已登记证据（¥0）").props.disabled).toBe(true);
  rejectCheck(new Error("TEST_ONLY_REPLAY_FAILED"));
  await pending;
  expect(html()).toContain("本次检查失败，未生成新的成功回执");
  expect(html()).not.toContain("TEST_ONLY_REPLAY_FAILED");
});

it("reads retained history without starting a check or mounting task controls", async () => {
  calls.history.mockResolvedValue({ action: "no_order", items: [check] });
  panel();
  await Promise.resolve();
  await Promise.resolve();
  expect(html()).toContain('id="long-term-research"');
  expect(html()).toContain("最新留存检查：首次核对");
  expect(html()).toContain("悲观 11.12 · 基准 22.20 · 乐观 33.30");
  expect(html()).toContain("F2 首要原因：TEST_ONLY_F2_BLOCKED");
  expect(html()).toContain("下一事件：TEST_ONLY下一事件");
  expect(html()).toContain("12.345678");
  expect(html()).toContain("不代表当前资料已更新");
  await button("查看历史").props.onClick();
  expect(calls.history).toHaveBeenCalledWith(member.symbol);
  expect(calls.check).not.toHaveBeenCalled();
  expect(html()).toContain("TEST_ONLY旧理由");
  expect(html()).not.toContain("data-task-controls");
});

it("refreshes only public history after an existing E1 task terminates", async () => {
  panel();
  await Promise.resolve();
  await Promise.resolve();
  button("重算已有修订／查看任务").props.onClick();
  const controls = nodes(panel()).find(
    (node) => node.props.initialOperation === "RECOMPILE_REGISTERED_E1",
  );
  calls.history.mockResolvedValue({ action: "no_order", items: [check] });
  controls.props.onTerminal();
  await Promise.resolve();
  await Promise.resolve();
  expect(calls.history).toHaveBeenCalledTimes(2);
  expect(calls.check).not.toHaveBeenCalled();
  expect(html()).toContain("请手动点“核对已登记证据”");
});

it("uses public GET and authorized POST with exact bodies", async () => {
  const { longTermResearch } = await vi.importActual<
    typeof import("../src/services/longTermResearch")
  >("../src/services/longTermResearch");
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ members: [member], action: "no_order" }),
    })
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ ...member, status: "ACTIVE", revision: 1 }),
    })
    .mockResolvedValueOnce({ ok: true, json: async () => check })
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ action: "no_order", items: [check] }),
    });
  vi.stubGlobal("fetch", fetcher);
  try {
    await longTermResearch.members();
    await longTermResearch.membership(
      member.symbol,
      "ACTIVE",
      "TEST_ONLY理由",
      2,
      0,
    );
    await longTermResearch.check(member.symbol);
    await longTermResearch.history(member.symbol);
    expect(fetcher.mock.calls[0][1].headers).toBeUndefined();
    expect(fetcher.mock.calls[0][1].credentials).toBe("same-origin");
    expect(fetcher.mock.calls[1][1].headers["X-Local-Session"]).toBe(
      "TEST_ONLY_TOKEN",
    );
    expect(JSON.parse(fetcher.mock.calls[1][1].body)).toEqual({
      status: "ACTIVE",
      reason: "TEST_ONLY理由",
      priority: 2,
      expected_revision: 0,
    });
    expect(fetcher.mock.calls[2][1].body).toBe("{}");
    expect(fetcher.mock.calls[3][1].headers).toBeUndefined();
    expect(calls.token).toHaveBeenCalledTimes(2);
  } finally {
    vi.unstubAllGlobals();
  }
});

it("rejects a membership response without no_order and shows only a safe reason", async () => {
  const { longTermResearch } = await vi.importActual<
    typeof import("../src/services/longTermResearch")
  >("../src/services/longTermResearch");
  const fetcher = vi
    .fn()
    .mockResolvedValueOnce({
      ok: true,
      json: async () => ({ ...member, action: undefined }),
    })
    .mockResolvedValueOnce({
      ok: false,
      status: 409,
      json: async () => ({
        action: "no_order",
        reason: "MEMBERSHIP_REVISION_CONFLICT",
      }),
    })
    .mockResolvedValueOnce({
      ok: false,
      status: 409,
      json: async () => ({ action: "no_order", reason: "C:\\secret\\stack" }),
    });
  vi.stubGlobal("fetch", fetcher);
  try {
    await expect(
      longTermResearch.membership(member.symbol, "ACTIVE", "TEST_ONLY", 2, 0),
    ).rejects.toThrow("边界不符");
    await expect(
      longTermResearch.membership(member.symbol, "ACTIVE", "TEST_ONLY", 2, 0),
    ).rejects.toMatchObject({ detail: "MEMBERSHIP_REVISION_CONFLICT" });
    await expect(
      longTermResearch.membership(member.symbol, "ACTIVE", "TEST_ONLY", 2, 0),
    ).rejects.toMatchObject({ detail: null });
  } finally {
    vi.unstubAllGlobals();
  }
});

it("opens public updates in existing task controls while preserving the separate E1 entry", async () => {
  panel();
  await Promise.resolve();
  button("更新本公司／查看任务").props.onClick();
  expect(
    nodes(panel()).some(
      (node) => node.props.initialOperation === "LONG_TERM_PUBLIC_UPDATE",
    ),
  ).toBe(true);
  expect(calls.check).not.toHaveBeenCalled();
  button("重算已有修订／查看任务").props.onClick();
  expect(
    nodes(panel()).some(
      (node) => node.props.initialOperation === "RECOMPILE_REGISTERED_E1",
    ),
  ).toBe(true);
  expect(
    nodes(panel()).some(
      (node) => node.props.initialOperation === "LONG_TERM_PUBLIC_UPDATE",
    ),
  ).toBe(false);
});

const E1_TASK_ID = "rt-" + "d".repeat(32);
function reviewCheck(status = "E1_READY") {
  return {
    ...check,
    scope: "REGISTERED_INPUT_AND_RETAINED_PUBLIC_UPDATE",
    modules: undefined,
    update_plan: {
      status,
      reason_codes: ["TEST_ONLY_EXISTING_REVISION"],
      changed_fields: ["assumption_binding"],
      update_binding: { path: "TEST_ONLY_UPDATE.json", sha256: "e".repeat(64) },
      public_update: {
        task_id: "rt-" + "f".repeat(32),
        classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
        scan_from: "2026-12-01",
        scan_to: "2026-12-06",
      },
      formal_eligibility: false,
    },
  };
}
async function settle() {
  for (let i = 0; i < 8; i++) await Promise.resolve();
}
async function activePanel() {
  calls.members.mockResolvedValue({
    action: "no_order",
    members: [{ ...member, status: "ACTIVE" }],
  });
  panel();
  await settle();
}
function e1Reply() {
  return {
    action: "no_order",
    check_id: check.check_id,
    task_id: E1_TASK_ID,
    reused: false,
    task: {
      task_id: E1_TASK_ID,
      symbol: member.symbol,
      operation: "RECOMPILE_REGISTERED_E1",
      status: "QUEUED",
      action: "no_order",
      formal_eligibility: false,
      new_llm_calls: 0,
      native_metadata: { new_llm_calls: 0, approval_changed: false },
    },
  };
}
it("reviews changes without starting E1 then applies only this check and opens the same task", async () => {
  await activePanel();
  calls.reviewUpdate.mockResolvedValue(reviewCheck());
  await button("复核变化并准备更新（¥0）").props.onClick();
  await settle();
  expect(calls.reviewUpdate).toHaveBeenCalledWith(member.symbol);
  expect(calls.applyUpdate).not.toHaveBeenCalled();
  expect(html()).toContain("已有来源绑定修订需重算");
  expect(html()).toContain("不代表公告材料性已通过");
  expect(html()).toContain("NEW_DISCLOSURES_REVIEW_REQUIRED");
  calls.applyUpdate.mockResolvedValue(e1Reply());
  const execute = button("执行本次E1更新（¥0）");
  execute.props.onClick();
  execute.props.onClick();
  await settle();
  expect(calls.applyUpdate).toHaveBeenCalledTimes(1);
  expect(calls.applyUpdate).toHaveBeenCalledWith(member.symbol, check.check_id);
  expect(nodes(panel()).some((n) => n.props.initialTaskId === E1_TASK_ID)).toBe(
    true,
  );
});
it("never exposes execution for non-ready plans, including evidence blocking", async () => {
  await activePanel();
  for (const status of [
    "NO_RECALCULATION",
    "F2_ONLY",
    "INPUT_REQUIRED",
    "BLOCKED",
  ]) {
    calls.reviewUpdate.mockResolvedValue(reviewCheck(status));
    await button("复核变化并准备更新（¥0）").props.onClick();
    await settle();
    expect(html()).toContain("TEST_ONLY_EXISTING_REVISION");
    expect(
      nodes(panel()).some(
        (n) => n.props.children === "执行本次E1更新（¥0）" && !n.props.disabled,
      ),
    ).toBe(false);
  }
  expect(calls.applyUpdate).not.toHaveBeenCalled();
});
it("recovers the history task without starting another E1", async () => {
  calls.history.mockResolvedValue({
    action: "no_order",
    items: [
      {
        ...reviewCheck(),
        e1_execution: { task_id: E1_TASK_ID, status: "SUCCESS" },
      },
    ],
  });
  await activePanel();
  const link = nodes(panel()).find(
    (n) =>
      Array.isArray(n.props.children) &&
      n.props.children.includes(E1_TASK_ID) &&
      n.type === "button",
  );
  link.props.onClick();
  expect(nodes(panel()).some((n) => n.props.initialTaskId === E1_TASK_ID)).toBe(
    true,
  );
  expect(calls.applyUpdate).not.toHaveBeenCalled();
});
it("rejects mismatched apply receipts and invalid review boundaries without mounting tasks", async () => {
  await activePanel();
  calls.reviewUpdate.mockResolvedValue(reviewCheck());
  await button("复核变化并准备更新（¥0）").props.onClick();
  await settle();
  calls.applyUpdate.mockResolvedValue({
    ...e1Reply(),
    check_id: "TEST_ONLY_WRONG",
  });
  await button("执行本次E1更新（¥0）").props.onClick();
  await settle();
  expect(nodes(panel()).some((n) => n.props.initialTaskId === E1_TASK_ID)).toBe(
    false,
  );
  calls.reviewUpdate.mockResolvedValue({
    ...reviewCheck(),
    update_plan: { ...reviewCheck().update_plan, formal_eligibility: true },
  });
  await button("复核变化并准备更新（¥0）").props.onClick();
  await settle();
  expect(button("执行本次E1更新（¥0）").props.disabled).toBe(true);
});

it.each(["NO_RECALCULATION", "F2_ONLY"])(
  "opens the already computed E1 from %s history without reapplying",
  async (status) => {
    const retained = reviewCheck(status);
    retained.update_plan.reason_codes = ["E1_ALREADY_COMPUTED_FOR_SAME_INPUT"];
    calls.history.mockResolvedValue({
      action: "no_order",
      items: [
        {
          ...retained,
          e1_execution: {
            task_id: E1_TASK_ID,
            status: "SUCCESS",
            currently_consumable: true,
          },
        },
      ],
    });
    await activePanel();
    expect(html()).toContain("E1_ALREADY_COMPUTED_FOR_SAME_INPUT");
    expect(
      nodes(panel()).some((n) => n.props.children === "执行本次E1更新（¥0）"),
    ).toBe(false);
    const link = nodes(panel()).find(
      (n) =>
        n.type === "button" &&
        Array.isArray(n.props.children) &&
        n.props.children.includes(E1_TASK_ID),
    );
    expect(link).toBeDefined();
    expect(link.props.disabled).toBeFalsy();
    link.props.onClick();
    expect(
      nodes(panel()).some((n) => n.props.initialTaskId === E1_TASK_ID),
    ).toBe(true);
    expect(calls.applyUpdate).not.toHaveBeenCalled();
    expect(calls.reviewUpdate).not.toHaveBeenCalled();
  },
);
