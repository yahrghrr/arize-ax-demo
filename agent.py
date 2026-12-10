"""US stock market health agent, traced with Arize.

Usage:
  python agent.py                       # full market health report
  python agent.py "Is tech leading?"    # ask a specific question
  MARKET_DATA_DEMO=1 python agent.py    # sample data, no Yahoo access needed

Needs Claude API credentials (`ant auth login`, ANTHROPIC_API_KEY, or
MARKET_AGENT_ANTHROPIC_API_KEY in a Claude Code cloud environment) and, for tracing,
the Arize settings described in tracing.py and README.md.
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import date

import anthropic
from openinference.instrumentation import using_attributes

import tracing
from market_data import TOOL_DEFINITIONS, TOOL_FUNCTIONS, demo_mode

MODEL = "claude-opus-5-5"
MAX_TURNS = 8

SYSTEM_PROMPT = """You are a markets analyst who reports on the current health of the US stock market.

Use the tools to gather data before answering. A full health check looks at the major \
indexes (trend, momentum, distance from highs), risk gauges (VIX, 10-year yield, dollar, \
high-yield credit), and sector leadership and breadth. Call the tools you need in \
parallel.

Then write a short report for an informed reader:
1. A one-line verdict: Healthy, Mixed, or Stressed, with the main reason.
2. Three to five bullet points on the evidence, citing the numbers.
3. One line on what would change the verdict.

Base every claim on the tool results. If a tool returns an error, say so. \
This is information, not investment advice."""

# Added to the system prompt when MARKET_DATA_DEMO is on. Without it the model sees
# `demo_data: true` and declines to give a reading, which defeats the demo.
DEMO_PROMPT = """

This is a demo run. The tools return fixed sample market data (marked demo_data) so the \
agent and its tracing can be shown without live prices. Treat those numbers as the current \
market for this exercise and write the full report as usual, verdict included. Open with one \
short line saying the report uses sample data, not live prices, and don't repeat it."""

DEFAULT_QUESTION = "How healthy is the US stock market right now?"


def run_tool(tracer, name: str, tool_input: dict) -> tuple[str, bool]:
    """Run one market-data tool inside its own TOOL span. Returns (json_result, is_error)."""
    with tracer.start_as_current_span(name, openinference_span_kind="tool") as span:
        span.set_tool(
            name=name,
            description=next(t["description"] for t in TOOL_DEFINITIONS if t["name"] == name),
            parameters=json.dumps(tool_input),
        )
        span.set_input(tool_input)
        try:
            fn = TOOL_FUNCTIONS[name]
            result = json.dumps(fn(**tool_input))
            span.set_output(result, mime_type="application/json")
            span.set_status(tracing.otel_trace.Status(tracing.otel_trace.StatusCode.OK))
            return result, False
        except Exception as exc:
            span.record_exception(exc)
            span.set_status(tracing.otel_trace.Status(tracing.otel_trace.StatusCode.ERROR, str(exc)))
            return json.dumps({"error": f"{type(exc).__name__}: {exc}"}), True


# Claude Code cloud sessions don't pass ANTHROPIC_API_KEY through to commands, and
# they point ANTHROPIC_BASE_URL at their own proxy. So in the cloud, store the key
# as MARKET_AGENT_ANTHROPIC_API_KEY and the agent calls the Claude API directly.
FALLBACK_KEY_VAR = "MARKET_AGENT_ANTHROPIC_API_KEY"


def make_client() -> anthropic.Anthropic:
    fallback_key = os.environ.get(FALLBACK_KEY_VAR)
    if fallback_key and not os.environ.get("ANTHROPIC_API_KEY"):
        return anthropic.Anthropic(
            api_key=fallback_key, base_url="https://api.anthropic.com", open_telemetry=False
        )
    return anthropic.Anthropic(open_telemetry=False)


def run_agent(question: str = DEFAULT_QUESTION, client: anthropic.Anthropic | None = None) -> str:
    tracing.setup_tracing()
    tracer = tracing.get_tracer()
    # The OpenInference instrumentor traces the SDK, so the SDK's own OpenTelemetry
    # spans are turned off to avoid recording every Claude call twice.
    client = client or make_client()

    demo = demo_mode()
    system_prompt = SYSTEM_PROMPT + (DEMO_PROMPT if demo else "")
    messages: list[dict] = [
        {"role": "user", "content": f"Today is {date.today().isoformat()}. {question}"}
    ]
    session_id = str(uuid.uuid4())
    # Metadata and tags are copied onto every span of the run. They let you filter
    # traces in Arize (for example demo vs live) and give Signal context when it
    # groups failures. MARKET_AGENT_RUN_SOURCE and MARKET_AGENT_TAGS are optional.
    run_source = os.environ.get("MARKET_AGENT_RUN_SOURCE", "manual")
    fault = os.environ.get("MARKET_DATA_FAULT", "").strip()
    metadata = {"data_mode": "demo" if demo else "live", "run_source": run_source}
    if fault:
        metadata["simulated_fault"] = fault
    tags = ["demo" if demo else "live", run_source] + [
        t.strip() for t in os.environ.get("MARKET_AGENT_TAGS", "").split(",") if t.strip()
    ]

    with using_attributes(session_id=session_id, metadata=metadata, tags=tags), tracer.start_as_current_span(
        "market_health_agent", openinference_span_kind="agent"
    ) as agent_span:
        agent_span.set_input(question)
        agent_span.set_attribute("agent.model", MODEL)
        agent_span.set_attribute("agent.demo_mode", demo)
        report = ""
        for turn in range(MAX_TURNS):
            response = client.beta.messages.create(
                model=MODEL,
                max_tokens=16000,
                system=system_prompt,
                tools=TOOL_DEFINITIONS,
                messages=messages,
                output_config={"effort": "medium"},
                # If a safety classifier declines, the API retries on a fallback model.
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
            )
            # Keep the full content (thinking blocks included) for the next turn.
            messages.append({"role": "assistant", "content": response.content})

            if response.stop_reason == "refusal":
                report = "The model declined to answer this request."
                break
            if response.stop_reason != "tool_use":
                report = "".join(b.text for b in response.content if b.type == "text").strip()
                if response.stop_reason == "max_tokens":
                    report += "\n\n[report cut off: hit max_tokens]"
                break

            results = []
            for block in response.content:
                if block.type == "tool_use":
                    output, is_error = run_tool(tracer, block.name, block.input or {})
                    results.append(
                        {
                            "type": "tool_result",
                            "tool_use_id": block.id,
                            "content": output,
                            "is_error": is_error,
                        }
                    )
            messages.append({"role": "user", "content": results})  # all results in one message
        else:
            report = f"Stopped after {MAX_TURNS} turns without a final answer."

        agent_span.set_attribute("agent.turns", turn + 1)
        agent_span.set_output(report)

    tracing.flush()
    return report


def main() -> None:
    question = " ".join(sys.argv[1:]).strip() or DEFAULT_QUESTION
    print(run_agent(question))


if __name__ == "__main__":
    main()
