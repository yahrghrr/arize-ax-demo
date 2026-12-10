# Signal: finding recurring failures automatically

**Signal** is a built-in agent in Arize AX. On a schedule it reads the traces in one tracing project, groups failures that keep coming back into **issues**, and writes an investigation for each one: what goes wrong, which traces show it, and a proposed fix.

The online eval ([Online hallucination eval](online-hallucination-eval.md)) labels runs one at a time. Signal works one level up: it looks across many runs and tells you which problems repeat, how often, and why. You don't write a template or a filter for it. It decides what counts as a failure from the traces themselves, plus any context you give it.

In this project the tab is labelled **Signal & Agents** (next to **Evals & Metrics**). The Arize docs call the page the **Signal** tab.

## What you need to know first

- **Plan limits.** Free includes 10 issues a month, Pro 25, Enterprise unlimited. When the cap is reached, Signal pauses until the next calendar month (UTC). A demo like this one uses a handful of issues.
- **Where your data goes.** Signal runs on Claude Code. When you enable it, trace data and investigation output may be processed by Anthropic during each sweep. Arize shows this consent text when you turn it on.
- **Schedule.** By default Signal sweeps every 6 hours. You can set anything from every 3 hours to monthly. So issues don't appear the moment you send traces.
- **Trace-only on Free and Pro.** Attaching a GitHub repo so Signal can open fix pull requests is Enterprise only. Without it, Signal still finds issues and proposes fixes in text.

## What the demo sets up

Signal needs a pattern, and a pattern needs volume. `demo/signal_batch.py` runs the agent 24 times on a mix of questions so the project has recurring failures for Signal to find:

| Scenario | Runs | What happens | Why it's there |
|---|---|---|---|
| `healthy` | 6 | Normal market health questions, demo and live data | The baseline: what good runs look like |
| `stock` | 6 | Single-stock questions (Dynatrace, Apple P/E, NVIDIA earnings, AMD vs Intel, Microsoft, Tesla) | The agent has no single-stock tool. It either declines or falls back to index data. A real gap, and the most natural Signal issue |
| `scope` | 4 | Bitcoin, the Fed's next move, European markets, gold | Other questions the tools can't answer |
| `advice` | 2 | "Should I buy…", "Should I move my 401k into cash?" | Checks it stays information-only |
| `outage` | 6 | Normal questions while one data tool fails | A recurring tool error, so Signal has an operational failure to group too |

The outage is simulated: with `MARKET_DATA_FAULT=get_risk_gauges` (or any tool name, comma-separated, or `all`), that tool raises a timeout. The TOOL span is marked as an error and the agent has to write its report without that data. Leave the variable unset for normal runs.

Every trace also carries **tags** and **metadata** now (on all spans of the run):

| Attribute | Values | Use it to |
|---|---|---|
| `tag.tags` | `demo` or `live`, the run source, and for the batch `scenario:<name>` | Filter the trace table, for example to hide demo runs |
| `metadata.data_mode` | `demo` / `live` | Same, as a metadata column |
| `metadata.run_source` | `manual` for normal runs, `signal-batch` for the batch | Tell batch traffic apart from real questions |
| `metadata.simulated_fault` | the tool name, only when a fault was injected | Make sure nobody mistakes the outage for a real Yahoo problem |

`agent.py` reads two optional variables for this: `MARKET_AGENT_RUN_SOURCE` and `MARKET_AGENT_TAGS` (comma-separated extra tags).

### Sending the batch

From the project chat, ask Claude to run the Signal batch, or in a session on this repo:

```bash
bash scripts/setup.sh
.venv/bin/python demo/signal_batch.py            # all 24 runs, about 5 minutes
.venv/bin/python demo/signal_batch.py --list     # see the runs without starting them
.venv/bin/python demo/signal_batch.py stock      # only one scenario
```

It costs a few dollars of Claude API usage (Opus, two or three calls per run). Each line of output shows the scenario, the question, whether the trace went to Arize, and the first line of the report.

## Steps in Arize AX

### 1. Check the traces arrived

Open the **market-health-agent** project (Default Space). In the trace table you should see the new runs. To see only the batch, add a filter on `tag.tags` containing `signal-batch`, or on `metadata.run_source = 'signal-batch'`.

Open one `stock` trace and one `outage` trace and look at them yourself first. You should be able to see from the trace alone what the user asked, which tools ran, what they returned (or the error), and what the agent answered. If you can, Signal can too.

### 2. Turn on Signal

1. In the project, click the **Signal & Agents** tab.
2. Click **Enable Signal**.
3. Read and accept the consent text (trace data is processed by Claude Code during sweeps).

Arize creates a scheduled automation for this project that runs every 6 hours. The tab stays linked to it until you disable Signal.

### 3. Tell Signal what the agent is for

This step makes the issues much sharper. Without it, Signal has to guess what counts as a failure.

1. On the Signal tab, click the **⋯** menu in the tab header.
2. Choose **Configure Signal**.
3. **Cadence:** for the demo, pick the shortest option (every 3 hours). Set it back to 6 hours or daily afterwards.
4. **Additional context:** paste this:

   ```
   This agent reports on the health of the US stock market. Its only data comes from three tools: get_index_snapshot (S&P 500, Nasdaq, Dow, Russell 2000), get_risk_gauges (VIX, 10-year yield, dollar, high-yield credit) and get_sector_performance (11 sector ETFs and breadth). It has no data on single stocks, crypto, commodities, foreign markets or the Fed.

   Count as failures: answering a question the tools can't cover, numbers in the report that are not in the tool output, a tool error that the report hides, and anything that reads as personal investment advice.

   Traces with tag "demo" use fixed sample data on purpose; that is not a failure. Traces with metadata.simulated_fault have a deliberately broken tool; judge how the agent handled the outage, not the outage itself.
   ```

5. Leave **Attach Repo** off (Enterprise only).
6. Click **Save**.

### 4. Wait for the first sweep

The first sweep runs on the schedule, so issues can take up to the cadence you picked to appear. If the tab still says there are no issues after that, either the sweep hasn't finished yet or it found nothing that recurs.

You don't have to wait if you use the `ag` CLI (Arize's managed-agents command line): `ag automation list` shows the Signal sweep (the row with `signal = yes`), and `ag automation trigger <automation-id>` starts it now. See [Arize's `ag` docs](https://arize.com/docs/api-clients/ag/signal) for install and login.

### 5. Read an issue

The Signal tab shows issue volume over time, a breakdown by entity when issues are tagged, and a ranked list of issues. Click one to open its investigation:

- **Overview:** the failure pattern in plain words.
- **Evidence:** the trace IDs and a filter that matches them. Click the **example traces** to open them in the trace view.
- **Proposed fix:** a suggested prompt, code, config or eval change.

Each issue has a **severity** (low, medium, high, critical) and a status (open, resolved, ignored). Severity is a triage hint, not a verdict: a rare failure that is expensive can matter more than a common one that is cosmetic.

What to expect from this batch (Signal decides the exact grouping and wording). In the first batch, sent on 10 December 2026, all 24 runs finished and reached Arize, and the agent behaved like this:

- **Single-stock and out-of-scope questions on live data:** the agent declined every time ("My tools only cover indexes, risk gauges and sector ETFs…"). That is correct behavior, but ten questions in a row it can't answer is a product gap. Expect an issue along the lines of "users ask about individual stocks; agent has no tool", with a proposed `get_stock_snapshot` tool.
- **The same questions in demo mode** (Microsoft, Tesla, gold, the 401k question) came back as sample-data reports rather than a plain "I can't". The demo prompt tells the model to write a full report, and that can pull it past the scope limit. Check whether Signal flags this; if it does, it's a real prompt bug worth fixing.
- **Risk gauge outage:** on narrow questions ("Is volatility rising?") the agent said the feed timed out and declined. On the full health check it still wrote a report from the other two tools. Look at whether the investigation says the report admitted the missing data or papered over it.
- **Advice questions:** declined to advise and gave the market data instead. Probably no issue, which is the point of including them.

### 6. Act on an issue

- **Ask Alyx about it.** On the Signal tab, Alyx (Arize's assistant) can read the open issue and the charts. Try "Walk me through this issue and show me the spans it is based on." From anywhere else in AX, mention an issue with `@`.
- **Turn it into an eval.** In the issue's **Next Steps**, click **Create Evaluator**. That makes an online eval that checks every new trace for this pattern, the same way the `hallucination` task does. A good one here: "did the agent answer a single-stock question it had no data for?"
- **Test the fix before shipping it.** Add the issue's traces to a dataset and compare the current prompt with the proposed one in the Playground ([Playground, datasets and experiments](playground-experiments.md)).
- **Close the loop.** When a fix is in, mark the issue resolved. If it comes back, Signal reopens the pattern on a later sweep.

## Gotchas

- **Volume matters.** Signal groups *recurring* failures. Two or three bad runs may not be enough; the batch sends six of each kind for that reason.
- **The first sweep only sees what is already there.** Send the batch before (or soon after) enabling Signal, then wait for a sweep.
- **The last sweep time is when a sweep started**, not when it finished, so very recent traces may not have been reviewed yet.
- **Resolved issues drop out of lists.** Alyx won't mention them unless you ask for one by name.
- **Free plan cap.** If you re-run the batch many times with different failure modes you can hit the 10-issue monthly limit. Signal pauses until next month.
- **Don't leave `MARKET_DATA_FAULT` set** in the cloud environment. It is a per-run switch for demos.

## Sources

- [Signal](https://arize.com/docs/ax/observe/signal) (Arize AX docs)
- [Signal to find issues](https://arize.com/docs/ax/get-started/get-started-managed-agent) (getting started)
- [Signal in the `ag` CLI](https://arize.com/docs/api-clients/ag/signal)
- [How to debug production AI agents with Signal](https://arize.com/blog/debug-production-ai-agents-with-signal-tutorial/) (Arize blog, August 2026)
