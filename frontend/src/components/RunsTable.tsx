"use client";

import Link from "next/link";
import { dateTime, MODE_LABEL, wallClock } from "@/lib/format";
import type { RunSummary } from "@/lib/types";
import { Badge, Empty } from "./ui";

export default function RunsTable({ runs }: { runs: RunSummary[] }) {
  if (runs.length === 0) return <Empty>No runs yet. An analyst starts one on the Run agent page.</Empty>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead className="text-left text-xs text-slate-500">
          <tr className="border-b border-slate-100">
            <th className="px-4 py-2 font-medium">Run</th>
            <th className="px-4 py-2 font-medium">Scenario</th>
            <th className="px-4 py-2 font-medium">Model</th>
            <th className="px-4 py-2 font-medium">Matches labels</th>
            <th className="px-4 py-2 font-medium">Waiting</th>
            <th className="px-4 py-2 font-medium">Started by</th>
          </tr>
        </thead>
        <tbody>
          {runs.map((run) => (
            <tr key={run.id} className="border-b border-slate-50 hover:bg-slate-50">
              <td className="px-4 py-2">
                <Link href={`/runs/${run.id}`} className="font-medium text-indigo-700 hover:underline">
                  #{run.id}
                </Link>
              </td>
              <td className="px-4 py-2">
                <div className="text-slate-800">{run.scenario_title}</div>
                <div className="text-xs text-slate-500">feed of {wallClock(run.as_of)}</div>
              </td>
              <td className="px-4 py-2">
                <div className="text-slate-800">{run.model_label}</div>
                <div className="text-xs text-slate-500">{MODE_LABEL[run.mode]}</div>
              </td>
              <td className="px-4 py-2 tabular-nums">
                {run.status === "failed" ? (
                  <Badge tone="red">failed</Badge>
                ) : (
                  <Badge tone={run.correct === run.actions ? "green" : "amber"}>
                    {run.correct}/{run.actions}
                  </Badge>
                )}
              </td>
              <td className="px-4 py-2">
                {run.pending > 0 ? <Badge tone="amber">{run.pending} to approve</Badge> : "–"}
              </td>
              <td className="px-4 py-2 text-xs text-slate-500">
                {run.created_by}
                <br />
                {dateTime(run.created_at)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
