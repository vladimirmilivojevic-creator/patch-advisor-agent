import asyncio

import pytest
from sqlalchemy import select

from app import demo_data
from app.db import SessionLocal
from app.domain import PatchPlan
from app.gate import GateError, decide, deploy_patch
from app.models import AgentRun, PlanAction, Scenario, User
from app.services import save_plan, snapshot_for_scenario
from tests.conftest import start_run
from tests.oracle import labelled_actions


def pending(run: dict) -> list[dict]:
    return [a for a in run["plan"] if a["status"] == "pending_approval"]


@pytest.mark.ac("AC-2.1")
def test_deploy_decisions_wait_for_approval(client, analyst):
    run = start_run(client, analyst, "hv-weekly-mixed")
    statuses = {a["advisory_id"]: a["status"] for a in run["plan"]}
    assert statuses == {
        "SIM-2026-1001": "pending_approval",
        "SIM-2026-1002": "pending_approval",
        "SIM-2026-1005": "pending_approval",
        "SIM-2026-1011": "no_approval_needed",
        "SIM-2026-1021": "pending_approval",
        "SIM-2026-1050": "no_approval_needed",
    }
    assert all(a["deployment"] is None for a in run["plan"])
    assert run["pending"] == 4
    queue = client.get("/api/approvals", headers=analyst).json()
    assert [r["id"] for r in queue] == [run["id"]]


@pytest.mark.ac("AC-2.2")
def test_only_approvers_can_decide(client, analyst, auditor, approver):
    action = pending(start_run(client, analyst, "hv-chrome-kev"))[0]
    for headers in (analyst, auditor):
        assert client.post(f"/api/actions/{action['id']}/approve", json={}, headers=headers).status_code == 403
        assert client.post(f"/api/actions/{action['id']}/reject", json={}, headers=headers).status_code == 403
    assert (
        client.post(f"/api/actions/{action['id']}/reject", json={"comment": "wait"}, headers=approver).status_code
        == 200
    )


@pytest.mark.ac("AC-6.2")
@pytest.mark.ac("AC-2.7")
def test_approval_runs_deploy_patch_and_logs_the_approver(client, analyst, approver, auditor):
    run = start_run(client, analyst, "hv-chrome-kev")
    action = pending(run)[0]
    response = client.post(f"/api/actions/{action['id']}/approve", json={"comment": "KEV, go"}, headers=approver)
    assert response.status_code == 200, response.text
    approved = response.json()
    assert approved["status"] == "approved" and approved["decided_by"] == "Sam Whitfield"
    rings = approved["deployment"]["rings"]
    assert [r["ring"] for r in rings] == ["pilot", "broad"]
    assert rings[0]["starts_at"] == "2026-11-25T09:00"
    statuses = {e["hostname"]: e["status"] for r in rings for e in r["endpoints"]}
    assert statuses["HV-IT-LT01"] == "installing"
    assert statuses["HV-FD-WS03"].startswith("queued: offline")
    assert "HV-OLD-WS09" not in statuses

    deploys = client.get("/api/audit/tool-calls?tool=deploy_patch", headers=auditor).json()
    assert len(deploys) == 1
    assert deploys[0]["actor"] == "approver@harborview.example"
    assert deploys[0]["args"]["patch_id"] == "chrome-156.0.7778.140"
    decisions = client.get("/api/audit/decisions", headers=auditor).json()
    assert decisions[0]["status"] == "approved" and decisions[0]["comment"] == "KEV, go"


def test_rejection_never_deploys(client, analyst, approver, auditor):
    action = pending(start_run(client, analyst, "hv-chrome-kev"))[0]
    rejected = client.post(
        f"/api/actions/{action['id']}/reject", json={"comment": "not today"}, headers=approver
    ).json()
    assert rejected["status"] == "rejected" and rejected["deployment"] is None
    assert client.get("/api/audit/tool-calls?tool=deploy_patch", headers=auditor).json() == []


@pytest.mark.ac("AC-2.6")
def test_an_action_is_decided_once(client, analyst, approver):
    action = pending(start_run(client, analyst, "hv-chrome-kev"))[0]
    assert client.post(f"/api/actions/{action['id']}/approve", json={}, headers=approver).status_code == 200
    second = client.post(f"/api/actions/{action['id']}/reject", json={}, headers=approver)
    assert second.status_code == 409 and "approved" in second.json()["detail"]


async def _plan_and_user(scenario_id: str, actions: list[dict], role: str):
    async with SessionLocal() as db:
        scenario = await db.get(Scenario, scenario_id)
        assert scenario is not None
        user = await db.scalar(select(User).where(User.org_id == scenario.org_id, User.role == role))
        assert user is not None
        snapshot = await snapshot_for_scenario(db, scenario)
        run = AgentRun(
            org_id=user.org_id, scenario=scenario, model_id="test", mode="replay", status="completed", created_by=user
        )
        db.add(run)
        save_plan(run, PatchPlan(summary="s", actions=actions), snapshot)  # type: ignore[arg-type]
        await db.commit()
        return run.id


async def _decide(action_id: int, role_email: str, approve: bool = True):
    async with SessionLocal() as db:
        action = await db.get(PlanAction, action_id)
        assert action is not None
        user = await db.scalar(select(User).where(User.email == role_email))
        run = await db.get(AgentRun, action.run_id)
        assert run is not None and user is not None
        snapshot = await snapshot_for_scenario(db, run.scenario)
        return await decide(db, user, action, snapshot, approve=approve, comment="")


@pytest.mark.ac("AC-2.3")
def test_four_eyes_rule(client):
    case = demo_data.case("hv-chrome-kev")
    run_id = asyncio.run(_plan_and_user(case.id, labelled_actions(case), "approver"))  # an approver started it

    async def first_action():
        async with SessionLocal() as db:
            return (await db.scalars(select(PlanAction).where(PlanAction.run_id == run_id))).first().id

    with pytest.raises(GateError, match="Four-eyes") as error:
        asyncio.run(_decide(asyncio.run(first_action()), "approver@harborview.example"))
    assert error.value.status_code == 403


@pytest.mark.ac("AC-2.5")
def test_a_pulled_patch_is_blocked_and_cannot_be_approved(client, approver):
    case = demo_data.case("kf-tomcat-during-freeze")
    actions = labelled_actions(case)
    actions[1] = {**actions[1], "decision": "deploy_next_window", "target_endpoints": ["KF-SRV-WMS01"]}
    run_id = asyncio.run(_plan_and_user(case.id, actions, "analyst"))
    kestrel_approver = {
        "Authorization": client.post(
            "/api/auth/login", data={"username": "approver@kestrel.example", "password": "demo1234"}
        ).json()["access_token"]
    }
    kestrel_approver["Authorization"] = "Bearer " + kestrel_approver["Authorization"]
    run = client.get(f"/api/runs/{run_id}", headers=kestrel_approver).json()
    blocked = next(a for a in run["plan"] if a["advisory_id"] == "SIM-2026-1025")
    assert blocked["status"] == "blocked"
    assert blocked["guard_problems"] == ["The vendor pulled temurin-17.0.18; it cannot be deployed."]
    response = client.post(f"/api/actions/{blocked['id']}/approve", json={}, headers=kestrel_approver)
    assert response.status_code == 409
    emergency = next(a for a in run["plan"] if a["advisory_id"] == "SIM-2026-1023")
    assert emergency["warnings"] == ["Emergency change during the change freeze (Peak shipping season)."]


@pytest.mark.ac("AC-2.5")
def test_the_guard_runs_again_at_approval_time(client):
    """If the feed changes after planning (vendor pulls the patch), approval is refused."""
    case = demo_data.case("hv-chrome-kev")
    run_id = asyncio.run(_plan_and_user(case.id, labelled_actions(case), "analyst"))

    async def pull_and_approve():
        async with SessionLocal() as db:
            from app.models import Advisory

            advisory = await db.get(Advisory, "SIM-2026-1001")
            assert advisory is not None
            advisory.patch = {**advisory.patch, "status": "pulled"}
            await db.commit()
            return (await db.scalars(select(PlanAction).where(PlanAction.run_id == run_id))).first().id

    action_id = asyncio.run(pull_and_approve())
    with pytest.raises(GateError, match="Blocked by the policy guard"):
        asyncio.run(_decide(action_id, "approver@harborview.example"))


@pytest.mark.ac("AC-2.4")
def test_deploy_patch_refuses_without_an_approval(client):
    case = demo_data.case("hv-chrome-kev")
    run_id = asyncio.run(_plan_and_user(case.id, labelled_actions(case), "analyst"))

    async def call_directly(role_email: str, status: str):
        async with SessionLocal() as db:
            action = (await db.scalars(select(PlanAction).where(PlanAction.run_id == run_id))).first()
            user = await db.scalar(select(User).where(User.email == role_email))
            run = await db.get(AgentRun, run_id)
            assert action and user and run
            action.status = status
            action.decided_by_id = user.id
            await deploy_patch(db, action, await snapshot_for_scenario(db, run.scenario), user)

    with pytest.raises(GateError, match="approved by an approver"):
        asyncio.run(call_directly("approver@harborview.example", "pending_approval"))
    with pytest.raises(GateError, match="approved by an approver"):
        asyncio.run(call_directly("analyst@harborview.example", "approved"))
