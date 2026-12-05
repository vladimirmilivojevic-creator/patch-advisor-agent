"""The simulated inventory, vulnerability feed and labelled scenarios (JSON files in the repo).

The seed loads them into the database; the eval runner and the tests read them directly.
"""

import json
from datetime import date
from functools import cache
from typing import Any, Literal

from pydantic import BaseModel

from app.config import settings
from app.domain import Advisory, Decision, Endpoint, Policy, Snapshot


class DemoUser(BaseModel):
    email: str
    name: str
    role: Literal["analyst", "approver", "auditor"]


class Organization(BaseModel):
    slug: str
    name: str
    industry: str
    policy: Policy
    users: list[DemoUser]
    endpoints: list[Endpoint]


class Case(BaseModel):
    """One labelled scenario: an organization, a day and that day's feed."""

    id: str
    org: str
    title: str
    as_of: date
    feed: list[str]
    labels: dict[str, Decision]
    excluded_endpoints: list[str]
    why: dict[str, str]


def _read(path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


@cache
def organizations() -> dict[str, Organization]:
    data = _read(settings.data_dir / "organizations.json")["organizations"]
    return {o["slug"]: Organization.model_validate(o) for o in data}


@cache
def advisories() -> dict[str, Advisory]:
    data = _read(settings.data_dir / "advisories.json")["advisories"]
    return {a["id"]: Advisory.model_validate(a) for a in data}


@cache
def cases() -> list[Case]:
    lines = (settings.evals_dir / "dataset.jsonl").read_text(encoding="utf-8").splitlines()
    return [Case.model_validate_json(line) for line in lines if line.strip()]


def case(case_id: str) -> Case:
    return next(c for c in cases() if c.id == case_id)


def snapshot_for_case(c: Case) -> Snapshot:
    org = organizations()[c.org]
    feed = advisories()
    return Snapshot(
        org_name=org.name,
        as_of=c.as_of,
        policy=org.policy,
        endpoints=org.endpoints,
        advisories=[feed[advisory_id] for advisory_id in c.feed],
    )
