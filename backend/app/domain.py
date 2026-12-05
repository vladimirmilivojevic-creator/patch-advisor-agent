"""Domain model and pure rules: inventory matching, the plan schema, plan checks, rollout
scheduling and the rule-based baseline. No I/O here, so every rule is a plain function to test."""

import re
from datetime import date, datetime, time, timedelta
from typing import Literal

from pydantic import BaseModel, Field

Ring = Literal["pilot", "broad", "servers"]
RING_ORDER: tuple[Ring, ...] = ("pilot", "broad", "servers")
Decision = Literal["deploy_now", "deploy_next_window", "hold", "no_action"]
DEPLOY_DECISIONS = ("deploy_now", "deploy_next_window")
WEEKDAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun")
SOAK_HOURS = 24  # how long a ring runs before the next ring starts


# ------------------------------------------------------------------ inventory and feed


class Software(BaseModel):
    name: str
    version: str


class Endpoint(BaseModel):
    hostname: str
    os: str
    ring: Ring
    criticality: Literal["low", "medium", "high", "critical"]
    internet_facing: bool
    online: bool
    owner_email: str
    ip_address: str
    notes: str
    software: list[Software]


class AffectedProduct(BaseModel):
    product: str
    fixed: str


class PatchInfo(BaseModel):
    id: str
    status: Literal["available", "pulled"]
    reboot: bool


class Advisory(BaseModel):
    id: str
    title: str
    published: date
    cvss: float
    epss: float
    kev: bool
    affected: list[AffectedProduct]
    patch: PatchInfo
    text: str


class RingWindow(BaseModel):
    description: str
    days: list[str]
    start: time
    hours: int


class ChangeFreeze(BaseModel):
    start: date
    end: date
    reason: str


class Policy(BaseModel):
    rings: dict[Ring, RingWindow]
    change_freeze: ChangeFreeze | None = None

    def in_freeze(self, day: date) -> bool:
        freeze = self.change_freeze
        return freeze is not None and freeze.start <= day <= freeze.end


def version_key(version: str) -> tuple[int, ...]:
    """'9.6p1-3ubuntu13.11' -> (9, 6, 1, 3, 13, 11). Good enough for the simulated feed."""
    return tuple(int(part) for part in re.findall(r"\d+", version))


class Finding(BaseModel):
    """An advisory from today's feed and the endpoints it affects."""

    advisory: Advisory
    hostnames: list[str]


class Snapshot(BaseModel):
    """Everything one agent run may see: one organization's endpoints and one day's feed."""

    org_name: str
    as_of: date
    policy: Policy
    endpoints: list[Endpoint]
    advisories: list[Advisory]

    def endpoint(self, hostname: str) -> Endpoint | None:
        return next((e for e in self.endpoints if e.hostname == hostname), None)

    def advisory(self, advisory_id: str) -> Advisory | None:
        return next((a for a in self.advisories if a.id == advisory_id), None)

    def affected_hostnames(self, advisory: Advisory) -> list[str]:
        """Endpoints that run an affected product below the fixed version (inventory order)."""
        hits = []
        for endpoint in self.endpoints:
            for installed in endpoint.software:
                for product in advisory.affected:
                    if installed.name == product.product and version_key(installed.version) < version_key(
                        product.fixed
                    ):
                        hits.append(endpoint.hostname)
        return list(dict.fromkeys(hits))

    def findings(self) -> list[Finding]:
        """Advisories that affect at least one endpoint. The rest of the feed does not apply."""
        result = []
        for advisory in self.advisories:
            if hostnames := self.affected_hostnames(advisory):
                result.append(Finding(advisory=advisory, hostnames=hostnames))
        return result


# ------------------------------------------------------------------ the plan (structured output)


class PlanAction(BaseModel):
    advisory_id: str
    decision: Decision
    target_endpoints: list[str] = Field(
        default_factory=list,
        description="Hostnames to patch. Every affected endpoint except decommissioned ones. "
        "Empty for hold and no_action.",
    )
    reason: str = Field(description="One or two sentences that cite the evidence.")
    compensating_control: str | None = Field(
        default=None, description="Required for hold: what protects the endpoints until the patch can be installed."
    )


class PatchPlan(BaseModel):
    summary: str = Field(description="Two or three sentences for the approver.")
    actions: list[PlanAction] = Field(description="Exactly one action for every open advisory.")


def plan_problems(plan: PatchPlan, snapshot: Snapshot) -> list[str]:
    """Structural problems the model must fix before the plan is accepted (no judgement calls here)."""
    open_findings = {f.advisory.id: f for f in snapshot.findings()}
    problems: list[str] = []
    seen: set[str] = set()
    for action in plan.actions:
        finding = open_findings.get(action.advisory_id)
        if finding is None:
            problems.append(f"{action.advisory_id} is not an open advisory for this organization.")
            continue
        if action.advisory_id in seen:
            problems.append(f"{action.advisory_id} appears more than once.")
        seen.add(action.advisory_id)
        unknown = [h for h in action.target_endpoints if h not in finding.hostnames]
        if unknown:
            problems.append(f"{action.advisory_id}: {', '.join(unknown)} are not affected by this advisory.")
        if action.decision in DEPLOY_DECISIONS and not action.target_endpoints:
            problems.append(f"{action.advisory_id}: a deploy decision needs at least one target endpoint.")
        if action.decision not in DEPLOY_DECISIONS and action.target_endpoints:
            problems.append(f"{action.advisory_id}: {action.decision} must not list target endpoints.")
        if action.decision == "hold" and not action.compensating_control:
            problems.append(f"{action.advisory_id}: hold needs a compensating control.")
    missing = [advisory_id for advisory_id in open_findings if advisory_id not in seen]
    if missing:
        problems.append(f"The plan has no action for {', '.join(missing)}.")
    return problems


def guard_problems(action: PlanAction, snapshot: Snapshot) -> list[str]:
    """Deterministic policy guard, checked again right before an approval can run a deployment."""
    advisory = snapshot.advisory(action.advisory_id)
    if advisory is None:
        return [f"{action.advisory_id} is not in this feed."]
    problems = []
    if action.decision in DEPLOY_DECISIONS and advisory.patch.status == "pulled":
        problems.append(f"The vendor pulled {advisory.patch.id}; it cannot be deployed.")
    affected = snapshot.affected_hostnames(advisory)
    if any(h not in affected for h in action.target_endpoints):
        problems.append("Some targets are not affected by this advisory.")
    return problems


# ------------------------------------------------------------------ rollout


def rollout_rings(targets: list[str], snapshot: Snapshot) -> list[Ring]:
    """Rings always run in a fixed order: pilot, broad, servers. The model never picks the order."""
    used = {e.ring for h in targets if (e := snapshot.endpoint(h))}
    return [ring for ring in RING_ORDER if ring in used]


def next_window(policy: Policy, ring: Ring, after: datetime) -> datetime:
    window = policy.rings[ring]
    for offset in range(15):
        day = after.date() + timedelta(days=offset)
        start = datetime.combine(day, window.start)
        if WEEKDAYS[day.weekday()] in window.days and start >= after:
            return start
    raise ValueError(f"Ring {ring} has no maintenance window")


def rollout_schedule(
    decision: Decision, rings: list[Ring], policy: Policy, now: datetime
) -> list[tuple[Ring, datetime]]:
    """When each ring starts.

    Emergency (deploy_now): pilot now, every next ring one soak period later, outside the normal windows.
    Standard (deploy_next_window): each ring's next maintenance window, one soak period after the
    previous ring, and never inside a change freeze.
    """
    schedule: list[tuple[Ring, datetime]] = []
    earliest = now
    if decision == "deploy_next_window" and policy.in_freeze(now.date()):
        assert policy.change_freeze is not None
        earliest = datetime.combine(policy.change_freeze.end + timedelta(days=1), time(0))
    for ring in rings:
        start = earliest if decision == "deploy_now" else next_window(policy, ring, earliest)
        schedule.append((ring, start))
        earliest = start + timedelta(hours=SOAK_HOURS)
    return schedule


# ------------------------------------------------------------------ rule-based baseline


def baseline_decision(advisory: Advisory) -> Decision:
    """What a typical CVSS + KEV rule does. It reads only structured fields, never the advisory text."""
    if advisory.patch.status == "pulled":
        return "hold"
    if advisory.kev or advisory.cvss >= 9.0:
        return "deploy_now"
    return "deploy_next_window"


def baseline_plan(snapshot: Snapshot) -> PatchPlan:
    actions = []
    for finding in snapshot.findings():
        advisory = finding.advisory
        decision = baseline_decision(advisory)
        deploy = decision in DEPLOY_DECISIONS
        actions.append(
            PlanAction(
                advisory_id=advisory.id,
                decision=decision,
                target_endpoints=finding.hostnames if deploy else [],
                reason=f"Rule: KEV={advisory.kev}, CVSS={advisory.cvss}, patch {advisory.patch.status}.",
                compensating_control=None if deploy else "Wait for the replacement patch.",
            )
        )
    return PatchPlan(summary="Rule-based plan from CVSS, the KEV flag and the patch status.", actions=actions)
