"""A scripted model that plays the agent's part: it calls the tools like a real model would and
submits the labelled answer. Tests record it into cassettes, so the API and the eval runner go
through the same replay path as with real recordings."""

from pydantic_ai.messages import ModelMessage, ModelResponse, ToolCallPart
from pydantic_ai.models.function import AgentInfo, FunctionModel

from app import demo_data
from app.domain import DEPLOY_DECISIONS


def labelled_actions(case: demo_data.Case) -> list[dict]:
    findings = {f.advisory.id: f.hostnames for f in demo_data.snapshot_for_case(case).findings()}
    actions = []
    for advisory_id, decision in case.labels.items():
        deploy = decision in DEPLOY_DECISIONS
        actions.append(
            {
                "advisory_id": advisory_id,
                "decision": decision,
                "target_endpoints": [h for h in findings[advisory_id] if h not in case.excluded_endpoints]
                if deploy
                else [],
                "reason": case.why[advisory_id],
                "compensating_control": "Keep the Print Spooler off and isolate the host."
                if decision == "hold"
                else None,
            }
        )
    return actions


def oracle_model(case: demo_data.Case, *, actions: list[dict] | None = None, first_plan: list[dict] | None = None):
    """Step 1: list advisories. Step 2: read every advisory and the affected endpoints. Step 3: submit.
    first_plan: submit this (wrong) plan first, then the right one after the retry."""
    findings = {f.advisory.id: f.hostnames for f in demo_data.snapshot_for_case(case).findings()}
    final = actions if actions is not None else labelled_actions(case)

    def respond(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        step = sum(1 for m in messages if isinstance(m, ModelResponse))
        if step == 0:
            return ModelResponse(parts=[ToolCallPart("list_open_advisories", {}, tool_call_id="c0")])
        if step == 1:
            parts = [
                ToolCallPart("get_advisory", {"advisory_id": a}, tool_call_id=f"a{i}") for i, a in enumerate(findings)
            ]
            hostnames = list(dict.fromkeys(h for hs in findings.values() for h in hs))
            parts.append(ToolCallPart("get_endpoints", {"hostnames": hostnames}, tool_call_id="e0"))
            return ModelResponse(parts=parts)
        plan = first_plan if (first_plan is not None and step == 2) else final
        return ModelResponse(
            parts=[
                ToolCallPart(
                    "submit_plan", {"summary": "Plan from the labels.", "actions": plan}, tool_call_id=f"p{step}"
                )
            ]
        )

    return FunctionModel(respond, model_name="oracle")
