"""Model access: recorded responses (replay), live providers, recording, and the redaction guard.

Every model the agent talks to is wrapped like this:

    RedactionGuard( ReplayModel(cassette, fallback=live model or None) )   <- API and evals
    RedactionGuard( RecordingModel(live model, cassette) )                  <- scripts/record.py

A cassette maps a fingerprint of the conversation so far (instructions, prompt, tool results, earlier
tool calls) to the response the real model gave. Same input -> same recorded answer, so the demo and
CI need no API key, and any change to the prompt or the tool output shows up as a cassette miss.
"""

import hashlib
import json
from dataclasses import dataclass, field
from datetime import UTC, datetime
from functools import cache
from pathlib import Path
from typing import Any

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    RetryPromptPart,
    SystemPromptPart,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model, ModelRequestParameters
from pydantic_ai.models.wrapper import WrapperModel
from pydantic_ai.settings import ModelSettings
from pydantic_core import to_jsonable_python

from app.config import settings
from app.redaction import find_sensitive

BASELINE = "rules-baseline"


@dataclass(frozen=True)
class ModelInfo:
    id: str
    label: str
    provider: str  # "google" | "openai" | "rules"
    input_usd_per_m: float  # list price per 1M tokens, paid tier
    output_usd_per_m: float  # includes thinking tokens


# List prices from the provider pricing pages (December 2026). Recording used the free tier;
# the numbers show what the same runs would cost on the paid tier.
MODELS: dict[str, ModelInfo] = {
    m.id: m
    for m in [
        ModelInfo("gemini-3.1-flash-lite", "Gemini 3.1 Flash-Lite", "google", 0.25, 1.50),
        ModelInfo("gemini-3.5-flash-lite", "Gemini 3.5 Flash-Lite", "google", 0.30, 2.50),
        ModelInfo("gemini-3.8-flash", "Gemini 3.8 Flash", "google", 0.75, 3.75),
        ModelInfo("gemini-4-hydrogen", "Gemini 4 Hydrogen", "google", 1.50, 7.50),
        ModelInfo("gpt-4.1-mini", "GPT-4.1 mini (any OpenAI-compatible API)", "openai", 0.40, 1.60),
        ModelInfo(BASELINE, "Rules baseline (no LLM)", "rules", 0.0, 0.0),
    ]
}


def cost_usd(model_id: str, input_tokens: int, output_tokens: int) -> float:
    info = MODELS.get(model_id)
    if info is None:
        return 0.0
    return round((input_tokens * info.input_usd_per_m + output_tokens * info.output_usd_per_m) / 1_000_000, 6)


class ModelUnavailable(RuntimeError):
    """No recording matches this input and no live model may answer."""


class SensitiveDataBlocked(RuntimeError):
    """The guard found unredacted sensitive data in a request and stopped it before the model call."""


# ------------------------------------------------------------------ fingerprints


def _stable(content: Any) -> Any:
    """Tool results as JSON; validation errors without their version-specific doc URLs."""
    data = to_jsonable_python(content)
    if isinstance(data, list) and all(isinstance(e, dict) and "loc" in e for e in data):
        return [{k: e.get(k) for k in ("type", "loc", "msg")} for e in data]
    return data


def fingerprint(messages: list[ModelMessage], params: ModelRequestParameters) -> str:
    items: list[Any] = []
    for message in messages:
        if isinstance(message, ModelRequest):
            if message.instructions:
                items.append(["instructions", message.instructions])
            for part in message.parts:
                if isinstance(part, SystemPromptPart):
                    items.append(["system", part.content])
                elif isinstance(part, UserPromptPart):
                    items.append(["user", _stable(part.content)])
                elif isinstance(part, ToolReturnPart):
                    items.append(["tool-return", part.tool_name, _stable(part.content)])
                elif isinstance(part, RetryPromptPart):
                    items.append(["retry", part.tool_name, _stable(part.content)])
        else:
            for part in message.parts:
                if isinstance(part, ToolCallPart):
                    items.append(["tool-call", part.tool_name, part.args_as_dict()])
                elif isinstance(part, TextPart):
                    items.append(["text", part.content])
    # Tool names, not schemas: providers rewrite schemas differently (record vs replay).
    items.append(["tools", sorted(t.name for t in [*params.function_tools, *params.output_tools])])
    return hashlib.sha256(json.dumps(items, sort_keys=True, default=str).encode()).hexdigest()[:16]


# ------------------------------------------------------------------ cassettes


@dataclass
class Cassette:
    model_id: str
    path: Path
    interactions: dict[str, dict[str, Any]] = field(default_factory=dict)
    meta: dict[str, Any] = field(default_factory=dict)

    def response(self, key: str) -> ModelResponse | None:
        entry = self.interactions.get(key)
        if entry is None:
            return None
        return ModelMessagesTypeAdapter.validate_python([entry["response"]])[0]  # type: ignore[return-value]

    def add(self, key: str, response: ModelResponse, label: str) -> None:
        data = ModelMessagesTypeAdapter.dump_python([response], mode="json")[0]
        self.interactions[key] = {"label": label, "response": data}

    def save(self) -> None:
        self.meta["recorded_at"] = datetime.now(UTC).isoformat(timespec="seconds")
        body = {"model": self.model_id, **self.meta, "interactions": self.interactions}
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(body, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def cassette_path(model_id: str) -> Path:
    return settings.cassettes_dir / f"{model_id}.json"


@cache
def load_cassette(model_id: str) -> Cassette:
    path = cassette_path(model_id)
    if not path.exists():
        return Cassette(model_id, path)
    body = json.loads(path.read_text(encoding="utf-8"))
    interactions = body.pop("interactions")
    body.pop("model", None)
    return Cassette(model_id, path, interactions, body)


def recorded_models() -> list[str]:
    return [p.stem for p in sorted(settings.cassettes_dir.glob("*.json"))]


# ------------------------------------------------------------------ model wrappers


class ReplayModel(Model):
    """Answers from a cassette. On a miss it asks the fallback (a live model) or raises."""

    def __init__(self, cassette: Cassette, fallback: Model | None = None):
        super().__init__()
        self.cassette = cassette
        self.fallback = fallback
        self.live_calls = 0

    @property
    def model_name(self) -> str:
        return self.cassette.model_id

    @property
    def system(self) -> str:
        return "replay"

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        recorded = self.cassette.response(fingerprint(messages, model_request_parameters))
        if recorded is not None:
            return recorded
        if self.fallback is None:
            raise ModelUnavailable(
                f"No recorded {self.cassette.model_id} response for this input and live models are off. "
                "Record it with scripts/record.py or enable LIVE_MODELS with an API key."
            )
        self.live_calls += 1
        return await self.fallback.request(messages, model_settings, model_request_parameters)


class RecordingModel(WrapperModel):
    """Calls the live model and stores every response in the cassette."""

    def __init__(self, wrapped: Model, cassette: Cassette, case_label: str = ""):
        super().__init__(wrapped)
        self.cassette = cassette
        self.case_label = case_label

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        response = await super().request(messages, model_settings, model_request_parameters)
        self.cassette.add(fingerprint(messages, model_request_parameters), response, self.case_label)
        self.cassette.save()  # after every call, so an interrupted run keeps what it has
        return response


def outgoing_text(messages: list[ModelMessage]) -> str:
    """Everything we send to the model: instructions, prompts, tool results and retry messages."""
    chunks: list[str] = []
    for message in messages:
        if isinstance(message, ModelRequest):
            chunks.append(message.instructions or "")
            for part in message.parts:
                if isinstance(part, SystemPromptPart | UserPromptPart | ToolReturnPart | RetryPromptPart):
                    chunks.append(json.dumps(_stable(part.content), default=str))
    return "\n".join(chunks)


class RedactionGuard(WrapperModel):
    """Last check before any model call: fail closed if sensitive data slipped through a tool."""

    async def request(
        self,
        messages: list[ModelMessage],
        model_settings: ModelSettings | None,
        model_request_parameters: ModelRequestParameters,
    ) -> ModelResponse:
        kinds = find_sensitive(outgoing_text(messages))
        if kinds:
            raise SensitiveDataBlocked(f"Request blocked before the model call: unredacted {', '.join(kinds)}.")
        return await super().request(messages, model_settings, model_request_parameters)


# ------------------------------------------------------------------ live models


def live_model(model_id: str) -> Model:
    """A real provider model. Imports stay inside, so the demo does not load provider SDKs."""
    info = MODELS.get(model_id)
    if info is None or info.provider == "rules":
        raise ModelUnavailable(f"Unknown model: {model_id}")
    if info.provider == "google":
        if not settings.gemini_api_key:
            raise ModelUnavailable("GEMINI_API_KEY is not set.")
        from pydantic_ai.models.google import GoogleModel
        from pydantic_ai.providers.google import GoogleProvider

        return GoogleModel(model_id, provider=GoogleProvider(api_key=settings.gemini_api_key))
    if not settings.openai_api_key:
        raise ModelUnavailable("OPENAI_API_KEY is not set.")
    from pydantic_ai.models.openai import OpenAIChatModel
    from pydantic_ai.providers.openai import OpenAIProvider

    return OpenAIChatModel(
        model_id, provider=OpenAIProvider(base_url=settings.openai_base_url, api_key=settings.openai_api_key)
    )


def model_for_run(model_id: str, *, allow_live: bool) -> ReplayModel:
    """The model the API and the eval runner use: recorded answers first, a live model only if allowed."""
    fallback = None
    if allow_live:
        try:
            fallback = live_model(model_id)
        except ModelUnavailable:
            fallback = None
    if model_id not in MODELS or MODELS[model_id].provider == "rules":
        raise ModelUnavailable(f"Unknown model: {model_id}")
    return ReplayModel(load_cassette(model_id), fallback)
