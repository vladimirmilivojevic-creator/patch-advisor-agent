"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";
import { Badge, Button, Card, ErrorBox, Loading, PageHeader, Select } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { wallClock } from "@/lib/format";
import { useCreateRun, useModels, useScenarios } from "@/lib/hooks";
import type { Scenario } from "@/lib/types";

function Feed({ scenario }: { scenario: Scenario }) {
  return (
    <ul className="divide-y divide-slate-100">
      {scenario.feed.map((item) => (
        <li
          key={item.id}
          className={`flex items-start justify-between gap-3 py-2 ${item.affected.length ? "" : "opacity-50"}`}
        >
          <div className="min-w-0">
            <div className="text-xs text-slate-500">{item.id}</div>
            <div className="text-sm text-slate-800">{item.title}</div>
            <div className="mt-0.5 text-xs text-slate-500">
              {item.affected.length ? `Affects ${item.affected.length} endpoint(s)` : "Affects none of our endpoints"}
            </div>
          </div>
          <div className="flex shrink-0 flex-wrap justify-end gap-1">
            <Badge tone={item.cvss >= 9 ? "red" : item.cvss >= 7 ? "amber" : "gray"}>CVSS {item.cvss.toFixed(1)}</Badge>
            {item.kev && <Badge tone="red">KEV</Badge>}
            {item.patch_status === "pulled" && <Badge tone="violet">patch pulled</Badge>}
          </div>
        </li>
      ))}
    </ul>
  );
}

export default function AgentPage() {
  const { user } = useAuth();
  const router = useRouter();
  const scenarios = useScenarios();
  const models = useModels();
  const createRun = useCreateRun();
  const [scenarioId, setScenarioId] = useState("");
  const [modelId, setModelId] = useState("");

  if (scenarios.isLoading || models.isLoading) return <Loading />;
  const list = scenarios.data ?? [];
  const selected = list.find((s) => s.id === scenarioId) ?? list.find((s) => s.id.includes("weekly")) ?? list[0];
  const modelList = models.data ?? [];
  const model = modelId || modelList.find((m) => m.id !== "rules-baseline")?.id || "rules-baseline";
  const canRun = user?.role === "analyst";

  const run = () =>
    createRun.mutate(
      { scenario_id: selected.id, model_id: model },
      { onSuccess: (detail) => router.push(`/runs/${detail.id}`) },
    );

  return (
    <>
      <PageHeader
        title="Run the agent"
        subtitle="Pick a day's vulnerability feed. The agent plans with read-only tools; deploy decisions wait for an approver."
      />
      <ErrorBox error={scenarios.error ?? models.error} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.3fr)]">
        <Card title="Scenarios (labelled for the evals)" padded={false}>
          <ul className="divide-y divide-slate-100">
            {list.map((s) => (
              <li key={s.id}>
                <button
                  onClick={() => setScenarioId(s.id)}
                  className={`w-full px-4 py-3 text-left hover:bg-slate-50 ${s.id === selected?.id ? "bg-indigo-50/60" : ""}`}
                  data-testid={`scenario-${s.id}`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="text-sm font-medium text-slate-900">{s.title}</span>
                    {s.in_freeze && <Badge tone="violet">change freeze</Badge>}
                  </div>
                  <div className="mt-0.5 text-xs text-slate-500">
                    Feed of {wallClock(s.as_of)} · {s.open_findings} of {s.feed.length} advisories affect us
                  </div>
                </button>
              </li>
            ))}
          </ul>
        </Card>

        {selected && (
          <Card title={selected.title} actions={selected.in_freeze && <Badge tone="violet">change freeze</Badge>}>
            <Feed scenario={selected} />
            <div className="mt-4 flex flex-wrap items-center gap-3 border-t border-slate-100 pt-4">
              <label className="flex items-center gap-2 text-sm text-slate-600">
                Model
                <Select value={model} onChange={(e) => setModelId(e.target.value)} aria-label="Model">
                  {modelList.map((m) => (
                    <option key={m.id} value={m.id}>
                      {m.label}
                      {m.id === "rules-baseline" ? "" : m.live ? " (live)" : " (recorded)"}
                    </option>
                  ))}
                </Select>
              </label>
              <Button onClick={run} disabled={!canRun || createRun.isPending} className="ml-auto">
                {createRun.isPending ? "Agent is planning…" : "Run agent"}
              </Button>
            </div>
            {!canRun && (
              <p className="mt-2 text-xs text-slate-500">
                Only analysts start runs (separation of duties). Switch role at the top right.
              </p>
            )}
            <p className="mt-2 text-xs text-slate-500">
              Recorded models replay real responses captured once from the model API, so the demo needs no key and gives
              the same result every time.
            </p>
            <div className="mt-3">
              <ErrorBox error={createRun.error} />
            </div>
          </Card>
        )}
      </div>
    </>
  );
}
