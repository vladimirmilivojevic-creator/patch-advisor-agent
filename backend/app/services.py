"""Use cases shared by the API routes: build the agent's view of a tenant, run a plan, save the result."""

import time

from fastapi import HTTPException
from pydantic_ai.exceptions import AgentRunError, ModelAPIError
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app import llm
from app.agent import AgentDeps, plan_patches
from app.config import settings
from app.domain import DEPLOY_DECISIONS, PatchPlan, Policy, Snapshot, baseline_plan, guard_problems, rollout_rings
from app.domain import Advisory as DomainAdvisory
from app.domain import Endpoint as DomainEndpoint
from app.models import Advisory, AgentRun, Endpoint, Organization, PlanAction, Scenario, ToolCall, User
from app.telemetry import tracer


async def get_scenario(db: AsyncSession, user: User, scenario_id: str) -> Scenario:
    scenario = await db.get(Scenario, scenario_id)
    if scenario is None or scenario.org_id != user.org_id:  # other tenants' data does not exist for you
        raise HTTPException(404, "Scenario not found")
    return scenario


async def get_run(db: AsyncSession, user: User, run_id: int) -> AgentRun:
    run = await db.get(AgentRun, run_id)
    if run is None or run.org_id != user.org_id:
        raise HTTPException(404, "Run not found")
    return run


async def get_action(db: AsyncSession, user: User, action_id: int) -> PlanAction:
    action = await db.get(PlanAction, action_id)
    if action is None or action.org_id != user.org_id:
        raise HTTPException(404, "Action not found")
    return action


async def snapshot_for_scenario(db: AsyncSession, scenario: Scenario) -> Snapshot:
    """The agent's whole world for one run: this tenant's endpoints and this day's feed."""
    org = await db.get(Organization, scenario.org_id)
    assert org is not None
    endpoints = await db.scalars(select(Endpoint).where(Endpoint.org_id == org.id).order_by(Endpoint.id))
    rows = {a.id: a for a in await db.scalars(select(Advisory).where(Advisory.id.in_(scenario.feed)))}
    return Snapshot(
        org_name=org.name,
        as_of=scenario.as_of,
        policy=Policy.model_validate(org.policy),
        endpoints=[DomainEndpoint.model_validate(e, from_attributes=True) for e in endpoints],
        advisories=[DomainAdvisory.model_validate(rows[i], from_attributes=True) for i in scenario.feed],
    )


def action_warnings(decision: str, targets: list[str], snapshot: Snapshot) -> list[str]:
    warnings = []
    freeze = snapshot.policy.change_freeze
    if decision == "deploy_now" and freeze and snapshot.policy.in_freeze(snapshot.as_of):
        warnings.append(f"Emergency change during the change freeze ({freeze.reason}).")
    offline = [h for h in targets if (e := snapshot.endpoint(h)) and not e.online]
    if offline:
        warnings.append(f"Offline, will install when back online: {', '.join(offline)}.")
    return warnings


def save_plan(run: AgentRun, plan: PatchPlan, snapshot: Snapshot) -> None:
    run.summary = plan.summary
    for action in plan.actions:
        problems = guard_problems(action, snapshot)
        if action.decision not in DEPLOY_DECISIONS:
            status = "no_approval_needed"
        else:
            status = "blocked" if problems else "pending_approval"
        run.actions.append(
            PlanAction(
                org_id=run.org_id,
                advisory_id=action.advisory_id,
                decision=action.decision,
                targets=action.target_endpoints,
                rings=rollout_rings(action.target_endpoints, snapshot),
                reason=action.reason,
                compensating_control=action.compensating_control,
                status=status,
                guard_problems=problems,
                warnings=action_warnings(action.decision, action.target_endpoints, snapshot),
            )
        )


async def run_scenario(db: AsyncSession, user: User, scenario_id: str, model_id: str) -> AgentRun:
    scenario = await get_scenario(db, user, scenario_id)
    snapshot = await snapshot_for_scenario(db, scenario)
    if model_id != llm.BASELINE and model_id not in llm.MODELS:
        raise HTTPException(422, f"Unknown model: {model_id}")

    run = AgentRun(org_id=user.org_id, scenario=scenario, model_id=model_id, created_by=user, status="completed")
    db.add(run)
    started = time.perf_counter()
    deps = AgentDeps(snapshot)
    with tracer().start_as_current_span(
        "patch_plan_run", attributes={"scenario": scenario.id, "model": model_id}
    ) as span:
        run.trace_id = format(span.get_span_context().trace_id, "032x")
        if model_id == llm.BASELINE:
            run.mode = "rules"
            save_plan(run, baseline_plan(snapshot), snapshot)
        else:
            model = llm.model_for_run(model_id, allow_live=settings.live_models)
            try:
                result = await plan_patches(snapshot, model, deps)
            except (llm.ModelUnavailable, llm.SensitiveDataBlocked, AgentRunError, ModelAPIError) as exc:
                run.status, run.error = "failed", str(exc)
            else:
                run.messages = result.messages
                run.requests, run.input_tokens, run.output_tokens = (
                    result.requests,
                    result.input_tokens,
                    result.output_tokens,
                )
                run.model_ms, run.redactions = result.model_ms, result.redactions
                save_plan(run, result.plan, snapshot)
            run.mode = "replay" if model.live_calls == 0 else "live"
    run.duration_ms = int((time.perf_counter() - started) * 1000)

    await db.flush()  # assigns run.id for the tool call rows
    for seq, call in enumerate(deps.calls, start=1):
        db.add(
            ToolCall(
                org_id=run.org_id,
                run_id=run.id,
                seq=seq,
                tool=call.tool,
                actor="agent",
                args=call.args,
                result=call.result,
                status=call.status,
                duration_ms=call.duration_ms,
                redactions=call.redactions,
            )
        )
    await db.commit()
    return run


def baseline_decisions(snapshot: Snapshot) -> dict[str, str]:
    return {a.advisory_id: a.decision for a in baseline_plan(snapshot).actions}
