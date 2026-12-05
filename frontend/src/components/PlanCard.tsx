"use client";

import { useState } from "react";
import { useAuth } from "@/lib/auth";
import { DECISION_LABEL, wallClock } from "@/lib/format";
import { useDecide } from "@/lib/hooks";
import type { Action, Deployment } from "@/lib/types";
import { Badge, Button, DecisionBadge, ErrorBox, Host, StatusBadge } from "./ui";

const RING_LABEL = { pilot: "Pilot", broad: "Broad", servers: "Servers" } as const;

export function DeploymentRings({ deployment }: { deployment: Deployment }) {
  return (
    <div className="mt-3 rounded-lg border border-emerald-200 bg-emerald-50/50 p-3" data-testid="deployment">
      <div className="mb-2 flex items-center justify-between text-xs">
        <span className="font-semibold text-emerald-800">
          deploy_patch · <code className="font-mono">{deployment.patch_id}</code>
        </span>
        <Badge tone="green">simulated rollout</Badge>
      </div>
      <ol className="grid gap-2 sm:grid-cols-3">
        {deployment.rings.map((ring, i) => (
          <li
            key={ring.ring}
            className="animate-rise rounded-md bg-white p-2 ring-1 ring-emerald-100"
            style={{ animationDelay: `${i * 120}ms` }}
          >
            <div className="flex items-baseline justify-between">
              <span className="text-xs font-semibold text-slate-800">
                {i + 1}. {RING_LABEL[ring.ring]}
              </span>
              <span className="text-[11px] text-slate-500">{wallClock(ring.starts_at)}</span>
            </div>
            <ul className="mt-1.5 space-y-1">
              {ring.endpoints.map((e) => (
                <li key={e.hostname} className="flex items-center justify-between gap-2 text-[11px]">
                  <Host name={e.hostname} />
                  <span
                    className={
                      e.status.startsWith("installing")
                        ? "text-emerald-700"
                        : e.status.startsWith("queued")
                          ? "text-amber-700"
                          : "text-slate-500"
                    }
                  >
                    {e.status.split(":")[0]}
                  </span>
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </div>
  );
}

function DecideButtons({ action, onDecided }: { action: Action; onDecided?: (action: Action) => void }) {
  const decide = useDecide();
  const [comment, setComment] = useState("");
  return (
    <div className="mt-3 rounded-lg bg-amber-50/60 p-3 ring-1 ring-amber-200">
      <div className="flex flex-wrap items-center gap-2">
        <input
          className="min-w-0 flex-1 rounded-md border border-slate-300 bg-white px-2 py-1 text-sm"
          placeholder="Comment for the audit log (optional)"
          value={comment}
          onChange={(e) => setComment(e.target.value)}
        />
        <Button
          variant="approve"
          disabled={decide.isPending}
          onClick={() => decide.mutate({ id: action.id, approve: true, comment }, { onSuccess: onDecided })}
        >
          Approve &amp; deploy
        </Button>
        <Button
          variant="danger"
          disabled={decide.isPending}
          onClick={() => decide.mutate({ id: action.id, approve: false, comment }, { onSuccess: onDecided })}
        >
          Reject
        </Button>
      </div>
      <div className="mt-2">
        <ErrorBox error={decide.error} />
      </div>
    </div>
  );
}

export default function PlanCard({
  action,
  showEval = true,
  onDecided,
}: {
  action: Action;
  showEval?: boolean;
  onDecided?: (action: Action) => void;
}) {
  const { user } = useAuth();
  const matches = action.label === action.decision;
  const baselineWrong = action.label && action.baseline_decision && action.baseline_decision !== action.label;
  return (
    <article
      className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm"
      data-testid={`action-${action.advisory_id}`}
    >
      <header className="flex flex-wrap items-start justify-between gap-2">
        <div className="min-w-0">
          <div className="text-xs font-medium text-slate-500">{action.advisory_id}</div>
          <h3 className="font-medium text-slate-900">{action.advisory_title}</h3>
        </div>
        <div className="flex items-center gap-1.5">
          <DecisionBadge decision={action.decision} />
          <StatusBadge status={action.status} />
        </div>
      </header>

      <p className="mt-2 text-sm text-slate-700">{action.reason}</p>
      {action.compensating_control && (
        <p className="mt-1.5 text-sm text-amber-800">
          <span className="font-medium">Compensating control:</span> {action.compensating_control}
        </p>
      )}

      {action.targets.length > 0 && (
        <div className="mt-3 flex flex-wrap items-center gap-1.5 text-xs text-slate-500">
          <span>Targets</span>
          {action.targets.map((t) => (
            <Host key={t} name={t} />
          ))}
          <span className="ml-1">· rings {action.rings.map((r) => RING_LABEL[r]).join(" → ")}</span>
        </div>
      )}

      {action.warnings.map((w) => (
        <div key={w} className="mt-2 rounded-md bg-amber-50 px-2 py-1 text-xs text-amber-800">
          ⚠ {w}
        </div>
      ))}
      {action.guard_problems.map((p) => (
        <div key={p} className="mt-2 rounded-md bg-rose-50 px-2 py-1 text-xs text-rose-700">
          Policy guard: {p}
        </div>
      ))}

      {showEval && action.label && (
        <div className="mt-3 flex flex-wrap items-center gap-2 border-t border-slate-100 pt-2 text-xs text-slate-500">
          <Badge tone={matches ? "green" : "red"} title={action.label_why ?? undefined}>
            {matches ? "✓ matches label" : `✗ label: ${DECISION_LABEL[action.label]}`}
          </Badge>
          {action.baseline_decision && (
            <span>
              Rules baseline: {DECISION_LABEL[action.baseline_decision]}
              {baselineWrong ? " (wrong)" : ""}
            </span>
          )}
          {action.label_why && <span className="basis-full text-slate-400">Why: {action.label_why}</span>}
        </div>
      )}

      {action.status === "pending_approval" && user?.role === "approver" && (
        <DecideButtons action={action} onDecided={onDecided} />
      )}
      {action.decided_by && (
        <div className="mt-2 text-xs text-slate-500">
          {action.status === "rejected" ? "Rejected" : "Decided"} by {action.decided_by}
          {action.decision_comment ? ` · “${action.decision_comment}”` : ""}
        </div>
      )}
      {action.deployment && <DeploymentRings deployment={action.deployment} />}
    </article>
  );
}
