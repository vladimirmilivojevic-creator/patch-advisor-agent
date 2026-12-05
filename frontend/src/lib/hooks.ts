"use client";

// Data hooks (TanStack Query). Mutations invalidate what they change, so every page stays fresh.

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./api";
import type {
  Action,
  DecisionLog,
  Endpoint,
  EvalReport,
  Model,
  OrgPolicy,
  RunDetail,
  RunSummary,
  Scenario,
  ToolCall,
} from "./types";

const post = (body: unknown) => ({ method: "POST", body: JSON.stringify(body) });

export const useScenarios = () =>
  useQuery({ queryKey: ["scenarios"], queryFn: () => api<Scenario[]>("/api/scenarios"), staleTime: 300_000 });

export const useModels = () =>
  useQuery({ queryKey: ["models"], queryFn: () => api<Model[]>("/api/models"), staleTime: 300_000 });

export const useEndpoints = () =>
  useQuery({ queryKey: ["endpoints"], queryFn: () => api<Endpoint[]>("/api/endpoints"), staleTime: 300_000 });

export const usePolicy = () =>
  useQuery({ queryKey: ["policy"], queryFn: () => api<OrgPolicy>("/api/policy"), staleTime: 300_000 });

export const useRuns = () => useQuery({ queryKey: ["runs"], queryFn: () => api<RunSummary[]>("/api/runs") });

export const useRun = (id: number) =>
  useQuery({ queryKey: ["run", id], queryFn: () => api<RunDetail>(`/api/runs/${id}`), enabled: id > 0 });

export const useApprovals = () =>
  useQuery({ queryKey: ["approvals"], queryFn: () => api<RunDetail[]>("/api/approvals") });

export const useToolCalls = (tool: string) =>
  useQuery({
    queryKey: ["tool-calls", tool],
    queryFn: () => api<ToolCall[]>(`/api/audit/tool-calls${tool ? `?tool=${tool}` : ""}`),
  });

export const useDecisions = () =>
  useQuery({ queryKey: ["decisions"], queryFn: () => api<DecisionLog[]>("/api/audit/decisions") });

export const useEvalReport = () =>
  useQuery({ queryKey: ["eval-report"], queryFn: () => api<EvalReport>("/api/evals/report"), staleTime: Infinity });

export function useCreateRun() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (body: { scenario_id: string; model_id: string }) => api<RunDetail>("/api/runs", post(body)),
    onSuccess: (run) => {
      client.setQueryData(["run", run.id], run);
      return Promise.all(
        ["runs", "approvals", "tool-calls"].map((key) => client.invalidateQueries({ queryKey: [key] })),
      );
    },
  });
}

export function useDecide() {
  const client = useQueryClient();
  return useMutation({
    mutationFn: ({ id, approve, comment }: { id: number; approve: boolean; comment: string }) =>
      api<Action>(`/api/actions/${id}/${approve ? "approve" : "reject"}`, post({ comment })),
    // not awaited: the caller's onSuccess must run before the decided card leaves the queue
    onSuccess: () => {
      for (const key of ["run", "runs", "approvals", "tool-calls", "decisions"]) {
        void client.invalidateQueries({ queryKey: [key] });
      }
    },
    // a refused approval (e.g. blocked by the guard) keeps the card and its message on screen
    onError: () => client.invalidateQueries({ queryKey: ["run"] }),
  });
}
