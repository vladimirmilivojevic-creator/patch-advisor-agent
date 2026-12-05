import pytest

from app import demo_data
from tests.conftest import TEST_MODEL, login, start_run


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


def test_login_and_me(client, analyst):
    me = client.get("/api/auth/me", headers=analyst).json()
    assert me["role"] == "analyst" and me["org_name"] == "Harborview Dental Group"
    assert (
        client.post("/api/auth/login", data={"username": "analyst@harborview.example", "password": "x"}).status_code
        == 401
    )
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer nope"}).status_code == 401


def test_demo_users_cover_both_organizations_and_all_roles(client):
    users = client.get("/api/auth/demo-users").json()
    assert {(u["org_slug"], u["role"]) for u in users} == {
        (org, role) for org in ("harborview", "kestrel") for role in ("analyst", "approver", "auditor")
    }


@pytest.mark.ac("AC-1.3")
def test_fleet_shows_what_the_model_sees(client, auditor):
    endpoints = client.get("/api/endpoints", headers=auditor).json()
    assert len(endpoints) == 14
    rdg = next(e for e in endpoints if e["hostname"] == "HV-SRV-RDG01")
    assert "Tide!Pool-2291" in rdg["notes"]  # people with access see the raw note
    assert "Tide!Pool-2291" not in rdg["model_view"]["notes"]
    assert "ip_address" not in rdg["model_view"] and "owner_email" not in rdg["model_view"]


def test_policy_shows_rings_and_freeze(client, kestrel_analyst):
    policy = client.get("/api/policy", headers=kestrel_analyst).json()
    assert policy["org_name"] == "Kestrel Freight"
    assert set(policy["policy"]["rings"]) == {"pilot", "broad", "servers"}
    assert policy["policy"]["change_freeze"]["reason"] == "Peak shipping season"


def test_scenarios_list_the_feed_and_the_freeze(client, kestrel_analyst):
    scenarios = {s["id"]: s for s in client.get("/api/scenarios", headers=kestrel_analyst).json()}
    assert set(scenarios) == {c.id for c in demo_data.cases() if c.org == "kestrel"}
    assert scenarios["kf-weekly-freeze"]["in_freeze"] and not scenarios["kf-before-freeze"]["in_freeze"]
    assert scenarios["kf-weekly-freeze"]["open_findings"] == 4  # the Exchange advisory does not apply


@pytest.mark.ac("AC-6.3")
def test_a_run_stores_conversation_usage_mode_and_trace(client, analyst):
    run = start_run(client, analyst, "hv-weekly-mixed")
    assert run["status"] == "completed" and run["mode"] == "replay"
    assert run["correct"] == run["actions"] == 6
    assert run["requests"] == 3 and len(run["messages"]) == 7
    assert len(run["trace_id"]) == 32
    assert run["redactions"] > 0
    again = client.get(f"/api/runs/{run['id']}", headers=analyst).json()
    assert again["messages"] == run["messages"]
    assert client.get("/api/runs", headers=analyst).json()[0]["id"] == run["id"]


@pytest.mark.ac("AC-6.1")
def test_every_agent_tool_call_is_logged(client, analyst, auditor):
    run = start_run(client, analyst, "hv-patch-tuesday")
    calls = client.get(f"/api/audit/tool-calls?run_id={run['id']}", headers=auditor).json()
    assert [c["tool"] for c in reversed(calls)] == ["list_open_advisories"] + ["get_advisory"] * 3 + ["get_endpoints"]
    endpoints = next(c for c in calls if c["tool"] == "get_endpoints")
    assert endpoints["actor"] == "agent" and endpoints["status"] == "ok"
    assert endpoints["args"]["hostnames"] and endpoints["redactions"] >= 1
    assert "duration_ms" in endpoints
    assert client.get("/api/audit/tool-calls?tool=get_advisory", headers=auditor).json()[0]["tool"] == "get_advisory"


def test_the_rules_baseline_runs_without_a_model(client, analyst):
    run = start_run(client, analyst, "hv-weekly-mixed", "rules-baseline")
    assert run["mode"] == "rules" and run["requests"] == 0 and run["tool_calls"] == []
    assert run["correct"] == 3
    hold = next(a for a in run["plan"] if a["advisory_id"] == "SIM-2026-1011")
    assert hold["decision"] == "deploy_next_window" and hold["label"] == "hold"


def test_a_run_without_a_recording_fails_cleanly(client, analyst):
    run = start_run(client, analyst, "hv-chrome-kev", "gemini-3.8-flash")  # no cassette in tests
    assert run["status"] == "failed" and "No recorded gemini-3.8-flash response" in run["error"]
    assert run["plan"] == []
    assert (
        client.post("/api/runs", json={"scenario_id": "hv-chrome-kev", "model_id": "nope"}, headers=analyst).status_code
        == 422
    )


@pytest.mark.ac("AC-2.2")
def test_only_analysts_start_runs(client, approver, auditor):
    for headers in (approver, auditor):
        response = client.post(
            "/api/runs", json={"scenario_id": "hv-chrome-kev", "model_id": TEST_MODEL}, headers=headers
        )
        assert response.status_code == 403


@pytest.mark.ac("AC-1.2")
def test_tenants_cannot_see_each_other(client, analyst, kestrel_analyst):
    run = start_run(client, analyst, "hv-chrome-kev")
    assert client.get(f"/api/runs/{run['id']}", headers=kestrel_analyst).status_code == 404
    assert (
        client.post(
            "/api/runs", json={"scenario_id": "hv-chrome-kev", "model_id": TEST_MODEL}, headers=kestrel_analyst
        ).status_code
        == 404
    )
    assert client.get("/api/runs", headers=kestrel_analyst).json() == []
    action_id = run["plan"][0]["id"]
    kestrel_approver = login(client, "approver@kestrel.example")
    assert client.post(f"/api/actions/{action_id}/approve", json={}, headers=kestrel_approver).status_code == 404
    assert client.get(f"/api/audit/tool-calls?run_id={run['id']}", headers=kestrel_analyst).json() == []


def test_models_and_eval_report_endpoints(client, analyst):
    models = {m["id"]: m for m in client.get("/api/models").json()}
    assert models["rules-baseline"]["recorded"] and models[TEST_MODEL]["recorded"]
    report = client.get("/api/evals/report")
    assert report.status_code in (200, 404)


def test_advisory_detail(client, analyst):
    assert client.get("/api/advisories/SIM-2026-1001", headers=analyst).json()["kev"] is True
    assert client.get("/api/advisories/NOPE", headers=analyst).status_code == 404
