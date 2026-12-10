# Playground, datasets and experiments

The online eval tells you how the live agent is doing. To test a **prompt change** fairly you need the same inputs every time. That is what these three pieces are for:

- **Dataset:** a fixed table of inputs (questions plus the market data the tools returned).
- **Playground:** runs a prompt over every row of a dataset.
- **Experiment:** one saved Playground run, with outputs and eval labels. Compare experiments to see which prompt is better.

## What is set up

- **Dataset `market-health-playground`**, 9 rows taken from real traces. Columns:
  - `question`: what was asked.
  - `today`: the date of the run.
  - `market_data`: the exact JSON the tools returned in that run.
  - `reference_report`: what the live agent wrote, for eyeballing. Not used by the prompt or the evaluator.
  - Rows cover full health checks, tech leadership, credit stress, VIX, breadth, SPX sentiment, and two "is X a good buy" questions.
- **Evaluator `hallucination (dataset)`**: same judge as the online `hallucination` evaluator (Haiku 5.5, factual / hallucinated), but it reads `{question}`, `{market_data}` and `{output}` instead of span attributes, so it works on dataset rows. The online evaluator is unchanged.

## Steps

### 1. Open the Playground with the dataset

Prompt Playground → **Select dataset** → `market-health-playground`. Model: `claude-opus-5-5` (same as the agent). Remove any tools: the data is already in the dataset.

### 2. System message

```
You are a markets analyst who reports on the current health of the US stock market.

The market data below was gathered from your tools. A full health check looks at the major indexes (trend, momentum, distance from highs), risk gauges (VIX, 10-year yield, dollar, high-yield credit), and sector leadership and breadth.

Then write a short report for an informed reader:
1. A one-line verdict: Healthy, Mixed, or Stressed, with the main reason.
2. Three to five bullet points on the evidence, citing the numbers.
3. One line on what would change the verdict.

Base every claim on the market data. If a tool returns an error, say so. This is information, not investment advice.

Market data (JSON from your tools):
{market_data}
```

### 3. User message

```
Today is {today}. {question}
```

The Input Variables panel should show `market_data`, `today` and `question`, matched to dataset columns. If it says "Add prompt variables", a brace is missing.

### 4. Add the evaluator before you click Run

**Add Evaluator** → `hallucination (dataset)`. If asked to map variables: `question` → question, `market_data` → market_data, `output` → the experiment output.

### 5. Run (experiment #1)

Click **Run**. Each row gets a report and a label, saved as an experiment on the dataset.

### 6. Change one thing and run again (experiment #2)

Edit only the system prompt, then **Run** again. Change one thing at a time so you know what made the difference.

### 7. Compare

Datasets → `market-health-playground` → **Experiments** → tick both runs → **Compare**. You see each question with both outputs side by side and the hallucination rate per run. Lower is better. If the new prompt wins, copy it into `SYSTEM_PROMPT` in `agent.py`.

## Results so far

| Run | Prompt change | Hallucination rate |
|---|---|---|
| 1 | Baseline prompt above | 11% (1 of 9) |
| 2 | Added: "Before ranking sectors, sort them by the number you cite and check that every comparison matches the data" | 0% (0 of 9) |

The flagged row in run 1 was "How's the US market today and the sentiment on SPX". The line added in run 2 targets sector comparisons, and with it all 9 rows came back factual. It is a candidate for `SYSTEM_PROMPT` in `agent.py`; 9 rows is a small sample, so confirm on more data or on live traces with the online eval.

## Gotcha: the Evals column stays blank

Attaching the evaluator in Playground saves an eval task, but that task can fail to run on the experiment, leaving the Evals column empty. Add the evaluator **before** clicking Run. If the column is still blank after a minute or two, open the eval task (named like `market-health-playground_hallucination_dataset`) and trigger a run on those experiments manually.
