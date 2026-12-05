"""Test setup.

Tests use SQLite by default (no services needed). CI runs the same tests against PostgreSQL by
setting DATABASE_URL. Every test starts from the same seeded database, so tests are independent.

Model answers come from a temporary cassette folder: the scripted oracle model (tests/oracle.py) is
recorded once per session for every scenario. No test ever calls a real model API.
"""

import asyncio
import os
import shutil
import tempfile
from pathlib import Path

import pytest

CASSETTES = Path(tempfile.mkdtemp(prefix="cassettes-"))
TEST_MODEL = "gemini-3.5-flash-lite"

# Settings are read at import time, so configure the environment first.
os.environ.setdefault("DATABASE_URL", "sqlite+aiosqlite:///./test.db")
os.environ["DB_POOL"] = "false"
os.environ["BCRYPT_ROUNDS"] = "4"
os.environ["AUTO_CREATE_TABLES"] = "false"
os.environ["SEED_DEMO_DATA"] = "false"  # the fixtures below seed the database
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["LIVE_MODELS"] = "false"
os.environ["DEFAULT_MODEL"] = TEST_MODEL
os.environ["CASSETTES_DIR"] = str(CASSETTES)
os.environ["OTEL_EXPORTER_OTLP_ENDPOINT"] = ""

from fastapi.testclient import TestClient  # noqa: E402

from app import demo_data, llm  # noqa: E402
from app.agent import plan_patches  # noqa: E402
from app.db import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.seed import seed_demo  # noqa: E402
from tests.oracle import oracle_model  # noqa: E402

PASSWORD = "demo1234"
IS_SQLITE = os.environ["DATABASE_URL"].startswith("sqlite")
SQLITE_FILE = Path("test.db")
SQLITE_TEMPLATE = Path("test-template.db")


async def record_oracle_cassettes() -> None:
    llm.load_cassette.cache_clear()
    cassette = llm.load_cassette(TEST_MODEL)
    for case in demo_data.cases():
        model = llm.RecordingModel(oracle_model(case), cassette, case_label=case.id)
        await plan_patches(demo_data.snapshot_for_case(case), model)
    llm.load_cassette.cache_clear()


async def _reset_and_seed() -> None:
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.drop_all)
        await conn.run_sync(Base.metadata.create_all)
    async with SessionLocal() as db:
        await seed_demo(db)


@pytest.fixture(scope="session", autouse=True)
def cassettes():
    asyncio.run(record_oracle_cassettes())
    yield CASSETTES
    shutil.rmtree(CASSETTES, ignore_errors=True)


@pytest.fixture(scope="session")
def seeded_template(cassettes):
    """With SQLite we seed once and copy the file for every test (much faster)."""
    if IS_SQLITE:
        asyncio.run(_reset_and_seed())
        shutil.copy(SQLITE_FILE, SQLITE_TEMPLATE)
        yield
        SQLITE_TEMPLATE.unlink(missing_ok=True)
    else:
        yield


@pytest.fixture
def client(seeded_template):
    if IS_SQLITE:
        shutil.copy(SQLITE_TEMPLATE, SQLITE_FILE)
    else:
        asyncio.run(_reset_and_seed())
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def db_session():
    """For tests that need to look at the database directly."""

    def run(coro_factory):
        async def runner():
            async with SessionLocal() as db:
                return await coro_factory(db)

        return asyncio.run(runner())

    return run


def login(client: TestClient, email: str, password: str = PASSWORD) -> dict[str, str]:
    response = client.post("/api/auth/login", data={"username": email, "password": password})
    assert response.status_code == 200, response.text
    return {"Authorization": f"Bearer {response.json()['access_token']}"}


@pytest.fixture
def analyst(client):
    return login(client, "analyst@harborview.example")


@pytest.fixture
def approver(client):
    return login(client, "approver@harborview.example")


@pytest.fixture
def auditor(client):
    return login(client, "auditor@harborview.example")


@pytest.fixture
def kestrel_analyst(client):
    return login(client, "analyst@kestrel.example")


def start_run(client: TestClient, headers: dict[str, str], scenario_id: str, model_id: str = TEST_MODEL) -> dict:
    response = client.post("/api/runs", json={"scenario_id": scenario_id, "model_id": model_id}, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()
