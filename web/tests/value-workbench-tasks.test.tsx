import React, { useEffect } from "react";
import { webcrypto } from "node:crypto";
import { afterEach, beforeEach, expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import type {
  ValueWorkbenchTask,
  PreparedWorkbenchOperation,
} from "../src/services/api";
const hooks = vi.hoisted(() => ({ values: [] as any[], cursor: 0 }));
const calls = vi.hoisted(() => ({
  start: vi.fn(),
  list: vi.fn(),
  read: vi.fn(),
  control: vi.fn(),
  history: vi.fn(),
  prepare: vi.fn(),
}));
vi.mock("react", async (original) => {
  const actual = await original<typeof import("react")>();
  return {
    ...actual,
    useEffect: vi.fn(),
    useState(initial: any) {
      const i = hooks.cursor++;
      if (!(i in hooks.values))
        hooks.values[i] = typeof initial === "function" ? initial() : initial;
      return [
        hooks.values[i],
        (next: any) => {
          hooks.values[i] =
            typeof next === "function" ? next(hooks.values[i]) : next;
        },
      ];
    },
    useRef(initial: any) {
      const i = hooks.cursor++;
      if (!(i in hooks.values)) hooks.values[i] = { current: initial };
      return hooks.values[i];
    },
  };
});
vi.mock("../src/services/api", async (original) => {
  const actual = await original<typeof import("../src/services/api")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      createValueWorkbenchTask: calls.start,
      valueWorkbenchTasks: calls.list,
      valueWorkbenchTask: calls.read,
      controlValueWorkbenchTask: calls.control,
      valueWorkbenchTaskHistory: calls.history,
      valueWorkbenchTaskInputs: calls.prepare,
    },
  };
});
import { api, ApiError } from "../src/services/api";
import {
  TransparentTaskControls,
  watchWorkbenchTask,
  readWorkbenchTask,
  preparedTaskPayload,
  TaskRunFeedback,
} from "../src/components/TransparentTaskControls";
const binding = { path: "TEST_ONLY_PUBLIC_ARTIFACT", sha256: "c".repeat(64) };
function preparedRows(): PreparedWorkbenchOperation[] {
  return [
    [
      "B",
      "FRESH_PUBLIC_SCAN",
      { network_authorized: false, max_per_channel: 50 },
    ],
    [
      "B",
      "REPLAY_SELECTION",
      { manifest_binding: binding, evaluation_at: "TEST_ONLY_TIME", limit: 50 },
    ],
    [
      "F1",
      "RECALCULATE_MAIN",
      { registry_binding: binding, spec_binding: binding },
    ],
    [
      "F1",
      "SIMULATE_ASSUMPTIONS",
      {
        registry_binding: binding,
        spec_binding: binding,
        scenario: "base",
        changes: [],
        rationale: "",
      },
    ],
    ["A", "VERIFY_EVIDENCE", { bundle_binding: binding }],
    ["G2", "REVIEW_NOTE", { target_binding: binding, opinion: "" }],
  ].map(([module_id, operation, payload]) => ({
    module_id: String(module_id),
    operation: String(operation),
    prepared_payload: payload as Record<string, unknown>,
    enabled: true,
    user_fields: [],
    network_authorization_required: operation === "FRESH_PUBLIC_SCAN",
  }));
}
const ID = "rt-" + "a".repeat(32),
  CHILD = "rt-" + "b".repeat(32);
function task(change: Partial<ValueWorkbenchTask> = {}): ValueWorkbenchTask {
  return {
    retry_allowed: ["FAILED", "BLOCKED", "CANCELLED"].includes(
      change.status || "QUEUED",
    ),
    task_id: ID,
    symbol: "000568",
    status: "QUEUED",
    operation: "FRESH_PUBLIC_SCAN",
    action: "no_order",
    formal_eligibility: false,
    new_llm_calls: 0,
    native_metadata: {
      schema_version: "transparent-task-v1",
      new_llm_calls: 0,
      approval_changed: false,
      execution: "NATIVE_ORIGIN_SERVICE",
    },
    completed_steps: 0,
    total_steps: 3,
    ...change,
  };
}
function render() {
  hooks.cursor = 0;
  return TransparentTaskControls({ symbol: "000568" });
}
function nodes(v: any): any[] {
  return Array.isArray(v)
    ? v.flatMap(nodes)
    : React.isValidElement(v)
      ? [v, ...nodes((v as any).props.children)]
      : [];
}
function button(label: string) {
  const n = nodes(render()).find(
    (n) => n.props.children === label && typeof n.props.onClick === "function",
  );
  expect(n, label).toBeDefined();
  return n;
}
async function click(label: string) {
  const n = button(label);
  expect(n.props.disabled).toBeFalsy();
  await n.props.onClick();
}
function authorize() {
  nodes(render())
    .find((n) => n.props.type === "checkbox")
    .props.onChange({ target: { checked: true } });
}
async function select(status = "FAILED", resume_required = false) {
  calls.list.mockResolvedValue({
    total: 1,
    has_more: false,
    offset: 0,
    limit: 20,
    symbol: "000568",
    action: "no_order",
    formal_eligibility: false,
    items: [task({ status, resume_required })],
  });
  await click("读取任务列表");
  const n = nodes(render()).find(
    (n) =>
      typeof n.props.onClick === "function" &&
      Array.isArray(n.props.children) &&
      n.props.children.includes(ID),
  );
  expect(n).toBeDefined();
  n.props.onClick();
}
beforeEach(() => {
  hooks.values = [];
  hooks.cursor = 0;
  for (const call of Object.values(calls)) call.mockReset();
  vi.stubGlobal("crypto", webcrypto);
  calls.prepare.mockResolvedValue({
    symbol: "000568",
    action: "no_order",
    formal_eligibility: false,
    tasks_started: 0,
    operations: preparedRows(),
  });
});
afterEach(() => {
  vi.useRealTimers();
  vi.unstubAllGlobals();
});
it("does not request on mount and requires explicit network authorization for a fresh public task", async () => {
  vi.useFakeTimers();
  render();
  await vi.advanceTimersByTimeAsync(30000);
  for (const call of Object.values(calls)) expect(call).not.toHaveBeenCalled();
  const n = button("执行所选操作");
  expect(n.props.disabled).toBe(true);
  await n.props.onClick();
  expect(calls.start).not.toHaveBeenCalled();
});
it("posts the actual route/native payload only once for duplicate clicks", async () => {
  await click("读取可执行操作与绑定");
  authorize();
  let complete!: (v: any) => void;
  calls.start.mockImplementation(
    () =>
      new Promise((resolve) => {
        complete = resolve;
      }),
  );
  const n = button("执行所选操作");
  const first = n.props.onClick();
  await n.props.onClick();
  expect(calls.start).toHaveBeenCalledTimes(1);
  expect(calls.start.mock.calls[0][0]).toMatchObject({
    module_id: "B",
    operation: "FRESH_PUBLIC_SCAN",
    symbol: "000568",
    payload: { network_authorized: true, max_per_channel: 10 },
  });
  expect(calls.start.mock.calls[0][0].request_key).toMatch(
    /^[A-Za-z0-9_]{8,80}$/,
  );
  complete(task());
  await first;
  expect(JSON.stringify(render())).toContain(ID);
});
it("reads history and existing task, retries to a new child and cancels through real controls", async () => {
  await select();
  calls.read.mockResolvedValue(task({ status: "FAILED" }));
  await click("刷新所选任务");
  expect(calls.read).toHaveBeenCalledWith(ID, undefined);
  calls.history.mockResolvedValue({
    task_id: ID,
    action: "no_order",
    formal_eligibility: false,
    history: [
      {
        record_binding: { path: "TEST_ONLY", sha256: "c".repeat(64) },
        record: { version: 1, status: "FAILED" },
      },
    ],
  });
  await click("查看所选任务历史");
  expect(calls.history).toHaveBeenCalledWith(ID);
  calls.control.mockResolvedValueOnce(
    task({ task_id: CHILD, status: "RUNNING" }),
  );
  await click("重试所选任务");
  expect(calls.control).toHaveBeenCalledWith(ID, "retry");
  calls.control.mockResolvedValueOnce(
    task({ task_id: CHILD, status: "CANCELLED" }),
  );
  await click("取消所选任务");
  expect(calls.control).toHaveBeenCalledWith(CHILD, "cancel");
});
it("resumes only when the service explicitly marks interrupted work, not ordinary failures", async () => {
  await select("FAILED");
  expect(button("恢复所选任务").props.disabled).toBe(true);
  await select("BLOCKED", true);
  expect(button("重试所选任务").props.disabled).toBe(true);
  calls.control.mockResolvedValue(task({ status: "QUEUED" }));
  await click("恢复所选任务");
  expect(calls.control).toHaveBeenCalledWith(ID, "resume");
});
it("isolates 401 from public research and rejects mismatched/unsafe task results", async () => {
  calls.list.mockRejectedValue(new ApiError(401, "AUTH_REQUIRED", null));
  await click("读取任务列表");
  expect(JSON.stringify(render())).toContain("仍可阅读公开研究");
  await click("读取可执行操作与绑定");
  authorize();
  calls.start.mockResolvedValue(task({ formal_eligibility: true as any }));
  await click("执行所选操作");
  expect(JSON.stringify(render())).not.toContain("所选任务：");
});
it("polls a selected real task without overlapping and stops on terminal state", async () => {
  vi.useFakeTimers();
  let complete!: (v: any) => void;
  calls.read
    .mockImplementationOnce(
      () =>
        new Promise((resolve) => {
          complete = resolve;
        }),
    )
    .mockResolvedValueOnce(task({ status: "SUCCESS" }));
  const value = vi.fn(),
    error = vi.fn(),
    stop = watchWorkbenchTask("000568", ID, value, error);
  expect(calls.read).not.toHaveBeenCalled();
  await vi.advanceTimersByTimeAsync(15000);
  expect(calls.read).toHaveBeenCalledTimes(1);
  complete(task({ status: "RUNNING" }));
  await vi.advanceTimersByTimeAsync(0);
  await vi.advanceTimersByTimeAsync(3000);
  await vi.advanceTimersByTimeAsync(30000);
  expect(value).toHaveBeenCalledTimes(2);
  expect(calls.read).toHaveBeenCalledTimes(2);
  expect(error).not.toHaveBeenCalled();
  expect(calls.start).not.toHaveBeenCalled();
  stop();
});
it("aborts and discards late polling after selection change or unmount", async () => {
  vi.useFakeTimers();
  let complete!: (v: any) => void;
  calls.read.mockImplementation(
    () =>
      new Promise((resolve) => {
        complete = resolve;
      }),
  );
  const value = vi.fn(),
    error = vi.fn(),
    stop = watchWorkbenchTask("000568", ID, value, error);
  await vi.advanceTimersByTimeAsync(3000);
  const signal = calls.read.mock.calls[0][1];
  stop();
  expect(signal.aborted).toBe(true);
  complete(task());
  await vi.advanceTimersByTimeAsync(30000);
  expect(value).not.toHaveBeenCalled();
  expect(error).not.toHaveBeenCalled();
});
it.each([
  () => Promise.reject(new ApiError(401, "AUTH_REQUIRED", null)),
  () => Promise.resolve(task({ symbol: "600519" })),
])("stops failed or misbound polling without auto-retry", async (read) => {
  vi.useFakeTimers();
  calls.read.mockImplementation(read);
  const value = vi.fn(),
    error = vi.fn(),
    stop = watchWorkbenchTask("000568", ID, value, error);
  await vi.advanceTimersByTimeAsync(60000);
  expect(error).toHaveBeenCalledTimes(1);
  expect(calls.read).toHaveBeenCalledTimes(1);
  expect(value).not.toHaveBeenCalled();
  stop();
});
it("keeps unsupported actions disabled with exact reasons, and cleans up tracking on dependencies", () => {
  const source = readFileSync(
    "src/components/TransparentTaskControls.tsx",
    "utf8",
  );
  expect(source).toContain("return watchWorkbenchTask");
  expect(source).toMatch(/task\?\.status,\s*following,\s*busy/);
  expect(source).toContain("服务端自动选择并核验来源");
  expect(source).toContain("追加人工复核意见（非批准）");
  expect(source).not.toContain("operating-research");
  expect(source).not.toContain("localStorage");
});

it.each(["REPLAY_SELECTION", "RECALCULATE_MAIN", "VERIFY_EVIDENCE"])(
  "posts prepared %s inputs without asking for raw paths or hashes",
  async (operation) => {
    await click("读取可执行操作与绑定");
    nodes(render())
      .find((n) => n.type === "select")
      .props.onChange({ target: { value: operation } });
    calls.start.mockResolvedValue(task({ status: "SUCCESS", operation }));
    await click("执行所选操作");
    expect(calls.start.mock.calls[0][0]).toMatchObject({
      symbol: "000568",
      operation,
      payload: preparedRows().find((row) => row.operation === operation)!
        .prepared_payload,
    });
  },
);
it("keeps source bindings immutable when constructing explicit scenario simulation or review opinion", () => {
  const options = {
    network: false,
    limit: 10,
    scenario: "bear",
    field: "annual.2.target_payout_ratio",
    value: "0.10",
    rationale: "TEST_ONLY_SOURCE_ANCHOR",
    opinion: "TEST_ONLY_REVIEW",
  };
  const sim = preparedRows().find(
    (row) => row.operation === "SIMULATE_ASSUMPTIONS",
  )!;
  const result = preparedTaskPayload(sim, options);
  expect(result).toMatchObject({
    registry_binding: binding,
    spec_binding: binding,
    scenario: "bear",
    changes: [{ field: "annual.2.target_payout_ratio", value: "0.10" }],
    rationale: "TEST_ONLY_SOURCE_ANCHOR",
  });
  expect(sim.prepared_payload?.changes).toEqual([]);
  const review = preparedRows().find((row) => row.operation === "REVIEW_NOTE")!;
  expect(preparedTaskPayload(review, options)).toEqual({
    target_binding: binding,
    opinion: "TEST_ONLY_REVIEW",
  });
  expect(review.prepared_payload?.opinion).toBe("");
});
it("disables unavailable preparation with the precise native reason and blocks unwhitelisted simulation", async () => {
  calls.prepare.mockResolvedValue({
    symbol: "000568",
    action: "no_order",
    formal_eligibility: false,
    tasks_started: 0,
    operations: [
      {
        ...preparedRows()[0],
        enabled: false,
        reason: "REGISTERED_SCAN_MISSING",
        prepared_payload: null,
      },
    ],
  });
  await click("读取可执行操作与绑定");
  authorize();
  expect(button("执行所选操作").props.disabled).toBe(true);
  expect(JSON.stringify(render())).toContain("REGISTERED_SCAN_MISSING");
  const sim = preparedRows().find(
    (row) => row.operation === "SIMULATE_ASSUMPTIONS",
  )!;
  expect(() =>
    preparedTaskPayload(sim, {
      network: false,
      limit: 10,
      scenario: "base",
      field: "source.cash",
      value: "1",
      rationale: "TEST_ONLY",
      opinion: "",
    }),
  ).toThrow("白名单");
});

it("submits explicit Chinese-form simulation values against the server baseline without source/hash inputs", async () => {
  await click("读取可执行操作与绑定");
  nodes(render())
    .find((n) => n.type === "select")
    .props.onChange({ target: { value: "SIMULATE_ASSUMPTIONS" } });
  expect(button("执行所选操作").props.disabled).toBe(true);
  nodes(render())
    .find((n) => n.type === "input" && n.props.placeholder === "填写明确小数")
    .props.onChange({ target: { value: "0.10" } });
  nodes(render())
    .find((n) => n.type === "textarea")
    .props.onChange({ target: { value: "TEST_ONLY_SCENARIO_REASON" } });
  calls.start.mockResolvedValue(
    task({ status: "SUCCESS", operation: "SIMULATE_ASSUMPTIONS" }),
  );
  await click("执行所选操作");
  const request = calls.start.mock.calls[0][0];
  expect(request).toMatchObject({
    module_id: "F1",
    operation: "SIMULATE_ASSUMPTIONS",
    payload: {
      registry_binding: binding,
      spec_binding: binding,
      scenario: "bear",
      changes: [{ field: "cost_of_equity", value: "0.10" }],
      rationale: "TEST_ONLY_SCENARIO_REASON",
    },
  });
  expect(Object.keys(request)).not.toContain("approved");
});
it("posts a review opinion bound by the server without editable actor or approval", async () => {
  await click("读取可执行操作与绑定");
  nodes(render())
    .find((n) => n.type === "select")
    .props.onChange({ target: { value: "REVIEW_NOTE" } });
  nodes(render())
    .find((n) => n.type === "textarea")
    .props.onChange({ target: { value: "TEST_ONLY_COMMENT_NOT_APPROVAL" } });
  calls.start.mockResolvedValue(
    task({ status: "SUCCESS", operation: "REVIEW_NOTE" }),
  );
  await click("执行所选操作");
  expect(calls.start.mock.calls[0][0].payload).toEqual({
    target_binding: binding,
    opinion: "TEST_ONLY_COMMENT_NOT_APPROVAL",
  });
  expect(Object.keys(calls.start.mock.calls[0][0])).not.toContain(
    "actor_context",
  );
  expect(JSON.stringify(render())).not.toContain("已批准");
});

it("renders actual server feedback and leaves unknown clocks/identities unknown without fake progress", () => {
  const { renderToStaticMarkup } = require("react-dom/server");
  const known = task({
    module_id: "F1",
    module_version: "TEST_ONLY_VERSION",
    run_id: "TEST_ONLY_RUN",
    input_binding: { path: "TEST_ONLY", sha256: "d".repeat(64) },
    started_at: "TEST_ONLY_START",
    finished_at: "TEST_ONLY_END",
    duration_seconds: 12.5,
    current_step: "VERIFY_OUTPUT",
    retry_allowed: false,
  });
  const html = renderToStaticMarkup(<TaskRunFeedback task={known} />);
  for (const text of [
    "F1",
    "TEST_ONLY_VERSION",
    "TEST_ONLY_RUN",
    "TEST_ONLY_START",
    "TEST_ONLY_END",
    "12.5",
    "VERIFY_OUTPUT",
    "服务端不允许",
  ])
    expect(html).toContain(text);
  const missing = renderToStaticMarkup(<TaskRunFeedback task={task()} />);
  expect(missing).toContain("未提供");
  expect(missing).toContain("未开始");
  expect(missing).not.toContain("100%");
  expect(
    renderToStaticMarkup(
      <TaskRunFeedback
        task={task({
          current_validation: "UNASSESSABLE",
          current_validation_reason: "TEST_ONLY_SOURCE_CHANGED",
        })}
      />,
    ),
  ).toContain("不能当作当前有效成果");
});

it("defaults to bounded automatic refresh when the backend advertises it", async () => {
  const auto: PreparedWorkbenchOperation = {
    module_id: "B",
    operation: "VALUE_RESEARCH_REFRESH",
    enabled: true,
    prepared_payload: {
      source_mode: "FRESH",
      network_authorized: false,
      tracking_budget: 30,
      enrichment_batches: 1,
      comparison_batches: 1,
      operating_budget: 0,
    },
    user_fields: [],
    network_authorization_required: true,
  };
  calls.prepare.mockResolvedValue({
    symbol: "000568",
    action: "no_order",
    formal_eligibility: false,
    tasks_started: 0,
    operations: [...preparedRows(), auto],
  });
  await click("读取可执行操作与绑定");
  authorize();
  calls.start.mockResolvedValue(task({ operation: "VALUE_RESEARCH_REFRESH" }));
  await click("执行所选操作");
  expect(calls.start).toHaveBeenCalledTimes(1);
  expect(calls.start.mock.calls[0][0]).toMatchObject({
    operation: "VALUE_RESEARCH_REFRESH",
    timeout_seconds: 1800,
    payload: {
      source_mode: "FRESH",
      network_authorized: true,
      tracking_budget: 30,
      enrichment_batches: 1,
      operating_budget: 0,
    },
  });
});

const publicPayload = {
  network_authorized: false,
  scan_from: "2026-12-01",
  scan_to: "2026-12-06",
  previous_update_binding: null,
};
const publicRow: PreparedWorkbenchOperation = {
  ...preparedRows()[0],
  module_id: "A",
  operation: "LONG_TERM_PUBLIC_UPDATE",
  prepared_payload: publicPayload,
  network_authorization_required: true,
};
const publicOptions = {
  network: true,
  limit: 30,
  scenario: "bear",
  field: "",
  value: "",
  rationale: "",
  opinion: "",
};
it("public updates require explicit authorization and preserve the exact server window and pathsha", () => {
  expect(() =>
    preparedTaskPayload(publicRow, { ...publicOptions, network: false }),
  ).toThrow("明确允许");
  expect(preparedTaskPayload(publicRow, publicOptions)).toEqual({
    ...publicPayload,
    network_authorized: true,
  });
  const bound = {
    ...publicRow,
    prepared_payload: { ...publicPayload, previous_update_binding: binding },
  };
  expect(
    preparedTaskPayload(bound, publicOptions).previous_update_binding,
  ).toEqual(binding);
  expect(publicRow.prepared_payload).toEqual(publicPayload);
  for (const patch of [
    { scan_from: "2026-12-07" },
    { scan_from: "2026-02-30" },
    { previous_update_binding: undefined },
    { previous_update_binding: { path: "x", sha256: "bad" } },
    { network_authorized: true },
  ])
    expect(() =>
      preparedTaskPayload(
        { ...publicRow, prepared_payload: { ...publicPayload, ...patch } },
        publicOptions,
      ),
    ).toThrow("绑定");
  expect(() =>
    preparedTaskPayload({ ...publicRow, module_id: "B" }, publicOptions),
  ).toThrow("绑定");
});
it("starts module A public update only after checking authorization, without another operation or LLM payload", async () => {
  hooks.cursor = 0;
  TransparentTaskControls({
    symbol: "000568",
    initialOperation: "LONG_TERM_PUBLIC_UPDATE",
  });
  calls.prepare.mockResolvedValue({
    symbol: "000568",
    action: "no_order",
    formal_eligibility: false,
    tasks_started: 0,
    operations: [publicRow],
  });
  calls.start.mockResolvedValue(task({ operation: "LONG_TERM_PUBLIC_UPDATE" }));
  await click("读取可执行操作与绑定");
  expect(button("执行所选操作").props.disabled).toBe(true);
  await button("执行所选操作").props.onClick();
  expect(calls.start).not.toHaveBeenCalled();
  authorize();
  await click("执行所选操作");
  expect(calls.start).toHaveBeenCalledTimes(1);
  expect(calls.start.mock.calls[0][0]).toMatchObject({
    module_id: "A",
    operation: "LONG_TERM_PUBLIC_UPDATE",
    symbol: "000568",
    payload: { ...publicPayload, network_authorized: true },
  });
  expect(calls.start.mock.calls[0][0].payload).toEqual({
    ...publicPayload,
    network_authorized: true,
  });
});
it("does not substitute an unavailable public update with another prepared operation", async () => {
  hooks.cursor = 0;
  TransparentTaskControls({
    symbol: "000568",
    initialOperation: "LONG_TERM_PUBLIC_UPDATE",
  });
  await click("读取可执行操作与绑定");
  expect(button("执行所选操作").props.disabled).toBe(true);
  expect(calls.start).not.toHaveBeenCalled();
});

it("requires fresh explicit public authorization before retrying a failed history task", async () => {
  calls.list.mockResolvedValue({
    total: 1,
    has_more: false,
    offset: 0,
    limit: 20,
    symbol: "000568",
    action: "no_order",
    formal_eligibility: false,
    items: [
      task({
        operation: "LONG_TERM_PUBLIC_UPDATE",
        status: "FAILED",
        retry_allowed: true,
      }),
    ],
  });
  await click("读取任务列表");
  nodes(render())
    .find(
      (n) =>
        typeof n.props.onClick === "function" &&
        Array.isArray(n.props.children) &&
        n.props.children.includes(ID),
    )
    .props.onClick();
  expect(button("重试所选任务").props.disabled).toBe(true);
  await button("重试所选任务").props.onClick();
  expect(calls.control).not.toHaveBeenCalled();
  authorize();
  calls.control.mockResolvedValue(
    task({ operation: "LONG_TERM_PUBLIC_UPDATE", task_id: CHILD }),
  );
  await click("重试所选任务");
  expect(calls.control).toHaveBeenCalledWith(ID, "retry");
});

it("preserves catalog_binding and all prepared public payload fields without mutation", () => {
  const payload = {
    ...publicPayload,
    previous_update_binding: binding,
    catalog_binding: { path: "TEST_ONLY_CATALOG.json", sha256: "d".repeat(64) },
  };
  const before = JSON.stringify(payload);
  const result = preparedTaskPayload(
    { ...publicRow, prepared_payload: payload },
    publicOptions,
  );
  expect(result).toEqual({ ...payload, network_authorized: true });
  expect(result.catalog_binding).toBe(payload.catalog_binding);
  expect(JSON.stringify(payload)).toBe(before);
});

function pageTasks(start: number, count: number) {
  return Array.from({ length: count }, (_, i) =>
    task({ task_id: "rt-" + (start + i).toString(16).padStart(32, "0") }),
  );
}
function taskPage(offset: number, count: number, total: number) {
  return {
    symbol: "000568",
    action: "no_order",
    formal_eligibility: false,
    items: pageTasks(offset + 1, count),
    offset,
    limit: 20,
    total,
    has_more: offset + count < total,
  };
}
function selectedTaskButtons() {
  return nodes(render()).filter(
    (n) =>
      typeof n.props.onClick === "function" &&
      Array.isArray(n.props.children) &&
      n.props.children[0] === "选择任务 ",
  );
}
it("loads real pages beyond twenty and hides more only at the server end", async () => {
  calls.list
    .mockResolvedValueOnce(taskPage(0, 20, 25))
    .mockResolvedValueOnce(taskPage(20, 5, 25));
  await click("读取任务列表");
  expect(calls.list).toHaveBeenLastCalledWith("000568", undefined, {
    offset: 0,
    limit: 20,
  });
  expect(selectedTaskButtons()).toHaveLength(20);
  await click("查看更多任务");
  expect(calls.list).toHaveBeenLastCalledWith("000568", undefined, {
    offset: 20,
    limit: 20,
  });
  expect(selectedTaskButtons()).toHaveLength(25);
  expect(nodes(render()).some((n) => n.props.children === "查看更多任务")).toBe(
    false,
  );
  selectedTaskButtons()[24].props.onClick();
  expect(JSON.stringify(render())).toContain(pageTasks(25, 1)[0].task_id);
  calls.list.mockResolvedValueOnce(taskPage(0, 1, 1));
  await click("读取任务列表");
  expect(selectedTaskButtons()).toHaveLength(1);
});
it("keeps loaded pages and cursor on failure and deduplicates shifted pages", async () => {
  calls.list
    .mockResolvedValueOnce(taskPage(0, 20, 25))
    .mockRejectedValueOnce(new Error("offline"));
  await click("读取任务列表");
  await click("查看更多任务");
  expect(selectedTaskButtons()).toHaveLength(20);
  expect(JSON.stringify(render())).toContain("已加载内容保留");
  calls.list.mockResolvedValueOnce({
    ...taskPage(20, 5, 25),
    items: pageTasks(20, 5),
  });
  await click("查看更多任务");
  expect(calls.list).toHaveBeenLastCalledWith("000568", undefined, {
    offset: 20,
    limit: 20,
  });
  expect(selectedTaskButtons()).toHaveLength(24);
});
it("rejects malformed pagination without replacing loaded tasks", async () => {
  calls.list.mockResolvedValueOnce(taskPage(0, 20, 25));
  await click("读取任务列表");
  for (const patch of [
    { offset: 0 },
    { total: -1 },
    { has_more: "yes" },
    { limit: 100 },
    { items: [], has_more: true },
    { symbol: "600887" },
  ]) {
    calls.list.mockResolvedValueOnce({ ...taskPage(20, 5, 25), ...patch });
    await click("查看更多任务");
    expect(selectedTaskButtons()).toHaveLength(20);
  }
});
it("does not overlap more requests or accept stale pages after changing company", async () => {
  calls.list.mockResolvedValueOnce(taskPage(0, 20, 25));
  await click("读取任务列表");
  let resolve!: (value: any) => void;
  calls.list.mockImplementationOnce(
    () =>
      new Promise((r) => {
        resolve = r;
      }),
  );
  const pending = button("查看更多任务").props.onClick();
  await button("查看更多任务").props.onClick();
  expect(calls.list).toHaveBeenCalledTimes(2);
  hooks.cursor = 0;
  const other = TransparentTaskControls({ symbol: "600887" });
  expect(nodes(other).some((n) => n.props.children === "查看更多任务")).toBe(
    false,
  );
  resolve(taskPage(20, 5, 25));
  await pending;
  expect(selectedTaskButtons()).toHaveLength(20);
});

it("reads an initial task by ID and reuses existing polling without creating another task", async () => {
  vi.mocked(useEffect).mockClear();
  calls.read.mockResolvedValue(task({ operation: "RECOMPILE_REGISTERED_E1" }));
  hooks.cursor = 0;
  TransparentTaskControls({ symbol: "000568", initialTaskId: ID });
  const effect = vi
    .mocked(useEffect)
    .mock.calls.find(([, deps]) => deps?.includes(ID))![0];
  const cleanup = effect();
  for (let i = 0; i < 6; i++) await Promise.resolve();
  expect(calls.read).toHaveBeenCalledWith(ID, expect.any(AbortSignal));
  expect(calls.start).not.toHaveBeenCalled();
  expect(JSON.stringify(render())).toContain(ID);
  expect(button("取消所选任务").props.disabled).toBe(false);
  if (typeof cleanup === "function") cleanup();
});
it("rejects an initial task from another issuer and ignores a load after cleanup", async () => {
  vi.mocked(useEffect).mockClear();
  calls.read.mockResolvedValue(task({ symbol: "600887" }));
  hooks.cursor = 0;
  TransparentTaskControls({ symbol: "000568", initialTaskId: ID });
  vi.mocked(useEffect).mock.calls.find(([, deps]) => deps?.includes(ID))![0]();
  for (let i = 0; i < 6; i++) await Promise.resolve();
  expect(button("取消所选任务").props.disabled).toBe(true);
  vi.mocked(useEffect).mockClear();
  let resolve!: (v: any) => void;
  calls.read.mockReturnValue(
    new Promise((r) => {
      resolve = r;
    }),
  );
  hooks.cursor = 0;
  TransparentTaskControls({ symbol: "000568", initialTaskId: CHILD });
  const cleanup = vi
    .mocked(useEffect)
    .mock.calls.find(([, deps]) => deps?.includes(CHILD))![0]();
  if (typeof cleanup === "function") cleanup();
  resolve(task({ task_id: CHILD }));
  for (let i = 0; i < 6; i++) await Promise.resolve();
  expect(button("取消所选任务").props.disabled).toBe(true);
});

it("loads an existing completed E1 into the shared result view without starting or polling a new task", async () => {
  vi.mocked(useEffect).mockClear();
  const completed = task({
    status: "SUCCESS",
    operation: "RECOMPILE_REGISTERED_E1",
    currently_consumable: true,
    current_validation: "VERIFIED",
  });
  calls.read.mockResolvedValue(completed);
  const terminal = vi.fn();
  hooks.cursor = 0;
  TransparentTaskControls({
    symbol: "000568",
    initialTaskId: ID,
    onTerminal: terminal,
  });
  const cleanup = vi
    .mocked(useEffect)
    .mock.calls.find(([, deps]) => deps?.includes(ID))![0]();
  for (let i = 0; i < 6; i++) await Promise.resolve();
  const tree = render();
  expect(calls.read).toHaveBeenCalledTimes(1);
  expect(nodes(tree).some((n) => n.props.task === completed)).toBe(true);
  expect(terminal).toHaveBeenCalledTimes(1);
  expect(button("取消所选任务").props.disabled).toBe(true);
  expect(calls.start).not.toHaveBeenCalled();
  expect(calls.control).not.toHaveBeenCalled();
  if (typeof cleanup === "function") cleanup();
});

it("retries only state-publication reads without restarting a task", async () => {
  vi.useFakeTimers();
  const read = vi
    .spyOn(api, "valueWorkbenchTask")
    .mockRejectedValueOnce(
      new ApiError(422, "UNASSESSABLE", "TASK_STATE_READ_LOCK_BUSY"),
    )
    .mockResolvedValueOnce({ task_id: ID } as any);
  try {
    const pending = readWorkbenchTask(ID);
    await vi.advanceTimersByTimeAsync(1000);
    expect(await pending).toEqual({ task_id: ID });
    expect(read).toHaveBeenCalledTimes(2);
  } finally {
    read.mockRestore();
    vi.useRealTimers();
  }
});
it("does not hide true orphan-state recovery errors", async () => {
  const read = vi
    .spyOn(api, "valueWorkbenchTask")
    .mockRejectedValue(
      new ApiError(422, "UNASSESSABLE", "EXPLICIT_RESUME_REQUIRED"),
    );
  try {
    await expect(readWorkbenchTask(ID)).rejects.toThrow(
      "EXPLICIT_RESUME_REQUIRED",
    );
    expect(read).toHaveBeenCalledTimes(1);
  } finally {
    read.mockRestore();
  }
});
