"""Offline check that one agent run produces the expected Arize/OpenInference trace.

A local fake of the Messages API answers twice (first with three tool calls, then with
a report), market data runs in demo mode, and spans go to an in-memory exporter.
No Claude API key, Arize account or network access is needed.

Run: python -m pytest tests/ -q
"""

from __future__ import annotations

import json
import os
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

TOOLS = ["get_index_snapshot", "get_risk_gauges", "get_sector_performance"]


def _message(content, stop_reason, n):
    return {
        "id": f"msg_fake_{n}",
        "type": "message",
        "role": "assistant",
        "model": "claude-opus-5-5",
        "content": content,
        "stop_reason": stop_reason,
        "stop_sequence": None,
        "usage": {"input_tokens": 1200, "output_tokens": 150},
    }


class FakeMessagesAPI(BaseHTTPRequestHandler):
    calls: list[dict] = []

    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["content-length"])))
        FakeMessagesAPI.calls.append(body)
        if len(FakeMessagesAPI.calls) == 1:
            reply = _message(
                [{"type": "text", "text": "Checking the market."}]
                + [
                    {"type": "tool_use", "id": f"toolu_{i}", "name": t, "input": {}}
                    for i, t in enumerate(TOOLS)
                ],
                "tool_use",
                1,
            )
        else:
            reply = _message(
                [{"type": "text", "text": "Verdict: Healthy (demo data)."}], "end_turn", 2
            )
        data = json.dumps(reply).encode()
        self.send_response(200)
        self.send_header("content-type", "application/json")
        self.send_header("content-length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


def test_agent_run_produces_agent_llm_and_tool_spans():
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

    os.environ["MARKET_DATA_DEMO"] = "1"
    os.environ["TRACE_TARGET"] = "none"

    server = HTTPServer(("127.0.0.1", 0), FakeMessagesAPI)
    threading.Thread(target=server.serve_forever, daemon=True).start()

    import anthropic

    import agent
    import tracing

    exporter = InMemorySpanExporter()
    tracing.setup_tracing(span_processor=SimpleSpanProcessor(exporter))
    client = anthropic.Anthropic(
        api_key="test", base_url=f"http://127.0.0.1:{server.server_port}", open_telemetry=False
    )

    report = agent.run_agent(client=client)
    server.shutdown()

    assert report == "Verdict: Healthy (demo data)."
    assert len(FakeMessagesAPI.calls) == 2
    # Demo runs tell the model to report on the sample data instead of declining.
    assert "This is a demo run" in FakeMessagesAPI.calls[0]["system"]
    # The second request carries all three tool results in one user message.
    last_user = FakeMessagesAPI.calls[1]["messages"][-1]
    assert [b["type"] for b in last_user["content"]] == ["tool_result"] * 3

    spans = exporter.get_finished_spans()
    kind = lambda s: s.attributes.get("openinference.span.kind")  # noqa: E731
    by_kind: dict[str, list] = {}
    for s in spans:
        by_kind.setdefault(kind(s), []).append(s)

    assert len(by_kind["AGENT"]) == 1
    assert len(by_kind["LLM"]) == 2
    assert sorted(s.name for s in by_kind["TOOL"]) == sorted(TOOLS)

    root = by_kind["AGENT"][0]
    assert root.parent is None
    for s in by_kind["LLM"] + by_kind["TOOL"]:
        assert s.parent.span_id == root.context.span_id
        assert s.context.trace_id == root.context.trace_id
        assert s.attributes.get("session.id") == root.attributes.get("session.id")

    llm = by_kind["LLM"][0]
    assert llm.attributes.get("llm.model_name") == "claude-opus-5-5"
    assert llm.attributes.get("llm.token_count.prompt") == 1200
    tool = by_kind["TOOL"][0]
    assert '"demo_data": true' in tool.attributes.get("output.value")
    assert root.attributes.get("output.value") == report
    assert root.attributes.get("agent.demo_mode") is True
    # Metadata and tags reach every span, so traces can be filtered in Arize.
    assert json.loads(root.attributes.get("metadata"))["data_mode"] == "demo"
    assert "demo" in root.attributes.get("tag.tags")
    assert "demo" in tool.attributes.get("tag.tags")


def test_market_data_fault_simulates_an_outage(monkeypatch):
    import pytest

    import market_data

    monkeypatch.setenv("MARKET_DATA_DEMO", "1")
    monkeypatch.setenv("MARKET_DATA_FAULT", "get_risk_gauges")
    with pytest.raises(TimeoutError):
        market_data.get_risk_gauges()
    assert market_data.get_index_snapshot()["demo_data"] is True
