"""The approval gate: the only code path that can run a deployment.

The agent has no deploy tool. A deploy decision in its plan becomes a PlanAction with status
"pending_approval". Only a user with the approver role, who did not start the run, can approve it.
Approval re-checks the deterministic policy guard and then calls deploy_patch with exactly the
targets the approver saw. deploy_patch itself refuses to run without a recorded approval.
"""

from datetime import datetime, time
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db import utcnow
from app.domain import PlanAction as DomainAction
from app.domain import Snapshot, guard_problems, rollout_schedule
from app.models import AgentRun, PlanAction, ToolCall, User


class GateError(Exception):
    def __init__(self, message: str, status_code: int = 409):
        super().__init__(message)
        self.status_code = status_code


def as_domain(action: PlanAction) -> DomainAction:
    return DomainAction.model_validate(
        {
            "advisory_id": action.advisory_id,
            "decision": action.decision,
            "target_endpoints": action.targets,
            "reason": action.reason,
            "compensating_control": action.compensating_control,
        }
    )


async def decide(
    db: AsyncSession, approver: User, action: PlanAction, snapshot: Snapshot, *, approve: bool, comment: str
) -> PlanAction:
    run = await db.get(AgentRun, action.run_id)
    assert run is not None
    if action.status != "pending_approval":
        raise GateError(f"This action is {action.status.replace('_', ' ')}; only pending actions can be decided.")
    if run.created_by_id == approver.id:
        raise GateError("Four-eyes rule: you cannot approve a plan you started.", 403)

    action.decided_by, action.decided_by_id = approver, approver.id
    action.decided_at = utcnow()
    action.decision_comment = comment
    if not approve:
        action.status = "rejected"
        await db.commit()
        return action

    problems = guard_problems(as_domain(action), snapshot)
    if problems:  # the feed may have changed since the plan was made
        action.status = "blocked"
        action.guard_problems = problems
        await db.commit()
        raise GateError("Blocked by the policy guard: " + " ".join(problems))

    action.status = "approved"
    action.deployment = await deploy_patch(db, action, snapshot, approver)
    await db.commit()
    return action


async def deploy_patch(db: AsyncSession, action: PlanAction, snapshot: Snapshot, approver: User) -> dict[str, Any]:
    """The deployment tool (simulated). Refuses to run unless the action carries an approval."""
    if action.status != "approved" or action.decided_by_id != approver.id or approver.role != "approver":
        raise GateError("deploy_patch runs only for an action approved by an approver.", 403)

    advisory = snapshot.advisory(action.advisory_id)
    assert advisory is not None
    now = datetime.combine(snapshot.as_of, time(9, 0))  # the scenario's "now"
    rings = []
    for ring, starts_at in rollout_schedule(action.decision, action.rings, snapshot.policy, now):  # type: ignore[arg-type]
        endpoints = []
        for hostname in action.targets:
            endpoint = snapshot.endpoint(hostname)
            if endpoint is None or endpoint.ring != ring:
                continue
            if not endpoint.online:
                status = "queued: offline, installs when it comes back"
            elif starts_at <= now:
                status = "installing" + (" (reboot needed)" if advisory.patch.reboot else "")
            else:
                status = "scheduled"
            endpoints.append({"hostname": hostname, "status": status})
        rings.append({"ring": ring, "starts_at": starts_at.isoformat(timespec="minutes"), "endpoints": endpoints})
    result = {"patch_id": advisory.patch.id, "simulated": True, "rings": rings}

    seq = await db.scalar(select(func.count()).select_from(ToolCall).where(ToolCall.run_id == action.run_id))
    db.add(
        ToolCall(
            org_id=action.org_id,
            run_id=action.run_id,
            seq=(seq or 0) + 1,
            tool="deploy_patch",
            actor=approver.email,
            args={"action_id": action.id, "patch_id": advisory.patch.id, "targets": action.targets},
            result=result,
            status="ok",
        )
    )
    return result
