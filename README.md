# US Market Health Agent (traced with Arize AX)

A small Claude agent that checks the health of the US stock market and writes a short
report (Healthy / Mixed / Stressed, with the evidence). Every run is traced to Arize AX
through OpenTelemetry and OpenInference, so you can inspect and evaluate each step.

## Guides

New to Arize AX? Start with the [guides](guides/README.md):

- [Running the agent](guides/running-the-agent.md): `/market-health`, demo mode, cloud setup, reading traces
- [Online hallucination eval](guides/online-hallucination-eval.md): automatic LLM-judge scoring of every trace
- [Playground, datasets and experiments](guides/playground-experiments.md): testing prompt changes and comparing runs
- [Signal](guides/signal.md): recurring failures found automatically, plus `demo/signal_batch.py` to seed them
- [Arize AX cheat sheet](guides/arize-cheat-sheet.md): languages, SDKs, instrumentation effort, competitors and USPs, for demos

## What a trace looks like

```
market_health_agent            AGENT  question in, report out, session id
├─ beta.messages.create        LLM    prompt, response, tool calls, token counts
├─ get_index_snapshot          TOOL   S&P 500, Nasdaq, Dow, Russell 2000
├─ get_risk_gauges             TOOL   VIX, 10-year yield, dollar, high-yield credit
├─ get_sector_performance      TOOL   11 sector ETFs + breadth
└─ beta.messages.create        LLM    final report
```

LLM spans come from `openinference-instrumentation-anthropic`. The AGENT and TOOL spans
are added in `agent.py`. The Anthropic SDK's own OpenTelemetry spans are turned off so
each Claude call is recorded once.

## Setup

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env      # then fill it in (see below); .env is git-ignored
ant auth login            # or set ANTHROPIC_API_KEY in .env
```

### Arize AX settings

| Variable | Where to find it |
|---|---|
| `ARIZE_SPACE_ID` | Arize AX: Space Settings (also shown in the tracing setup screen) |
| `ARIZE_API_KEY` | Arize AX: Space Settings > API Keys |
| `ARIZE_PROJECT_NAME` | Any name; the project is created on first trace. Default `market-health-agent` |
| `ARIZE_REGION=eu` | Only if your space is hosted in the EU |
| `ARIZE_OTLP_ENDPOINT` | Only for a dedicated or self-hosted AX collector |

Keep these in `.env` or your shell profile. Don't paste them into chats or commit them.

## Run it

```bash
set -a; . ./.env; set +a
python agent.py                          # full health report
python agent.py "Are small caps lagging?"
MARKET_DATA_DEMO=1 python agent.py       # sample data instead of Yahoo Finance
TRACE_TO_CONSOLE=1 python agent.py       # print spans instead of sending them
```

### From Claude Code

Open this repo in Claude Code and type `/market-health` (optionally `demo` and/or a
question). `/arize-evals` runs `demo/evaluate_traces.py` to score recent runs and log
the evals and dataset to Arize AX. Both commands load `.env` when there is one.

### In a Claude Code cloud session (no Mac needed)

A `SessionStart` hook runs `scripts/setup.sh`, which builds `.venv` from
`requirements.txt` on first start. Create a cloud environment at claude.ai/code with:

- **Network access:** Limited, with "Allow package managers" checked, plus these
  allowed domains: `*.yahoo.com` (market data) and `*.arize.com` (traces, evals,
  datasets). `api.anthropic.com` is on the default allowlist.
- **Environment variables:** `MARKET_AGENT_ANTHROPIC_API_KEY` (your Claude API key, as a
  plain env var: cloud sessions don't pass `ANTHROPIC_API_KEY` to commands), `ARIZE_SPACE_ID`,
  `ARIZE_API_KEY`, and `ARIZE_TRANSPORT=http` (sends traces over HTTPS, which passes the cloud proxy).
  Anyone who can use the environment can read these, so keep it a personal environment.

Then start a session on this repo with that environment and type `/market-health`.

## Test

```bash
python -m pytest tests/ -q
```

The test runs the agent against a local fake of the Claude API with demo market data and
checks the trace shape (one AGENT span, LLM and TOOL spans under it, shared session id).
It needs no keys or network.

## Notes and assumptions

- Market data is Yahoo Finance via `yfinance`: free, no key, roughly 15 minutes delayed,
  unofficial. Swap `market_data.py` for a paid feed if you need guarantees.
- Model: `claude-opus-5-5` at medium effort, with server-side refusal fallback enabled.
- Not investment advice.
