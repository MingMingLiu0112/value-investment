import { ApiError, getLocalSessionToken, type ValueWorkbenchTask } from "./api";

export type MembershipStatus = "NOT_JOINED" | "ACTIVE" | "PAUSED" | "ARCHIVED";
export type ManagedStatus = Exclude<MembershipStatus, "NOT_JOINED">;

export interface LongTermMember {
  symbol: string;
  name: string;
  status: MembershipStatus;
  reason: string;
  priority: number;
  revision: number;
  updated_at: string | null;
}

export interface LongTermUpdatePlan {
  status:
    "E1_READY" | "NO_RECALCULATION" | "F2_ONLY" | "INPUT_REQUIRED" | "BLOCKED";
  reason_codes: string[];
  changed_fields: string[];
  update_binding?: { path: string; sha256: string };
  public_update?: {
    task_id: string;
    classification: string;
    scan_from: string;
    scan_to: string;
  };
  formal_eligibility: false;
}
export interface LongTermCheck {
  update_plan?: LongTermUpdatePlan;
  e1_execution?: {
    task_id: string;
    status?: string;
    currently_consumable?: boolean;
    result_binding?: { path: string; sha256: string } | null;
  };
  check_id: string;
  symbol: string;
  checked_at: string;
  classification:
    | "INITIAL_REVIEW"
    | "NO_CHANGE"
    | "PRICE_REVIEW"
    | "RESEARCH_INPUT_CHANGED"
    | "BLOCKED";
  scope:
    "REGISTERED_EVIDENCE_ONLY" | "REGISTERED_INPUT_AND_RETAINED_PUBLIC_UPDATE";
  model_cost_cny: 0;
  modules?: { module_id: string; activity: string; status: string }[];
  research: Record<string, unknown>;
  e1: Record<string, unknown>;
  historical_e1?: Record<string, unknown> | null;
  price_review: Record<string, unknown>;
  previous_check_id: string | null;
  action: "no_order";
}

const base = "/api/v1/value/long-term-research";

async function request<T>(
  path: string,
  method: "GET" | "POST",
  body?: object,
): Promise<T> {
  const token = method === "POST" ? await getLocalSessionToken() : null;
  const response = await fetch(base + path, {
    method,
    credentials: "same-origin",
    headers: token
      ? { "X-Local-Session": token, "Content-Type": "application/json" }
      : undefined,
    ...(body ? { body: JSON.stringify(body) } : {}),
  });
  let payload: unknown;
  try {
    payload = await response.json();
  } catch {
    throw new Error("长期跟踪响应无法核验");
  }
  if (!payload || typeof payload !== "object" || Array.isArray(payload))
    throw new Error("长期跟踪响应无法核验");
  const data = payload as Record<string, unknown>;
  if (!response.ok)
    throw new ApiError(
      response.status,
      String(data.status ?? "HTTP_ERROR"),
      typeof data.reason === "string" &&
        /^[A-Z][A-Z0-9_]{2,120}$/.test(data.reason)
        ? data.reason
        : null,
    );
  if (data.action !== "no_order") throw new Error("长期跟踪响应边界不符");
  return payload as T;
}

function symbolPath(symbol: string): string {
  if (!/^\d{6}$/.test(symbol)) throw new Error("证券代码格式不符");
  return "/" + symbol;
}

export const longTermResearch = {
  members: () =>
    request<{ members: LongTermMember[]; action: "no_order" }>("", "GET"),
  membership: (
    symbol: string,
    status: ManagedStatus,
    reason: string,
    priority: number,
    expected_revision: number,
  ) =>
    request<LongTermMember>(symbolPath(symbol) + "/membership", "POST", {
      status,
      reason,
      priority,
      expected_revision,
    }),
  check: (symbol: string) =>
    request<LongTermCheck>(symbolPath(symbol) + "/check", "POST", {}),
  reviewUpdate: (symbol: string) =>
    request<LongTermCheck>(symbolPath(symbol) + "/review-update", "POST", {}),
  applyUpdate: (symbol: string, check_id: string) =>
    request<{
      action: "no_order";
      check_id: string;
      task_id: string;
      task: ValueWorkbenchTask;
      reused: boolean;
    }>(symbolPath(symbol) + "/apply-update", "POST", { check_id }),
  history: (symbol: string) =>
    request<{ items: LongTermCheck[]; action: "no_order" }>(
      symbolPath(symbol) + "/history",
      "GET",
    ),
};
