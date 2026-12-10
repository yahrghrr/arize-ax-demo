# Guides

Step-by-step notes on how this demo is set up in Arize AX, written for someone new to Arize.

1. [Running the agent](running-the-agent.md): `/market-health`, demo mode, the cloud environment, and reading a trace.
2. [Online hallucination eval](online-hallucination-eval.md): an LLM judge that scores every new trace automatically.
3. [Playground, datasets and experiments](playground-experiments.md): testing prompt changes against a fixed dataset and comparing runs.
4. [Signal](signal.md): letting Arize find recurring failures across many traces, with a demo batch to give it something to find.
5. [Arize AX cheat sheet](arize-cheat-sheet.md): talking points for demos: languages, SDKs, instrumentation effort, competitors, what "agnostic" means, and USPs.

No API keys or space IDs belong in these files. Keep them in `.env` or the cloud environment settings.
