import React from "react";
import { expect, it, vi } from "vitest";
import { readFileSync } from "node:fs";
import type { ValueWorkbenchTask } from "../src/services/api";
vi.mock("../src/components/MainValuationRevalidationPanel", () => ({
  MainValuationRevalidationPanel: ({ value, symbol }: any) => (
    <p>
      TEST_ONLY_MAIN:{symbol}:{value.marker}
    </p>
  ),
}));
import {
  TransparentTaskResult,
  taskFailure,
} from "../src/components/TransparentTaskControls";
import { ApiError } from "../src/services/api";
const { renderToStaticMarkup } = require("react-dom/server");
function task(
  operation: string,
  result: Record<string, unknown>,
): ValueWorkbenchTask {
  return {
    task_id: "rt-" + "a".repeat(32),
    symbol: "000568",
    operation,
    status: "SUCCESS",
    action: "no_order",
    formal_eligibility: false,
    new_llm_calls: 0,
    current_validation: "VERIFIED",
    currently_consumable: true,
    native_metadata: {
      schema_version: "transparent-task-v1",
      execution: "NATIVE_ORIGIN_SERVICE",
      new_llm_calls: 0,
      approval_changed: false,
    },
    result: {
      operation,
      outcome: "SUCCESS",
      result,
      action: "no_order",
      formal_eligibility: false,
      approval_changed: false,
      current_published: false,
      new_llm_calls: 0,
    },
  };
}
it("renders simulation model values, exact RI/DDM difference, changes, reason and ledger with missing baseline explicit", () => {
  const value = task("SIMULATE_ASSUMPTIONS", {
    scope: "SOURCE_BOUND_USER_ASSUMPTION_SIMULATION_NOT_ADOPTED",
    action: "no_order",
    formal_eligibility: false,
    main_range_adopted: false,
    changes: [{ field: "annual.2.target_payout_ratio", value: "0.10" }],
    rationale: "TEST_ONLY_EXPLICIT_RATIONALE",
    calculation: {
      per_share_value: "1234.56789",
      conditional_equity_value_cny: "3000000",
      dividend_crosscheck_equity_value_cny: "3000000",
      dividend_crosscheck_difference_cny: "1E-38",
    },
    ledger: {
      rows: [
        {
          year: 2,
          period_start: "TEST_ONLY_START",
          period_end: "TEST_ONLY_END",
          profit: "100",
          accessible_profit: "90",
          mandatory_cash: "20",
          distribution: "50",
          closing_cash: "120",
          closing_book: "200",
        },
      ],
    },
  });
  const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
  for (const text of [
    "1,234.57",
    "3,000,000.00",
    "1E-38",
    "同版本基线",
    "未提供",
    "条件分配比例",
    "0.10",
    "第2模型年",
    "TEST_ONLY_EXPLICIT_RATIONALE",
    "TEST_ONLY_START",
    "50.00",
    "本次独立条件模拟",
    "未采用",
  ])
    expect(html).toContain(text);
  expect(html).not.toContain("<pre");
  expect(html).not.toContain("已采用主区间");
});
it("delegates the actual independent main payload to the existing verified valuation presenter", () => {
  const html = renderToStaticMarkup(
    <TransparentTaskResult
      task={task("RECALCULATE_MAIN", {
        symbol: "000568",
        marker: "TEST_ONLY_INDEPENDENT",
      })}
    />,
  );
  expect(html).toContain("TEST_ONLY_MAIN:000568:TEST_ONLY_INDEPENDENT");
});
it("shows actual run_once coverage, channel counts and dates without claiming whole-A or current publication", () => {
  const html = renderToStaticMarkup(
    <TransparentTaskResult
      task={task("FRESH_PUBLIC_SCAN", {
        generated_at: "TEST_ONLY_GENERATED",
        as_of: "TEST_ONLY_ASOF",
        quote_date: "TEST_ONLY_QUOTE",
        quote_date_verification: "UNVERIFIED_PROVIDER_TRADE_DATE",
        data_health: {
          universe_count: 5224,
          matched_quote_count: 5200,
          missing_quote_count: 24,
          price_conflict_count: 2,
        },
        channel_counts: { quality: 0, value: 20 },
        screening_scope: {
          covered_venues: ["SSE", "SZSE"],
          failed_venues: ["BSE"],
          all_a_complete: false,
        },
      })}
    />,
  );
  for (const text of [
    "5224",
    "5200",
    "24",
    "TEST_ONLY_GENERATED",
    "TEST_ONLY_ASOF",
    "TEST_ONLY_QUOTE",
    "质量初筛",
    "20",
    "BSE",
    "未证明全A覆盖完整",
    "任务响应尚未提供已核验的候选内容",
  ])
    expect(html).toContain(text);
});
it("reads replay selection content and explicitly rejects path-only output as a candidate explanation", () => {
  const body = {
    status: "PARTIAL",
    selection_content: {
      quote_date: "TEST_ONLY_DATE",
      coverage: { universe_count: 3 },
      shortlist: [
        {
          symbol: "TEST_ONLY_SYMBOL",
          name: "TEST_ONLY_COMPANY",
          reasons: ["TEST_ONLY_REASON"],
          blockers: ["TEST_ONLY_GAP"],
        },
      ],
    },
  };
  const html = renderToStaticMarkup(
    <TransparentTaskResult task={task("REPLAY_SELECTION", body)} />,
  );
  for (const text of [
    "TEST_ONLY_COMPANY",
    "TEST_ONLY_REASON",
    "TEST_ONLY_GAP",
    "独立历史筛选重放",
  ])
    expect(html).toContain(text);
  const absent = renderToStaticMarkup(
    <TransparentTaskResult
      task={task("REPLAY_SELECTION", {
        status: "PARTIAL",
        output_manifest: { items: [{ path: "selection.json" }] },
      })}
    />,
  );
  expect(absent).toContain("缺少selection内容");
  expect(absent).not.toContain("候选明细0条");
});
it("shows the actual verification file/hash scope and review opinion/target version as non-G3", () => {
  const hash = "b".repeat(64);
  const verify = renderToStaticMarkup(
    <TransparentTaskResult
      task={task("VERIFY_EVIDENCE", {
        bundle_status: "VERIFIED",
        source_bindings: [
          { path: "TEST_ONLY_FILE_ONE", sha256: hash },
          { path: "TEST_ONLY_FILE_TWO", sha256: hash },
        ],
      })}
    />,
  );
  expect(verify).toContain("文件数：2");
  expect(verify).toContain(hash);
  expect(verify).toContain("不证明完整财报");
  const review = renderToStaticMarkup(
    <TransparentTaskResult
      task={task("REVIEW_NOTE", {
        symbol: "000568",
        scope: "COMMENT_NOT_G3_APPROVAL",
        action: "no_order",
        formal_eligibility: false,
        approval_changed: false,
        signed: false,
        opinion: "TEST_ONLY_NOTE",
        recorded_at: "TEST_ONLY_RECORDED",
        target_binding: { path: "TEST_ONLY_TARGET", sha256: hash },
      })}
    />,
  );
  for (const text of ["TEST_ONLY_NOTE", "TEST_ONLY_RECORDED", hash, "非G3批准"])
    expect(review).toContain(text);
});
it.each([
  { current_validation: "UNASSESSABLE" },
  { currently_consumable: false },
])(
  "hides private output unless current source validation is consumable: %j",
  (change) => {
    const value = {
      ...task("FRESH_PUBLIC_SCAN", { generated_at: "SHOULD_NOT_RENDER" }),
      ...change,
    };
    const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
    expect(html).not.toContain("SHOULD_NOT_RENDER");
    expect(html).toContain("不展示旧结果正文");
  },
);
it("rejects operation/authority mismatches even if task status is success and constrains 390px layout locally", () => {
  const value = task("FRESH_PUBLIC_SCAN", {
    generated_at: "SHOULD_NOT_RENDER",
  });
  value.result!.operation = "REVIEW_NOTE";
  expect(
    renderToStaticMarkup(<TransparentTaskResult task={value} />),
  ).not.toContain("SHOULD_NOT_RENDER");
  const css = readFileSync("src/pages/ValueWorkbench/workbench.css", "utf8");
  expect(css).toContain("overflow-wrap: anywhere");
  expect(css).toContain(".task-result-scroll");
  expect(css).toContain("overflow-x: auto");
  expect(css).toContain("margin-inline-start: 0");
});

it("fresh native candidates link to value context without inventing a current buy", () => {
  const html = renderToStaticMarkup(
    <TransparentTaskResult
      task={task("FRESH_PUBLIC_SCAN", {
        shortlist: [
          {
            symbol: "000568",
            company_name: "TEST_ONLY_COMPANY",
            channel: "value",
            reasons: ["TEST_ONLY_REASON"],
          },
        ],
      })}
    />,
  );
  expect(html).toContain("/decisions/000568?strategy=value");
  expect(html).toContain("TEST_ONLY_REASON");
  expect(html).toContain("不是当前入池或买入名单");
});
it("retains the exact native failure reason while unauthorized reads stay generic", () => {
  expect(
    taskFailure(
      new ApiError(422, "UNASSESSABLE", "TASK_CHANGED_DURING_PUBLIC_READ"),
    ),
  ).toContain("TASK_CHANGED_DURING_PUBLIC_READ");
  expect(
    taskFailure(
      new ApiError(401, "AUTHORIZATION_REQUIRED", "TEST_ONLY_PRIVATE_DETAIL"),
    ),
  ).not.toContain("TEST_ONLY_PRIVATE_DETAIL");
});

it("shows a real bounded value refresh outcome without claiming investment readiness", () => {
  const value = task("VALUE_RESEARCH_REFRESH", {
    status: "PARTIAL",
    latest_research: { candidate_count: 736, tracking_count: 30 },
    stages: [{ stage: "PUBLIC_ENRICHMENT", state: "FINISHED" }],
    batches: [{ attempted_count: 3 }],
    operating_research: [],
    stop_reason: "TEST_ONLY_FINANCIAL_SCOPE_PENDING",
  });
  const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
  expect(html).toContain("自动筛选与补证周期");
  expect(html).toContain("736");
  expect(html).toContain("30");
  expect(html).toContain("TEST_ONLY_FINANCIAL_SCOPE_PENDING");
  expect(html).toContain("/strategy/value");
  expect(html).toContain("不能据此买入");
});

it("renders an unapproved E1 recompilation with distinct valuations and fingerprints", () => {
  const data = {
    status: "SUCCESSOR_CONDITIONAL_RESEARCH_PENDING_REVIEW",
    action: "no_order",
    formal_eligibility: false,
    main_range_adopted: false,
    price_admitted: false,
    predecessor_valuation: { base_value: "10.25" },
    successor_valuation: { base_value: "9.75" },
    predecessor_input_fingerprint: "TEST_OLD_FINGERPRINT",
    successor_input_fingerprint: "TEST_NEW_FINGERPRINT",
  };
  const value = task("RECOMPILE_REGISTERED_E1", data);
  const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
  expect(html).toContain("E1 后继研究已重算，待复核");
  expect(html).toContain("10.25 → 9.75");
  expect(html).toContain("TEST_NEW_FINGERPRINT");
  const invalid = task("RECOMPILE_REGISTERED_E1", {
    ...data,
    price_admitted: true,
  });
  expect(
    renderToStaticMarkup(<TransparentTaskResult task={invalid} />),
  ).not.toContain("10.25 → 9.75");
});

function publicResult(patch: Record<string, unknown> = {}) {
  return {
    schema_version: "long-term-public-update-v1",
    symbol: "000568",
    scan_from: "2026-12-01",
    scan_to: "2026-12-06",
    classification: "NO_NEW_DISCLOSURES",
    announcements: [],
    new_count: 0,
    changed_count: 0,
    coverage_verified: true,
    reason_codes: [],
    next_action: "等待下次更新",
    scope: "PUBLIC_ANNOUNCEMENTS_ONLY",
    action: "no_order",
    e1_recomputed: false,
    ...patch,
  };
}
function publicHtml(patch: Record<string, unknown> = {}) {
  return renderToStaticMarkup(
    <TransparentTaskResult
      task={task("LONG_TERM_PUBLIC_UPDATE", publicResult(patch))}
    />,
  );
}
it("shows verified empty public windows without validating the thesis or triggering E1/G3", () => {
  const html = publicHtml();
  for (const text of [
    "2026-12-01",
    "2026-12-06",
    "公告数量：0",
    "无新公告不代表投资论点有效",
    "不自动重算 E1",
    "不触发 G3",
  ])
    expect(html).toContain(text);
});
it("shows new and changed announcements with source links and evidence", () => {
  const html = publicHtml({
    classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
    new_count: 1,
    changed_count: 1,
    announcements: ["NEW", "CHANGED"].map((change, i) => ({
      announcement_id: String(i),
      title: "TEST公告" + i,
      published_at: "2026-12-05",
      source_url: i
        ? "javascript:alert(1)"
        : "https://example.com/announcement.pdf",
      evidence_refs: [{ path: "TEST_ONLY.pdf", sha256: "a".repeat(64) }],
      change,
    })),
  });
  expect(html).toContain("公告数量：2");
  expect(html).toContain("新增：1");
  expect(html).toContain("变更：1");
  expect(html).toContain('href="https://example.com/announcement.pdf"');
  expect(html).not.toContain('href="javascript:');
  expect(html).toContain("TEST_ONLY.pdf");
});
it("shows blocked failure reasons, coverage impact and next action", () => {
  const html = publicHtml({
    classification: "BLOCKED",
    coverage_verified: false,
    reason_codes: ["SOURCE_TIMEOUT", "WINDOW_INCOMPLETE"],
    next_action: "恢复来源后手动重试",
  });
  for (const text of [
    "SOURCE_TIMEOUT",
    "WINDOW_INCOMPLETE",
    "不能得出无新公告结论",
    "恢复来源后手动重试",
  ])
    expect(html).toContain(text);
});
it("rejects invalid public contracts and unverified empty-window claims", () => {
  for (const patch of [
    { schema_version: "old" },
    { e1_recomputed: true },
    { action: "order" },
    { coverage_verified: false },
    { new_count: 1 },
    { announcements: [null] },
    { scan_from: "2026-02-30" },
    { reason_codes: null },
    { classification: "toString" },
    { classification: "NEW_DISCLOSURES_REVIEW_REQUIRED" },
  ])
    expect(publicHtml(patch)).toContain("公共公告结果合同不符");
  expect(publicHtml({ symbol: "600887" })).toContain("任务输出身份");
});

it("preserves real BLOCKED null counts as unknown with failure details", () => {
  const value = task(
    "LONG_TERM_PUBLIC_UPDATE",
    publicResult({
      classification: "BLOCKED",
      new_count: null,
      changed_count: null,
      coverage_verified: false,
      reason_codes: ["SOURCE_TIMEOUT"],
      next_action: "恢复来源后手动重试",
    }),
  );
  value.status = "BLOCKED";
  const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
  for (const text of [
    "新增：未知",
    "变更：未知",
    "SOURCE_TIMEOUT",
    "不能得出无新公告结论",
    "恢复来源后手动重试",
  ])
    expect(html).toContain(text);
  expect(html).not.toContain("公共公告结果合同不符");
  expect(html).not.toContain("新增：0");
});
it("accepts missing-only review results with zero new and changed counts", () => {
  const html = publicHtml({
    classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
    missing_announcement_ids: ["TEST_MISSING_001", "TEST_MISSING_002"],
    new_count: 0,
    changed_count: 0,
    coverage_verified: false,
  });
  for (const text of [
    "需人工复核",
    "原公告消失 ID",
    "TEST_MISSING_001",
    "TEST_MISSING_002",
    "新增：0",
    "变更：0",
  ])
    expect(html).toContain(text);
  expect(html).not.toContain("公共公告结果合同不符");
});
it("explains that NEW means first observation rather than publication today", () => {
  expect(publicHtml()).toContain("未提供观察依据，不能确定是否为首次窗口");
  expect(publicHtml()).toContain("均不表示今日新发布");
});
it("keeps null counts restricted to BLOCKED and no-change coverage strict", () => {
  for (const patch of [
    { new_count: null, changed_count: null },
    {
      classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
      new_count: null,
      changed_count: null,
      missing_announcement_ids: ["x"],
    },
    { classification: "BLOCKED", new_count: undefined },
    { classification: "BLOCKED", new_count: -1 },
    { classification: "BLOCKED", new_count: "0" },
    { coverage_verified: false },
    { coverage_verified: "true" },
    { missing_announcement_ids: ["x"] },
    {
      classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
      missing_announcement_ids: [],
    },
    {
      classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
      missing_announcement_ids: [null],
    },
    {
      classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
      missing_announcement_ids: [" "],
    },
    {
      classification: "NEW_DISCLOSURES_REVIEW_REQUIRED",
      missing_announcement_ids: "x",
    },
  ])
    expect(publicHtml(patch)).toContain("公共公告结果合同不符");
});

it("recognizes FIRST-prefixed observation modes without assuming a single backend spelling", () => {
  for (const observation_basis of [
    "FIRST_VERIFIED_WINDOW",
    "FIRST_OBSERVATION",
  ]) {
    const html = publicHtml({
      observation_basis,
      new_count_basis: "FIRST_OBSERVED_NOT_PUBLICATION_DATE",
    });
    expect(html).toContain("首次观察窗口");
    expect(html).toContain("不代表相对历史窗口新增");
    expect(html).toContain("均不表示今日新发布");
    expect(html).toContain(observation_basis);
    expect(html).toContain("FIRST_OBSERVED_NOT_PUBLICATION_DATE");
  }
});
it("uses the observation basis for comparison even when the count basis starts with FIRST", () => {
  const html = publicHtml({
    observation_basis: "PREVIOUS_VERIFIED_WINDOW",
    new_count_basis: "FIRST_OBSERVED_NOT_PUBLICATION_DATE",
  });
  expect(html).toContain("比较观察窗口");
  expect(html).not.toContain("首次观察窗口");
  expect(html).toContain("均不表示今日新发布");
  expect(html).toContain("PREVIOUS_VERIFIED_WINDOW");
});
it("keeps absent observation basis unknown even when count semantics are provided", () => {
  for (const observation_basis of [undefined, null, ""]) {
    const html = publicHtml({
      observation_basis,
      new_count_basis: "FIRST_OBSERVED_NOT_PUBLICATION_DATE",
    });
    expect(html).toContain("未提供观察依据，不能确定是否为首次窗口");
    expect(html).toContain("均不表示今日新发布");
  }
});

// TEST_ONLY: mirrors the sealed E1 result shape, without runtime paths or issuer data.
function e1Fixture() {
  return task("RECOMPILE_REGISTERED_E1", {
    schema_version: "first-research-input-update-v1",
    symbol: "000568",
    status: "SUCCESSOR_CONDITIONAL_RESEARCH_PENDING_REVIEW",
    action: "no_order",
    approvals_created: 0,
    formal_eligibility: false,
    main_range_adopted: false,
    price_admitted: false,
    valuation_changed: true,
    changed_input_fields: ["assumption_binding"],
    predecessor_input_fingerprint: "TEST_ONLY_PREDECESSOR",
    successor_input_fingerprint: "TEST_ONLY_SUCCESSOR",
    predecessor_valuation: {
      bear_value: "12.125",
      base_value: "30.25",
      bull_value: "45.5",
    },
    successor_valuation: {
      bear_value: "9.625",
      base_value: "30.25",
      bull_value: "45.5",
    },
  });
}
function e1Context() {
  return {
    status: "VERIFIED",
    source_bindings: [
      { path: "TEST_ONLY_ASSUMPTIONS.json", sha256: "a".repeat(64) },
    ],
    change_reason: "TEST_ONLY_REASON",
    counter_evidence: ["TEST_ONLY_COUNTER_A", "TEST_ONLY_COUNTER_B"],
  };
}
it("renders all three sealed E1 scenarios without inventing absent reasons", () => {
  const html = renderToStaticMarkup(
    <TransparentTaskResult task={e1Fixture()} />,
  );
  for (const text of [
    "压力情景 Bear",
    "12.125 → 9.625",
    "中性情景 Base",
    "30.25 → 30.25",
    "修复情景 Bull",
    "45.5 → 45.5",
    "未提供已核验的同版本复核上下文",
    "不从数值变化推断原因",
  ])
    expect(html).toContain(text);
});
it("uses VERIFIED E1 review context from the sealed successor chain", () => {
  const html = renderToStaticMarkup(
    <TransparentTaskResult
      task={{ ...e1Fixture(), e1_review_context: e1Context() } as any}
    />,
  );
  for (const text of [
    "TEST_ONLY_REASON",
    "TEST_ONLY_COUNTER_A",
    "TEST_ONLY_COUNTER_B",
  ])
    expect(html).toContain(text);
  const scalar = renderToStaticMarkup(
    <TransparentTaskResult
      task={
        {
          ...e1Fixture(),
          e1_review_context: {
            ...e1Context(),
            counter_evidence: "TEST_ONLY_SCALAR",
          },
        } as any
      }
    />,
  );
  expect(scalar).toContain("TEST_ONLY_SCALAR");
});
it("hides unverified E1 context and marks missing scenario values explicitly", () => {
  for (const patch of [
    { status: "UNVERIFIED" },
    { status: "UNASSESSABLE", reason: "TEST_ONLY_BINDING_MISMATCH" },
    { status: undefined },
  ]) {
    const html = renderToStaticMarkup(
      <TransparentTaskResult
        task={
          {
            ...e1Fixture(),
            e1_review_context: { ...e1Context(), ...patch },
          } as any
        }
      />,
    );
    expect(html).not.toContain("TEST_ONLY_REASON");
    expect(html).not.toContain("TEST_ONLY_COUNTER_A");
    expect(html).toContain("未提供已核验");
  }
  const value = e1Fixture();
  delete (value.result!.result.successor_valuation as Record<string, unknown>)
    .bear_value;
  const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
  expect(html).toContain("12.125 → 未提供");
});
it("does not stringify malformed context evidence into apparent research text", () => {
  const html = renderToStaticMarkup(
    <TransparentTaskResult
      task={
        {
          ...e1Fixture(),
          e1_review_context: {
            ...e1Context(),
            change_reason: {},
            counter_evidence: [null],
          },
        } as any
      }
    />,
  );
  expect(html).toContain("变更理由：未提供");
  expect(html).toContain("反证：未提供");
  expect(html).not.toContain("[object Object]");
});

it("prioritizes sealed E1 reason and counter-evidence over supplementary context", () => {
  const value = e1Fixture();
  Object.assign(value.result!.result, {
    change_rationale: "TEST_ONLY_SEALED_REASON",
    counter_evidence: ["TEST_ONLY_SEALED_COUNTER"],
  });
  const html = renderToStaticMarkup(
    <TransparentTaskResult
      task={{ ...value, e1_review_context: e1Context() } as any}
    />,
  );
  expect(html).toContain("TEST_ONLY_SEALED_REASON");
  expect(html).toContain("TEST_ONLY_SEALED_COUNTER");
  expect(html).not.toContain("TEST_ONLY_REASON");
  expect(html).not.toContain("TEST_ONLY_COUNTER_A");
});
it("shows why E1 review context is unassessable without exposing unverified evidence", () => {
  const html = renderToStaticMarkup(
    <TransparentTaskResult
      task={
        {
          ...e1Fixture(),
          e1_review_context: {
            ...e1Context(),
            status: "UNASSESSABLE",
            reason: "TEST_ONLY_SEALED_BINDING_MISMATCH",
          },
        } as any
      }
    />,
  );
  expect(html).toContain("TEST_ONLY_SEALED_BINDING_MISMATCH");
  expect(html).toContain("理由或反证未核验");
  expect(html).not.toContain("TEST_ONLY_REASON");
});

it("uses existing four-decimal unit-price formatting and retains exact E1 decimals only in details", () => {
  const value = e1Fixture();
  const before = value.result!.result.predecessor_valuation as Record<
    string,
    unknown
  >;
  const after = value.result!.result.successor_valuation as Record<
    string,
    unknown
  >;
  before.bear_value = "12.123456789012345678901234567890";
  after.bear_value = "9.987654321098765432109876543210";
  const snapshot = JSON.stringify(value);
  const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
  const visible = html.replace(/<details>[\s\S]*?<\/details>/g, "");
  expect(visible).toContain("12.1235 → 9.9877");
  expect(visible).not.toContain(before.bear_value);
  expect(html).toContain(before.bear_value);
  expect(html).toContain(after.bear_value);
  expect(html).toContain("精确值");
  expect(JSON.stringify(value)).toBe(snapshot);
});
it("does not convert missing or blank E1 values to zero in the compact display", () => {
  for (const missing of [null, undefined, "", "   "]) {
    const value = e1Fixture();
    (
      value.result!.result.successor_valuation as Record<string, unknown>
    ).bear_value = missing;
    const html = renderToStaticMarkup(<TransparentTaskResult task={value} />);
    const visible = html.replace(/<details>[\s\S]*?<\/details>/g, "");
    expect(visible).toContain("12.125 → 未提供");
    expect(visible).not.toContain("12.125 → 0");
  }
});
