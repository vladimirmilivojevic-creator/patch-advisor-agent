from datetime import date, datetime

import pytest

from app import demo_data
from app.domain import (
    PatchPlan,
    PlanAction,
    baseline_decision,
    baseline_plan,
    guard_problems,
    next_window,
    plan_problems,
    rollout_rings,
    rollout_schedule,
    version_key,
)


def snap(case_id: str):
    return demo_data.snapshot_for_case(demo_data.case(case_id))


def test_version_key_compares_numbers_not_text():
    assert version_key("9.0.98") < version_key("9.0.112")
    assert version_key("9.6p1-3ubuntu13.11") < version_key("9.6p1-3ubuntu13.15")
    assert version_key("8u471") < version_key("8u481")
    assert version_key("158.0.1") < version_key("159.0")


def test_findings_only_include_advisories_that_affect_an_endpoint():
    snapshot = snap("hv-patch-tuesday")  # feed also has a macOS advisory the Mac already has
    assert [f.advisory.id for f in snapshot.findings()] == ["SIM-2026-1012", "SIM-2026-1011", "SIM-2026-1004"]
    chrome = snap("hv-chrome-kev").findings()[0]
    assert "HV-OLD-WS09" in chrome.hostnames and "HV-IMG-WS01" not in chrome.hostnames


def action(advisory_id, decision, targets=(), control=None):
    return PlanAction(
        advisory_id=advisory_id,
        decision=decision,
        target_endpoints=list(targets),
        reason="r",
        compensating_control=control,
    )


@pytest.mark.ac("AC-4.2")
def test_plan_problems_catch_structural_mistakes():
    snapshot = snap("hv-weekly-mixed")
    plan = PatchPlan(
        summary="s",
        actions=[
            action("SIM-2026-1001", "deploy_now", ["HV-IT-LT01", "HV-SRV-DC01"]),  # DC01 has no Chrome
            action("SIM-2026-1001", "deploy_now", ["HV-IT-LT01"]),  # duplicate
            action("SIM-2026-1002", "deploy_next_window"),  # no targets
            action("SIM-2026-1011", "hold"),  # no compensating control
            action("SIM-2026-1050", "no_action", ["HV-OLD-WS09"]),  # no_action with targets
            action("SIM-2026-9999", "hold", control="x"),  # not in the feed
        ],
    )
    problems = " ".join(plan_problems(plan, snapshot))
    assert "HV-SRV-DC01 are not affected" in problems
    assert "SIM-2026-1001 appears more than once" in problems
    assert "SIM-2026-1002: a deploy decision needs at least one target" in problems
    assert "SIM-2026-1011: hold needs a compensating control" in problems
    assert "SIM-2026-1050: no_action must not list target endpoints" in problems
    assert "SIM-2026-9999 is not an open advisory" in problems
    assert "no action for SIM-2026-1005, SIM-2026-1021" in problems


@pytest.mark.ac("AC-2.5")
def test_guard_blocks_a_pulled_patch():
    snapshot = snap("kf-tomcat-during-freeze")
    assert guard_problems(action("SIM-2026-1025", "deploy_next_window", ["KF-SRV-WMS01"]), snapshot) == [
        "The vendor pulled temurin-17.0.18; it cannot be deployed."
    ]
    assert guard_problems(action("SIM-2026-1025", "hold", control="x"), snapshot) == []
    assert guard_problems(action("SIM-2026-1023", "deploy_now", ["KF-SRV-SQL01"]), snapshot) == [
        "Some targets are not affected by this advisory."
    ]
    assert guard_problems(action("SIM-2026-0000", "hold"), snapshot) == ["SIM-2026-0000 is not in this feed."]


@pytest.mark.ac("AC-4.3")
def test_rollout_rings_follow_the_fixed_order():
    snapshot = snap("hv-weekly-mixed")
    assert rollout_rings(["HV-SRV-WEB01", "HV-FD-WS01", "HV-IT-LT01"], snapshot) == ["pilot", "broad", "servers"]
    assert rollout_rings(["HV-SRV-WEB01"], snapshot) == ["servers"]


def test_next_window_uses_the_ring_days():
    policy = snap("hv-weekly-mixed").policy
    # 2026-12-02 is a Wednesday; servers patch on Sunday 01:00, broad on Tue/Thu 19:00
    assert next_window(policy, "servers", datetime(2026, 12, 2, 9)) == datetime(2026, 12, 6, 1)
    assert next_window(policy, "broad", datetime(2026, 12, 2, 9)) == datetime(2026, 12, 3, 19)


@pytest.mark.ac("AC-2.7")
def test_emergency_starts_now_and_rings_follow_one_day_apart():
    policy = snap("hv-weekly-mixed").policy
    now = datetime(2026, 12, 2, 9)
    assert rollout_schedule("deploy_now", ["pilot", "broad", "servers"], policy, now) == [
        ("pilot", datetime(2026, 12, 2, 9)),
        ("broad", datetime(2026, 12, 3, 9)),
        ("servers", datetime(2026, 12, 4, 9)),
    ]


@pytest.mark.ac("AC-2.7")
def test_standard_change_waits_for_the_end_of_the_freeze():
    policy = snap("kf-routine-during-freeze").policy  # freeze until 2027-01-04
    assert policy.in_freeze(date(2026, 12, 1))
    schedule = rollout_schedule("deploy_next_window", ["pilot", "broad", "servers"], policy, datetime(2026, 12, 1, 9))
    starts = [start for _, start in schedule]
    assert starts[0] == datetime(2027, 1, 5, 7)  # first pilot window after the freeze (Tue 07:00)
    assert starts == sorted(starts) and all(s.date() > date(2027, 1, 4) for s in starts)


@pytest.mark.ac("AC-5.2")
def test_baseline_reads_only_structured_fields():
    snapshot = snap("hv-7zip-exploited")
    seven_zip = snapshot.advisory("SIM-2026-1003")
    assert seven_zip is not None
    quiet = seven_zip.model_copy(update={"text": "Nothing to see here."})
    assert baseline_decision(seven_zip) == baseline_decision(quiet) == "deploy_next_window"
    pulled = seven_zip.model_copy(update={"patch": seven_zip.patch.model_copy(update={"status": "pulled"})})
    assert baseline_decision(pulled) == "hold"
    kev = seven_zip.model_copy(update={"kev": True})
    assert baseline_decision(kev) == "deploy_now"


def test_baseline_plan_is_structurally_valid_for_every_scenario():
    for case in demo_data.cases():
        snapshot = demo_data.snapshot_for_case(case)
        assert plan_problems(baseline_plan(snapshot), snapshot) == []
