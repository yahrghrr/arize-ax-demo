---
description: Score recent agent runs with an LLM judge and log the evals to Arize AX
argument-hint: "[hours back, default 3]"
allowed-tools: Bash(set -a:*), Bash(set +a:*), Bash(. ./.env:*), Bash(scripts/setup.sh:*), Bash(.venv/bin/python demo/evaluate_traces.py:*)
---

Run the Arize demo evaluation script from the root of this repository and summarize what it logged.

1. If `.venv/bin/python` is missing, run `scripts/setup.sh` once first.
2. Never print, cat or echo `.env` or any key. Run one command, with `$ARGUMENTS` as the hours-back number if given:
   - With a `.env` file: `set -a && . ./.env && set +a && .venv/bin/python demo/evaluate_traces.py $ARGUMENTS`
   - Without one: `.venv/bin/python demo/evaluate_traces.py $ARGUMENTS`
3. Tell me how many runs were scored, the groundedness / scope / has_verdict results, and whether the "market-health-questions" dataset was created or already existed. If it fails reaching a website, name the blocked host.
