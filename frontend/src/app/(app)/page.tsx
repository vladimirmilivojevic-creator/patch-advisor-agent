"use client";

import Link from "next/link";
import RunsTable from "@/components/RunsTable";
import { ButtonLink, Card, Loading, PageHeader, Stat } from "@/components/ui";
import { useAuth } from "@/lib/auth";
import { pct } from "@/lib/format";
import { useApprovals, useEndpoints, useEvalReport, useRuns, useScenarios } from "@/lib/hooks";

const STEPS = [
  {
    title: "1 · Agent reads",
    text: "Three read-only tools: open advisories, one advisory, endpoint facts. Scoped to one tenant; secrets redacted.",
    href: "/fleet",
    link: "What the model sees",
  },
  {
    title: "2 · Agent proposes",
    text: "A PatchPlan (structured output). Checks send a broken plan back to the model before anyone sees it.",
    href: "/agent",
    link: "Run the agent",
  },
  {
    title: "3 · A person approves",
    text: "Deploy actions wait for an approver. Four-eyes rule; a deterministic policy guard runs again first.",
    href: "/approvals",
    link: "Approval queue",
  },
  {
    title: "4 · deploy_patch runs",
    text: "Only after approval. Rings pilot → broad → servers, maintenance windows, change freezes. Simulated.",
    href: "/audit",
    link: "Audit log",
  },
];

export default function OverviewPage() {
  const { user } = useAuth();
  const endpoints = useEndpoints();
  const scenarios = useScenarios();
  const runs = useRuns();
  const approvals = useApprovals();
  const report = useEvalReport();

  const pending = approvals.data?.reduce((sum, run) => sum + run.pending, 0) ?? 0;
  const offline = endpoints.data?.filter((e) => !e.online).length ?? 0;
  const baseline = report.data?.models.find((m) => m.id === "rules-baseline");
  const best = report.data?.models
    .filter((m) => m.id !== "rules-baseline")
    .sort((a, b) => b.metrics.accuracy - a.metrics.accuracy)[0];

  return (
    <>
      <PageHeader
        title={user?.org_name}
        subtitle="Patch planning with an LLM agent that can read, propose and explain, but never deploy on its own."
        actions={
          user?.role === "analyst" ? (
            <ButtonLink href="/agent" primary>
              Run the agent
            </ButtonLink>
          ) : user?.role === "approver" ? (
            <ButtonLink href="/approvals" primary>
              Open the approval queue
            </ButtonLink>
          ) : (
            <ButtonLink href="/audit" primary>
              Open the audit log
            </ButtonLink>
          )
        }
      />

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Stat label="Endpoints" value={endpoints.data?.length ?? "–"} hint={`${offline} offline`} />
        <Stat label="Feed days to plan" value={scenarios.data?.length ?? "–"} hint="labelled scenarios" />
        <Stat label="Waiting for approval" value={pending} hint="deploy actions" />
        <Stat
          label="Agent vs rules"
          value={best && baseline ? `${pct(best.metrics.accuracy)} vs ${pct(baseline.metrics.accuracy)}` : "–"}
          hint={best ? `${best.label}, ${best.metrics.unsafe} unsafe vs ${baseline?.metrics.unsafe}` : "eval report"}
        />
      </div>

      <div className="mt-6 grid gap-3 md:grid-cols-2 lg:grid-cols-4">
        {STEPS.map((step) => (
          <div key={step.title} className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <div className="text-sm font-semibold text-slate-900">{step.title}</div>
            <p className="mt-1 text-sm text-slate-600">{step.text}</p>
            <Link href={step.href} className="mt-2 inline-block text-sm font-medium text-indigo-700 hover:underline">
              {step.link} →
            </Link>
          </div>
        ))}
      </div>

      <Card title="Recent runs" className="mt-6" padded={false}>
        {runs.isLoading ? <Loading /> : <RunsTable runs={(runs.data ?? []).slice(0, 8)} />}
      </Card>
    </>
  );
}
