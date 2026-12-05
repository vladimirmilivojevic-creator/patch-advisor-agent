"""Audit log: every tool call (agent and deploy_patch) and every approval decision."""

from fastapi import APIRouter
from sqlalchemy import select

from app.deps import DB, CurrentUser
from app.models import PlanAction, ToolCall
from app.schemas import ToolCallOut

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("/tool-calls", response_model=list[ToolCallOut])
async def tool_calls(
    db: DB, user: CurrentUser, tool: str | None = None, run_id: int | None = None
) -> list[ToolCallOut]:
    query = select(ToolCall).where(ToolCall.org_id == user.org_id)
    if tool:
        query = query.where(ToolCall.tool == tool)
    if run_id:
        query = query.where(ToolCall.run_id == run_id)
    rows = await db.scalars(query.order_by(ToolCall.id.desc()).limit(200))
    return [ToolCallOut.model_validate(r) for r in rows]


@router.get("/decisions")
async def decisions(db: DB, user: CurrentUser) -> list[dict]:
    rows = await db.scalars(
        select(PlanAction)
        .where(PlanAction.org_id == user.org_id, PlanAction.decided_at.is_not(None))
        .order_by(PlanAction.decided_at.desc())
        .limit(200)
    )
    return [
        {
            "action_id": a.id,
            "run_id": a.run_id,
            "advisory_id": a.advisory_id,
            "decision": a.decision,
            "status": a.status,
            "decided_by": a.decided_by.name if a.decided_by else None,
            "decided_at": a.decided_at,
            "comment": a.decision_comment,
        }
        for a in rows
    ]
