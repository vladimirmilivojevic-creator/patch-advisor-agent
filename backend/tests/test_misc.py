import asyncio
import importlib.util
from pathlib import Path

import pytest
from sqlalchemy import func, select

from app.config import normalize_database_url
from app.db import SessionLocal
from app.models import AgentRun, Organization
from app.seed import reset, seed_demo


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        (
            "postgresql://u:p@ep-x.eu-central-1.aws.neon.tech/db?sslmode=require&channel_binding=require",
            "postgresql+asyncpg://u:p@ep-x.eu-central-1.aws.neon.tech/db?ssl=require",
        ),
        ("postgres://u:p@h/db", "postgresql+asyncpg://u:p@h/db"),
        ("sqlite+aiosqlite:///./x.db", "sqlite+aiosqlite:///./x.db"),
    ],
)
def test_database_urls_are_normalized_for_asyncpg(url, expected):
    assert normalize_database_url(url) == expected


def test_seed_is_idempotent_and_can_add_example_runs(client):
    async def go():
        async with SessionLocal() as db:
            assert await seed_demo(db) is False  # already seeded
            await reset(db)
            assert await seed_demo(db, with_runs=True) is True
            orgs = await db.scalar(select(func.count()).select_from(Organization))
            runs = (await db.scalars(select(AgentRun))).all()
            return orgs, [(r.scenario_id, r.status) for r in runs]

    orgs, runs = asyncio.run(go())
    assert orgs == 2
    assert runs == [("hv-weekly-mixed", "completed"), ("kf-weekly-freeze", "completed")]


@pytest.mark.ac("AC-1.1")
def test_spec_check_passes():
    path = Path(__file__).resolve().parents[1] / "scripts" / "check_specs.py"
    spec = importlib.util.spec_from_file_location("check_specs", path)
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    assert module.main() == 0
