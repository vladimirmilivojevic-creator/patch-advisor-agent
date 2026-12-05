"use client";

import Link from "next/link";
import { useState } from "react";
import PlanCard from "@/components/PlanCard";
import { Badge, Card, Empty, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { wallClock } from "@/lib/format";
import { useApprovals } from "@/lib/hooks";
import type { Action } from "@/lib/types";

export default function ApprovalsPage() {
  const { user } = useAuth();
  const { data, error, isLoading } = useApprovals();
  const [decided, setDecided] = useState<Action[]>([]);
  const onDecided = (action: Action) => setDecided((previous) => [action, ...previous]);
  return (
    <>
      <PageHeader
        title="Approval queue"
        subtitle="Deploy actions proposed by the agent. Approving re-checks the policy guard, then runs deploy_patch with exactly these targets. Nobody approves a plan they started."
      />
      {user?.role !== "approver" && (
        <div className="mb-4 rounded-lg border border-slate-200 bg-white px-3 py-2 text-sm text-slate-600">
          You can look, but only a change approver can decide. Switch role at the top right.
        </div>
      )}
      <ErrorBox error={error} />
      {isLoading && <Loading />}
      {decided.length > 0 && (
        <section className="mb-8">
          <h2 className="mb-2 text-sm font-semibold text-slate-800">Decided just now</h2>
          <div className="grid gap-3 lg:grid-cols-2">
            {decided.map((action) => (
              <PlanCard key={action.id} action={action} showEval={false} />
            ))}
          </div>
        </section>
      )}
      {data?.length === 0 && (
        <Card>
          <Empty>Nothing is waiting. Run the agent as the analyst to create a plan.</Empty>
        </Card>
      )}
      <div className="space-y-8">
        {data?.map((run) => (
          <section key={run.id} data-testid={`approval-run-${run.id}`}>
            <div className="mb-2 flex flex-wrap items-center gap-2">
              <Link href={`/runs/${run.id}`} className="font-medium text-indigo-700 hover:underline">
                Run #{run.id}
              </Link>
              <span className="text-sm text-slate-600">
                {run.scenario_title} · feed of {wallClock(run.as_of)} · {run.model_label} · by {run.created_by}
              </span>
              <Badge tone="amber">{run.pending} waiting</Badge>
            </div>
            <div className="grid gap-3 lg:grid-cols-2">
              {run.plan
                .filter((a) => a.status === "pending_approval")
                .map((action) => (
                  <PlanCard key={action.id} action={action} showEval={false} onDecided={onDecided} />
                ))}
            </div>
          </section>
        ))}
      </div>
    </>
  );
}
