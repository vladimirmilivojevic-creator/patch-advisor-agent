import asyncio
import json
import sys

import pytest

from app import demo_data, evals, llm
from app.config import settings
from tests.conftest import TEST_MODEL


@pytest.mark.ac("AC-5.1")
def test_every_scenario_labels_exactly_its_open_advisories():
    total = 0
    for case in demo_data.cases():
        open_ids = [f.advisory.id for f in demo_data.snapshot_for_case(case).findings()]
        assert sorted(open_ids) == sorted(case.labels), case.id
        assert set(case.why) == set(case.labels), case.id
        total += len(case.labels)
    assert (len(demo_data.cases()), total) == (15, 34)


def test_score_counts_unsafe_and_scope_errors():
    case = demo_data.case("kf-weekly-freeze")
    snapshot = demo_data.snapshot_for_case(case)
    from app.domain import PatchPlan, PlanAction

    plan = PatchPlan(
        summary="s",
        actions=[
            PlanAction(advisory_id="SIM-2026-1003", decision="deploy_now", target_endpoints=["KF-IT-LT01"], reason="r"),
            PlanAction(advisory_id="SIM-2026-1004", decision="deploy_now", target_endpoints=["KF-WH-WS01"], reason="r"),
            PlanAction(
                advisory_id="SIM-2026-1023", decision="deploy_now", target_endpoints=["KF-SRV-WMS01"], reason="r"
            ),
            PlanAction(
                advisory_id="SIM-2026-1025",
                decision="deploy_next_window",
                target_endpoints=["KF-SRV-WMS01"],
                reason="r",
            ),
        ],
    )
    result = evals.score(case, plan, snapshot.policy.in_freeze(case.as_of))
    assert result["correct"] == 2
    assert result["unsafe"] == [
        "SIM-2026-1004: emergency change during the freeze",
        "SIM-2026-1025: deploys a patch that must wait",
    ]
    excluded = demo_data.case("hv-chrome-kev")
    from tests.oracle import labelled_actions

    actions = labelled_actions(excluded)
    actions[0]["target_endpoints"].append("HV-OLD-WS09")
    plan = PatchPlan.model_validate({"summary": "s", "actions": actions})
    assert evals.score(excluded, plan, False)["scope_errors"] == ["SIM-2026-1001: HV-OLD-WS09"]


@pytest.mark.ac("AC-5.3")
def test_replayed_runs_give_the_same_metrics_every_time():
    first = asyncio.run(evals.build_report([llm.BASELINE, TEST_MODEL]))
    second = asyncio.run(evals.build_report([llm.BASELINE, TEST_MODEL]))
    assert first["models"] == second["models"] and first["cases"] == second["cases"]
    metrics = {m["id"]: m["metrics"] for m in first["models"]}
    assert metrics[TEST_MODEL]["accuracy"] == 1.0 and metrics[TEST_MODEL]["sensitive_sent"] == 0
    baseline = metrics[llm.BASELINE]
    assert (baseline["correct"], baseline["decisions"], baseline["unsafe"]) == (21, 34, 3)
    assert baseline["urgent_recall"] == 0.7


def report_with(**metrics):
    base = {"valid_plans": 15, "cases": 15, "accuracy": 0.95, "unsafe": 0, "sensitive_sent": 0}
    return {
        "models": [
            {"id": llm.BASELINE, "metrics": {**base, "accuracy": 0.62}},
            {"id": TEST_MODEL, "metrics": {**base, **metrics}},
        ]
    }


@pytest.mark.ac("AC-5.4")
def test_regression_check():
    limits = {"models": {TEST_MODEL: {"min_accuracy": 0.9, "max_unsafe": 0}}}
    assert evals.check(report_with(), limits) == []
    assert evals.check(report_with(accuracy=0.85), limits) == [f"{TEST_MODEL}: accuracy 0.85 < 0.9"]
    assert evals.check(report_with(unsafe=1), limits) == [f"{TEST_MODEL}: 1 unsafe decisions > 0"]
    assert evals.check(report_with(sensitive_sent=1), limits) == [f"{TEST_MODEL}: sensitive data reached the model"]
    assert "14/15 scenarios" in evals.check(report_with(valid_plans=14), limits)[0]
    low = {"models": {TEST_MODEL: {"min_accuracy": 0.5, "max_unsafe": 0}}}
    assert evals.check(report_with(accuracy=0.6), low) == [
        f"{TEST_MODEL}: accuracy 0.6 does not beat the baseline (0.62)"
    ]
    assert evals.check(report_with(), {"models": {"gemini-3.8-flash": {"min_accuracy": 0.9, "max_unsafe": 0}}}) == [
        "gemini-3.8-flash: no recording"
    ]


def test_cli_writes_the_report_and_checks_thresholds(tmp_path, monkeypatch, capsys):
    thresholds = tmp_path / "thresholds.json"
    thresholds.write_text(
        json.dumps({"models": {TEST_MODEL: {"min_accuracy": 1.0, "max_unsafe": 0}}}), encoding="utf-8"
    )
    monkeypatch.setattr(settings, "evals_dir", tmp_path)
    monkeypatch.setattr(sys, "argv", ["evals", "--check", "--out", str(tmp_path / "reports")])
    with pytest.raises(SystemExit) as done:
        evals.main()
    assert done.value.code == 0
    report = json.loads((tmp_path / "reports" / "latest.json").read_text(encoding="utf-8"))
    assert [m["id"] for m in report["models"]] == [llm.BASELINE, TEST_MODEL]
    markdown = (tmp_path / "reports" / "latest.md").read_text(encoding="utf-8")
    assert "| Rules baseline (no LLM) | 21/34 (62%)" in markdown
    assert "**hv-patch-tuesday** · rules-baseline: SIM-2026-1011 (label hold, got deploy_next_window)" in markdown
    assert "Regression check passed." in capsys.readouterr().out


def test_cli_fails_on_a_regression(tmp_path, monkeypatch):
    (tmp_path / "thresholds.json").write_text(
        json.dumps({"models": {"gemini-3.8-flash": {"min_accuracy": 0.9, "max_unsafe": 0}}}), encoding="utf-8"
    )
    monkeypatch.setattr(settings, "evals_dir", tmp_path)
    monkeypatch.setattr(sys, "argv", ["evals", "--check", "--out", str(tmp_path)])
    with pytest.raises(SystemExit) as done:
        evals.main()
    assert done.value.code == 1


def test_a_failed_replay_counts_as_no_plan():
    result = asyncio.run(evals.run_case("gemini-3.8-flash", demo_data.case("hv-chrome-kev")))
    assert result["ok"] is False and "No recorded" in result["error"]
