// Response shapes of the FastAPI backend (see backend/app/schemas.py).

export type Role = "analyst" | "approver" | "auditor";
export type Ring = "pilot" | "broad" | "servers";
export type Decision = "deploy_now" | "deploy_next_window" | "hold" | "no_action";
export type ActionStatus = "pending_approval" | "no_approval_needed" | "blocked" | "approved" | "rejected";

export interface Me {
  id: number;
  email: string;
  name: string;
  role: Role;
  org_slug: string;
  org_name: string;
}

export interface Software {
  name: string;
  version: string;
}

export interface Endpoint {
  hostname: string;
  os: string;
  ring: Ring;
  criticality: string;
  internet_facing: boolean;
  online: boolean;
  owner_email: string;
  ip_address: string;
  notes: string;
  software: Software[];
  model_view: Record<string, unknown>;
}

export interface RingWindow {
  description: string;
  days: string[];
  start: string;
  hours: number;
}

export interface OrgPolicy {
  org_name: string;
  industry: string;
  policy: {
    rings: Record<Ring, RingWindow>;
    change_freeze: { start: string; end: string; reason: string } | null;
  };
}

export interface FeedItem {
  id: string;
  title: string;
  cvss: number;
  kev: boolean;
  patch_status: "available" | "pulled";
  affected: string[];
}

export interface Scenario {
  id: string;
  title: string;
  as_of: string;
  in_freeze: boolean;
  feed: FeedItem[];
  open_findings: number;
}

export interface Model {
  id: string;
  label: string;
  provider: string;
  recorded: boolean;
  live: boolean;
}

export interface Deployment {
  patch_id: string;
  simulated: boolean;
  rings: { ring: Ring; starts_at: string; endpoints: { hostname: string; status: string }[] }[];
}

export interface Action {
  id: number;
  advisory_id: string;
  advisory_title: string;
  decision: Decision;
  targets: string[];
  rings: Ring[];
  reason: string;
  compensating_control: string | null;
  status: ActionStatus;
  guard_problems: string[];
  warnings: string[];
  decided_by: string | null;
  decided_at: string | null;
  decision_comment: string;
  deployment: Deployment | null;
  label: Decision | null;
  label_why: string | null;
  baseline_decision: Decision | null;
}

export interface ToolCall {
  id: number;
  run_id: number;
  seq: number;
  tool: string;
  actor: string;
  args: Record<string, unknown>;
  result: unknown;
  status: "ok" | "error";
  duration_ms: number;
  redactions: number;
  created_at: string;
}

export interface RunSummary {
  id: number;
  scenario_id: string;
  scenario_title: string;
  as_of: string;
  model_id: string;
  model_label: string;
  mode: "replay" | "live" | "rules";
  status: "completed" | "failed";
  created_by: string;
  created_at: string;
  actions: number;
  pending: number;
  correct: number;
}

/** One part of a model message, as PydanticAI stores it. */
export interface MessagePart {
  part_kind: string; // user-prompt, tool-call, tool-return, retry-prompt, text
  tool_name?: string;
  args?: Record<string, unknown> | string;
  content?: unknown;
  tool_call_id?: string;
}

export interface Message {
  kind: "request" | "response";
  parts: MessagePart[];
  instructions?: string | null;
  usage?: { input_tokens?: number; output_tokens?: number };
}

export interface RunDetail extends RunSummary {
  summary: string;
  error: string | null;
  requests: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
  model_ms: number;
  duration_ms: number;
  redactions: number;
  trace_id: string;
  plan: Action[];
  messages: Message[];
  tool_calls: ToolCall[];
}

export interface DecisionLog {
  action_id: number;
  run_id: number;
  advisory_id: string;
  decision: Decision;
  status: ActionStatus;
  decided_by: string | null;
  decided_at: string;
  comment: string;
}

export interface EvalMetrics {
  valid_plans: number;
  cases: number;
  accuracy: number;
  correct: number;
  decisions: number;
  urgent_recall: number;
  unsafe: number;
  scope_errors: number;
  sensitive_sent: number;
  avg_requests: number;
  avg_tool_calls: number;
  avg_model_ms: number;
  input_tokens: number;
  output_tokens: number;
  cost_per_run_usd: number;
}

export interface EvalCaseResult {
  ok: boolean;
  error?: string;
  decisions?: Record<string, Decision>;
  correct: number;
  unsafe?: string[];
  scope_errors?: string[];
}

export interface EvalReport {
  generated_at: string;
  dataset: { cases: number; decisions: number; labels: Partial<Record<Decision, number>> };
  models: { id: string; label: string; metrics: EvalMetrics }[];
  cases: {
    id: string;
    title: string;
    org: string;
    labels: Record<string, Decision>;
    results: Record<string, EvalCaseResult>;
  }[];
}
