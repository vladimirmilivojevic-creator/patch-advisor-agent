"""The tenant's endpoint inventory and the scenarios (one day's feed) the agent can plan for."""

from fastapi import APIRouter
from sqlalchemy import select

from app.agent import endpoint_for_model
from app.deps import DB, CurrentUser
from app.domain import Endpoint as DomainEndpoint
from app.models import Endpoint, Organization, Scenario
from app.redaction import Redactor
from app.schemas import EndpointOut, FeedItem, ScenarioOut
from app.services import snapshot_for_scenario

router = APIRouter(prefix="/api", tags=["fleet"])


@router.get("/endpoints", response_model=list[EndpointOut])
async def list_endpoints(db: DB, user: CurrentUser) -> list[EndpointOut]:
    rows = await db.scalars(select(Endpoint).where(Endpoint.org_id == user.org_id).order_by(Endpoint.id))
    result = []
    for row in rows:
        model_view = Redactor().data(endpoint_for_model(DomainEndpoint.model_validate(row, from_attributes=True)))
        fields = {name: getattr(row, name) for name in EndpointOut.model_fields if name != "model_view"}
        result.append(EndpointOut.model_validate({**fields, "model_view": model_view}))
    return result


@router.get("/policy")
async def get_policy(db: DB, user: CurrentUser) -> dict:
    """The organization's rollout rings, maintenance windows and change freeze."""
    org = await db.get(Organization, user.org_id)
    assert org is not None
    return {"org_name": org.name, "industry": org.industry, "policy": org.policy}


@router.get("/scenarios", response_model=list[ScenarioOut])
async def list_scenarios(db: DB, user: CurrentUser) -> list[ScenarioOut]:
    rows = await db.scalars(select(Scenario).where(Scenario.org_id == user.org_id).order_by(Scenario.as_of))
    result = []
    for scenario in rows:
        snapshot = await snapshot_for_scenario(db, scenario)
        feed = [
            FeedItem(
                id=a.id,
                title=a.title,
                cvss=a.cvss,
                kev=a.kev,
                patch_status=a.patch.status,
                affected=snapshot.affected_hostnames(a),
            )
            for a in snapshot.advisories
        ]
        result.append(
            ScenarioOut(
                id=scenario.id,
                title=scenario.title,
                as_of=scenario.as_of,
                in_freeze=snapshot.policy.in_freeze(scenario.as_of),
                feed=feed,
                open_findings=sum(1 for item in feed if item.affected),
            )
        )
    return result
