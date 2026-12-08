import type { Applicability, RetrospectiveObservation } from "./industryBoard";
export type EntityType = "stock" | "industry" | "index";
export type BandMode = "CURRENT_WINDOW_FIXED" | "ROLLING_ASOF";
export interface Entity {
  entity_type: EntityType;
  entity_id: string;
  name: string;
  [key: string]: unknown;
}
export interface Identity {
  snapshot_id: string;
  rank_snapshot_id?: string;
  entity_type: EntityType;
  entity_id: string;
  series_id?: string;
}
export interface Point {
  date: string;
  pe: number | string | null;
  mean?: number | string | null;
  lower?: number | string | null;
  upper?: number | string | null;
  market_cap?: number | string | null;
  earnings_ttm?: number | string | null;
  member_count?: number | null;
  profitable_count?: number | null;
  loss_count?: number | null;
  unknown_count?: number | null;
  expected_member_count?: number | null;
  actual_member_count?: number | null;
  missing_members?: unknown;
  point_evidence_id?: string;
  reason_code?: string;
}
export interface Series {
  applicability?: Applicability;
  retrospective_observation?: RetrospectiveObservation;
  historical_signal_eligible?: boolean;
  identity: Identity;
  method: Record<string, unknown>;
  coverage: Record<string, unknown>;
  summary: Record<string, unknown>;
  points: Point[];
}
export interface Task {
  task_id: string;
  status: string;
  operation: string;
  current_step?: string;
  completed_steps?: number;
  total_steps?: number;
  allowed_actions: ("cancel" | "retry" | "resume")[];
  error_detail?: string;
  latest_published_snapshot_id?: string;
}
export interface Snapshot {
  warnings?: string[];
  industry_preflight?: { status: string; reason: string; source_url?: string };
  entities?: Entity[];
  snapshot_id?: string;
  rank_snapshot_id?: string;
  as_of_trade_date?: string;
  readiness: string;
  ranking_scope?: string;
  coverage: Record<string, unknown>;
  engineering_milestones?: unknown[];
  runtime_progress?: unknown;
  latest_task?: Task;
}
export interface Detail {
  reported_dividend_events?: unknown[];
  dividend_reason?: string;
  reason?: string;
  identity: Identity;
  name: string;
  available_series: { series_id: string; name?: string }[];
  default_series_id?: string;
  industry_links: Entity[];
  index_links: Entity[];
  coverage: Record<string, unknown>;
  implemented_dividend_events?: unknown[];
  planned_dividend_events?: unknown[];
}
export interface Catalog {
  entities?: Entity[];
  stocks?: Entity[];
  indices?: Entity[];
}
