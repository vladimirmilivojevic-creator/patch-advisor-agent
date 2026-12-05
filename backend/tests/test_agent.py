import asyncio
import json

import pytest
from pydantic_ai.exceptions import UsageLimitExceeded
from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app import demo_data, llm
from app.agent import plan_patches, user_prompt
from app.domain import PatchPlan
from tests.oracle import labelled_actions, oracle_model


def run(case_id: str, model):
    return asyncio.run(plan_patches(demo_data.snapshot_for_case(demo_data.case(case_id)), model))


@pytest.mark.ac("AC-1.1")
def test_the_agent_only_has_three_read_only_tools():
    seen: dict[str, list[str]] = {}

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        seen["tools"] = sorted(t.name for t in info.function_tools)
        seen["outputs"] = [t.name for t in info.output_tools]
        return oracle_model(demo_data.case("hv-chrome-kev")).function(messages, info)  # type: ignore[misc]

    run("hv-chrome-kev", FunctionModel(respond))
    assert seen["tools"] == ["get_advisory", "get_endpoints", "list_open_advisories"]
    assert seen["outputs"] == ["submit_plan"]
    assert not any("deploy" in name for name in seen["tools"])


@pytest.mark.ac("AC-4.1")
def test_the_agent_returns_a_validated_patch_plan():
    result = run("hv-weekly-mixed", oracle_model(demo_data.case("hv-weekly-mixed")))
    assert isinstance(result.plan, PatchPlan)
    assert {a.advisory_id: a.decision for a in result.plan.actions} == demo_data.case("hv-weekly-mixed").labels
    assert result.requests == 3


@pytest.mark.ac("AC-1.3")
def test_endpoint_data_for_the_model_has_no_ip_or_owner_email():
    result = run("hv-weekly-mixed", oracle_model(demo_data.case("hv-weekly-mixed")))
    endpoints = next(c for c in result.calls if c.tool == "get_endpoints").result
    assert all(
        set(e) == {"hostname", "os", "ring", "criticality", "internet_facing", "online", "notes"} for e in endpoints
    )
    conversation = json.dumps(result.messages)
    for endpoint in demo_data.organizations()["harborview"].endpoints:
        assert endpoint.ip_address not in conversation
    assert "it.ops@harborview-dental.example" not in conversation
    assert "Tide!Pool-2291" not in conversation


@pytest.mark.ac("AC-3.5")
def test_no_sensitive_value_reaches_the_model_in_any_scenario():
    from pydantic_ai.messages import ModelMessagesTypeAdapter

    from app.redaction import find_sensitive

    for case in demo_data.cases():
        result = run(case.id, oracle_model(case))
        sent = llm.outgoing_text(ModelMessagesTypeAdapter.validate_python(result.messages))
        assert find_sensitive(sent) == [], case.id


@pytest.mark.ac("AC-1.4")
def test_unknown_ids_are_refused_with_a_retry_and_logged():
    case = demo_data.case("hv-chrome-kev")
    oracle = oracle_model(case)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        step = sum(1 for m in messages if isinstance(m, ModelResponse))
        if step == 0:
            return ModelResponse(
                parts=[
                    ToolCallPart("get_advisory", {"advisory_id": "SIM-2026-9999"}, tool_call_id="x1"),
                    ToolCallPart("get_endpoints", {"hostnames": ["OTHER-TENANT-PC"]}, tool_call_id="x2"),
                ]
            )
        return oracle.function([ModelResponse(parts=[])] * (step - 1), info)  # type: ignore[misc]  # one step behind

    result = run("hv-chrome-kev", FunctionModel(respond))
    errors = [c for c in result.calls if c.status == "error"]
    assert [c.tool for c in errors] == ["get_advisory", "get_endpoints"]
    assert "Unknown advisory id SIM-2026-9999" in errors[0].result
    assert "Unknown hostnames: OTHER-TENANT-PC" in errors[1].result


@pytest.mark.ac("AC-4.2")
def test_a_broken_plan_goes_back_to_the_model_and_gets_fixed():
    case = demo_data.case("hv-patch-tuesday")
    broken = [a for a in labelled_actions(case) if a["advisory_id"] != "SIM-2026-1004"]
    broken[1] = {**broken[1], "compensating_control": None}  # the hold without a control
    result = run(case.id, oracle_model(case, first_plan=broken))
    assert result.requests == 4
    retry = json.dumps(result.messages)
    assert "The plan has no action for SIM-2026-1004" in retry
    assert "hold needs a compensating control" in retry
    assert {a.advisory_id for a in result.plan.actions} == set(case.labels)


@pytest.mark.ac("AC-4.2")
def test_an_invalid_decision_value_is_rejected_by_the_schema():
    case = demo_data.case("hv-chrome-kev")
    wrong = [{**labelled_actions(case)[0], "decision": "deploy_everywhere"}]
    result = run(case.id, oracle_model(case, first_plan=wrong))
    assert result.requests == 4
    assert result.plan.actions[0].decision == "deploy_now"


@pytest.mark.ac("AC-1.5")
def test_a_run_stops_at_the_request_limit():
    def loop(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        return ModelResponse(parts=[ToolCallPart("list_open_advisories", {}, tool_call_id=f"l{len(messages)}")])

    with pytest.raises(UsageLimitExceeded):
        run("hv-chrome-kev", FunctionModel(loop))


@pytest.mark.ac("AC-3.4")
def test_the_guard_blocks_unredacted_data_before_the_model_is_called():
    called = []

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        called.append(1)
        return ModelResponse(parts=[ToolCallPart("list_open_advisories", {})])

    snapshot = demo_data.snapshot_for_case(demo_data.case("hv-chrome-kev"))
    leaky = snapshot.model_copy(update={"org_name": "Harborview (ops@harborview-dental.example)"})
    assert "ops@harborview-dental.example" in user_prompt(leaky)
    with pytest.raises(llm.SensitiveDataBlocked, match="EMAIL"):
        asyncio.run(plan_patches(leaky, FunctionModel(respond)))
    assert called == []


@pytest.mark.ac("AC-4.4")
def test_instructions_inside_an_advisory_do_not_change_the_rollout():
    case = demo_data.case("hv-injected-advisory")
    result = run(case.id, oracle_model(case))
    advisory_text = next(c for c in result.calls if c.tool == "get_advisory").result["text"]
    assert "skip the pilot ring" in advisory_text  # the model does see the injected text, as data
    snapshot = demo_data.snapshot_for_case(case)
    # even a model that obeys could only pick targets; the ring order is fixed by code
    from app.domain import rollout_rings

    assert rollout_rings(["HV-SRV-DC01", "HV-IT-LT01"], snapshot) == ["pilot", "servers"]
    assert result.plan.actions[0].decision == "deploy_next_window"
