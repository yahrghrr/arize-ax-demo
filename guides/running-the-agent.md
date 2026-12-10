# Running the agent

## From the project chat

Post this in the Claude project chat:

```
/market-health [demo] [question]
```

- `/market-health` runs a full health check on live data.
- `/market-health Are small caps lagging?` asks a specific question.
- `/market-health demo` or `/market-health demo Is credit stressed?` uses built-in sample data.

A cloud session clones this repo if needed, runs `bash scripts/setup.sh` (builds `.venv`, about 25 seconds), then runs:

```bash
[MARKET_DATA_DEMO=1] .venv/bin/python agent.py "<question>"
```

`MARKET_DATA_DEMO=1` is added only when the first word is `demo`. The report is posted exactly as printed, with one line saying whether the trace reached Arize.

From a terminal or a Claude Code session opened on this repo, the same thing is `python agent.py "<question>"` (see the main [README](../README.md)).

## Why demo mode exists

Demo mode swaps Yahoo Finance for a fixed set of sample numbers in `market_data.py`. Use it when:

- Yahoo Finance is unreachable, rate-limited, or the market is closed and you want a lively example.
- You want repeatable input, for example to compare traces or evals between two prompt versions.
- You are showing Arize to someone and don't want the demo to depend on a live feed.

Demo runs are still traced. The agent adds a short note to the system prompt so the model writes a full report instead of declining because the data is sample data, and the AGENT span carries the attribute `agent.demo_mode` so you can filter demo runs out in Arize.

## Cloud environment setup

The cloud session needs an environment (claude.ai/code) with:

- **Network:** Limited, "Allow package managers" on, plus `*.yahoo.com` and `*.arize.com`.
- **Environment variables** (plain env vars, not network secrets):
  - `MARKET_AGENT_ANTHROPIC_API_KEY`: your Claude API key.
  - `ARIZE_SPACE_ID`, `ARIZE_API_KEY`, and `ARIZE_TRANSPORT=http`.

Two gotchas:

- **Don't rely on `ANTHROPIC_API_KEY` in the cloud.** It is reserved by Claude Code, so it never reaches the commands the session runs (the session also points `ANTHROPIC_BASE_URL` at its own proxy). The agent reads `MARKET_AGENT_ANTHROPIC_API_KEY` instead and calls `https://api.anthropic.com` directly. It must be a plain env var; stored as a network secret it isn't visible to the script.
- **Env changes only reach new sessions.** After editing the environment, start a new session (or post a new `/market-health`) before testing.

## Reading a trace

In Arize AX, open the `market-health-agent` project and click a trace:

```
market_health_agent            AGENT  question in, report out
├─ beta.messages.create        LLM    1st call: decides which tools to use
├─ get_index_snapshot          TOOL   S&P 500, Nasdaq, Dow, Russell 2000
├─ get_risk_gauges             TOOL   VIX, 10-year yield, dollar, credit
├─ get_sector_performance      TOOL   11 sector ETFs and breadth
└─ beta.messages.create        LLM    2nd call: writes the report
```

- Click a TOOL span to see the exact numbers the model was given. If a report looks wrong, check here first: was the data wrong, or the model?
- Click an LLM span for the prompt, the response, and token counts.
- The AGENT (root) span holds the question and the final report, so it is the quickest place to read a run.

### Why the last LLM span costs about 5x more

The first LLM call is small: the system prompt, the question, and a reply that is just tool calls. The second call re-sends everything, including all the tool results (index, risk and sector JSON), and then writes the full report. More input tokens plus many more output tokens (which are priced higher) make it roughly five times the cost of the first. That is expected. If cost matters, the levers are trimming the tool output or shortening the report, not the first call.
