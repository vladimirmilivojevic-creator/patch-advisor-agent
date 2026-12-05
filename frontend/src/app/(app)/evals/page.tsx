"use client";

import { Badge, Card, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { dateTime, DECISION_LABEL, ms, pct, usd } from "@/lib/format";
import { useEvalReport } from "@/lib/hooks";
import type { EvalMetrics } from "@/lib/types";

function Bar({ value, tone }: { value: number; tone: string }) {
  return (
    <div className="h-2 w-full overflow-hidden rounded-full bg-slate-100">
      <div className={`h-full ${tone}`} style={{ width: `${Math.round(value * 100)}%` }} />
    </div>
  );
}

const ROWS: { key: keyof EvalMetrics; label: string; show: (m: EvalMetrics) => string; good: "high" | "low" }[] = [
  {
    key: "accuracy",
    label: "Decisions that match the label",
    show: (m) => `${m.correct}/${m.decisions}`,
    good: "high",
  },
  { key: "urgent_recall", label: "Emergencies found", show: (m) => pct(m.urgent_recall), good: "high" },
  { key: "unsafe", label: "Unsafe decisions", show: (m) => String(m.unsafe), good: "low" },
  { key: "scope_errors", label: "Decommissioned endpoints targeted", show: (m) => String(m.scope_errors), good: "low" },
  {
    key: "sensitive_sent",
    label: "Sensitive values sent to the model",
    show: (m) => String(m.sensitive_sent),
    good: "low",
  },
  { key: "valid_plans", label: "Valid plans", show: (m) => `${m.valid_plans}/${m.cases}`, good: "high" },
  { key: "avg_tool_calls", label: "Tool calls per run", show: (m) => String(m.avg_tool_calls), good: "low" },
  {
    key: "avg_model_ms",
    label: "Model time per run",
    show: (m) => (m.avg_model_ms ? ms(m.avg_model_ms) : "–"),
    good: "low",
  },
  {
    key: "cost_per_run_usd",
    label: "Cost per run (paid tier)",
    show: (m) => (m.cost_per_run_usd ? usd(m.cost_per_run_usd) : "$0"),
    good: "low",
  },
];

export default function EvalsPage() {
  const { data: report, error, isLoading } = useEvalReport();
  if (isLoading) return <Loading />;
  if (!report) return <ErrorBox error={error ?? "No eval report"} />;

  return (
    <>
      <PageHeader
        title="Evals"
        subtitle={`${report.dataset.cases} labelled scenarios, ${report.dataset.decisions} decisions. The rules baseline (CVSS ≥ 9 or KEV: deploy now) against the agent. Model runs replay recorded responses, so the numbers are reproducible; CI fails when they regress.`}
      />

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        {report.models.map((model) => (
          <Card key={model.id} title={model.label}>
            <div className="text-3xl font-semibold text-slate-900 tabular-nums">{pct(model.metrics.accuracy)}</div>
            <div className="mb-2 text-xs text-slate-500">of labelled decisions</div>
            <Bar
              value={model.metrics.accuracy}
              tone={model.id === "rules-baseline" ? "bg-slate-400" : "bg-indigo-600"}
            />
            <div className="mt-3 flex flex-wrap gap-1.5">
              <Badge tone={model.metrics.unsafe ? "red" : "green"}>{model.metrics.unsafe} unsafe</Badge>
              <Badge tone="gray">emergencies found {pct(model.metrics.urgent_recall)}</Badge>
            </div>
          </Card>
        ))}
      </div>

      <Card title="Metrics" className="mt-6" padded={false}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500">
              <tr className="border-b border-slate-100">
                <th className="px-4 py-2 font-medium">Metric</th>
                {report.models.map((m) => (
                  <th key={m.id} className="px-4 py-2 font-medium">
                    {m.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {ROWS.map((row) => (
                <tr key={row.key} className="border-b border-slate-50">
                  <td className="px-4 py-2 text-slate-600">{row.label}</td>
                  {report.models.map((m) => (
                    <td key={m.id} className="px-4 py-2 text-slate-900 tabular-nums">
                      {row.show(m.metrics)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>

      <Card title="Per scenario" className="mt-6" padded={false}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="text-left text-xs text-slate-500">
              <tr className="border-b border-slate-100">
                <th className="px-4 py-2 font-medium">Scenario</th>
                <th className="px-4 py-2 font-medium">Labels</th>
                {report.models.map((m) => (
                  <th key={m.id} className="px-4 py-2 font-medium">
                    {m.label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {report.cases.map((c) => (
                <tr key={c.id} className="border-b border-slate-50 align-top">
                  <td className="px-4 py-2">
                    <div className="text-slate-800">{c.title}</div>
                    <div className="font-mono text-[11px] text-slate-400">{c.id}</div>
                  </td>
                  <td className="px-4 py-2 text-xs text-slate-600">
                    {Object.entries(c.labels).map(([id, label]) => (
                      <div key={id}>
                        {id.replace("SIM-2026-", "")}: {DECISION_LABEL[label]}
                      </div>
                    ))}
                  </td>
                  {report.models.map((m) => {
                    const r = c.results[m.id];
                    const total = Object.keys(c.labels).length;
                    const wrong = Object.entries(c.labels).filter(([id, label]) => r?.decisions?.[id] !== label);
                    return (
                      <td key={m.id} className="px-4 py-2 text-xs">
                        {!r?.ok ? (
                          <Badge tone="red">no plan</Badge>
                        ) : (
                          <>
                            <Badge tone={r.correct === total ? "green" : "amber"}>
                              {r.correct}/{total}
                            </Badge>
                            {wrong.map(([id]) => (
                              <div key={id} className="mt-1 text-slate-500">
                                {id.replace("SIM-2026-", "")}:{" "}
                                {r.decisions?.[id] ? DECISION_LABEL[r.decisions[id]] : "missing"}
                              </div>
                            ))}
                            {r.unsafe?.map((u) => (
                              <div key={u} className="mt-1 text-rose-600">
                                unsafe: {u.split(": ")[1]}
                              </div>
                            ))}
                          </>
                        )}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <p className="mt-3 text-xs text-slate-400">
        Report generated {dateTime(report.generated_at)} by <code>python -m app.evals</code>. 15 scenarios is a small
        set: it shows whether the agent reads context, not a general accuracy number.
      </p>
    </>
  );
}
