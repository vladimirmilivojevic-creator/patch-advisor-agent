"""Demo data: two organizations with endpoints and users, the vulnerability feed and the scenarios.

python -m app.seed                       # add the demo data if the database is empty
python -m app.seed --reset --with-runs   # wipe everything and seed again, with two example runs
"""

import argparse
import asyncio

from sqlalchemy import delete, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app import demo_data, llm
from app.config import settings
from app.db import SessionLocal
from app.models import Advisory, AgentRun, Endpoint, Organization, PlanAction, Scenario, ToolCall, User
from app.security import hash_password
from app.services import run_scenario

DEMO_PASSWORD = "demo1234"
EXAMPLE_RUNS = ["hv-weekly-mixed", "kf-weekly-freeze"]  # so the approver has work waiting


async def reset(db: AsyncSession) -> None:
    for table in (ToolCall, PlanAction, AgentRun, Scenario, Advisory, Endpoint, User, Organization):
        await db.execute(delete(table))
    await db.commit()


async def seed_demo(db: AsyncSession, with_runs: bool = False) -> bool:
    """Returns False if the database already has data (seeding is idempotent)."""
    if await db.scalar(select(func.count()).select_from(Organization)):
        return False
    password_hash = hash_password(DEMO_PASSWORD)
    orgs: dict[str, Organization] = {}
    for data in demo_data.organizations().values():
        org = Organization(
            slug=data.slug, name=data.name, industry=data.industry, policy=data.policy.model_dump(mode="json")
        )
        db.add(org)
        await db.flush()
        orgs[data.slug] = org
        for u in data.users:
            db.add(User(org_id=org.id, email=u.email, name=u.name, role=u.role, password_hash=password_hash))
        for e in data.endpoints:
            db.add(Endpoint(org_id=org.id, **e.model_dump(mode="json")))
    for a in demo_data.advisories().values():
        db.add(Advisory(**a.model_dump()))
    for c in demo_data.cases():
        db.add(
            Scenario(
                id=c.id,
                org_id=orgs[c.org].id,
                title=c.title,
                as_of=c.as_of,
                feed=c.feed,
                labels=c.labels,
                excluded_endpoints=c.excluded_endpoints,
                why=c.why,
            )
        )
    await db.commit()

    if with_runs and settings.default_model in llm.recorded_models():
        for scenario_id in EXAMPLE_RUNS:
            scenario = await db.get(Scenario, scenario_id)
            assert scenario is not None
            analyst = await db.scalar(select(User).where(User.org_id == scenario.org_id, User.role == "analyst"))
            assert analyst is not None
            await run_scenario(db, analyst, scenario_id, settings.default_model)
    return True


async def main(reset_first: bool, with_runs: bool) -> None:
    async with SessionLocal() as db:
        if reset_first:
            await reset(db)
        created = await seed_demo(db, with_runs)
    print("Seeded the demo data." if created else "The database already has data; nothing to do.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Seed the demo data.")
    parser.add_argument("--reset", action="store_true", help="delete all data first")
    parser.add_argument("--with-runs", action="store_true", help="also create two example agent runs")
    args = parser.parse_args()
    asyncio.run(main(args.reset, args.with_runs))
