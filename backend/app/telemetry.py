"""OpenTelemetry tracing. PydanticAI emits spans for the agent run, every model request and every
tool call; we add one span per plan run. Spans carry timings, token counts and tool names, not
message content. Without OTEL_EXPORTER_OTLP_ENDPOINT nothing is exported (trace ids still exist)."""

from opentelemetry import trace
from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from pydantic_ai import Agent, InstrumentationSettings

from app.config import settings

_provider: TracerProvider | None = None


def setup_tracing() -> TracerProvider:
    global _provider
    if _provider is None:
        _provider = TracerProvider(resource=Resource.create({"service.name": settings.otel_service_name}))
        endpoint = settings.otel_exporter_otlp_endpoint.rstrip("/")
        if endpoint:
            _provider.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=f"{endpoint}/v1/traces")))
        Agent.instrument_all(InstrumentationSettings(tracer_provider=_provider, include_content=False))
    return _provider


def tracer() -> trace.Tracer:
    return setup_tracing().get_tracer("patch-advisor-agent")
