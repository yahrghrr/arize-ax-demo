# Arize AX cheat sheet

Last checked 10 Dec 2026. Quick answers for demos and customer conversations: what Arize AX instruments, how, who it competes with, and what it does well. Facts are linked to sources; vendor claims are marked as such.

## In one breath

Arize AX is a SaaS (or self-hosted) platform for tracing, evaluating and improving LLM apps and agents. It ingests standard OpenTelemetry traces in the OpenInference format, so it works with any model and most frameworks. The loop it sells is: **trace** real runs, let **Signal** surface recurring issues, **evaluate** with LLM or code judges, and prove fixes with **experiments** ([Arize AX docs](https://www.arize.com/docs/ax.md)).

In this demo, the Claude-based market health agent is traced with about 10 lines of setup, and every run shows up as AGENT, LLM and TOOL spans in Arize AX.

## Languages

Arize AX has prebuilt instrumentation for **Python, TypeScript/JavaScript, Java, Go and .NET/C#**. Anything else that can emit OpenTelemetry (OTLP) spans can send traces too, by hand.

| Language | Prebuilt coverage (Dec 2026) | Examples |
| --- | --- | --- |
| Python | Deepest: 35+ OpenInference packages | OpenAI, Anthropic, Bedrock, LangChain, LlamaIndex, CrewAI, DSPy, OpenAI Agents SDK, Claude Agent SDK, MCP |
| TypeScript / JS | ~14 packages | OpenAI, Anthropic, LangChain.js, Vercel AI SDK, Mastra, MCP, Claude Agent SDK |
| Java | 6 packages | LangChain4j, Spring AI, Google ADK for Java, annotations |
| Go | 2 packages | Anthropic Go SDK, OpenAI Go SDK |
| .NET / C# | 1 docs page | Microsoft Agent Framework |
| Anything else | Manual, via the OpenTelemetry SDK for that language | Ruby, Rust, etc. (no prebuilt packages) |

Sources: [OpenInference repo](https://github.com/Arize-ai/openinference), [Arize AX integrations](https://www.arize.com/docs/ax/integrations.md).

## SDKs and frameworks beyond OpenInference

OpenInference is Arize's open-source *format and instrumentor set*, but it is only one way in. The others:

| Route | What it is | How it reaches Arize |
| --- | --- | --- |
| [arize-otel](https://www.arize.com/docs/ax/integrations/opentelemetry/opentelemetry-arize-otel.md) | Arize's thin Python wrapper: `register()` sets up the OTel tracer and endpoint | Used alongside an instrumentor; does no instrumenting itself |
| [OpenLLMetry / Traceloop](https://www.arize.com/docs/ax/integrations/opentelemetry/openllmetry-traceloop.md) | Third-party OTel auto-instrumentation for 20+ providers, one `Traceloop.init()` | A span processor converts its spans to OpenInference |
| OpenLIT | Third-party OTel instrumentation | Same: a converter span processor |
| Vercel AI SDK (v6, v7) | Emits OTel natively | `@arizeai/openinference-vercel` maps it |
| Plain OpenTelemetry SDK or [OTel Collector](https://www.arize.com/docs/ax/concepts/otel-openinference/otel-collector.md) | Hand-written spans, or a collector that fans out to several backends | OTLP over gRPC or HTTP |
| No-code platforms | Dify, Flowise, LangFlow, n8n, Prompt flow, Claude Managed Agents | Built-in Arize/OTel export settings |
| Coding agents | Claude Code, Cursor, Codex, GitHub Copilot, Gemini CLI, Devin and others | Integration guides per tool |

Beyond tracing, Arize ships its own clients: a Python SDK (v8), TypeScript and Go clients, the `ax` CLI, and an MCP server plus skills for AI coding agents. For evals it plugs into Phoenix Evals, Ragas and Azure AI Evaluation ([integrations](https://www.arize.com/docs/ax/integrations.md)).

## Instrumentation process

Mostly automatic, and easy when your framework or LLM SDK has an instrumentor: install two packages, add about 10 lines at startup, change no business code. Manual spans are added only where you want more detail.

1. Install `arize-otel` plus the instrumentor for your stack (e.g. `openinference-instrumentation-anthropic`).
2. Call `register(space_id, api_key, project_name)` once at startup.
3. Call `XInstrumentor().instrument(tracer_provider=...)`. Every SDK call is now an LLM span with prompt, response, tool calls and token counts.
4. Optional: wrap your own functions in AGENT, CHAIN or TOOL spans with OpenInference decorators or the OTel API, so the trace shows the agent's structure.

Arize also offers a one-command path (`npx evals` or `ax instrument`) that launches a coding agent to detect your stack and wire it up ([Arize AX docs](https://www.arize.com/docs/ax.md)).

| Approach | Effort | When |
| --- | --- | --- |
| Auto (instrumentor exists) | ~10 lines, minutes | Supported provider or framework |
| Auto + a few manual spans | ~10 lines + one decorator or `with` block per function | You want agent and tool steps visible, as in this demo |
| Fully manual (OTel API) | Hours to days, depends on app size | Unsupported language or homegrown framework ([manual instrumentation](https://www.arize.com/docs/ax/observe/tracing/how-to-tracing-manual.md)) |

One gotcha from the docs: with an agent framework on top of an LLM SDK, **instrument both**, because the framework instrumentor does not trace the underlying LLM calls.

**This demo, concretely** ([tracing.py](../tracing.py)): the Anthropic SDK is auto-instrumented, and `agent.py` adds an AGENT span per run and a TOOL span per market-data fetch.

```python
from arize.otel import register
from openinference.instrumentation.anthropic import AnthropicInstrumentor

tracer_provider = register(
    space_id=os.environ["ARIZE_SPACE_ID"],
    api_key=os.environ["ARIZE_API_KEY"],
    project_name="market-health-agent",
)
AnthropicInstrumentor().instrument(tracer_provider=tracer_provider)
```

The rest of `tracing.py` is optional plumbing: choosing Arize, Phoenix or console from env vars, and an HTTPS exporter for proxied cloud networks.

## What "agnostic" means

It means Arize does not care which model, framework, cloud or language you use, because it reads an open standard (OpenTelemetry + OpenInference) rather than its own SDK format. Concretely, four layers:

| Layer | What is agnostic | Evidence |
| --- | --- | --- |
| Model / provider | OpenAI, Anthropic, Bedrock, Gemini, Mistral, Groq, Ollama, LiteLLM, OpenRouter… | Fact: 17 provider integrations listed |
| Framework | LangChain, LlamaIndex, CrewAI, DSPy, OpenAI Agents, Claude Agent SDK, Mastra… | Fact: 30+ agent frameworks across Python and JS |
| Telemetry | Accepts any OTLP spans; OpenLLMetry and OpenLIT spans are converted; an OTel Collector can send the same spans to Datadog and Arize at once | Fact: documented routes |
| Data | Traces stored in open formats (Parquet, Iceberg) and can sync to your BigQuery or Snowflake via Data Fabric | Vendor claim ([adb overview](https://www.arize.com/docs/ax/concepts/adb/overview.md)) |

What it does **not** mean: zero work to switch. You still use Arize's own UI, evaluators and APIs, and its storage engine (adb, a heavily rewritten Apache Druid fork) is proprietary. The honest pitch is that your instrumentation code is portable: the same OpenInference spans work in open-source Phoenix, and in other OTel backends.

## Competitors

The closest rivals are LangSmith, Langfuse and Braintrust; Datadog is the incumbent APM threat. Competitor sites could not be reached when this was written, so this table comes from 2026 third-party roundups plus general knowledge: verify any detail before quoting it to a customer.

| Competitor | Positioning | Where it beats Arize | Arize's counter |
| --- | --- | --- | --- |
| LangSmith (LangChain) | Tracing, evals, prompt hub for LangChain/LangGraph teams | Tightest LangChain/LangGraph fit | Framework-agnostic, OTel-native; LangSmith is weaker outside LangChain |
| Langfuse | Open-source (MIT), self-hostable tracing + evals | Free self-host, big OSS community | Deeper evals, Signal, Alyx, scale; Arize has its own OSS option (Phoenix) |
| Braintrust | Evals-first, CI gates on prompt changes | Polished eval/CI workflow | Arize says Braintrust converts OTel into its own schema; Arize keeps OpenInference end to end (vendor claim) |
| Datadog LLM Observability | LLM add-on to existing APM | Already deployed and paid for | Deeper LLM evals and experiments; OTel Collector can feed both |
| Others | W&B Weave, MLflow tracing, Comet Opik, Helicone, Galileo, Fiddler | Varies | |

Arize also publishes head-to-head pages ([vs LangSmith](https://arize.com/compare/arize-vs-langsmith/), [vs Braintrust](https://arize.com/compare/arize-vs-braintrust/)). Treat them as vendor marketing.

## Key USPs and use cases

Arize's strongest story is the full loop on open standards: production traces feed automatic issue-finding, evals and experiments in one place, at enterprise scale.

| USP | Fact or claim | What to show in this demo |
| --- | --- | --- |
| Open standards: OpenTelemetry + OpenInference, which Arize created and maintains | Fact ([OpenInference repo](https://github.com/Arize-ai/openinference)) | The 10-line setup in `tracing.py`; same spans work in Phoenix |
| Breadth: 5 languages, 30+ frameworks, 17 LLM providers | Fact ([integrations](https://www.arize.com/docs/ax/integrations.md)) | The integrations page |
| Signal: finds recurring issues across traces without you writing a query | Product feature; how well it works is a claim | Seed failures with `demo/signal_batch.py` ([Signal guide](signal.md)), then show the issues |
| Alyx: built-in AI agent that searches traces, builds evals and runs experiments from plain English | Product feature ([Alyx](https://www.arize.com/docs/ax/alyx.md)) | Ask Alyx to group failed tool calls |
| Online evals: LLM-, agent- or code-judges score every new trace | Product feature | The [hallucination eval](online-hallucination-eval.md) on each run |
| Experiments + Playground: prove a prompt or model change on a dataset before shipping | Product feature | The [Playground guide](playground-experiments.md)'s prompt comparison |
| Scale: adb, "billions of spans monthly, sub-second queries" | Vendor claim ([adb](https://www.arize.com/docs/ax/concepts/adb/overview.md)) | Mention only |
| Enterprise: SaaS or self-host, data sync to BigQuery/Snowflake | Documented options | Mention only |
| Open-source on-ramp: Phoenix is free and self-hostable; AX is the managed upgrade | Fact | The `TRACE_TARGET=phoenix` switch |

**Use cases it does well**

- Debugging multi-step agents: seeing which tool call or LLM step went wrong in one trace.
- Production monitoring of LLM apps: cost, latency, errors and eval scores over time.
- RAG quality: retrieval relevance and hallucination evals.
- Regression-testing prompt and model changes with datasets and experiments.
- Teams on several frameworks or models that want one observability layer.

Pricing (Dec 2026): AX Free, AX Pro at $50/month, AX Enterprise custom ([plans](https://www.arize.com/docs/ax/security-and-settings/pricing-and-usage.md)).

## Sources

Arize pages were read on 10 Dec 2026.

- [OpenInference GitHub repo](https://github.com/Arize-ai/openinference): languages and instrumentor packages
- [Arize AX overview](https://www.arize.com/docs/ax.md)
- [Arize AX integrations](https://www.arize.com/docs/ax/integrations.md)
- [OpenTelemetry integrations overview](https://www.arize.com/docs/ax/integrations/opentelemetry/overview.md)
- [arize-otel](https://www.arize.com/docs/ax/integrations/opentelemetry/opentelemetry-arize-otel.md)
- [OpenLLMetry & Traceloop](https://www.arize.com/docs/ax/integrations/opentelemetry/openllmetry-traceloop.md)
- [Manual instrumentation](https://www.arize.com/docs/ax/observe/tracing/how-to-tracing-manual.md)
- [OpenTelemetry Collector](https://www.arize.com/docs/ax/concepts/otel-openinference/otel-collector.md)
- [adb overview](https://www.arize.com/docs/ax/concepts/adb/overview.md)
- [Alyx](https://www.arize.com/docs/ax/alyx.md)
- [Plans and usage](https://www.arize.com/docs/ax/security-and-settings/pricing-and-usage.md)
