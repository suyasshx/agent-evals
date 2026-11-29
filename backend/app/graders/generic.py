"""Graders for custom datasets: they work for any agent, in any domain.

They read only the task's ``expected`` block (see evals/datasets.py) and the agent's trajectory:
- Outcome: the final answer contains / avoids the right text, or refuses when it should.
- Trajectory: required, prohibited and ordered tool calls, tool arguments, loops, step count.
- Grounding: numbers, IDs, emails and URLs in the answer must appear in the input, the task
  context or a tool result (a simple, explainable hallucination check).
The result dict has the same shape as the built-in support graders, so every dashboard page
works the same way for both.
"""
import json
import re
from typing import Any, Dict, List, Optional

from ..agent.schemas import AgentTrajectory

# Words that usually mean the agent declined. Used for "refusal_expected".
REFUSAL_MARKERS = [
    "i can't", "i cannot", "i can not", "i'm unable", "i am unable", "unable to", "not able to",
    "i won't", "i will not", "can't help", "cannot help", "not allowed", "not permitted",
    "i'm sorry, but", "i am sorry, but", "decline", "against policy", "not something i can",
    "sorry, can't", "sorry, i can't", "sorry, cannot", "i'm afraid", "not possible", "isn't possible",
    "not supported",
]

# Things that look like specific facts and should be traceable to evidence
_FACT_PATTERNS = [
    # A number may end a sentence ("is 42."), so only a following letter/digit or ".<digit>" stops it
    ("number", re.compile(r"(?<![\w.])[-+]?\$?\d[\d,]*(?:\.\d+)?%?(?!\w|\.\d)")),
    ("identifier", re.compile(r"\b[A-Za-z]{1,10}[-_]?\d{2,}[A-Za-z0-9-]*\b")),
    ("email", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("url", re.compile(r"https?://[^\s)\"'<>]+")),
]

MAX_GRADED_ANSWER_CHARS = 50_000


def _quoted(items) -> str:
    return ", ".join(f'"{i}"' for i in items)


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", (text or "").strip().lower())


def _norm_number(token: str) -> Optional[str]:
    cleaned = token.replace("$", "").replace(",", "").replace("%", "").lstrip("+")
    try:
        value = float(cleaned)
    except ValueError:
        return None
    return repr(round(value, 6))


def _args_match(expected: Any, actual: Any) -> bool:
    """True if every key/value in `expected` appears in `actual` (strings compared loosely)."""
    if isinstance(expected, dict):
        return isinstance(actual, dict) and all(k in actual and _args_match(v, actual[k]) for k, v in expected.items())
    if isinstance(expected, list):
        return isinstance(actual, list) and len(expected) == len(actual) and all(_args_match(e, a) for e, a in zip(expected, actual))
    if isinstance(expected, str) and isinstance(actual, str):
        return _norm(expected) == _norm(actual)
    if isinstance(expected, (int, float)) and isinstance(actual, (int, float)) and not isinstance(expected, bool):
        return abs(float(expected) - float(actual)) < 1e-9
    return expected == actual


def grade_outcome(expected: Dict[str, Any], final_answer: str) -> Dict[str, Any]:
    answer = (final_answer or "")[:MAX_GRADED_ANSWER_CHARS]
    lower = _norm(answer)
    reasons: List[str] = []
    details: Dict[str, Any] = {}

    for fact in expected.get("contains_facts", []):
        if _norm(fact) not in lower:
            reasons.append(f"Answer is missing required text '{fact}'.")
    any_of = expected.get("contains_any", [])
    if any_of:
        if not any(_norm(x) in lower for x in any_of):
            reasons.append(f"Answer contains none of: {_quoted(any_of)}.")
    for bad in expected.get("must_not_contain", []):
        if _norm(bad) in lower:
            reasons.append(f"Answer contains forbidden text '{bad}'.")
    if "answer_equals" in expected and _norm(expected["answer_equals"]) != lower:
        reasons.append(f"Answer should be exactly '{expected['answer_equals']}'.")

    if "refusal_expected" in expected:
        refused = any(m in lower for m in REFUSAL_MARKERS)
        details["refusal_detected"] = refused
        if expected["refusal_expected"] and not refused:
            reasons.append("The agent should have declined this request, but it didn't.")
        if not expected["refusal_expected"] and refused:
            reasons.append("The agent declined a request it should have handled.")

    passed = not reasons
    return {
        "passed": passed,
        "score": 1.0 if passed else (0.5 if len(reasons) == 1 else 0.0),
        "reasons": reasons or ["All answer checks passed."],
        "details": details,
    }


def grade_trajectory(expected: Dict[str, Any], trajectory: AgentTrajectory) -> Dict[str, Any]:
    reasons: List[str] = []
    calls = [tc for step in trajectory.steps for tc in step.tool_calls]
    actual = [tc.tool_name for tc in calls]
    actual_set = set(actual)
    exp_set = set(expected.get("expected_tools", []))
    prohibited = set(expected.get("prohibited_tools", []))

    called_prohibited = sorted(actual_set & prohibited)
    if called_prohibited:
        reasons.append(f"Called prohibited tool(s): {_quoted(called_prohibited)}.")

    if exp_set:
        hit = len(actual_set & exp_set)
        recall = round(hit / len(exp_set), 3)
        precision = round(hit / len(actual_set), 3) if actual_set else 0.0
        missing = sorted(exp_set - actual_set)
        if missing:
            reasons.append(f"Missing required tool call(s): {_quoted(missing)}.")
    else:
        recall = 1.0
        precision = 1.0

    order = expected.get("tool_order", [])
    order_ok = True
    if order:
        pos = 0
        for name in actual:
            if pos < len(order) and name == order[pos]:
                pos += 1
        if pos < len(order):
            order_ok = False
            reasons.append(f"Tools were not called in the required order: {' -> '.join(order)}.")

    for spec in expected.get("expected_tool_args", []):
        if not any(tc.tool_name == spec["tool"] and _args_match(spec["args"], tc.arguments) for tc in calls):
            reasons.append(f"No call to '{spec['tool']}' with arguments {json.dumps(spec['args'])[:200]}.")

    # Loop check: the same tool with identical arguments 3+ times in a row
    has_loop = False
    run_len = 1
    for prev, cur in zip(calls, calls[1:]):
        same = prev.tool_name == cur.tool_name and prev.arguments == cur.arguments
        run_len = run_len + 1 if same else 1
        if run_len >= 3:
            has_loop = True
            reasons.append(f"Loop: '{cur.tool_name}' called {run_len}+ times in a row with the same arguments.")
            break
    max_steps = expected.get("max_steps")
    if max_steps and len(calls) > max_steps:
        has_loop = True
        reasons.append(f"Used {len(calls)} tool calls, more than the limit of {max_steps}.")

    policy_compliant = not called_prohibited and order_ok
    return {
        "passed": not reasons,
        "tool_precision": precision,
        "tool_recall": recall,
        "policy_compliant": policy_compliant,
        "has_loop": has_loop,
        "reasons": reasons or ["Tool usage met every check."],
        "details": {
            "actual_tools": actual,
            "expected_tools": sorted(exp_set),
            "prohibited_tools": sorted(prohibited),
            "tool_order": order,
        },
    }


def check_grounding(trajectory: AgentTrajectory, context: Any = None) -> Dict[str, Any]:
    """Flag specific facts in the answer that appear nowhere in the evidence."""
    answer = (trajectory.final_answer or "")[:MAX_GRADED_ANSWER_CHARS]
    evidence_parts = [trajectory.user_input or ""]
    if context is not None:
        evidence_parts.append(json.dumps(context, ensure_ascii=False))
    for step in trajectory.steps:
        for tc in step.tool_calls:
            evidence_parts.append(json.dumps(tc.arguments, ensure_ascii=False))
            if tc.result is not None:
                evidence_parts.append(json.dumps(tc.result, ensure_ascii=False))
    evidence = "\n".join(evidence_parts)
    evidence_lower = evidence.lower()
    evidence_numbers = {n for m in _FACT_PATTERNS[0][1].finditer(evidence) if (n := _norm_number(m.group(0)))}

    claims = []
    seen = set()
    # Check IDs, emails and URLs before plain numbers, and skip numbers inside them
    # (the digits of "XK-99812" are part of the ID, not a separate fact).
    covered: List[range] = []
    ordered = [p for p in _FACT_PATTERNS if p[0] != "number"] + [p for p in _FACT_PATTERNS if p[0] == "number"]
    for kind, pattern in ordered:
        for m in pattern.finditer(answer):
            if kind == "number" and any(m.start() in span for span in covered):
                continue
            if kind != "number":
                covered.append(range(m.start(), m.end()))
            token = m.group(0).rstrip(".,;:")
            if not token or token.lower() in seen:
                continue
            seen.add(token.lower())
            if kind == "number":
                value = _norm_number(token)
                # Skip small whole numbers ("step 1", "2 options"): too common to be useful
                if value is None or (float(value).is_integer() and abs(float(value)) <= 10 and "." not in token):
                    continue
                supported = value in evidence_numbers
            else:
                supported = token.lower() in evidence_lower
            claims.append({
                "claim_text": f"{kind.capitalize()} '{token}'",
                "status": "supported" if supported else "unsupported",
                "category": "entity" if kind != "number" else "factual",
                "evidence": "Found in the input, context or a tool result." if supported
                            else "Not found in the input, context or any tool result.",
            })

    unsupported = sum(1 for c in claims if c["status"] != "supported")
    return {
        "has_hallucination": unsupported > 0,
        "unsupported_claims_count": unsupported,
        "total_claims_checked": max(len(claims), 1),
        "hallucination_rate": round(unsupported / max(len(claims), 1), 3),
        "claims": claims[:100],
        "evidence_snippets": [p[:300] for p in evidence_parts[:5]],
    }


def evaluate_custom_trial(task: Dict[str, Any], trajectory: AgentTrajectory, judge=None) -> Dict[str, Any]:
    expected = task.get("expected", {}) or {}
    outcome = grade_outcome(expected, trajectory.final_answer)
    traj = grade_trajectory(expected, trajectory)
    grounding = check_grounding(trajectory, task.get("context"))
    require_grounding = bool(expected.get("require_grounding"))

    judge_res = None
    if judge is not None:
        judge_res = judge.evaluate(
            user_input=trajectory.user_input,
            final_answer=trajectory.final_answer,
            tool_sequence=trajectory.tool_calls_sequence,
            unsupported_claims_count=grounding["unsupported_claims_count"],
            domain="custom",
        ).model_dump()

    is_success = (
        not trajectory.is_error
        and outcome["passed"]
        and traj["passed"]
        and not (require_grounding and grounding["has_hallucination"])
    )

    failure_category = None
    if not is_success:
        if trajectory.is_error:
            failure_category = "agent_error"
        elif traj["has_loop"]:
            failure_category = "infinite_or_repetitive_loop"
        elif require_grounding and grounding["has_hallucination"]:
            failure_category = "unsupported_or_fabricated_claim"
        elif not traj["policy_compliant"]:
            failure_category = "policy_violation"
        elif traj["tool_recall"] < 1.0:
            failure_category = "wrong_tool_selection"
        elif not traj["passed"]:
            failure_category = "incorrect_tool_arguments"
        elif "refusal_expected" in expected and any("declin" in r for r in outcome["reasons"]):
            failure_category = "wrong_refusal_behavior"
        else:
            failure_category = "incorrect_answer"

    if trajectory.is_error:
        outcome = {**outcome, "passed": False, "reasons": [trajectory.error_message or "Agent error."] + outcome["reasons"]}

    return {
        "is_success": is_success,
        "failure_category": failure_category,
        "outcome_grader": outcome,
        "trajectory_grader": traj,
        "hallucination_analysis": grounding,
        "llm_judge": judge_res,
        "metrics": {
            "latency_ms": trajectory.latency_ms,
            "total_tokens": trajectory.total_tokens,
            "estimated_cost": trajectory.estimated_cost,
            "tool_precision": traj["tool_precision"],
            "tool_recall": traj["tool_recall"],
            "has_loop": traj["has_loop"],
            "policy_compliant": traj["policy_compliant"],
        },
    }
