---
description: Run the US market health agent and show its report (traced to Arize)
argument-hint: "[demo] [optional question, e.g. Is tech leading the market?]"
allowed-tools: Bash(set -a:*), Bash(set +a:*), Bash(. ./.env:*), Bash(test -f .env:*), Bash(scripts/setup.sh:*), Bash(.venv/bin/python agent.py:*), Bash(MARKET_DATA_DEMO=1 .venv/bin/python agent.py:*)
---

Run the market health agent from the root of this repository and show me its report. This works the same on my Mac and in a Claude Code cloud session.

Arguments: `$ARGUMENTS`

1. If the first word of the arguments is `demo` (any case), drop it and use demo mode (sample data, no Yahoo access). The rest, if any, is the question.
2. If `.venv/bin/python` is missing, run `scripts/setup.sh` once first.
3. Keys come from `.env` on my Mac, or from the cloud environment's variables in a cloud session. Never print, cat or echo `.env` or any key. Run one command, passing the question (if any) as one double-quoted argument:
   - With a `.env` file: `set -a && . ./.env && set +a && .venv/bin/python agent.py "<question>"`
   - Without one: `.venv/bin/python agent.py "<question>"`
   - In demo mode, put `MARKET_DATA_DEMO=1 ` right before `.venv/bin/python`. With no question, leave off the quoted argument.
4. If it fails on a missing key, tell me which variable is missing (by name only). If it fails with a 403 or a connection error to a website, tell me which host was blocked so I can add it to the environment's allowed domains.
5. Show the report exactly as printed. Then add one line saying where the trace went, from the `[tracing]` line on stderr (or that tracing is off if there is none). In demo mode, also say the numbers are sample data.
