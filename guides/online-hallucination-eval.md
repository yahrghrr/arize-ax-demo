# Online hallucination eval

An online eval is a task in Arize AX that runs an LLM judge on new traces as they arrive and writes a label (here `factual` or `hallucinated`) next to each span. You set it up once; after that every run is scored without you doing anything.

## What it grades

Each run makes two Claude calls (see [Running the agent](running-the-agent.md#reading-a-trace)). The eval grades the **second `beta.messages.create` LLM span**, because:

- its **input** holds the question plus all the tool results, so the judge sees the real market data, and
- its **output** is the report.

That makes the question "does the report only claim what the data supports?" answerable.

## Setup

1. **Evaluator.** In Arize AX, create a custom template evaluator named `hallucination`.
   - Judge model: `claude-haiku-5-5` (cheap and fast; a judge doesn't need the big model).
   - Labels: `factual`, `hallucinated`.
   - Template variables: `{attributes.input.value}` and `{attributes.output.value}`. They map to the span columns of the same name, so no manual mapping is needed.
   - The prompt asks the judge to compare every number and claim in the output against the input data and answer `hallucinated` if any claim is unsupported.
2. **Task.** Create an online eval task on the `market-health-agent` project with that evaluator.
   - Filter: `attributes.openinference.span.kind = 'LLM'`
   - Sampling: 100%
3. Run the agent a few times, wait for the next batch, then look at the **Evals** column on the LLM spans.

## Gotchas

- **Evals sit on child spans, not the root span.** The filter targets LLM spans, so the label shows on the `beta.messages.create` rows. Expand the trace, or switch the table from traces to spans, to see it.
- **The first LLM span gets scored too.** With this filter both LLM calls are graded. The first one only contains tool calls, so read its label with that in mind, or tighten the filter if it gets noisy.
- **Runs happen in batches.** A run started right after ingest can say "no data matches filter… Task run cancelled". That only means nothing new had arrived yet. Wait for the next batch.
- **Backfill old traces** by running the task on historical data (pick a time range when you run it).
- **Don't use the stock hallucination template as is.** It expects a separate reference text. Without one, it marks everything as hallucinated. That is why this setup uses a custom template that treats the tool results in the input as the reference.
