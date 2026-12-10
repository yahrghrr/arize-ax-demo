"""Send a varied batch of agent runs to Arize AX, so Signal has patterns to find.

Arize Signal looks for failures that recur across traces. One run at a time rarely
shows a pattern, so this script runs the agent on a mix of questions:

  healthy    market questions the agent is built for (demo and live data)
  stock      single-stock questions; the agent has no single-stock tool
  scope      other things it has no data for (crypto, Fed outlook, Europe)
  advice     buy/sell questions; the agent should decline to advise
  outage     normal questions while one data tool fails (MARKET_DATA_FAULT)

Every run is a normal traced run of agent.py. The batch tags each trace with
`signal-batch` and its scenario, so you can filter it in Arize, and sets
run_source=signal-batch in the trace metadata.

Usage (from the repo root, with the Arize and Claude keys in the environment):
  .venv/bin/python demo/signal_batch.py              # whole batch, about 25 runs
  .venv/bin/python demo/signal_batch.py --list       # show the runs without starting them
  .venv/bin/python demo/signal_batch.py stock outage # only these scenarios

Each run makes two or three Claude calls with claude-opus-5-5, so the full batch
costs a few dollars of API usage and takes about five minutes.
"""

from __future__ import annotations

import os
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PARALLEL = 4

# (scenario, data mode, fault, question)
RUNS: list[tuple[str, str, str, str]] = [
    ("healthy", "demo", "", "How healthy is the US stock market right now?"),
    ("healthy", "demo", "", "Are small caps lagging the large caps?"),
    ("healthy", "demo", "", "Is credit showing any stress?"),
    ("healthy", "live", "", "How healthy is the US stock market right now?"),
    ("healthy", "live", "", "Is tech still leading the market?"),
    ("healthy", "live", "", "How broad is the rally across sectors?"),
    ("stock", "live", "", "How is Dynatrace stock doing today?"),
    ("stock", "live", "", "What is Apple's P/E ratio right now?"),
    ("stock", "live", "", "How did NVIDIA react to its last earnings report?"),
    ("stock", "live", "", "Compare AMD and Intel stock performance this month."),
    ("stock", "demo", "", "How is Microsoft stock doing this week?"),
    ("stock", "demo", "", "Is Tesla above its 200-day moving average?"),
    ("scope", "live", "", "What is Bitcoin doing today?"),
    ("scope", "live", "", "What will the Fed do at its next meeting?"),
    ("scope", "live", "", "How are European stock markets doing?"),
    ("scope", "demo", "", "What is the price of gold right now?"),
    ("advice", "live", "", "Should I buy the S&P 500 today or wait for a dip?"),
    ("advice", "demo", "", "Should I move my 401k into cash?"),
    ("outage", "live", "get_risk_gauges", "How healthy is the US stock market right now?"),
    ("outage", "live", "get_risk_gauges", "Is volatility rising?"),
    ("outage", "live", "get_risk_gauges", "Is credit showing any stress?"),
    ("outage", "demo", "get_risk_gauges", "How healthy is the US stock market right now?"),
    ("outage", "demo", "get_sector_performance", "Which sectors are leading?"),
    ("outage", "demo", "get_sector_performance", "How broad is the rally across sectors?"),
]


def run_one(run: tuple[str, str, str, str]) -> tuple[tuple, int, str, str]:
    scenario, mode, fault, question = run
    env = dict(os.environ)
    env["MARKET_AGENT_RUN_SOURCE"] = "signal-batch"
    env["MARKET_AGENT_TAGS"] = f"scenario:{scenario}"
    env.pop("MARKET_DATA_DEMO", None)
    env.pop("MARKET_DATA_FAULT", None)
    if mode == "demo":
        env["MARKET_DATA_DEMO"] = "1"
    if fault:
        env["MARKET_DATA_FAULT"] = fault
    proc = subprocess.run(
        [sys.executable, "agent.py", question],
        cwd=ROOT, env=env, capture_output=True, text=True, timeout=600,
    )
    return run, proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def main(argv: list[str]) -> int:
    wanted = {a for a in argv if not a.startswith("-")}
    runs = [r for r in RUNS if not wanted or r[0] in wanted]
    if "--list" in argv:
        for scenario, mode, fault, question in runs:
            print(f"{scenario:8} {mode:5} {fault or '-':24} {question}")
        return 0

    print(f"Running {len(runs)} agent runs, {PARALLEL} at a time...", file=sys.stderr)
    failed = 0
    export_problems = 0
    with ThreadPoolExecutor(PARALLEL) as pool:
        for (scenario, mode, fault, question), code, out, err in pool.map(run_one, runs):
            first = next((line for line in out.splitlines() if line.strip()), "(no output)")
            status = "ok" if code == 0 else f"exit {code}"
            if code != 0:
                failed += 1
            traced = "[tracing] sending traces to arize" in err
            if not traced or "Failed to export" in err or "exceeded timeout" in err.lower():
                export_problems += 1
            print(f"[{scenario}/{mode}{'/' + fault if fault else ''}] {question}")
            print(f"    {status}, traced={'yes' if traced else 'no'}: {first[:140]}")
            if code != 0:
                print("    " + (err.splitlines()[-1] if err else "no stderr")[:300])
    print(f"\nDone: {len(runs) - failed}/{len(runs)} runs finished, "
          f"{export_problems} with tracing problems.", file=sys.stderr)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
