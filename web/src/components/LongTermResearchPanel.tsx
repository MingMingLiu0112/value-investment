import { useEffect, useRef, useState } from "react";
import { ApiError } from "../services/api";
import {
  TransparentTaskControls,
  validWorkbenchTask,
} from "./TransparentTaskControls";
import {
  longTermResearch,
  type LongTermCheck,
  type LongTermMember,
  type ManagedStatus,
} from "../services/longTermResearch";

const labels = {
  NOT_JOINED: "未加入",
  ACTIVE: "持续跟踪",
  PAUSED: "已暂停",
  ARCHIVED: "已归档",
};

const classifications: Record<LongTermCheck["classification"], string> = {
  INITIAL_REVIEW: "首次核对",
  NO_CHANGE: "已登记证据无变化",
  PRICE_REVIEW: "价格复核",
  RESEARCH_INPUT_CHANGED: "研究输入变化",
  BLOCKED: "核对受阻",
};

const updateLabels = {
  E1_READY: "已有来源绑定修订需重算",
  NO_RECALCULATION: "不需重算",
  F2_ONLY: "仅需 F2 复核",
  INPUT_REQUIRED: "需要补充输入",
  BLOCKED: "证据阻断",
};
function validPlan(check: LongTermCheck) {
  const plan = check.update_plan;
  return (
    !!plan &&
    plan.formal_eligibility === false &&
    Object.prototype.hasOwnProperty.call(updateLabels, plan.status) &&
    Array.isArray(plan.reason_codes) &&
    plan.reason_codes.every((v) => typeof v === "string") &&
    Array.isArray(plan.changed_fields) &&
    plan.changed_fields.every((v) => typeof v === "string")
  );
}

function actions(
  status: LongTermMember["status"],
): { label: string; status: ManagedStatus }[] {
  if (status === "NOT_JOINED") return [{ label: "加入跟踪", status: "ACTIVE" }];
  if (status === "ACTIVE")
    return [
      { label: "暂停", status: "PAUSED" },
      { label: "归档", status: "ARCHIVED" },
    ];
  if (status === "PAUSED")
    return [
      { label: "恢复", status: "ACTIVE" },
      { label: "归档", status: "ARCHIVED" },
    ];
  return [{ label: "恢复跟踪", status: "ACTIVE" }];
}

function object(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" && !Array.isArray(value)
    ? (value as Record<string, unknown>)
    : {};
}

function shown(value: unknown): string {
  if (value === null || value === undefined || value === "") return "未提供";
  if (typeof value === "string" || typeof value === "number")
    return String(value);
  return JSON.stringify(value);
}

function texts(value: unknown): string {
  if (!Array.isArray(value) || value.length === 0) return "未提供";
  return value.map((item) => shown(object(item).text ?? item)).join("；");
}

function valuation(value: unknown) {
  const row = object(value);
  return (
    <span>
      悲观 {shown(row.bear_value)} · 基准 {shown(row.base_value)} · 乐观{" "}
      {shown(row.bull_value)} 元/股
    </span>
  );
}

function twoDigits(value: unknown): string {
  if (value === null || value === undefined || value === "") return "未提供";
  if (typeof value !== "string" && typeof value !== "number") return "未提供";
  const parsed = Number(value);
  return Number.isFinite(parsed) ? parsed.toFixed(2) : "未提供";
}

function latestSummary(check: LongTermCheck) {
  const value = object(check.research.valuation);
  const caseData = object(check.research.research_case);
  const reasons = check.price_review.reason_codes;
  const checks = check.price_review.checks;
  const failedCheck = Array.isArray(checks)
    ? checks.find((row) => object(row).status !== "PASS")
    : undefined;
  const failedReasons = object(failedCheck).reason_codes;
  const f2Reason =
    Array.isArray(reasons) && reasons.length
      ? reasons[0]
      : Array.isArray(failedReasons)
        ? failedReasons[0]
        : undefined;
  const next = caseData.next_events;
  const firstEvent = Array.isArray(next) ? next[0] : undefined;
  const draft = object(check.price_review.conditional_draft);
  return (
    <div aria-label="最新留存检查摘要">
      <p>
        最新留存检查：
        {classifications[check.classification] ?? check.classification} ·{" "}
        {shown(check.checked_at)}
      </p>
      <p>
        研究日期：{shown(check.research.research_as_of)}；财务依据：
        {shown(check.research.financial_basis)}
      </p>
      <p>
        历史条件估值（元/股）：悲观 {twoDigits(value.bear_value)} · 基准{" "}
        {twoDigits(value.base_value)} · 乐观 {twoDigits(value.bull_value)}
      </p>
      <p>
        F2 首要原因：{shown(f2Reason)}；价格复核状态：
        {shown(check.price_review.status)}
      </p>
      <p>
        条件价草稿状态：{shown(draft.condition_price_status)}；原生价格：
        {shown(draft.condition_price)}
      </p>
      <p>下一事件：{shown(object(firstEvent).text ?? firstEvent)}</p>
      <p>
        以上是已留存历史检查的来源快照，不代表当前资料已更新、当前价可比较或正式资格；精确值及理由可展开历史。
      </p>
    </div>
  );
}

function CheckHistory({ checks }: { checks: LongTermCheck[] }) {
  return checks.length ? (
    <div>
      {checks.map((check) => (
        <details key={check.check_id}>
          <summary>
            {check.checked_at} ·{" "}
            {classifications[check.classification] ?? check.classification}
          </summary>
          <p>
            {check.update_plan
              ? "复核已登记输入与留存公告；未自动采用公告"
              : "仅重放已登记证据"}
            ；模型费用 ¥{check.model_cost_cny}
            ；action=no_order。
          </p>
          <p>
            检查编号：{check.check_id}；前次检查：
            {check.previous_check_id ?? "无"}
          </p>
          <ul>
            {(check.modules ?? []).map((module) => (
              <li key={module.module_id}>
                {module.module_id} · {module.activity} · {module.status}
              </li>
            ))}
          </ul>
          <h5>已登记研究</h5>
          <p>
            状态：{shown(check.research.status)}；依据：
            {shown(check.research.financial_basis)}；研究截止：
            {shown(check.research.research_as_of)}
          </p>
          <p>三情景条件估值：{valuation(check.research.valuation)}</p>
          <p>论点：{shown(object(check.research.research_case).thesis)}</p>
          <p>
            关键反证：
            {texts(object(check.research.research_case).counter_evidence)}
          </p>
          <p>
            失效条件：
            {texts(object(check.research.research_case).thesis_breakers)}
          </p>
          <p>
            后续事件：{texts(object(check.research.research_case).next_events)}
          </p>
          <h5>当前 E1 后继修订</h5>
          <p>
            状态：{shown(check.e1.status)}；变更理由：
            {shown(check.e1.change_rationale)}；反例：
            {shown(check.e1.countercase)}
          </p>
          <p>变更字段：{texts(check.e1.changed_input_fields)}</p>
          <p>修订前：{valuation(check.e1.predecessor_valuation)}</p>
          <p>修订后：{valuation(check.e1.successor_valuation)}</p>
          <h5>历史 E1 记录（独立保留）</h5>
          <p>
            状态：{shown(check.historical_e1?.status)}；理由：
            {shown(check.historical_e1?.change_rationale)}
          </p>
          <h5>价格复核</h5>
          <p>
            状态：{shown(check.price_review.status)}；当前价可比较：
            {check.price_review.currentpricecomparison === true
              ? "是（仍未批准）"
              : "否或未核验"}
          </p>
          <p>原因代码：{texts(check.price_review.reason_codes)}</p>
          <p>
            条件价草稿状态：
            {shown(
              object(check.price_review.conditional_draft)
                .condition_price_status,
            )}
          </p>
          <p>
            条件价草稿（原生值）：
            {shown(
              object(check.price_review.conditional_draft).condition_price,
            )}
          </p>
          <p>
            条件价阻断：
            {texts(
              object(check.price_review.conditional_draft)
                .condition_price_blockers,
            )}
          </p>
          <details>
            <summary>查看旧检查完整研究、E1 与价格回执</summary>
            <pre style={{ whiteSpace: "pre-wrap", overflowWrap: "anywhere" }}>
              {JSON.stringify(
                {
                  research: check.research,
                  e1: check.e1,
                  historical_e1: check.historical_e1,
                  price_review: check.price_review,
                },
                null,
                2,
              )}
            </pre>
          </details>
        </details>
      ))}
    </div>
  ) : (
    <p>暂无已留存检查。</p>
  );
}

export function LongTermResearchPanel({ symbol }: { symbol?: string }) {
  const [members, setMembers] = useState<LongTermMember[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState<string>();
  const [busyKind, setBusyKind] = useState<
    "membership" | "check" | "history"
  >();
  const [checkErrors, setCheckErrors] = useState<Record<string, boolean>>({});
  const [notice, setNotice] = useState("");
  const [authorization, setAuthorization] = useState(false);
  const [reasons, setReasons] = useState<Record<string, string>>({});
  const [priorities, setPriorities] = useState<Record<string, number>>({});
  const [history, setHistory] = useState<Record<string, LongTermCheck[]>>({});
  const [historyLoading, setHistoryLoading] = useState<Record<string, boolean>>(
    {},
  );
  const [historyErrors, setHistoryErrors] = useState<Record<string, boolean>>(
    {},
  );
  const [historyLoaded, setHistoryLoaded] = useState<Record<string, boolean>>(
    {},
  );
  const [historyOpen, setHistoryOpen] = useState<Record<string, boolean>>({});
  const [taskControlsOpen, setTaskControlsOpen] = useState<
    Record<string, string>
  >({});
  const [selectedTasks, setSelectedTasks] = useState<Record<string, string>>(
    {},
  );
  const locked = useRef(new Set<string>());
  const historyEpoch = useRef<Record<string, number>>({});

  async function readHistory(company: string): Promise<boolean> {
    const epoch = (historyEpoch.current[company] ?? 0) + 1;
    historyEpoch.current[company] = epoch;
    setHistoryLoading((current) => ({ ...current, [company]: true }));
    setHistoryErrors((current) => ({ ...current, [company]: false }));
    try {
      const result = await longTermResearch.history(company);
      if (
        result.action !== "no_order" ||
        !Array.isArray(result.items) ||
        result.items.some(
          (item) =>
            item.symbol !== company ||
            item.action !== "no_order" ||
            !(
              item.scope === "REGISTERED_EVIDENCE_ONLY" ||
              (item.scope === "REGISTERED_INPUT_AND_RETAINED_PUBLIC_UPDATE" &&
                validPlan(item))
            ) ||
            item.model_cost_cny !== 0,
        )
      )
        throw new Error("历史回执边界不符");
      if (historyEpoch.current[company] !== epoch) return false;
      setHistory((current) => ({ ...current, [company]: result.items }));
      setHistoryLoaded((current) => ({ ...current, [company]: true }));
      return true;
    } catch (error) {
      if (historyEpoch.current[company] === epoch) {
        setHistoryErrors((current) => ({ ...current, [company]: true }));
        failure(error);
      }
      return false;
    } finally {
      if (historyEpoch.current[company] === epoch)
        setHistoryLoading((current) => ({ ...current, [company]: false }));
    }
  }

  useEffect(() => {
    let active = true;
    longTermResearch.members().then(
      (value) => {
        if (!active) return;
        if (value.action !== "no_order" || !Array.isArray(value.members)) {
          setLoading(false);
          setNotice("长期跟踪目录暂不可核验。");
          return;
        }
        setMembers(value.members);
        setLoading(false);
        for (const member of value.members) void readHistory(member.symbol);
      },
      (error: unknown) => {
        if (!active) return;
        setLoading(false);
        if (error instanceof ApiError && error.status === 401)
          setAuthorization(true);
        else setNotice("长期跟踪目录暂不可核验。");
      },
    );
    return () => {
      active = false;
    };
  }, []);

  function failure(error: unknown) {
    if (error instanceof ApiError && error.status === 401)
      setAuthorization(true);
    else {
      const reason =
        error instanceof ApiError &&
        typeof error.detail === "string" &&
        /^[A-Z][A-Z0-9_]{2,120}$/.test(error.detail)
          ? error.detail
          : null;
      setNotice(
        reason
          ? `操作未完成（${reason}）；原记录保留，请重试。`
          : "操作未完成或回执无法核验，请重试。",
      );
    }
  }

  async function update(member: LongTermMember, status: ManagedStatus) {
    const reason = (reasons[member.symbol] ?? "").trim();
    if (!reason) {
      setNotice("请先填写加入或状态变更理由。");
      return;
    }
    const priority = priorities[member.symbol] ?? member.priority ?? 2;
    if (![1, 2, 3].includes(priority) || locked.current.has(member.symbol))
      return;
    locked.current.add(member.symbol);
    setBusy(member.symbol);
    setBusyKind("membership");
    setNotice("");
    try {
      const result = await longTermResearch.membership(
        member.symbol,
        status,
        reason,
        priority,
        member.revision,
      );
      if (
        result.symbol !== member.symbol ||
        result.status !== status ||
        result.revision <= member.revision
      )
        throw new Error("成员回执身份或版本不符");
      setMembers((current) =>
        current.map((row) => (row.symbol === member.symbol ? result : row)),
      );
      setReasons((current) => ({ ...current, [member.symbol]: "" }));
    } catch (error) {
      failure(error);
    } finally {
      locked.current.delete(member.symbol);
      setBusy(undefined);
      setBusyKind(undefined);
    }
  }

  async function runCheck(member: LongTermMember, review = false) {
    if (locked.current.has(member.symbol)) return;
    locked.current.add(member.symbol);
    setBusy(member.symbol);
    setBusyKind("check");
    setCheckErrors((current) => ({ ...current, [member.symbol]: false }));
    setNotice("");
    try {
      const check = await (review
        ? longTermResearch.reviewUpdate(member.symbol)
        : longTermResearch.check(member.symbol));
      if (
        check.symbol !== member.symbol ||
        check.action !== "no_order" ||
        !(
          check.scope === "REGISTERED_EVIDENCE_ONLY" ||
          (check.scope === "REGISTERED_INPUT_AND_RETAINED_PUBLIC_UPDATE" &&
            validPlan(check))
        ) ||
        check.model_cost_cny !== 0 ||
        (review && !validPlan(check))
      )
        throw new Error("检查回执边界不符");
      setHistory((current) => ({
        ...current,
        [member.symbol]: [check, ...(current[member.symbol] ?? [])],
      }));
      historyEpoch.current[member.symbol] =
        (historyEpoch.current[member.symbol] ?? 0) + 1;
      setHistoryLoaded((current) => ({ ...current, [member.symbol]: true }));
      setHistoryOpen((current) => ({ ...current, [member.symbol]: true }));
    } catch (error) {
      failure(error);
      setCheckErrors((current) => ({ ...current, [member.symbol]: true }));
    } finally {
      locked.current.delete(member.symbol);
      setBusy(undefined);
      setBusyKind(undefined);
    }
  }

  async function applyUpdate(member: LongTermMember, check: LongTermCheck) {
    if (
      locked.current.has(member.symbol) ||
      member.status !== "ACTIVE" ||
      checkErrors[member.symbol] ||
      historyErrors[member.symbol] ||
      !validPlan(check) ||
      check.check_id !== history[member.symbol]?.[0]?.check_id ||
      check.update_plan?.status !== "E1_READY"
    )
      return;
    locked.current.add(member.symbol);
    setBusy(member.symbol);
    setBusyKind("check");
    setNotice("");
    try {
      const result = await longTermResearch.applyUpdate(
        member.symbol,
        check.check_id,
      );
      if (
        result.action !== "no_order" ||
        result.check_id !== check.check_id ||
        typeof result.reused !== "boolean" ||
        !validWorkbenchTask(result.task, member.symbol) ||
        result.task_id !== result.task.task_id ||
        result.task.operation !== "RECOMPILE_REGISTERED_E1"
      )
        throw new Error("本次 E1 任务回执身份或边界不符");
      historyEpoch.current[member.symbol] =
        (historyEpoch.current[member.symbol] ?? 0) + 1;
      setHistory((current) => ({
        ...current,
        [member.symbol]: (current[member.symbol] ?? []).map((item) =>
          item.check_id === check.check_id
            ? { ...item, e1_execution: { task_id: result.task_id } }
            : item,
        ),
      }));
      setSelectedTasks((current) => ({
        ...current,
        [member.symbol]: result.task_id,
      }));
      setTaskControlsOpen((current) => ({
        ...current,
        [member.symbol]: "RECOMPILE_REGISTERED_E1",
      }));
      setNotice(
        result.reused
          ? "已找回本次复核的既有任务，未重复创建。"
          : "本次 E1 已排队；不改变正式资格，不自动 G3。",
      );
    } catch (error) {
      failure(error);
    } finally {
      locked.current.delete(member.symbol);
      setBusy(undefined);
      setBusyKind(undefined);
    }
  }

  async function toggleHistory(member: LongTermMember) {
    if (historyOpen[member.symbol]) {
      setHistoryOpen((current) => ({ ...current, [member.symbol]: false }));
      return;
    }
    if (historyLoaded[member.symbol]) {
      setHistoryOpen((current) => ({ ...current, [member.symbol]: true }));
      return;
    }
    if (locked.current.has(member.symbol)) return;
    locked.current.add(member.symbol);
    setBusy(member.symbol);
    setBusyKind("history");
    try {
      if (await readHistory(member.symbol))
        setHistoryOpen((current) => ({ ...current, [member.symbol]: true }));
    } finally {
      locked.current.delete(member.symbol);
      setBusy(undefined);
      setBusyKind(undefined);
    }
  }

  return (
    <section
      id="long-term-research"
      aria-label="长期价值研究"
      style={{ borderTop: "3px solid #b42318", paddingTop: 12 }}
    >
      <h2 style={{ color: "#a61b1b" }}>长期价值研究</h2>
      <p>
        仅核对已登记证据；检查不会补采网络资料或启动付费研究，不表示生成新
        E1。所有结果均未批准，action=no_order。
      </p>
      {authorization && (
        <p role="alert">
          本机研究会话未解锁或已过期；请使用本机授权链接重新打开。公共研究内容仍可查看。
        </p>
      )}
      {notice && <p role="status">{notice}</p>}
      {loading && <p role="status">正在读取长期跟踪目录…</p>}
      {!loading && members.length === 0 && <p>目录暂无公司。</p>}
      {!loading &&
        symbol &&
        !members.some((member) => member.symbol === symbol) && (
          <p>此公司未在长期跟踪目录中。</p>
        )}
      {members
        .filter((member) => !symbol || member.symbol === symbol)
        .map((member) => (
          <article
            key={member.symbol}
            style={{ borderTop: "1px solid #e7d4d1", padding: "12px 0" }}
          >
            <h3>
              <a href={`/decisions/${member.symbol}?strategy=value`}>
                {member.name}（{member.symbol}）
              </a>
            </h3>
            <p>
              {labels[member.status]} · 优先级 {member.priority} · 版本{" "}
              {member.revision} · 更新 {member.updated_at ?? "未记录"}
            </p>
            <p>现有理由：{member.reason || "未填写"}</p>
            {historyLoading[member.symbol] && (
              <p role="status">正在读取已留存历史（只读，不执行研究）…</p>
            )}
            {historyErrors[member.symbol] && (
              <p role="alert">历史检查暂不可读取；当前资格仍未核验。</p>
            )}
            {history[member.symbol]?.[0] &&
              latestSummary(history[member.symbol][0])}
            {historyLoaded[member.symbol] &&
              !history[member.symbol]?.length && (
                <p>尚无已留存检查；未生成新的研究或 E1。</p>
              )}
            {(history[member.symbol] ?? [])
              .filter((check) => check.update_plan || check.e1_execution)
              .map((check) => (
                <section key={check.check_id} aria-label="变化复核更新计划">
                  <p>
                    复核编号：{check.check_id} · {check.checked_at}
                  </p>
                  {validPlan(check) ? (
                    <>
                      <p>{updateLabels[check.update_plan!.status]}</p>
                      <p>
                        原因：
                        {check.update_plan!.reason_codes.join("；") || "未提供"}
                      </p>
                      <p>
                        变化字段：
                        {check.update_plan!.changed_fields.join("、") || "无"}
                      </p>
                      <p>
                        本次分流不代表公告材料性已通过；E1
                        仅重算已有来源绑定修订，不是本次公告自动修订。不写当前候选、不自动
                        G3。
                      </p>
                      {check.update_plan!.public_update && (
                        <p>
                          公共公告任务：
                          {check.update_plan!.public_update.task_id} ·{" "}
                          {check.update_plan!.public_update.classification} ·{" "}
                          {check.update_plan!.public_update.scan_from} 至{" "}
                          {check.update_plan!.public_update.scan_to}
                        </p>
                      )}
                      {check.update_plan!.status === "E1_READY" &&
                        !check.e1_execution && (
                          <button
                            type="button"
                            disabled={
                              busy === member.symbol ||
                              member.status !== "ACTIVE" ||
                              check.check_id !==
                                history[member.symbol]?.[0]?.check_id ||
                              !!checkErrors[member.symbol] ||
                              !!historyErrors[member.symbol]
                            }
                            onClick={() => void applyUpdate(member, check)}
                          >
                            执行本次E1更新（¥0）
                          </button>
                        )}
                    </>
                  ) : (
                    <p role="alert">更新计划合同未核验，不能执行 E1。</p>
                  )}
                  {check.e1_execution &&
                    /^rt-[a-f0-9]{32}$/.test(check.e1_execution.task_id) && (
                      <button
                        type="button"
                        disabled={busy === member.symbol}
                        onClick={() => {
                          setSelectedTasks((current) => ({
                            ...current,
                            [member.symbol]: check.e1_execution!.task_id,
                          }));
                          setTaskControlsOpen((current) => ({
                            ...current,
                            [member.symbol]: "RECOMPILE_REGISTERED_E1",
                          }));
                        }}
                      >
                        查看本次E1任务 {check.e1_execution.task_id}
                      </button>
                    )}
                </section>
              ))}
            <label>
              变更理由{" "}
              <input
                aria-label={`${member.symbol}变更理由`}
                value={reasons[member.symbol] ?? ""}
                onChange={(event) =>
                  setReasons((current) => ({
                    ...current,
                    [member.symbol]: event.target.value,
                  }))
                }
              />
            </label>{" "}
            <label>
              优先级{" "}
              <select
                aria-label={`${member.symbol}优先级`}
                value={priorities[member.symbol] ?? member.priority ?? 2}
                onChange={(event) =>
                  setPriorities((current) => ({
                    ...current,
                    [member.symbol]: Number(event.target.value),
                  }))
                }
              >
                {[1, 2, 3].map((value) => (
                  <option key={value} value={value}>
                    {value}
                  </option>
                ))}
              </select>
            </label>{" "}
            {actions(member.status).map((action) => (
              <button
                key={action.status}
                type="button"
                disabled={
                  busy === member.symbol ||
                  !(reasons[member.symbol] ?? "").trim()
                }
                onClick={() => void update(member, action.status)}
              >
                {action.label}
              </button>
            ))}{" "}
            <button
              type="button"
              disabled={busy === member.symbol || member.status !== "ACTIVE"}
              onClick={() => void runCheck(member)}
            >
              核对已登记证据（¥0）
            </button>{" "}
            <button
              type="button"
              disabled={busy === member.symbol || member.status !== "ACTIVE"}
              onClick={() => void runCheck(member, true)}
            >
              复核变化并准备更新（¥0）
            </button>{" "}
            <button
              type="button"
              disabled={busy === member.symbol}
              onClick={() => void toggleHistory(member)}
            >
              {historyOpen[member.symbol] ? "收起历史" : "查看历史"}
            </button>
            {historyLoaded[member.symbol] && (
              <button
                type="button"
                disabled={historyLoading[member.symbol]}
                onClick={() => void readHistory(member.symbol)}
              >
                刷新已留存历史
              </button>
            )}
            {busy === member.symbol && (
              <p role="status">
                {busyKind === "check"
                  ? "正在冷重放已登记证据，可能超过一分钟；请勿重复点击。"
                  : busyKind === "history"
                    ? "正在读取已留存历史，不执行研究。"
                    : "正在核验状态变更回执，请勿重复点击。"}
              </p>
            )}
            {checkErrors[member.symbol] && (
              <p role="alert">
                本次检查失败，未生成新的成功回执；下方若有记录均为此前留存的历史检查。
              </p>
            )}
            {historyOpen[member.symbol] && (
              <CheckHistory checks={history[member.symbol] ?? []} />
            )}
            <p>
              <button
                type="button"
                onClick={() => {
                  setSelectedTasks((current) => ({
                    ...current,
                    [member.symbol]: "",
                  }));
                  setTaskControlsOpen((current) => ({
                    ...current,
                    [member.symbol]:
                      current[member.symbol] === "LONG_TERM_PUBLIC_UPDATE"
                        ? ""
                        : "LONG_TERM_PUBLIC_UPDATE",
                  }));
                }}
              >
                更新本公司／查看任务
              </button>
            </p>
            <p>
              <button
                type="button"
                onClick={() => {
                  setSelectedTasks((current) => ({
                    ...current,
                    [member.symbol]: "",
                  }));
                  setTaskControlsOpen((current) => ({
                    ...current,
                    [member.symbol]:
                      current[member.symbol] === "RECOMPILE_REGISTERED_E1"
                        ? ""
                        : "RECOMPILE_REGISTERED_E1",
                  }));
                }}
              >
                {taskControlsOpen[member.symbol] === "RECOMPILE_REGISTERED_E1"
                  ? "收起重算已有修订／查看任务"
                  : "重算已有修订／查看任务"}
              </button>{" "}
              如需重算已登记 E1，请在既有任务控制中选择
              RECOMPILE_REGISTERED_E1；这不是本页检查，也不会自动启动。
            </p>
            {taskControlsOpen[member.symbol] && (
              <TransparentTaskControls
                key={
                  member.symbol +
                  taskControlsOpen[member.symbol] +
                  (selectedTasks[member.symbol] ?? "")
                }
                symbol={member.symbol}
                initialOperation={taskControlsOpen[member.symbol]}
                initialTaskId={selectedTasks[member.symbol]}
                onTerminal={() => {
                  void readHistory(member.symbol).then(() =>
                    setNotice(
                      "任务已结束并刷新留存历史；如需消费修订后的登记输入，请手动点“核对已登记证据”。",
                    ),
                  );
                }}
              />
            )}
          </article>
        ))}
    </section>
  );
}
