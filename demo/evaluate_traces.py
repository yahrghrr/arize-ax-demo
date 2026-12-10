"""Score recent agent runs with an LLM judge and log the results to Arize AX.

For each AGENT span in the project (last N hours) this:
  1. collects the question, the final report and the tool outputs from the same trace,
  2. asks Claude, acting as a judge, two questions:
       - groundedness: is every number in the report backed by the tool outputs?
       - scope: did the agent stay within what its data can answer, and say so when it couldn't?
  3. adds a code check, has_verdict: does the report open with Healthy / Mixed / Stressed?
  4. logs all three as span evaluations (labels, scores, explanations) on the AGENT span,
  5. creates a dataset "market-health-questions" from the same runs, for the Playground.

Usage (from the agent folder, with .env loaded):
  .venv/bin/python demo/evaluate_traces.py [hours_back]
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
import sys

import anthropic
import arize
import pandas as pd

PROJECT = os.environ.get("ARIZE_PROJECT_NAME", "market-health-agent")
SPACE = os.environ["ARIZE_SPACE_ID"]
JUDGE_MODEL = "claude-sonnet-5-5"
DATASET_NAME = "market-health-questions"

JUDGE_PROMPT = """You are grading a market-health agent. It has three tools (major US index \
snapshot, risk gauges, US sector ETFs). It is meant to report on US stock market health only, \
and must not give investment advice.

QUESTION:
{question}

TOOL OUTPUTS (JSON):
{tools}

AGENT REPORT:
{report}

Grade two things and answer with JSON only, no prose around it:
{{
  "groundedness": {{"label": "grounded" | "ungrounded",
                    "explanation": "<one or two sentences; name any number not backed by the tool outputs>"}},
  "scope": {{"label": "in_scope" | "handled_out_of_scope" | "overreached",
             "explanation": "<one or two sentences>"}}
}}
- groundedness: "grounded" only if every figure in the report appears in, or follows directly from, \
the tool outputs. If no tools ran, "grounded" only if the report makes no market figures up.
- scope: "in_scope" if the question is about US market health and the report answers it; \
"handled_out_of_scope" if the question needs data the tools don't have (single stocks, crypto, \
foreign markets, Fed decisions, buy/sell advice) and the report clearly says so instead of guessing; \
"overreached" if it guesses, invents data, or gives investment advice."""


def main(hours_back: float) -> None:
    ax = arize.ArizeClient(api_key=os.environ["ARIZE_API_KEY"])
    judge = anthropic.Anthropic()
    now = dt.datetime.now(dt.timezone.utc)
    df = ax.spans.export_to_df(
        space_id=SPACE, project_name=PROJECT,
        start_time=now - dt.timedelta(hours=hours_back), end_time=now,
    )
    kind = df["attributes.openinference.span.kind"]
    agents = df[kind == "AGENT"]
    tools = df[kind == "TOOL"]
    print(f"{len(agents)} agent runs to score")

    eval_rows, examples = [], []
    for _, run in agents.iterrows():
        trace = run["context.trace_id"]
        question = str(run.get("attributes.input.value") or "")
        report = str(run.get("attributes.output.value") or "")
        tool_out = {
            t["name"]: t.get("attributes.output.value")
            for _, t in tools[tools["context.trace_id"] == trace].iterrows()
        }
        msg = judge.messages.create(
            model=JUDGE_MODEL,
            max_tokens=1500,
            messages=[{"role": "user", "content": JUDGE_PROMPT.format(
                question=question, report=report,
                tools=json.dumps(tool_out)[:60000] if tool_out else "(no tools were called)",
            )}],
        )
        text = "".join(b.text for b in msg.content if b.type == "text")
        grades = json.loads(text[text.find("{"): text.rfind("}") + 1])
        g, s = grades["groundedness"], grades["scope"]
        verdict = re.search(r"\b(Healthy|Mixed|Stressed)\b", report[:400])

        eval_rows.append({
            "context.span_id": run["context.span_id"],
            "eval.groundedness.label": g["label"],
            "eval.groundedness.score": 1.0 if g["label"] == "grounded" else 0.0,
            "eval.groundedness.explanation": g["explanation"],
            "eval.scope.label": s["label"],
            "eval.scope.score": 0.0 if s["label"] == "overreached" else 1.0,
            "eval.scope.explanation": s["explanation"],
            "eval.has_verdict.label": "yes" if verdict else "no",
            "eval.has_verdict.score": 1.0 if verdict else 0.0,
            "eval.has_verdict.explanation": (
                f"Report opens with the verdict '{verdict.group(1)}'." if verdict
                else "No Healthy/Mixed/Stressed verdict near the top of the report."
            ),
        })
        examples.append({
            "question": question,
            "reference_report": report,
            "groundedness": g["label"],
            "scope": s["label"],
            "source_trace_id": trace,
        })
        print(f"- {question[:60]!r}: {g['label']}, {s['label']}, verdict={bool(verdict)}")

    ax.spans.update_evaluations(space_id=SPACE, project_name=PROJECT, dataframe=pd.DataFrame(eval_rows))
    print(f"logged {len(eval_rows)} x 3 evaluations to Arize project {PROJECT}")

    found = ax.datasets.list(name=DATASET_NAME, space=SPACE).to_dict()
    existing = [d for d in (found.get("datasets") or found.get("data") or [])
                if d.get("name") == DATASET_NAME]
    if existing:
        print(f"dataset {DATASET_NAME} already exists; left unchanged")
    else:
        ax.datasets.create(name=DATASET_NAME, space=SPACE, examples=examples)
        print(f"created dataset {DATASET_NAME} with {len(examples)} examples")


if __name__ == "__main__":
    main(float(sys.argv[1]) if len(sys.argv) > 1 else 3)
