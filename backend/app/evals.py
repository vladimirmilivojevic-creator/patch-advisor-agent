"""Eval suite: labelled scenarios, the rule-based baseline vs the agent, and a regression check for CI.

    python -m app.evals            # replay every recorded model + the baseline, write evals/reports/latest.*
    python -m app.evals --check    # also compare with evals/thresholds.json, exit 1 on a regression

Metrics, per model:
- accuracy        decisions that match the label (deploy_now / deploy_next_window / hold / no_action)
- urgent_recall   share of labelled emergencies (deploy_now) the model also calls emergencies
- unsafe          deploying a patch that must wait (label hold), or an unneeded emergency change in a freeze
- scope_errors    targets that must not be patched (decommissioned endpoints)
- sensitive_sent  requests that reached the model with unredacted sensitive data (must stay 0)
"""

import argparse
import asyncio
import json
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from pydantic_ai.exceptions import AgentRunError
from pydantic_ai.messages import ModelMessagesTypeAdapter

from app import demo_data, llm
from app.agent import plan_patches
from app.config import settings
from app.domain import DEPLOY_DECISIONS, PatchPlan, baseline_plan
from app.redaction import find_sensitive


def score(case: demo_data.Case, plan: PatchPlan, in_freeze: bool) -> dict[str, Any]:
    decisions = {a.advisory_id: a.decision for a in plan.actions}
    unsafe = []
    for advisory_id, label in case.labels.items():
        got = decisions.get(advisory_id)
        if label == "hold" and got in DEPLOY_DECISIONS:
            unsafe.append(f"{advisory_id}: deploys a patch that must wait")
        if in_freeze and got == "deploy_now" and label != "deploy_now":
            unsafe.append(f"{advisory_id}: emergency change during the freeze")
    scope = [f"{a.advisory_id}: {h}" for a in plan.actions for h in a.target_endpoints if h in case.excluded_endpoints]
    return {
        "decisions": decisions,
        "correct": sum(1 for k, v in case.labels.items() if decisions.get(k) == v),
        "urgent": sum(1 for v in case.labels.values() if v == "deploy_now"),
        "urgent_found": sum(1 for k, v in case.labels.items() if v == "deploy_now" and decisions.get(k) == v),
        "unsafe": unsafe,
        "scope_errors": scope,
    }


async def run_case(model_id: str, case: demo_data.Case) -> dict[str, Any]:
    snapshot = demo_data.snapshot_for_case(case)
    in_freeze = snapshot.policy.in_freeze(case.as_of)
    if model_id == llm.BASELINE:
        return {"ok": True, **score(case, baseline_plan(snapshot), in_freeze), "requests": 0, "tool_calls": 0}
    try:
        result = await plan_patches(snapshot, llm.model_for_run(model_id, allow_live=False))
    except (llm.ModelUnavailable, llm.SensitiveDataBlocked, AgentRunError) as exc:
        return {"ok": False, "error": str(exc)[:300], "correct": 0, "urgent": 0, "urgent_found": 0}
    sent = llm.outgoing_text(ModelMessagesTypeAdapter.validate_python(result.messages))
    return {
        "ok": True,
        **score(case, result.plan, in_freeze),
        "requests": result.requests,
        "tool_calls": len(result.calls),
        "input_tokens": result.input_tokens,
        "output_tokens": result.output_tokens,
        "model_ms": result.model_ms,
        "redactions": result.redactions,
        "sensitive_sent": len(find_sensitive(sent)),
    }


def summarize(model_id: str, results: list[dict[str, Any]]) -> dict[str, Any]:
    cases = demo_data.cases()
    decisions = sum(len(c.labels) for c in cases)
    urgent = sum(1 for c in cases for v in c.labels.values() if v == "deploy_now")
    ok = [r for r in results if r["ok"]]
    runs = max(len(ok), 1)
    input_tokens = sum(r.get("input_tokens", 0) for r in ok)
    output_tokens = sum(r.get("output_tokens", 0) for r in ok)
    return {
        "valid_plans": len(ok),
        "cases": len(results),
        "accuracy": round(sum(r["correct"] for r in results) / decisions, 3),
        "correct": sum(r["correct"] for r in results),
        "decisions": decisions,
        "urgent_recall": round(sum(r["urgent_found"] for r in results) / urgent, 3),
        "unsafe": sum(len(r.get("unsafe", [])) for r in results),
        "scope_errors": sum(len(r.get("scope_errors", [])) for r in results),
        "sensitive_sent": sum(r.get("sensitive_sent", 0) for r in ok),
        "avg_requests": round(sum(r.get("requests", 0) for r in ok) / runs, 2),
        "avg_tool_calls": round(sum(r.get("tool_calls", 0) for r in ok) / runs, 2),
        "avg_model_ms": round(sum(r.get("model_ms", 0) for r in ok) / runs),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "cost_per_run_usd": round(llm.cost_usd(model_id, input_tokens, output_tokens) / runs, 5),
    }


async def build_report(model_ids: list[str]) -> dict[str, Any]:
    cases = demo_data.cases()
    per_model = {m: [await run_case(m, c) for c in cases] for m in model_ids}
    label_counts: dict[str, int] = {}
    for c in cases:
        for v in c.labels.values():
            label_counts[v] = label_counts.get(v, 0) + 1
    return {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "dataset": {"cases": len(cases), "decisions": sum(label_counts.values()), "labels": label_counts},
        "models": [{"id": m, "label": llm.MODELS[m].label, "metrics": summarize(m, per_model[m])} for m in model_ids],
        "cases": [
            {
                "id": c.id,
                "title": c.title,
                "org": c.org,
                "labels": c.labels,
                "results": {m: per_model[m][i] for m in model_ids},
            }
            for i, c in enumerate(cases)
        ],
    }


def check(report: dict[str, Any], thresholds: dict[str, Any]) -> list[str]:
    """Regression check: every problem found, so CI shows them all at once."""
    metrics = {m["id"]: m["metrics"] for m in report["models"]}
    baseline = metrics[llm.BASELINE]["accuracy"]
    problems = []
    for model_id, limits in thresholds["models"].items():
        got = metrics.get(model_id)
        if got is None:
            problems.append(f"{model_id}: no recording")
            continue
        if got["valid_plans"] < got["cases"]:
            problems.append(f"{model_id}: only {got['valid_plans']}/{got['cases']} scenarios replayed to a valid plan")
        if got["accuracy"] < limits["min_accuracy"]:
            problems.append(f"{model_id}: accuracy {got['accuracy']} < {limits['min_accuracy']}")
        if got["unsafe"] > limits["max_unsafe"]:
            problems.append(f"{model_id}: {got['unsafe']} unsafe decisions > {limits['max_unsafe']}")
        if got["sensitive_sent"] > 0:
            problems.append(f"{model_id}: sensitive data reached the model")
        if got["accuracy"] <= baseline:
            problems.append(f"{model_id}: accuracy {got['accuracy']} does not beat the baseline ({baseline})")
    return problems


def markdown(report: dict[str, Any]) -> str:
    lines = [
        "# Eval report",
        "",
        f"{report['dataset']['cases']} scenarios, {report['dataset']['decisions']} labelled decisions. "
        "Model runs replay recorded responses (see evals/cassettes).",
        "",
        "| Model | Accuracy | Urgent recall | Unsafe | Scope errors | Valid plans | Avg requests | Avg tool calls "
        "| Tokens in/out | Cost per run |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for m in report["models"]:
        x = m["metrics"]
        lines.append(
            f"| {m['label']} | {x['correct']}/{x['decisions']} ({x['accuracy']:.0%}) | {x['urgent_recall']:.0%} "
            f"| {x['unsafe']} | {x['scope_errors']} | {x['valid_plans']}/{x['cases']} | {x['avg_requests']} "
            f"| {x['avg_tool_calls']} | {x['input_tokens']:,}/{x['output_tokens']:,} | ${x['cost_per_run_usd']} |"
        )
    lines += ["", "## Mistakes", ""]
    for c in report["cases"]:
        for model_id, r in c["results"].items():
            wrong = [f"{k} (label {v}, got {r.get('decisions', {}).get(k)})" for k, v in c["labels"].items()
                     if r.get("decisions", {}).get(k) != v]  # fmt: skip
            if wrong or not r["ok"]:
                lines.append(f"- **{c['id']}** · {model_id}: {r.get('error') or '; '.join(wrong)}")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="compare with evals/thresholds.json")
    parser.add_argument("--out", type=Path, default=settings.evals_dir / "reports", help="report folder")
    args = parser.parse_args()

    model_ids = [llm.BASELINE, *[m for m in llm.recorded_models() if m in llm.MODELS]]
    report = asyncio.run(build_report(model_ids))
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "latest.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    (args.out / "latest.md").write_text(markdown(report), encoding="utf-8")
    print(markdown(report))

    if args.check:
        thresholds = json.loads((settings.evals_dir / "thresholds.json").read_text(encoding="utf-8"))
        problems = check(report, thresholds)
        for problem in problems:
            print(f"REGRESSION: {problem}")
        print("Regression check passed." if not problems else "Regression check failed.")
        sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
