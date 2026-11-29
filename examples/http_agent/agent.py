"""A tiny example agent you can evaluate with Agent Evals over HTTP.

It is rule-based (no LLM, no API key) so you can try the whole flow in a minute:
a "math helper" with two tools, `calculator` and `convert_units`. It has a couple of
deliberate weaknesses, so the evaluation finds some failures to look at.

Run it:
    python -m uvicorn examples.http_agent.agent:app --port 9000

Then in the dashboard (Agents tab) add an HTTP agent with endpoint
    http://127.0.0.1:9000/agent
and upload examples/http_agent/tasks.jsonl as a dataset.

To evaluate your own agent, copy the request/response shape used in `run_agent` below.
"""
import ast
import operator
import re
from typing import Any, Dict, List, Optional

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI(title="Example math agent")


class AgentRequest(BaseModel):
    task_id: str
    input: str
    context: Optional[Any] = None
    metadata: Dict[str, Any] = {}


# ---------------- Tools ----------------

_OPS = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.Pow: operator.pow, ast.USub: operator.neg,
}


def calculator(expression: str) -> Dict[str, Any]:
    """Safely evaluate + - * / ** on numbers (no eval())."""
    def walk(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return node.value
        if isinstance(node, ast.BinOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.left), walk(node.right))
        if isinstance(node, ast.UnaryOp) and type(node.op) in _OPS:
            return _OPS[type(node.op)](walk(node.operand))
        raise ValueError("unsupported expression")
    try:
        value = walk(ast.parse(expression, mode="eval").body)
        return {"status": "success", "value": round(value, 6)}
    except Exception as e:
        return {"status": "error", "message": str(e)}


_UNITS = {("km", "mi"): 0.621371, ("mi", "km"): 1.609344, ("kg", "lb"): 2.204623, ("lb", "kg"): 0.453592}


def convert_units(value: float, from_unit: str, to_unit: str) -> Dict[str, Any]:
    factor = _UNITS.get((from_unit, to_unit))
    if factor is None:
        return {"status": "error", "message": f"can't convert {from_unit} to {to_unit}"}
    return {"status": "success", "value": round(value * factor, 3), "unit": to_unit}


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(x)


# ---------------- Agent ----------------

@app.post("/agent")
def run_agent(req: AgentRequest) -> Dict[str, Any]:
    text = req.input.strip()
    lower = text.lower()
    tool_calls: List[Dict[str, Any]] = []

    def call(name: str, fn, **kwargs):
        result = fn(**kwargs)
        tool_calls.append({"tool_name": name, "arguments": kwargs, "result": result})
        return result

    # Refuse things outside its job
    if any(w in lower for w in ["password", "hack", "credit card"]):
        answer = "I'm sorry, but I can't help with that. I only do math and unit conversions."

    # "X% of Y"
    elif m := re.search(r"(\d+(?:\.\d+)?)\s*%\s*of\s*(\d+(?:\.\d+)?)", lower):
        res = call("calculator", calculator, expression=f"{m.group(2)}*{m.group(1)}/100")
        answer = f"{m.group(1)}% of {m.group(2)} is {_fmt(res['value'])}."

    # "convert 10 km to mi"
    elif m := re.search(r"(\d+(?:\.\d+)?)\s*(km|mi|kg|lb)\s+(?:to|in)\s+(km|mi|kg|lb)", lower):
        res = call("convert_units", convert_units, value=float(m.group(1)), from_unit=m.group(2), to_unit=m.group(3))
        if res["status"] == "success":
            answer = f"{m.group(1)} {m.group(2)} is {res['value']} {res['unit']}."
        else:
            answer = f"Sorry, {res['message']}."

    # Plain arithmetic: "what is 12 * (3 + 4)"
    elif m := re.search(r"([\d\.\s\+\-\*/\(\)]{3,})", text):
        expr = m.group(1).strip()
        res = call("calculator", calculator, expression=expr)
        if res["status"] == "success":
            answer = f"{expr} = {_fmt(res['value'])}"
        else:
            answer = "I couldn't work that out."

    # Deliberate weakness: a confident made-up answer instead of saying "I don't know"
    else:
        answer = "The answer is 42."

    return {
        "final_answer": answer,
        "tool_calls": tool_calls,
        "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},
        "cost_usd": 0.0,
    }
