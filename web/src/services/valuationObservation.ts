import type { IndustryBoard, BoardPreferences } from "../types/industryBoard";
import { getLocalSessionToken } from "./api";
import type {
  Snapshot,
  Catalog,
  Entity,
  Detail,
  Series,
  Task,
  BandMode,
} from "../types/valuationObservatory";
export async function request<T>(
  path: string,
  signal?: AbortSignal,
  body?: unknown,
): Promise<T> {
  const headers: Record<string, string> = {};
  if (body !== undefined || path.startsWith("tasks/")) {
    headers["X-Local-Session"] = await getLocalSessionToken();
  }
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const response = await fetch("/api/v1/valuation-observation/" + path, {
    signal,
    credentials: "same-origin",
    headers,
    method: body === undefined ? "GET" : "POST",
    ...(body === undefined ? {} : { body: JSON.stringify(body) }),
  });
  if (response.status === 401)
    throw new Error(
      "本地会话已过期，请从本机启动脚本的一次性链接重新解锁工作台",
    );
  const result = await response.json();
  if (result.action !== "no_order" || result.formal_eligibility !== false)
    throw new Error("估值观察响应契约不符");
  if (!response.ok)
    throw new Error(
      `${response.status}: ${result.error?.message ?? result.detail ?? result.status}`,
    );
  return result.data as T;
}
const query = (snapshot: string) =>
  "?snapshot_id=" + encodeURIComponent(snapshot);
const entityPath = (e: Entity) =>
  `entities/${encodeURIComponent(e.entity_type)}/${encodeURIComponent(e.entity_id)}`;
export const valuationObservation = {
  board: (years: number, signal?: AbortSignal, snapshot?: string) =>
    request<IndustryBoard>(
      `board?window_years=${years}${snapshot ? `&snapshot_id=${encodeURIComponent(snapshot)}` : ""}`,
      signal,
    ),
  preferences: (signal?: AbortSignal) =>
    request<BoardPreferences>("preferences", signal),
  favorite: (entity_id: string, starred: boolean) =>
    request<BoardPreferences>("preferences", undefined, { entity_id, starred }),
  catalog: (s?: AbortSignal) => request<Catalog>("catalog", s),
  overview: (s?: AbortSignal) => request<Snapshot>("overview", s),
  list: (
    kind: "ranking" | "industries" | "indices",
    snapshot: string,
    s?: AbortSignal,
  ) =>
    request<{ items: Entity[]; ranking_scope?: string }>(
      kind + query(snapshot),
      s,
    ),
  entity: (e: Entity, snapshot: string, s?: AbortSignal) =>
    request<Detail>(entityPath(e) + query(snapshot), s),
  series: (
    e: Entity,
    snapshot: string,
    id: string,
    years: number,
    mode: BandMode,
    s?: AbortSignal,
  ) =>
    request<Series>(
      entityPath(e) +
        "/series" +
        query(snapshot) +
        `&series_id=${encodeURIComponent(id)}&window_years=${years}&band_mode=${mode}`,
      s,
    ),
  evidence: (id: string, s?: AbortSignal) =>
    request<Record<string, unknown>>("evidence/" + encodeURIComponent(id), s),
  task: (id: string, s?: AbortSignal) =>
    request<Task>("tasks/" + encodeURIComponent(id), s),
  create: (operation: string, snapshot?: string) =>
    request<Task>("tasks", undefined, {
      operation,
      request_key: crypto.randomUUID(),
      payload:
        operation === "COMPLETE_MISSING"
          ? { base_snapshot_id: snapshot }
          : { as_of_trade_date: null, top_n: 30 },
    }),
  control: (id: string, action: string) =>
    request<Task>(`tasks/${encodeURIComponent(id)}/${action}`, undefined, {}),
};
