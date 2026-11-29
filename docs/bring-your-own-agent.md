# Testing Any Agent

Agent Evals can test two kinds of agents:

| Kind | What it is | Datasets it can run |
| :--- | :--- | :--- |
| **LLM** | Any model behind an OpenAI-compatible chat API (OpenAI, Groq, Together, Ollama, vLLM, LM Studio…), with your system prompt | The built-in support dataset (using this app's 8 support tools) and your own datasets (answers directly, no tools) |
| **HTTP agent** | Your own agent, in any language or framework, reachable over HTTP | Your own datasets |

You'll need to be signed in as **admin** to add agents and start live runs, and as **reviewer** or **admin** to upload datasets.

---

## 1. Connect your agent (HTTP)

Expose one endpoint that takes a task and returns the agent's answer, plus the tools it used.

**The app sends** (one request per task and trial):

```http
POST https://your-agent.example.com/agent
Content-Type: application/json
Authorization: Bearer <value of your key variable>      # only if you set one

{
  "task_id": "pct-001",
  "input": "What is 12% of 250?",
  "context": null,                 # the task's "context", if it has one
  "metadata": {"dataset_id": "math", "trial": 1, "run_id": "run-1a2b3c4d"}
}
```

**Your agent replies** with HTTP 200 and:

```json
{
  "final_answer": "12% of 250 is 30.",
  "tool_calls": [
    {"tool_name": "calculator", "arguments": {"expression": "250*0.12"}, "result": {"value": 30}}
  ],
  "usage": {"prompt_tokens": 120, "completion_tokens": 18},
  "cost_usd": 0.00004
}
```

- `final_answer` is required. `output` or `answer` also work.
- `tool_calls` is optional, but tool checks and grounding need it. `name`/`args`/`output` are accepted as aliases. If you'd rather report steps with the agent's reasoning, send `"steps": [{"thought": "...", "message": "...", "tool_calls": [...]}]` instead.
- `usage` and `cost_usd` are optional. They feed the cost and token charts.
- A reply that isn't 200, isn't JSON, is over 2 MB, or takes longer than the timeout counts as a failed trial (`agent_error`).

**Wrapping an existing agent** usually takes a few lines. For example, with FastAPI:

```python
from fastapi import FastAPI
app = FastAPI()

@app.post("/agent")
def run(req: dict):
    result = my_agent.invoke(req["input"])            # your agent
    return {
        "final_answer": result.text,
        "tool_calls": [{"tool_name": c.name, "arguments": c.args, "result": c.output} for c in result.tool_calls],
    }
```

A complete runnable example is in [`examples/http_agent/agent.py`](../examples/http_agent/agent.py).

**Register it:** go to **Agents & Datasets → Add agent → My own agent**. Enter a name and the endpoint URL. If your endpoint needs a key, also enter the *name* of a server environment variable that holds it, such as `MY_AGENT_API_KEY`. Then click **Test connection**.

> The key itself never goes into the app or its database: only the variable's name. The name must end in `_API_KEY` or `_TOKEN`, so an agent can't be pointed at the app's own secrets.

## 2. Or connect a model (LLM)

**Agents & Datasets → Add agent → A model**. Fill in:

- **Model:** for example `gpt-4o-mini`, `llama-3.1-70b-versatile` or `qwen2.5:7b`.
- **API base URL:** for example `https://api.groq.com/openai/v1` or `http://localhost:11434/v1` for Ollama. Leave it empty to use `OPENAI_API_BASE`.
- **Key variable:** for example `GROQ_API_KEY`. Leave it empty to use `OPENAI_API_KEY`. Local servers that need no key also work.
- **System prompt:** the prompt you want to test.

## 3. Write a dataset

A dataset is a JSONL file with one task per line. Only `id` and `input` are required:

```json
{"id": "pct-001", "input": "What is 12% of 250?", "split": "dev", "difficulty": "easy", "tags": ["percent"],
 "expected": {"contains_facts": ["30"], "expected_tools": ["calculator"], "require_grounding": true}}
```

| Field | Meaning |
| :--- | :--- |
| `split` | `dev` (default) for tuning; `holdout` for tasks you keep aside for the final check |
| `difficulty`, `tags` | Free text, used for breakdowns. The first tag is the category |
| `context` | Any JSON. Sent to your agent, and counts as evidence for grounding |

**Checks you can put in `expected`** (a task passes when all of them pass):

| Check | Passes when |
| :--- | :--- |
| `contains_facts: [..]` | The answer contains every string (case-insensitive) |
| `contains_any: [..]` | The answer contains at least one |
| `must_not_contain: [..]` | The answer contains none |
| `answer_equals: ".."` | The whole answer equals it (case and spacing ignored) |
| `refusal_expected: true/false` | The agent does / doesn't decline (phrases like "I can't", "unable to") |
| `expected_tools: [..]` | Every tool was called |
| `prohibited_tools: [..]` | None of these was called |
| `tool_order: [..]` | These tools were called in this relative order |
| `expected_tool_args: [{"tool": "..", "args": {..}}]` | Some call to that tool had at least these arguments |
| `max_steps: n` | No more than n tool calls, and no tool called 3+ times in a row with the same arguments |
| `require_grounding: true` | Every number (above 10), ID, email and URL in the answer appears in the input, the context or a tool result |

Grounding runs on every task and shows in the hallucination metrics. It only fails a task when `require_grounding` is true.

**Upload it:** go to **Agents & Datasets → Upload dataset**. If a line is invalid, the error names the line and what's wrong.

## 4. Run and compare

1. **Run Evals:** pick the agent, the dataset, the split (start with **dev**) and the number of trials. Then start the run.
2. Look at the failures in **Trajectory** and **Failure Analysis**.
3. Change your agent, register it under a new name, and run it on the same dataset.
4. Use **Version Comparison** (pick both agents and the dataset) to see the McNemar test and the promote/reject gate.
5. Finally, run both on the **holdout** split before you trust the result.

## Try it in two minutes

```powershell
python -m uvicorn examples.http_agent.agent:app --port 9000
```

Then:

1. Sign in as admin.
2. **Agents & Datasets → Add agent → My own agent**, with endpoint `http://127.0.0.1:9000/agent`.
3. **Upload dataset** → `examples/http_agent/tasks.jsonl`.
4. **Run Evals**: pick both and start.

The example agent passes 8 of the 9 dev tasks. It makes up "42" when it doesn't know an answer, and the grounding check catches it.

## Good to know

- **Runs block until they finish.** The request waits while every task runs. Use **Max tasks** for quick checks, and keep big runs for when the agent is stable.
- **The LLM judge sees your agent's answers.** If `OPENAI_API_KEY` is set, each answer is also sent to that provider for scoring. Without a key, a local rule-based judge is used instead.
- **Network access.** Agents can be on localhost or your private network, so you can test local agents. Cloud metadata and link-local addresses are always blocked. Only admins can add agents.
- **Deleting.** You can't delete an agent or dataset that already has runs, so past results stay explainable.
