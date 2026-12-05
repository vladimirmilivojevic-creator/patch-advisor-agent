import asyncio

import pytest
from pydantic_ai.messages import ModelRequest, ModelResponse, ToolReturnPart, UserPromptPart
from pydantic_ai.models import ModelRequestParameters

from app import demo_data, llm
from app.agent import plan_patches
from app.config import settings
from tests.conftest import TEST_MODEL
from tests.oracle import oracle_model

PARAMS = ModelRequestParameters()


def request(content):
    return [ModelRequest(parts=[UserPromptPart("plan"), ToolReturnPart("get_advisory", content, tool_call_id="1")])]


def test_fingerprint_depends_on_content_not_on_ids_or_timestamps():
    assert llm.fingerprint(request({"a": 1}), PARAMS) == llm.fingerprint(request({"a": 1}), PARAMS)
    assert llm.fingerprint(request({"a": 1}), PARAMS) != llm.fingerprint(request({"a": 2}), PARAMS)


def test_validation_errors_lose_their_version_specific_urls():
    errors = [
        {"type": "missing", "loc": ["x"], "msg": "Field required", "url": "https://errors.pydantic.dev/2.14/v/missing"}
    ]
    assert llm._stable(errors) == [{"type": "missing", "loc": ["x"], "msg": "Field required"}]


@pytest.mark.ac("AC-5.3")
def test_record_then_replay_gives_the_same_plan(tmp_path, monkeypatch):
    monkeypatch.setattr(settings, "cassettes_dir", tmp_path)
    llm.load_cassette.cache_clear()
    case = demo_data.case("hv-booking-portal")
    snapshot = demo_data.snapshot_for_case(case)
    cassette = llm.load_cassette(TEST_MODEL)
    recorded = asyncio.run(plan_patches(snapshot, llm.RecordingModel(oracle_model(case), cassette)))
    assert len(cassette.interactions) == 3 and (tmp_path / f"{TEST_MODEL}.json").exists()

    llm.load_cassette.cache_clear()
    replay = llm.model_for_run(TEST_MODEL, allow_live=False)
    replayed = asyncio.run(plan_patches(snapshot, replay))
    assert replayed.plan == recorded.plan
    assert replay.live_calls == 0
    llm.load_cassette.cache_clear()


def test_a_miss_without_a_live_model_says_what_to_do():
    other = demo_data.snapshot_for_case(demo_data.case("hv-chrome-kev")).model_copy(update={"org_name": "Someone else"})
    with pytest.raises(llm.ModelUnavailable, match="No recorded"):
        asyncio.run(plan_patches(other, llm.model_for_run(TEST_MODEL, allow_live=False)))


def test_a_miss_goes_to_the_fallback_model_when_live_models_are_allowed():
    case = demo_data.case("hv-chrome-kev")
    snapshot = demo_data.snapshot_for_case(case).model_copy(update={"org_name": "Live Org"})
    model = llm.ReplayModel(llm.load_cassette(TEST_MODEL), fallback=oracle_model(case))
    result = asyncio.run(plan_patches(snapshot, model))
    assert model.live_calls == 3
    assert result.plan.actions[0].decision == "deploy_now"


def test_live_models_need_a_key(monkeypatch):
    with pytest.raises(llm.ModelUnavailable, match="GEMINI_API_KEY"):
        llm.live_model("gemini-3.8-flash")
    with pytest.raises(llm.ModelUnavailable, match="OPENAI_API_KEY"):
        llm.live_model("gpt-4.1-mini")
    with pytest.raises(llm.ModelUnavailable, match="Unknown model"):
        llm.live_model("rules-baseline")
    monkeypatch.setattr(settings, "gemini_api_key", "test-key")
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    assert llm.live_model("gemini-3.8-flash").model_name == "gemini-3.8-flash"
    assert llm.live_model("gpt-4.1-mini").model_name == "gpt-4.1-mini"
    assert llm.model_for_run("gemini-3.8-flash", allow_live=True).fallback is not None


def test_unknown_models_are_refused():
    with pytest.raises(llm.ModelUnavailable):
        llm.model_for_run("no-such-model", allow_live=False)


def test_cost_uses_the_paid_list_price():
    assert llm.cost_usd("gemini-3.8-flash", 1_000_000, 100_000) == 0.75 + 0.375
    assert llm.cost_usd("unknown", 10, 10) == 0.0


def test_replay_model_reports_its_name():
    model = llm.ReplayModel(llm.load_cassette(TEST_MODEL))
    assert model.model_name == TEST_MODEL and model.system == "replay"
    assert TEST_MODEL in llm.recorded_models()
    assert isinstance(ModelResponse(parts=[]), ModelResponse)
