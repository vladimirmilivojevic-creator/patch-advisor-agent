"""Database tables (SQLAlchemy 2.0). Every row that belongs to a customer carries org_id (tenant)."""

from datetime import date, datetime
from typing import Any

from sqlalchemy import JSON, Boolean, Date, Float, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db import Base, UTCDateTime, utcnow


class Organization(Base):
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(primary_key=True)
    slug: Mapped[str] = mapped_column(String(40), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    industry: Mapped[str] = mapped_column(String(200))
    policy: Mapped[dict[str, Any]] = mapped_column(JSON)  # rings, maintenance windows, change freeze


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    email: Mapped[str] = mapped_column(String(200), unique=True)
    name: Mapped[str] = mapped_column(String(120))
    role: Mapped[str] = mapped_column(String(20))  # analyst | approver | auditor
    password_hash: Mapped[str] = mapped_column(String(100))

    org: Mapped[Organization] = relationship(lazy="joined")


class Endpoint(Base):
    __tablename__ = "endpoints"
    __table_args__ = (UniqueConstraint("org_id", "hostname"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    hostname: Mapped[str] = mapped_column(String(60))
    os: Mapped[str] = mapped_column(String(60))
    ring: Mapped[str] = mapped_column(String(20))
    criticality: Mapped[str] = mapped_column(String(20))
    internet_facing: Mapped[bool] = mapped_column(Boolean)
    online: Mapped[bool] = mapped_column(Boolean)
    owner_email: Mapped[str] = mapped_column(String(200))
    ip_address: Mapped[str] = mapped_column(String(45))
    notes: Mapped[str] = mapped_column(Text)
    software: Mapped[list[dict[str, str]]] = mapped_column(JSON)


class Advisory(Base):
    """The vulnerability feed is global (not per tenant), like a vendor feed."""

    __tablename__ = "advisories"

    id: Mapped[str] = mapped_column(String(20), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    published: Mapped[date] = mapped_column(Date)
    cvss: Mapped[float] = mapped_column(Float)
    epss: Mapped[float] = mapped_column(Float)
    kev: Mapped[bool] = mapped_column(Boolean)
    affected: Mapped[list[dict[str, str]]] = mapped_column(JSON)
    patch: Mapped[dict[str, Any]] = mapped_column(JSON)
    text: Mapped[str] = mapped_column(Text)


class Scenario(Base):
    """One day's feed for one organization, with the labelled answer from the eval dataset."""

    __tablename__ = "scenarios"

    id: Mapped[str] = mapped_column(String(60), primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    as_of: Mapped[date] = mapped_column(Date)
    feed: Mapped[list[str]] = mapped_column(JSON)
    labels: Mapped[dict[str, str]] = mapped_column(JSON)
    excluded_endpoints: Mapped[list[str]] = mapped_column(JSON)
    why: Mapped[dict[str, str]] = mapped_column(JSON)


class AgentRun(Base):
    __tablename__ = "agent_runs"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    scenario_id: Mapped[str] = mapped_column(ForeignKey("scenarios.id"))
    model_id: Mapped[str] = mapped_column(String(60))
    mode: Mapped[str] = mapped_column(String(20))  # replay | live | rules
    status: Mapped[str] = mapped_column(String(20))  # completed | failed
    created_by_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
    summary: Mapped[str] = mapped_column(Text, default="")
    messages: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list)  # what the model saw
    requests: Mapped[int] = mapped_column(Integer, default=0)
    input_tokens: Mapped[int] = mapped_column(Integer, default=0)
    output_tokens: Mapped[int] = mapped_column(Integer, default=0)
    model_ms: Mapped[int] = mapped_column(Integer, default=0)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    redactions: Mapped[int] = mapped_column(Integer, default=0)
    error: Mapped[str | None] = mapped_column(Text, default=None)
    trace_id: Mapped[str] = mapped_column(String(32), default="")

    created_by: Mapped[User] = relationship(lazy="joined")
    scenario: Mapped[Scenario] = relationship(lazy="joined")
    actions: Mapped[list["PlanAction"]] = relationship(
        back_populates="run", order_by="PlanAction.id", lazy="selectin", cascade="all, delete-orphan"
    )


class PlanAction(Base):
    """One decision of a plan. Deploy decisions wait here for a human approval."""

    __tablename__ = "plan_actions"

    id: Mapped[int] = mapped_column(primary_key=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    advisory_id: Mapped[str] = mapped_column(String(20))
    decision: Mapped[str] = mapped_column(String(30))
    targets: Mapped[list[str]] = mapped_column(JSON)
    rings: Mapped[list[str]] = mapped_column(JSON)
    reason: Mapped[str] = mapped_column(Text)
    compensating_control: Mapped[str | None] = mapped_column(Text, default=None)
    # pending_approval | approved | rejected | blocked (by the policy guard) | no_approval_needed
    status: Mapped[str] = mapped_column(String(30), index=True)
    guard_problems: Mapped[list[str]] = mapped_column(JSON, default=list)  # block the approval
    warnings: Mapped[list[str]] = mapped_column(JSON, default=list)  # shown to the approver
    decided_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), default=None)
    decided_at: Mapped[datetime | None] = mapped_column(UTCDateTime, default=None)
    decision_comment: Mapped[str] = mapped_column(Text, default="")
    deployment: Mapped[dict[str, Any] | None] = mapped_column(JSON, default=None)  # simulated rollout result

    run: Mapped[AgentRun] = relationship(back_populates="actions")
    decided_by: Mapped[User | None] = relationship(lazy="joined")


class ToolCall(Base):
    """Every tool call: the agent's read-only tools and the gated deploy_patch tool."""

    __tablename__ = "tool_calls"

    id: Mapped[int] = mapped_column(primary_key=True)
    org_id: Mapped[int] = mapped_column(ForeignKey("organizations.id"), index=True)
    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    seq: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(String(40), index=True)
    actor: Mapped[str] = mapped_column(String(200))  # "agent" or the approver's email
    args: Mapped[dict[str, Any]] = mapped_column(JSON)
    result: Mapped[Any] = mapped_column(JSON)  # redacted
    status: Mapped[str] = mapped_column(String(20))  # ok | error
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)
    redactions: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(UTCDateTime, default=utcnow)
