"use client";

import Link from "next/link";
import { useState } from "react";
import { Redacted } from "@/components/AgentTimeline";
import { Badge, Card, Empty, ErrorBox, Loading, PageHeader, Select, StatusBadge } from "@/components/ui";
import { dateTime, DECISION_LABEL, pretty } from "@/lib/format";
import { useDecisions, useToolCalls } from "@/lib/hooks";

const TOOLS = ["", "list_open_advisories", "get_advisory", "get_endpoints", "deploy_patch"];

export default function AuditPage() {
  const [tool, setTool] = useState("");
  const calls = useToolCalls(tool);
  const decisions = useDecisions();

  return (
    <>
      <PageHeader
        title="Audit log"
        subtitle="Every tool call (by the agent or by an approver's deploy_patch) and every approval decision. Results are stored exactly as the model saw them, after redaction."
      />
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.6fr)_minmax(0,1fr)]">
        <Card
          title="Tool calls"
          padded={false}
          actions={
            <Select value={tool} onChange={(e) => setTool(e.target.value)} aria-label="Filter by tool">
              {TOOLS.map((t) => (
                <option key={t} value={t}>
                  {t || "All tools"}
                </option>
              ))}
            </Select>
          }
        >
          <ErrorBox error={calls.error} />
          {calls.isLoading && <Loading />}
          {calls.data?.length === 0 && <Empty>No tool calls yet.</Empty>}
          <ul className="divide-y divide-slate-100" data-testid="tool-calls">
            {calls.data?.map((call) => (
              <li key={call.id} className="px-4 py-2.5">
                <div className="flex flex-wrap items-center gap-2 text-sm">
                  <code
                    className={`font-mono ${call.tool === "deploy_patch" ? "text-emerald-700" : "text-indigo-700"}`}
                  >
                    {call.tool}
                  </code>
                  <span className="text-xs text-slate-500">by {call.actor}</span>
                  {call.status === "error" && <Badge tone="red">refused</Badge>}
                  {call.redactions > 0 && <Badge tone="violet">{call.redactions} redacted</Badge>}
                  <span className="ml-auto text-xs text-slate-400">
                    <Link href={`/runs/${call.run_id}`} className="hover:underline">
                      run #{call.run_id}
                    </Link>{" "}
                    · {dateTime(call.created_at)}
                  </span>
                </div>
                <details className="mt-1 text-xs">
                  <summary className="cursor-pointer text-slate-500 select-none hover:text-slate-800">
                    args {JSON.stringify(call.args).slice(0, 90)}
                  </summary>
                  <pre className="mt-1 max-h-72 overflow-auto rounded-md bg-slate-50 p-2 font-mono text-[11px] whitespace-pre-wrap text-slate-700">
                    <Redacted text={pretty(call.result)} />
                  </pre>
                </details>
              </li>
            ))}
          </ul>
        </Card>

        <Card title="Approval decisions" padded={false}>
          <ErrorBox error={decisions.error} />
          {decisions.data?.length === 0 && <Empty>No decisions yet.</Empty>}
          <ul className="divide-y divide-slate-100" data-testid="decisions">
            {decisions.data?.map((d) => (
              <li key={d.action_id} className="px-4 py-2.5 text-sm">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-medium text-slate-800">{d.advisory_id}</span>
                  <span className="text-xs text-slate-500">{DECISION_LABEL[d.decision]}</span>
                  <span className="ml-auto">
                    <StatusBadge status={d.status} />
                  </span>
                </div>
                <div className="mt-0.5 text-xs text-slate-500">
                  {d.decided_by} · {dateTime(d.decided_at)} ·{" "}
                  <Link href={`/runs/${d.run_id}`} className="hover:underline">
                    run #{d.run_id}
                  </Link>
                  {d.comment && <> · “{d.comment}”</>}
                </div>
              </li>
            ))}
          </ul>
        </Card>
      </div>
    </>
  );
}
