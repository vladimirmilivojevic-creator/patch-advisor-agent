"""API request and response models (Pydantic v2)."""

from datetime import date, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class Token(BaseModel):
    access_token: str
    token_type: str = "bearer"


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str
    org_slug: str
    org_name: str


class DemoUserOut(BaseModel):
    email: str
    name: str
    role: str
    org_slug: str
    org_name: str


class EndpointOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    hostname: str
    os: str
    ring: str
    criticality: str
    internet_facing: bool
    online: bool
    owner_email: str
    ip_address: str
    notes: str
    software: list[dict[str, str]]
    model_view: dict[str, Any] = Field(description="Exactly what get_endpoints sends to the model (redacted).")


class FeedItem(BaseModel):
    id: str
    title: str
    cvss: float
    kev: bool
    patch_status: str
    affected: list[str]


class ScenarioOut(BaseModel):
    id: str
    title: str
    as_of: date
    in_freeze: bool
    feed: list[FeedItem]
    open_findings: int


class ActionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    advisory_id: str
    advisory_title: str
    decision: str
    targets: list[str]
    rings: list[str]
    reason: str
    compensating_control: str | None
    status: str
    guard_problems: list[str]
    warnings: list[str]
    decided_by: str | None
    decided_at: datetime | None
    decision_comment: str
    deployment: dict[str, Any] | None
    label: str | None = Field(description="The labelled answer from the eval dataset.")
    label_why: str | None
    baseline_decision: str | None = Field(description="What the rule-based baseline decides.")


class ToolCallOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_id: int
    seq: int
    tool: str
    actor: str
    args: dict[str, Any]
    result: Any
    status: str
    duration_ms: int
    redactions: int
    created_at: datetime


class RunSummary(BaseModel):
    id: int
    scenario_id: str
    scenario_title: str
    as_of: date
    model_id: str
    model_label: str
    mode: str
    status: str
    created_by: str
    created_at: datetime
    actions: int
    pending: int
    correct: int = Field(description="Actions that match the labelled answer.")


class RunDetail(RunSummary):
    summary: str
    error: str | None
    requests: int
    input_tokens: int
    output_tokens: int
    cost_usd: float = Field(description="What the same tokens cost on the paid tier.")
    model_ms: int
    duration_ms: int
    redactions: int
    trace_id: str
    plan: list[ActionOut]
    messages: list[dict[str, Any]]
    tool_calls: list[ToolCallOut]


class DecisionIn(BaseModel):
    comment: str = Field(default="", max_length=500)


class CreateRunIn(BaseModel):
    scenario_id: str
    model_id: str


class ModelOut(BaseModel):
    id: str
    label: str
    provider: str
    recorded: bool
    live: bool
