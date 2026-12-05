"use client";

import { useState } from "react";
import { Redacted } from "@/components/AgentTimeline";
import { Badge, Card, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { wallClock } from "@/lib/format";
import { useEndpoints, usePolicy } from "@/lib/hooks";
import type { Endpoint, Ring } from "@/lib/types";

const RINGS: Ring[] = ["pilot", "broad", "servers"];

function Policy() {
  const { data } = usePolicy();
  if (!data) return null;
  const freeze = data.policy.change_freeze;
  return (
    <Card title="Rollout policy" className="mb-6">
      <div className="grid gap-3 md:grid-cols-4">
        {RINGS.map((ring, i) => {
          const slot = data.policy.rings[ring];
          return (
            <div key={ring} className="rounded-lg bg-slate-50 p-3">
              <div className="text-xs font-semibold tracking-wide text-slate-500 uppercase">
                {i + 1}. {ring}
              </div>
              <div className="mt-1 text-sm text-slate-800">{slot.description}</div>
              <div className="mt-1 text-xs text-slate-500">
                {slot.days.join(", ")} · {slot.start.slice(0, 5)} · {slot.hours} h window
              </div>
            </div>
          );
        })}
        <div className={`rounded-lg p-3 ${freeze ? "bg-violet-50" : "bg-slate-50"}`}>
          <div className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Change freeze</div>
          {freeze ? (
            <>
              <div className="mt-1 text-sm text-violet-900">{freeze.reason}</div>
              <div className="mt-1 text-xs text-violet-700">
                {wallClock(freeze.start)} – {wallClock(freeze.end)}. Emergencies only.
              </div>
            </>
          ) : (
            <div className="mt-1 text-sm text-slate-600">None</div>
          )}
        </div>
      </div>
      <p className="mt-3 text-xs text-slate-500">
        Each ring starts at its next window, 24 hours after the ring before it. Emergencies (deploy now) skip the
        windows but keep the ring order. Code, not the model, decides the order and the schedule.
      </p>
    </Card>
  );
}

function ModelView({ endpoint }: { endpoint: Endpoint }) {
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div>
        <div className="mb-1 text-xs font-semibold text-slate-500">In the inventory (people with access)</div>
        <pre className="max-h-96 overflow-auto rounded-lg bg-slate-50 p-3 font-mono text-[11px] whitespace-pre-wrap text-slate-700">
          {JSON.stringify(
            {
              hostname: endpoint.hostname,
              ip_address: endpoint.ip_address,
              owner_email: endpoint.owner_email,
              notes: endpoint.notes,
              software: endpoint.software,
            },
            null,
            2,
          )}
        </pre>
      </div>
      <div>
        <div className="mb-1 text-xs font-semibold text-violet-700">What get_endpoints sends to the model</div>
        <pre
          className="max-h-96 overflow-auto rounded-lg bg-violet-50/50 p-3 font-mono text-[11px] whitespace-pre-wrap text-slate-700 ring-1 ring-violet-100"
          data-testid="model-view"
        >
          <Redacted text={JSON.stringify(endpoint.model_view, null, 2)} />
        </pre>
        <p className="mt-1 text-xs text-slate-500">
          No IP address, no owner email, no software list (the matching runs in code). Secrets in notes become
          placeholders.
        </p>
      </div>
    </div>
  );
}

export default function FleetPage() {
  const { data, error, isLoading } = useEndpoints();
  const [open, setOpen] = useState<string | null>(null);
  // until the user picks one, show an endpoint whose note had something to redact
  const fallback = data?.find((e) => e.model_view.notes !== e.notes)?.hostname;
  const selected = data?.find((e) => e.hostname === (open ?? fallback));

  return (
    <>
      <PageHeader
        title="Fleet"
        subtitle="The endpoint inventory of your organization. Click an endpoint to compare the record with what the model is allowed to see."
      />
      <Policy />
      <ErrorBox error={error} />
      {isLoading && <Loading />}
      {selected && (
        <Card title={`${selected.hostname}: record vs model view`} className="mb-6">
          <ModelView endpoint={selected} />
        </Card>
      )}
      <Card padded={false}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500">
              <tr className="border-b border-slate-100">
                <th className="px-4 py-2 font-medium">Endpoint</th>
                <th className="px-4 py-2 font-medium">Ring</th>
                <th className="px-4 py-2 font-medium">Exposure</th>
                <th className="px-4 py-2 font-medium">Software</th>
                <th className="px-4 py-2 font-medium">Notes</th>
              </tr>
            </thead>
            <tbody>
              {data?.map((e) => (
                <tr
                  key={e.hostname}
                  onClick={() => setOpen(e.hostname)}
                  className={`cursor-pointer border-b border-slate-50 align-top hover:bg-slate-50 ${selected?.hostname === e.hostname ? "bg-indigo-50/50" : ""}`}
                >
                  <td className="px-4 py-2">
                    <div className="font-mono text-xs font-medium text-slate-900">{e.hostname}</div>
                    <div className="text-xs text-slate-500">{e.os}</div>
                  </td>
                  <td className="px-4 py-2 text-xs text-slate-600">{e.ring}</td>
                  <td className="space-x-1 px-4 py-2">
                    {e.internet_facing && <Badge tone="red">internet</Badge>}
                    {!e.online && <Badge tone="amber">offline</Badge>}
                    <Badge tone={e.criticality === "critical" ? "red" : "gray"}>{e.criticality}</Badge>
                  </td>
                  <td className="px-4 py-2 text-xs text-slate-600">
                    {e.software.map((s) => `${s.name} ${s.version}`).join(", ")}
                  </td>
                  <td className="max-w-sm px-4 py-2 text-xs text-slate-500">{e.notes || "–"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
