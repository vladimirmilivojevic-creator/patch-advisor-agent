"use client";

import RunsTable from "@/components/RunsTable";
import { Card, ErrorBox, Loading, PageHeader } from "@/components/ui";
import { useRuns } from "@/lib/hooks";

export default function RunsPage() {
  const runs = useRuns();
  return (
    <>
      <PageHeader
        title="Runs"
        subtitle="Every agent run keeps its plan, the conversation exactly as the model saw it, token usage and a trace id."
      />
      <ErrorBox error={runs.error} />
      <Card padded={false}>{runs.isLoading ? <Loading /> : <RunsTable runs={runs.data ?? []} />}</Card>
    </>
  );
}
