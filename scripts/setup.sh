#!/usr/bin/env bash
# Creates .venv with the agent's dependencies if it isn't there yet.
# Used by the SessionStart hook in .claude/settings.json, so a Claude Code cloud
# session is ready to run without manual steps. On a Mac with .venv already built
# it does nothing.
set -u
cd "$(dirname "$0")/.."
if [ -x .venv/bin/python ] && .venv/bin/python -c "import anthropic, yfinance, arize, pandas" 2>/dev/null; then
  exit 0
fi
echo "[setup] installing the agent's Python dependencies into .venv" >&2
if python3 -m venv .venv 2>/dev/null; then
  .venv/bin/pip install -q --disable-pip-version-check -r requirements.txt >&2 || echo "[setup] pip install failed" >&2
else
  # No venv module on this machine: install for the system Python and point .venv at it.
  python3 -m pip install -q --disable-pip-version-check --break-system-packages -r requirements.txt >&2 \
    || echo "[setup] pip install failed" >&2
  mkdir -p .venv/bin && ln -sf "$(command -v python3)" .venv/bin/python
fi
exit 0
