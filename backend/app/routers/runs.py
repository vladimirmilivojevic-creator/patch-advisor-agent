"""Agent runs, the approval queue and the approve / reject decisions."""

from fastapi import APIRouter, HTTPException
from sqlalchemy import select

from app import llm
from app.deps import DB, Analyst, Approver, CurrentUser
from app.gate import GateError, decide
from app.models import Advisory, AgentRun, PlanAction, ToolCall
from app.schemas import ActionOut, CreateRunIn, DecisionIn, RunDetail, RunSummary, ToolCallOut
from app.services import baseline_decisions, get_action, get_run, run_scenario, snapshot_for_scenario

router = APIRouter(prefix="/api", tags=["runs"])

ACTION_FIELDS = (
    "id", "advisory_id", "decision", "targets", "rings", "reason", "compensating_control", "status",
    "guard_problems", "warnings", "decided_at", "decision_comment", "deployment",
)  # fmt: skip


def summary(run: AgentRun) -> RunSummary:
    labels = run.scenario.labels
    return RunSummary(
        id=run.id,
        scenario_id=run.scenario_id,
        scenario_title=run.scenario.title,
        as_of=run.scenario.as_of,
        model_id=run.model_id,
        model_label=llm.MODELS[run.model_id].label if run.model_id in llm.MODELS else run.model_id,
        mode=run.mode,
        status=run.status,
        created_by=run.created_by.name,
        created_at=run.created_at,
        actions=len(run.actions),
        pending=sum(1 for a in run.actions if a.status == "pending_approval"),
        correct=sum(1 for a in run.actions if labels.get(a.advisory_id) == a.decision),
    )


async def actions_out(db: DB, run: AgentRun, actions: list[PlanAction]) -> list[ActionOut]:
    snapshot = await snapshot_for_scenario(db, run.scenario)
    baseline = baseline_decisions(snapshot)
    titles = {a.id: a.title for a in snapshot.advisories}
    scenario = run.scenario
    return [
        ActionOut.model_validate(
            {
                **{field: getattr(action, field) for field in ACTION_FIELDS},
                "advisory_title": titles.get(action.advisory_id, action.advisory_id),
                "decided_by": action.decided_by.name if action.decided_by else None,
                "label": scenario.labels.get(action.advisory_id),
                "label_why": scenario.why.get(action.advisory_id),
                "baseline_decision": baseline.get(action.advisory_id),
            }
        )
        for action in actions
    ]


async def detail(db: DB, run: AgentRun) -> RunDetail:
    calls = await db.scalars(select(ToolCall).where(ToolCall.run_id == run.id).order_by(ToolCall.seq))
    return RunDetail(
        **summary(run).model_dump(),
        summary=run.summary,
        error=run.error,
        requests=run.requests,
        input_tokens=run.input_tokens,
        output_tokens=run.output_tokens,
        cost_usd=llm.cost_usd(run.model_id, run.input_tokens, run.output_tokens),
        model_ms=run.model_ms,
        duration_ms=run.duration_ms,
        redactions=run.redactions,
        trace_id=run.trace_id,
        plan=await actions_out(db, run, list(run.actions)),
        messages=run.messages,
        tool_calls=[ToolCallOut.model_validate(c) for c in calls],
    )


@router.post("/runs", response_model=RunDetail, status_code=201)
async def create_run(body: CreateRunIn, db: DB, user: Analyst) -> RunDetail:
    """Run the agent (or the rules baseline) on one scenario. Analysts only."""
    run = await run_scenario(db, user, body.scenario_id, body.model_id)
    fresh = await db.execute(select(AgentRun).where(AgentRun.id == run.id).execution_options(populate_existing=True))
    return await detail(db, fresh.scalar_one())


@router.get("/runs", response_model=list[RunSummary])
async def list_runs(db: DB, user: CurrentUser) -> list[RunSummary]:
    runs = await db.scalars(
        select(AgentRun).where(AgentRun.org_id == user.org_id).order_by(AgentRun.id.desc()).limit(50)
    )
    return [summary(r) for r in runs]


@router.get("/runs/{run_id}", response_model=RunDetail)
async def get_run_detail(run_id: int, db: DB, user: CurrentUser) -> RunDetail:
    return await detail(db, await get_run(db, user, run_id))


@router.get("/approvals", response_model=list[RunDetail])
async def approval_queue(db: DB, user: CurrentUser) -> list[RunDetail]:
    """Runs that still have deploy actions waiting for an approver."""
    run_ids = await db.scalars(
        select(PlanAction.run_id)
        .where(PlanAction.org_id == user.org_id, PlanAction.status == "pending_approval")
        .distinct()
    )
    runs = [await get_run(db, user, run_id) for run_id in sorted(run_ids, reverse=True)]
    return [await detail(db, run) for run in runs]


async def _decide(action_id: int, body: DecisionIn, db: DB, user: Approver, approve: bool) -> ActionOut:
    action = await get_action(db, user, action_id)
    run = await get_run(db, user, action.run_id)
    snapshot = await snapshot_for_scenario(db, run.scenario)
    try:
        action = await decide(db, user, action, snapshot, approve=approve, comment=body.comment)
    except GateError as exc:
        raise HTTPException(exc.status_code, str(exc)) from exc
    return (await actions_out(db, run, [action]))[0]


@router.post("/actions/{action_id}/approve", response_model=ActionOut)
async def approve(action_id: int, body: DecisionIn, db: DB, user: Approver) -> ActionOut:
    """Approve a deploy action: re-checks the policy guard, then runs deploy_patch (simulated)."""
    return await _decide(action_id, body, db, user, approve=True)


@router.post("/actions/{action_id}/reject", response_model=ActionOut)
async def reject(action_id: int, body: DecisionIn, db: DB, user: Approver) -> ActionOut:
    return await _decide(action_id, body, db, user, approve=False)


@router.get("/advisories/{advisory_id}")
async def get_advisory(advisory_id: str, db: DB, user: CurrentUser) -> dict:
    advisory = await db.get(Advisory, advisory_id)
    if advisory is None:
        raise HTTPException(404, "Advisory not found")
    return {k: v for k, v in advisory.__dict__.items() if not k.startswith("_")}
