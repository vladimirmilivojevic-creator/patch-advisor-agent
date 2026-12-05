import type { ActionStatus, Decision, Role } from "./types";

export const DECISION_LABEL: Record<Decision, string> = {
  deploy_now: "Deploy now",
  deploy_next_window: "Next window",
  hold: "Hold",
  no_action: "No action",
};

export const STATUS_LABEL: Record<ActionStatus, string> = {
  pending_approval: "Waiting for approval",
  no_approval_needed: "Nothing to deploy",
  blocked: "Blocked by the guard",
  approved: "Approved · deploying",
  rejected: "Rejected",
};

export const ROLE_LABEL: Record<Role, string> = {
  analyst: "Security analyst",
  approver: "Change approver",
  auditor: "Auditor",
};

export const MODE_LABEL = { replay: "Recorded replay", live: "Live model", rules: "Rules, no LLM" } as const;

export const pct = (value: number) => `${Math.round(value * 100)}%`;

export const usd = (value: number) => (value < 0.01 ? `$${value.toFixed(4)}` : `$${value.toFixed(3)}`);

export const ms = (value: number) => (value >= 1000 ? `${(value / 1000).toFixed(1)} s` : `${value} ms`);

export function dateTime(value: string) {
  return new Date(value).toLocaleString("en-GB", { dateStyle: "medium", timeStyle: "short" });
}

/** Scenario days and rollout times are wall-clock values of the tenant: show them as written. */
export function wallClock(value: string) {
  const [day, time] = value.split("T");
  const label = new Date(`${day}T00:00:00`).toLocaleDateString("en-GB", {
    weekday: "short",
    day: "numeric",
    month: "short",
    year: "numeric",
  });
  return time ? `${label}, ${time.slice(0, 5)}` : label;
}

/** Tool arguments and results arrive as objects or as JSON text, depending on the provider. */
export function asObject(value: unknown): unknown {
  if (typeof value !== "string") return value;
  try {
    return JSON.parse(value);
  } catch {
    return value;
  }
}

export function pretty(value: unknown) {
  const parsed = asObject(value);
  return typeof parsed === "string" ? parsed : JSON.stringify(parsed, null, 2);
}
