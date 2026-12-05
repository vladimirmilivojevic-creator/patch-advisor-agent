"use client";

// What the agent did, step by step, rebuilt from the stored conversation (exactly what the model saw).

import { asObject, pretty } from "@/lib/format";
import type { Message, MessagePart } from "@/lib/types";

const PLACEHOLDER = /(\[(?:SECRET|EMAIL|IP)_[0-9a-f]{6}\])/g;

/** Shows redaction placeholders so a reader sees where a value was removed before the model call. */
export function Redacted({ text }: { text: string }) {
  return (
    <>
      {text.split(PLACEHOLDER).map((piece, i) =>
        i % 2 === 1 ? (
          <mark key={i} className="rounded bg-violet-100 px-0.5 text-violet-800" title="Redacted before the model call">
            {piece}
          </mark>
        ) : (
          piece
        ),
      )}
    </>
  );
}

function argsText(args: MessagePart["args"]) {
  const value = asObject(args);
  if (!value || typeof value !== "object" || Object.keys(value).length === 0) return "";
  return Object.entries(value as Record<string, unknown>)
    .map(([k, v]) => `${k}=${Array.isArray(v) ? `[${v.length}]` : JSON.stringify(v)}`)
    .join(", ");
}

function returnSummary(part: MessagePart) {
  const value = asObject(part.content);
  if (part.tool_name === "list_open_advisories" && Array.isArray(value)) return `${value.length} open advisories`;
  if (part.tool_name === "get_endpoints" && Array.isArray(value))
    return `${value.length} endpoints (no IPs, no owner emails)`;
  if (part.tool_name === "get_advisory" && value && typeof value === "object") {
    const advisory = value as { id?: string; title?: string };
    return `${advisory.id}: ${advisory.title}`;
  }
  return typeof value === "string" ? value : "";
}

function Step({
  index,
  tone,
  title,
  detail,
  body,
}: {
  index: number;
  tone: "model" | "tool" | "retry" | "user" | "output";
  title: React.ReactNode;
  detail?: React.ReactNode;
  body?: string;
}) {
  const dot = {
    model: "bg-indigo-600",
    tool: "bg-slate-400",
    retry: "bg-amber-500",
    user: "bg-slate-800",
    output: "bg-emerald-600",
  }[tone];
  const redactions = body?.match(PLACEHOLDER)?.length ?? 0;
  return (
    <li className="animate-rise relative pb-4 pl-6" style={{ animationDelay: `${index * 90}ms` }}>
      <span className={`absolute top-1.5 -left-[5px] h-2.5 w-2.5 rounded-full ring-4 ring-white ${dot}`} />
      <div className="text-sm text-slate-800">{title}</div>
      {detail && <div className="text-xs text-slate-500">{detail}</div>}
      {body && (
        <details className="mt-1 text-xs">
          <summary className="cursor-pointer text-slate-500 select-none hover:text-slate-800">
            {tone === "tool" ? "What the model received" : "Show"}
            {redactions > 0 && <span className="ml-1.5 text-violet-700">· {redactions} redacted</span>}
          </summary>
          <pre className="mt-1 max-h-72 overflow-auto rounded-md bg-slate-50 p-2 font-mono text-[11px] leading-relaxed whitespace-pre-wrap text-slate-700">
            <Redacted text={body} />
          </pre>
        </details>
      )}
    </li>
  );
}

export default function AgentTimeline({ messages }: { messages: Message[] }) {
  const steps: React.ReactNode[] = [];
  let request = 0;
  const instructions = messages.find((m) => m.instructions)?.instructions;
  for (const message of messages) {
    if (message.kind === "response") {
      request += 1;
      for (const part of message.parts) {
        if (part.part_kind === "tool-call" && part.tool_name === "submit_plan") {
          const plan = asObject(part.args) as { actions?: unknown[] } | undefined;
          steps.push(
            <Step
              key={steps.length}
              index={steps.length}
              tone="output"
              title={
                <>
                  Model call {request}: submits the plan <b>({plan?.actions?.length ?? 0} actions)</b>
                </>
              }
              body={pretty(part.args)}
            />,
          );
        } else if (part.part_kind === "tool-call") {
          steps.push(
            <Step
              key={steps.length}
              index={steps.length}
              tone="model"
              title={
                <>
                  Model call {request}: <code className="font-mono text-indigo-700">{part.tool_name}</code>
                  <span className="text-slate-500">({argsText(part.args)})</span>
                </>
              }
            />,
          );
        } else if (part.part_kind === "text" && typeof part.content === "string" && part.content.trim()) {
          steps.push(
            <Step
              key={steps.length}
              index={steps.length}
              tone="model"
              title={`Model call ${request}: text`}
              body={part.content}
            />,
          );
        }
      }
      continue;
    }
    for (const part of message.parts) {
      if (part.part_kind === "user-prompt") {
        steps.push(
          <Step
            key={steps.length}
            index={steps.length}
            tone="user"
            title="Task"
            detail={String(part.content)}
            body={instructions ?? undefined}
          />,
        );
      } else if (part.part_kind === "tool-return" && part.tool_name !== "submit_plan") {
        steps.push(
          <Step
            key={steps.length}
            index={steps.length}
            tone="tool"
            title={
              <>
                <code className="font-mono text-slate-600">{part.tool_name}</code> returned
              </>
            }
            detail={returnSummary(part)}
            body={pretty(part.content)}
          />,
        );
      } else if (part.part_kind === "retry-prompt") {
        steps.push(
          <Step
            key={steps.length}
            index={steps.length}
            tone="retry"
            title={
              part.tool_name === "submit_plan" ? "Plan sent back to the model" : `Retry: ${part.tool_name ?? "output"}`
            }
            detail="A check failed; the model gets the reason and tries again."
            body={pretty(part.content)}
          />,
        );
      }
    }
  }
  return <ol className="border-l border-slate-200 pl-0">{steps}</ol>;
}
