"use client";

import { useParams } from "next/navigation";
import AgentTimeline from "@/components/AgentTimeline";
import PlanCard from "@/components/PlanCard";
import { Badge, Card, ErrorBox, Loading, PageHeader, Stat } from "@/components/ui";
import { dateTime, MODE_LABEL, ms, usd, wallClock } from "@/lib/format";
import { useRun } from "@/lib/hooks";

export default function RunPage() {
  const params = useParams<{ id: string }>();
  const { data: run, error, isLoading } = useRun(Number(params.id));

  if (isLoading) return <Loading />;
  if (!run) return <ErrorBox error={error ?? "Run not found"} />;

  const llm = run.mode !== "rules";
  return (
    <>
      <PageHeader
        title={
          <span className="flex flex-wrap items-center gap-2">
            Run #{run.id}
            <Badge tone={run.mode === "rules" ? "gray" : "indigo"}>{MODE_LABEL[run.mode]}</Badge>
            {run.status === "failed" && <Badge tone="red">failed</Badge>}
          </span>
        }
        subtitle={`${run.scenario_title} · feed of ${wallClock(run.as_of)} · ${run.model_label} · started by ${run.created_by}, ${dateTime(run.created_at)}`}
      />

      <div className="grid gap-3 sm:grid-cols-3 lg:grid-cols-6">
        <Stat label="Matches labels" value={`${run.correct}/${run.actions}`} />
        <Stat label="Waiting" value={run.pending} hint="for an approver" />
        <Stat label="Model calls" value={run.requests} hint={`${run.tool_calls.length} tool calls`} />
        <Stat
          label="Tokens"
          value={(run.input_tokens + run.output_tokens).toLocaleString("en")}
          hint={`${run.input_tokens.toLocaleString("en")} in`}
        />
        <Stat
          label="Cost (paid tier)"
          value={llm ? usd(run.cost_usd) : "$0"}
          hint={llm ? `model time ${ms(run.model_ms)}` : "no model"}
        />
        <Stat label="Redacted" value={run.redactions} hint="values kept from the model" />
      </div>

      {run.error && (
        <div className="mt-4">
          <ErrorBox error={run.error} />
        </div>
      )}

      <div className="mt-6 grid gap-6 lg:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
        <div className="space-y-3">
          {run.summary && (
            <Card title="Plan summary">
              <p className="text-sm text-slate-700">{run.summary}</p>
            </Card>
          )}
          {run.plan.map((action) => (
            <PlanCard key={action.id} action={action} />
          ))}
        </div>
        <div className="space-y-3">
          <Card title="What the agent did">
            {llm ? (
              <AgentTimeline messages={run.messages} />
            ) : (
              <p className="text-sm text-slate-500">
                The rules baseline reads only CVSS, the KEV flag and the patch status. No model, no tools.
              </p>
            )}
          </Card>
          {run.trace_id && (
            <p className="px-1 text-xs text-slate-400">
              OpenTelemetry trace <code className="font-mono">{run.trace_id}</code>
            </p>
          )}
        </div>
      </div>
    </>
  );
}
