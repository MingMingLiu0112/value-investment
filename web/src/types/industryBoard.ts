import type { Entity, Point, Task } from "./valuationObservatory";
export type BoardTag = {
  code: string;
  category:
    | "VALUATION"
    | "FUNDAMENTAL"
    | "DATA"
    | "HISTORY"
    | "USER"
    | "RESEARCH"
    | "APPLICABILITY";
  label: string;
  reason?: string;
  rule?: string;
  values?: unknown;
  period?: string;
  comparison_period?: string;
  source_refs?: unknown;
  updated_at?: string;
};
export type ApplicabilityStatus =
  "REFERENCE_OK" | "CAUTION" | "NOT_APPLICABLE" | "UNKNOWN";
export interface Applicability {
  status: ApplicabilityStatus;
  reason_codes: string[];
  summary?: string;
  evidence_refs?: unknown;
  diagnostics?: Record<string, unknown>;
  rule_version?: string;
  satisfied_conditions?: string[];
  missing_evidence?: string[];
  risk_factors?: string[];
  policy_evidence_refs?: unknown;
  limitation?: string;
}
export interface RetrospectiveObservation {
  eligible: boolean;
  state: string;
  basis: string;
  attention_level: string;
  reason_codes: string[];
}
export interface BoardCoverage {
  target?: number | null;
  valid?: number | null;
  with_current_pe?: number | null;
  with_curve?: number | null;
  reference_valid?: number | null;
  retrospective_eligible?: number | null;
  historical_signal_eligible?: number | null;
  applicability_counts?: Partial<Record<ApplicabilityStatus, number>>;
}
export interface BoardObject extends Entity {
  membership?: {
    snapshot_date?: string;
    complete?: boolean;
    members?: { entity_id: string; issuer_id?: string; listed_from?: string }[];
    source_refs?: unknown;
  };
  expected_member_count?: number | null;
  actual_member_count?: number | null;
  missing_members?: unknown;
  gaps?: unknown;
  applicability?: Applicability;
  retrospective_observation?: RetrospectiveObservation;
  historical_signal_eligible?: boolean;
  selection_basis?: {
    selection_reason?: string;
    reviewed_on?: string;
    sources?: unknown;
    latest_review_notes?: string[];
    latest_review_note_scope?: string;
  };
  current_basis?: Record<string, unknown>;
  financial_quality_status?: string;
  comparison_trade_date?: string;
  stock_id?: string;
  stock_code?: string;
  current_pe?: string | number | null;
  pe_ttm?: string | number | null;
  percentile?: string | number | null;
  data_status?: string;
  observation_state?: string;
  reasons?: string[];
  tags?: BoardTag[];
  points?: Point[];
  method?: Record<string, unknown>;
  statistics?: Record<string, unknown>;
  sources?: unknown;
  pit?: boolean;
  latest_point_date?: string;
  default_series_id?: string;
  available_series?: { series_id: string }[];
  research_mode_label?: string;
  valuation_guidance?: string;
  research_risks?: string[];
  industry_id?: string;
}
export interface IndustryTile {
  industry_id: string;
  industry_name: string;
  industry_code: string;
  industry_index_code: string;
  taxonomy: string;
  level: string;
  display_order: number;
  representative_count: number;
  industry: BoardObject;
  representatives: BoardObject[];
  tags?: BoardTag[];
  representative_attention?: unknown;
}
export interface IndustryBoard {
  schema_version: string;
  snapshot_id: string | null;
  selection_id: string;
  as_of_trade_date: string | null;
  years: number;
  tiles: IndustryTile[];
  indices: BoardObject[];
  coverage: Record<string, BoardCoverage>;
  user_overrides?: unknown;
  latest_task?: Task;
  calculation_ms?: number;
  user_override_count?: number;
}
export interface BoardPreferences {
  favorites: string[];
  updated_at?: string;
  origin?: string;
}
