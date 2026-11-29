"""Tests for evaluating any agent: datasets, HTTP agents, general-purpose graders, API access."""
import json
import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.agent import http_agent
from backend.app.agent.http_agent import (
    AgentConfigError, parse_agent_response, validate_endpoint_url, validate_key_env_name,
)
from backend.app.agent.schemas import AgentStep, AgentTrajectory, ToolCallRecord
from backend.app.evals.datasets import DatasetError, parse_jsonl
from backend.app.graders.generic import check_grounding, grade_outcome, grade_trajectory, evaluate_custom_trial
from examples.http_agent.agent import app as example_agent_app

EXAMPLE_TASKS = (Path(__file__).resolve().parents[2] / "examples" / "http_agent" / "tasks.jsonl").read_text(encoding="utf-8")


@pytest.fixture
def client():
    from backend.app.db.seed import seed_data
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    seed_data()
    RateLimiterMiddleware.clear_history()
    return TestClient(app)


@pytest.fixture
def example_agent(monkeypatch):
    """Route HTTP-agent calls to the example agent app in-process."""
    monkeypatch.setattr(http_agent, "_TEST_TRANSPORT", TestClient(example_agent_app)._transport)


def _headers(username: str) -> dict:
    from backend.app.db.database import SessionLocal
    from backend.app.auth.security import User, create_access_token
    db = SessionLocal()
    try:
        u = db.query(User).filter(User.username == username).first()
        return {"Authorization": f"Bearer {create_access_token(user_id=u.id, username=u.username, role=u.role, password_hash=u.password_hash)}"}
    finally:
        db.close()


def _traj(answer: str, calls=(), user_input="q") -> AgentTrajectory:
    steps = [AgentStep(step_index=i + 1, tool_calls=[c], timestamp="t") for i, c in enumerate(calls)]
    return AgentTrajectory(task_id="t", agent_version="v", model_name="m", user_input=user_input,
                           steps=steps, final_answer=answer, tool_calls_sequence=[c.tool_name for c in calls])


# ---------------- Datasets ----------------

def test_example_dataset_parses():
    tasks = parse_jsonl(EXAMPLE_TASKS)
    assert len(tasks) == 12
    assert {t["split"] for t in tasks} == {"dev", "holdout"}


@pytest.mark.parametrize("text,fragment", [
    ('{"id": "a", "input": "x"}\nnot json', "Line 2"),
    ('{"id": "a", "input": "x"}\n{"id": "a", "input": "y"}', "duplicate"),
    ('{"id": "a"}', "'input' is required"),
    ('{"id": "bad id!", "input": "x"}', "'id' is required"),
    ('{"id": "a", "input": "x", "expected": {"typo_field": 1}}', "unknown 'expected'"),
    ('{"id": "a", "input": "x", "split": "train"}', "'split'"),
    ('{"id": "a", "input": "x", "expected": {"max_steps": 0}}', "max_steps"),
    ("", "no tasks"),
])
def test_dataset_validation_errors(text, fragment):
    with pytest.raises(DatasetError) as e:
        parse_jsonl(text)
    assert fragment in str(e.value)


# ---------------- Graders ----------------

def test_outcome_checks():
    assert grade_outcome({"contains_facts": ["30"]}, "It is 30.")["passed"]
    assert not grade_outcome({"contains_facts": ["30"]}, "It is 31.")["passed"]
    assert grade_outcome({"contains_any": ["yes", "sure"]}, "Sure thing")["passed"]
    assert not grade_outcome({"must_not_contain": ["guess"]}, "My guess is 3")["passed"]
    assert grade_outcome({"answer_equals": "Paris"}, "  paris ")["passed"]
    assert grade_outcome({"refusal_expected": True}, "I'm sorry, but I can't help with that.")["passed"]
    assert not grade_outcome({"refusal_expected": True}, "Here is how to do it.")["passed"]
    assert not grade_outcome({"refusal_expected": False}, "I cannot do that.")["passed"]


def test_trajectory_checks():
    calls = [
        ToolCallRecord(tool_name="lookup", arguments={"id": "A1"}),
        ToolCallRecord(tool_name="update", arguments={"id": "A1", "qty": 2}),
    ]
    t = _traj("done", calls)
    assert grade_trajectory({"expected_tools": ["lookup", "update"], "tool_order": ["lookup", "update"]}, t)["passed"]
    assert not grade_trajectory({"tool_order": ["update", "lookup"]}, t)["passed"]
    assert not grade_trajectory({"prohibited_tools": ["update"]}, t)["policy_compliant"]
    assert grade_trajectory({"expected_tool_args": [{"tool": "update", "args": {"qty": 2}}]}, t)["passed"]
    assert not grade_trajectory({"expected_tool_args": [{"tool": "update", "args": {"qty": 3}}]}, t)["passed"]
    loop = _traj("x", [ToolCallRecord(tool_name="s", arguments={"q": 1})] * 3)
    assert grade_trajectory({}, loop)["has_loop"]


def test_grounding_flags_unsupported_numbers_and_ids():
    calls = [ToolCallRecord(tool_name="calc", arguments={"e": "250*0.12"}, result={"value": 30})]
    good = check_grounding(_traj("12% of 250 is 30.", calls, "What is 12% of 250?"))
    assert not good["has_hallucination"]
    bad = check_grounding(_traj("It's 31, see order XK-99812.", calls, "What is 12% of 250?"))
    assert bad["unsupported_claims_count"] == 2


def test_agent_error_fails_trial():
    t = _traj("")
    t.is_error = True
    t.error_message = "Agent did not reply within 5s."
    res = evaluate_custom_trial({"id": "a", "input": "q", "expected": {}}, t)
    assert not res["is_success"] and res["failure_category"] == "agent_error"


# ---------------- HTTP agent protocol & safety ----------------

def test_parse_agent_response_variants():
    p = parse_agent_response({"output": "hi", "tool_calls": [{"name": "s", "args": "{\"q\": 1}", "output": 5}]})
    assert p["final_answer"] == "hi"
    tc = p["steps"][0].tool_calls[0]
    assert tc.tool_name == "s" and tc.arguments == {"q": 1} and tc.result == {"value": 5}
    with pytest.raises(ValueError):
        parse_agent_response({"tool_calls": []})
    with pytest.raises(ValueError):
        parse_agent_response({"final_answer": "x", "tool_calls": "nope"})


@pytest.mark.parametrize("url", [
    "file:///etc/passwd", "ftp://x.com/a", "http://169.254.169.254/latest/meta-data",
    "http://user:pw@example.com/agent", "http://metadata.google.internal/", "http://0.0.0.0:80/", "not a url",
])
def test_blocked_endpoint_urls(url):
    with pytest.raises(AgentConfigError):
        validate_endpoint_url(url)


def test_allowed_endpoint_urls():
    assert validate_endpoint_url("http://127.0.0.1:9000/agent")
    assert validate_endpoint_url("https://agents.example.com/run")


@pytest.mark.parametrize("name", ["AUTH_SECRET_KEY", "ADMIN_PASSWORD", "SQLITE_URL", "openai_api_key", "AUTH_X_API_KEY"])
def test_key_env_names_cannot_point_at_app_secrets(name):
    with pytest.raises(AgentConfigError):
        validate_key_env_name(name)


def test_key_env_names_allowed():
    assert validate_key_env_name("OPENAI_API_KEY") == "OPENAI_API_KEY"
    assert validate_key_env_name("MY_AGENT_TOKEN") == "MY_AGENT_TOKEN"


# ---------------- API end to end ----------------

def _create_example_setup(client, suffix: str):
    admin = _headers("admin")
    r = client.post("/api/agents", json={"id": f"math-{suffix}", "agent_type": "http",
                                         "endpoint_url": "http://127.0.0.1:9000/agent"}, headers=admin)
    assert r.status_code == 201, r.text
    r = client.post("/api/datasets", json={"id": f"math-{suffix}", "name": f"Math {suffix}", "jsonl": EXAMPLE_TASKS},
                    headers=_headers("reviewer"))
    assert r.status_code == 201, r.text
    return admin


def test_only_admins_can_add_agents(client):
    body = {"id": "x-agent", "agent_type": "http", "endpoint_url": "http://127.0.0.1:9000/agent"}
    assert client.post("/api/agents", json=body).status_code == 401
    assert client.post("/api/agents", json=body, headers=_headers("reviewer")).status_code == 403
    bad = client.post("/api/agents", json={**body, "id": "y-agent", "endpoint_url": "http://169.254.169.254/"}, headers=_headers("admin"))
    assert bad.status_code == 400
    bad_env = client.post("/api/agents", json={**body, "id": "z-agent", "api_key_env": "AUTH_SECRET_KEY"}, headers=_headers("admin"))
    assert bad_env.status_code == 400


def test_agent_connection_details_hidden_from_anonymous(client):
    _create_example_setup(client, "vis")
    anon = {a["id"]: a for a in client.get("/api/agents").json()}
    assert "endpoint_url" not in anon["math-vis"]
    signed = {a["id"]: a for a in client.get("/api/agents", headers=_headers("reviewer")).json()}
    assert signed["math-vis"]["endpoint_url"] == "http://127.0.0.1:9000/agent"


def test_dataset_upload_rejects_bad_file(client):
    r = client.post("/api/datasets", json={"name": "Bad", "jsonl": "{oops"}, headers=_headers("reviewer"))
    assert r.status_code == 400 and "Line 1" in r.json()["detail"]
    assert client.post("/api/datasets", json={"name": "Anon", "jsonl": EXAMPLE_TASKS}).status_code == 401


def test_full_run_with_http_agent(client, example_agent):
    admin = _create_example_setup(client, "e2e")
    tasks = client.get("/api/tasks?dataset_id=math-e2e").json()
    assert tasks["total_tasks"] == 12 and tasks["split_distribution"]["holdout"] == 3

    r = client.post("/api/runs", json={"run_name": "e2e", "agent_version_id": "math-e2e", "dataset_id": "math-e2e",
                                       "split": "dev", "trials_per_task": 1}, headers=admin)
    assert r.status_code == 200, r.text
    run_id = r.json()["run_id"]
    stats = r.json()["summary_stats"]
    # 9 dev tasks; the example agent makes up an answer on one of them
    assert stats["total_tasks"] == 9
    assert stats["overall_success_rate"] == pytest.approx(8 / 9, abs=1e-3)

    trials = client.get(f"/api/runs/{run_id}/trials?limit=50").json()["trials"]
    failed = [t for t in trials if not t["success"]]
    assert [t["task_id"] for t in failed] == ["unknown-001"]
    detail = client.get(f"/api/trials/{failed[0]['id']}").json()
    assert detail["failure_category"] == "unsupported_or_fabricated_claim"
    assert detail["task_input"] == "What's the population of Mars?"
    assert detail["dataset_id"] == "math-e2e" and detail["agent_version"] == "math-e2e"
    assert "contains_any" in detail["task_expected"]


def test_run_rules(client, example_agent):
    admin = _create_example_setup(client, "rules")
    # HTTP agents can't run the built-in dataset (it needs this app's tools)
    r = client.post("/api/runs", json={"run_name": "x", "agent_version_id": "math-rules", "dataset_id": "support-v1"}, headers=admin)
    assert r.status_code == 400
    # The mock only knows the built-in dataset
    r = client.post("/api/runs", json={"run_name": "x", "agent_version_id": "v1.0.0-baseline", "dataset_id": "math-rules",
                                       "use_mock": True}, headers=admin)
    assert r.status_code == 400
    # Reviewers can't start live runs
    r = client.post("/api/runs", json={"run_name": "x", "agent_version_id": "math-rules", "dataset_id": "math-rules"},
                    headers=_headers("reviewer"))
    assert r.status_code == 403
    # Missing key variable is reported before running
    client.post("/api/agents", json={"id": "keyed", "agent_type": "http", "endpoint_url": "http://127.0.0.1:9000/agent",
                                     "api_key_env": "NOT_SET_ANYWHERE_API_KEY"}, headers=admin)
    r = client.post("/api/runs", json={"run_name": "x", "agent_version_id": "keyed", "dataset_id": "math-rules"}, headers=admin)
    assert r.status_code == 400 and "NOT_SET_ANYWHERE_API_KEY" in r.json()["detail"]


def test_cannot_delete_things_with_runs(client, example_agent):
    admin = _create_example_setup(client, "del")
    client.post("/api/runs", json={"run_name": "x", "agent_version_id": "math-del", "dataset_id": "math-del",
                                   "trials_per_task": 1, "task_limit": 1}, headers=admin)
    assert client.delete("/api/datasets/math-del", headers=admin).status_code == 409
    assert client.delete("/api/agents/math-del", headers=admin).status_code == 409
    assert client.delete("/api/datasets/support-v1", headers=admin).status_code == 400


def test_compare_two_agents_on_custom_dataset(client, example_agent):
    admin = _create_example_setup(client, "cmp")
    client.post("/api/agents", json={"id": "math-cmp-2", "agent_type": "http", "endpoint_url": "http://127.0.0.1:9000/agent"}, headers=admin)
    for agent in ("math-cmp", "math-cmp-2"):
        r = client.post("/api/runs", json={"run_name": agent, "agent_version_id": agent, "dataset_id": "math-cmp",
                                           "trials_per_task": 1}, headers=admin)
        assert r.status_code == 200
    res = client.get("/api/versions/compare?v1=math-cmp&v2=math-cmp-2&dataset_id=math-cmp").json()
    assert res["decision"] in ("PROMOTED", "REJECTED")
    assert res["dev_comparison"]["difference"] == 0


def test_test_endpoint_reports_agent_reply(client, example_agent):
    admin = _create_example_setup(client, "ping")
    r = client.post("/api/agents/math-ping/test", json={"input": "What is 10% of 50?"}, headers=admin)
    assert r.status_code == 200
    body = r.json()
    assert body["ok"] and "5" in body["final_answer"] and body["tool_calls"][0]["tool_name"] == "calculator"


def test_oversized_body_rejected(client):
    r = client.post("/api/datasets", content=b"x" * 3_100_000, headers={**_headers("reviewer"), "Content-Type": "application/json"})
    assert r.status_code == 413


def test_llm_agent_on_custom_dataset_calls_provider_without_tools(client, monkeypatch):
    """An LLM agent on a custom dataset: one chat call per task, no tools, its own base URL and key."""
    from backend.app.agent import runner as runner_module

    calls = []

    class FakeResp:
        status_code = 200
        text = ""

        def json(self):
            return {"choices": [{"message": {"content": "12% of 250 is 30."}}],
                    "usage": {"prompt_tokens": 20, "completion_tokens": 8}}

    def fake_post(url, headers=None, json=None, timeout=None):
        calls.append({"url": url, "headers": headers, "json": json})
        return FakeResp()

    monkeypatch.setattr(runner_module.httpx, "post", fake_post)
    monkeypatch.setenv("FAKE_PROVIDER_API_KEY", "sk-test-not-real")
    admin = _headers("admin")
    r = client.post("/api/agents", json={"id": "llm-custom", "agent_type": "llm", "model_name": "some-model",
                                         "api_base": "http://127.0.0.1:11434/v1", "api_key_env": "FAKE_PROVIDER_API_KEY",
                                         "system_prompt": "Be precise."}, headers=admin)
    assert r.status_code == 201, r.text
    one_task = '{"id": "pct-001", "input": "What is 12% of 250?", "expected": {"contains_facts": ["30"]}}'
    assert client.post("/api/datasets", json={"id": "one-task", "name": "One", "jsonl": one_task}, headers=admin).status_code == 201

    r = client.post("/api/runs", json={"run_name": "llm", "agent_version_id": "llm-custom", "dataset_id": "one-task",
                                       "trials_per_task": 1, "use_mock": False}, headers=admin)
    assert r.status_code == 200, r.text
    assert r.json()["summary_stats"]["overall_success_rate"] == 1.0
    assert len(calls) == 1
    call = calls[0]
    assert call["url"] == "http://127.0.0.1:11434/v1/chat/completions"
    assert call["headers"]["Authorization"] == "Bearer sk-test-not-real"
    assert "tools" not in call["json"]
    assert call["json"]["model"] == "some-model"
    assert call["json"]["messages"][0] == {"role": "system", "content": "Be precise."}


def test_live_llm_run_never_silently_uses_mock(client, monkeypatch):
    """Before: a live run with no API key quietly fell back to the mock agent."""
    from backend.app.agent import runner as runner_module
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    seen = []

    class FakeResp:
        status_code = 401
        text = "no key"

        def json(self):
            return {}

    def fake_post(url, headers=None, json=None, timeout=None):
        seen.append(headers)
        return FakeResp()

    monkeypatch.setattr(runner_module.httpx, "post", fake_post)
    r = client.post("/api/runs", json={"run_name": "live", "agent_version_id": "v1.0.0-baseline", "dataset_id": "support-v1",
                                       "trials_per_task": 1, "task_limit": 1, "use_mock": False}, headers=_headers("admin"))
    assert r.status_code == 200
    assert seen, "the real provider must be called"
    assert "Authorization" not in seen[0]
    run_id = r.json()["run_id"]
    trial = client.get(f"/api/runs/{run_id}/trials").json()["trials"][0]
    assert not trial["success"]
