"""Arize tracing setup (OpenTelemetry + OpenInference).

Picks where traces go from environment variables, so no keys live in code:

  Arize AX          ARIZE_SPACE_ID and ARIZE_API_KEY  (optional ARIZE_REGION=eu,
                    or ARIZE_OTLP_ENDPOINT for any other collector URL;
                    ARIZE_TRANSPORT=http sends OTLP over HTTPS instead of gRPC, which
                    suits proxied networks such as Claude Code cloud sessions)
  Phoenix           PHOENIX_COLLECTOR_ENDPOINT        (optional PHOENIX_API_KEY for Phoenix Cloud)
  Console (debug)   TRACE_TO_CONSOLE=1
  Nothing set       tracing is off; the agent still runs

Set TRACE_TARGET=arize|phoenix|console|none to force one when several are configured.
ARIZE_PROJECT_NAME names the project in either product (default "market-health-agent").

Every Claude call is traced by the OpenInference Anthropic instrumentor as an LLM span
(prompt, response, tool calls, token counts). agent.py adds an AGENT span around each
run and a TOOL span around each market-data fetch, so a trace reads:

  market_health_agent (AGENT)
    beta.messages.create (LLM)
    get_index_snapshot (TOOL)
    get_risk_gauges (TOOL)
    ...
    beta.messages.create (LLM)
"""

from __future__ import annotations

import atexit
import os
import sys

from opentelemetry import trace as otel_trace

PROJECT_NAME = os.environ.get("ARIZE_PROJECT_NAME", "market-health-agent")
_provider = None
_target = "none"


def _choose_target() -> str:
    forced = os.environ.get("TRACE_TARGET", "").strip().lower()
    if forced:
        return forced
    if os.environ.get("ARIZE_SPACE_ID") and os.environ.get("ARIZE_API_KEY"):
        return "arize"
    if os.environ.get("PHOENIX_COLLECTOR_ENDPOINT"):
        return "phoenix"
    if os.environ.get("TRACE_TO_CONSOLE", "").lower() in {"1", "true", "yes"}:
        return "console"
    return "none"


def setup_tracing(span_processor=None) -> str:
    """Register a tracer provider and instrument the Anthropic SDK. Returns the target.

    `span_processor` lets tests attach an in-memory exporter.
    """
    global _provider, _target
    if _provider is not None:
        return _target

    target = _choose_target()
    extra = [span_processor] if span_processor else None

    if target == "arize":
        from arize.otel import Endpoint, register

        region = os.environ.get("ARIZE_REGION", "").lower()
        endpoint = os.environ.get("ARIZE_OTLP_ENDPOINT") or (
            Endpoint.ARIZE_EUROPE if region == "eu" else Endpoint.ARIZE
        )
        if os.environ.get("ARIZE_TRANSPORT", "").strip().lower() in {"http", "https"}:
            _provider = _arize_http_provider(str(getattr(endpoint, "value", endpoint)), extra)
        else:
            _provider = register(
                space_id=os.environ["ARIZE_SPACE_ID"],
                api_key=os.environ["ARIZE_API_KEY"],
                project_name=PROJECT_NAME,
                endpoint=endpoint,
                span_processors=extra,
                verbose=False,
            )
    elif target == "phoenix":
        from phoenix.otel import register

        # Reads PHOENIX_COLLECTOR_ENDPOINT and PHOENIX_API_KEY itself.
        _provider = register(project_name=PROJECT_NAME, batch=True, verbose=False)
        if span_processor:
            _provider.add_span_processor(span_processor)
    else:
        from openinference.instrumentation import TracerProvider
        from opentelemetry.sdk.trace.export import ConsoleSpanExporter, SimpleSpanProcessor

        _provider = TracerProvider()
        if target == "console":
            _provider.add_span_processor(SimpleSpanProcessor(ConsoleSpanExporter()))
        if span_processor:
            _provider.add_span_processor(span_processor)
        otel_trace.set_tracer_provider(_provider)

    from openinference.instrumentation.anthropic import AnthropicInstrumentor

    AnthropicInstrumentor().instrument(tracer_provider=_provider)
    atexit.register(_provider.force_flush)  # don't lose the last batch of spans on exit
    _target = target
    if target != "none":
        print(f"[tracing] sending traces to {target} (project: {PROJECT_NAME})", file=sys.stderr)
    return target


def _arize_http_provider(endpoint: str, extra):
    """OTLP over HTTPS to Arize AX, for networks where gRPC can't get through a proxy.

    Built by hand because arize-otel's own HTTP path fails in `register` with the
    installed OpenTelemetry exporter.
    """
    from openinference.instrumentation import TracerProvider
    from openinference.semconv.resource import ResourceAttributes
    from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    url = endpoint.rstrip("/")
    if not url.endswith("/traces"):
        url += "/traces"
    space_id, api_key = os.environ["ARIZE_SPACE_ID"], os.environ["ARIZE_API_KEY"]
    exporter = OTLPSpanExporter(
        endpoint=url,
        headers={"authorization": api_key, "arize-space-id": space_id,
                 "arize-interface": "otel"},
    )
    provider = TracerProvider(
        resource=Resource.create({ResourceAttributes.PROJECT_NAME: PROJECT_NAME})
    )
    provider.add_span_processor(BatchSpanProcessor(exporter))
    for processor in extra or []:
        provider.add_span_processor(processor)
    otel_trace.set_tracer_provider(provider)
    return provider


def get_tracer():
    """An OpenInference tracer, which adds span-kind helpers to the OTel tracer."""
    from openinference.instrumentation import OITracer, TraceConfig

    provider = _provider or otel_trace.get_tracer_provider()
    return OITracer(provider.get_tracer("market-health-agent"), config=TraceConfig())


def flush() -> None:
    if _provider is not None:
        _provider.force_flush()
