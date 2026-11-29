"""Call your own agent over HTTP.

For each task the app sends::

    POST <endpoint_url>
    Authorization: Bearer <value of the agent's api_key_env>   (only if one is configured)
    {"task_id": "...", "input": "...", "context": {...} or null,
     "metadata": {"dataset_id": "...", "trial": 1}}

and expects a JSON reply::

    {
      "final_answer": "...",                     # required ("output" or "answer" also accepted)
      "tool_calls": [                             # optional: the tools your agent used, in order
        {"tool_name": "search", "arguments": {...}, "result": {...}, "error": null}
      ],
      "steps": [                                  # optional alternative to tool_calls
        {"thought": "...", "message": "...", "tool_calls": [...]}
      ],
      "usage": {"prompt_tokens": 0, "completion_tokens": 0, "total_tokens": 0},   # optional
      "cost_usd": 0.0                              # optional
    }

See docs/bring-your-own-agent.md for a full example.
"""
import ipaddress
import json
import logging
import re
import socket
import time
import os
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlsplit

import httpx

from .schemas import AgentStep, AgentTrajectory, ToolCallRecord

logger = logging.getLogger("agent_evals.http_agent")

MAX_RESPONSE_BYTES = 2_000_000
MAX_TIMEOUT_SECONDS = 300
MAX_TOOL_CALLS = 200

# Set by tests to route requests to an in-process app instead of the network.
_TEST_TRANSPORT: Optional[httpx.BaseTransport] = None

# Env var names an agent may read its key from. Restricting the name means an agent config
# can't be pointed at the app's own secrets (AUTH_SECRET_KEY, *_PASSWORD, ...) to send them
# to an endpoint.
KEY_ENV_PATTERN = re.compile(r"^[A-Z][A-Z0-9_]{0,62}(_API_KEY|_TOKEN)$")

_BLOCKED_HOSTNAMES = {"metadata.google.internal", "metadata", "instance-data"}


class AgentConfigError(ValueError):
    pass


def validate_key_env_name(name: Optional[str]) -> Optional[str]:
    if name is None or name == "":
        return None
    if not KEY_ENV_PATTERN.match(name) or name.startswith("AUTH_"):
        raise AgentConfigError(
            "The key variable name must be uppercase and end in _API_KEY or _TOKEN (for example MY_AGENT_API_KEY)."
        )
    return name


def _is_forbidden_ip(ip: ipaddress._BaseAddress) -> bool:
    # Link-local covers cloud metadata services (169.254.169.254, fe80::/10). Unspecified and
    # multicast addresses are never valid targets. Loopback and private ranges stay allowed so
    # you can test agents running on your own machine or network.
    return ip.is_link_local or ip.is_unspecified or ip.is_multicast or ip.is_reserved or str(ip) == "fd00:ec2::254"


def validate_endpoint_url(url: str) -> str:
    """Check an agent URL's shape. DNS is re-checked on every call (see _check_resolved_host)."""
    url = (url or "").strip()
    if len(url) > 2048:
        raise AgentConfigError("Endpoint URL is too long.")
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https"):
        raise AgentConfigError("Endpoint URL must start with http:// or https://.")
    if not parts.hostname:
        raise AgentConfigError("Endpoint URL needs a host name.")
    if parts.username or parts.password:
        raise AgentConfigError("Don't put credentials in the URL; use the key variable instead.")
    if parts.hostname.lower() in _BLOCKED_HOSTNAMES:
        raise AgentConfigError("That host is not allowed.")
    try:
        literal_ip = ipaddress.ip_address(parts.hostname)
    except ValueError:
        literal_ip = None  # a host name, not an IP literal
    if literal_ip is not None and _is_forbidden_ip(literal_ip):
        raise AgentConfigError("That address is not allowed (link-local, metadata or reserved).")
    return url


def _check_resolved_host(url: str) -> None:
    host = urlsplit(url).hostname or ""
    try:
        infos = socket.getaddrinfo(host, None)
    except socket.gaierror:
        raise AgentConfigError(f"Could not resolve host '{host}'.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0].split("%")[0])
        if _is_forbidden_ip(ip):
            raise AgentConfigError(f"Host '{host}' resolves to a blocked address.")


def _as_dict(value: Any) -> Optional[Dict[str, Any]]:
    if value is None:
        return None
    if isinstance(value, dict):
        return value
    return {"value": value}


def _parse_tool_call(raw: Any) -> ToolCallRecord:
    if not isinstance(raw, dict):
        raise ValueError("each tool call must be an object")
    name = raw.get("tool_name", raw.get("name"))
    if not isinstance(name, str) or not name:
        raise ValueError("each tool call needs a 'tool_name'")
    args = raw.get("arguments", raw.get("args", raw.get("input", {})))
    if isinstance(args, str):
        try:
            args = json.loads(args)
        except json.JSONDecodeError:
            args = {"value": args}
    error = raw.get("error")
    return ToolCallRecord(
        tool_name=name[:200],
        arguments=args if isinstance(args, dict) else {"value": args},
        result=_as_dict(raw.get("result", raw.get("output"))),
        error=str(error)[:2000] if error else None,
    )


def parse_agent_response(data: Any) -> Dict[str, Any]:
    """Turn an agent's JSON reply into final answer, steps and usage. Raises ValueError."""
    if not isinstance(data, dict):
        raise ValueError("response must be a JSON object")
    answer = data.get("final_answer", data.get("output", data.get("answer")))
    if not isinstance(answer, str):
        raise ValueError("response needs a text 'final_answer'")

    now = datetime.now(timezone.utc).isoformat()
    steps: List[AgentStep] = []
    if isinstance(data.get("steps"), list):
        for i, raw_step in enumerate(data["steps"], start=1):
            if not isinstance(raw_step, dict):
                raise ValueError("each step must be an object")
            calls = [_parse_tool_call(tc) for tc in (raw_step.get("tool_calls") or [])]
            thought = raw_step.get("thought")
            message = raw_step.get("message", raw_step.get("assistant_message"))
            steps.append(AgentStep(
                step_index=i,
                thought=str(thought)[:5000] if thought else None,
                assistant_message=str(message)[:5000] if message else None,
                tool_calls=calls,
                timestamp=now,
            ))
    elif isinstance(data.get("tool_calls"), list):
        # One step per tool call keeps the trajectory view readable
        for i, raw in enumerate(data["tool_calls"], start=1):
            steps.append(AgentStep(step_index=i, tool_calls=[_parse_tool_call(raw)], timestamp=now))
    elif data.get("tool_calls") is not None or data.get("steps") is not None:
        raise ValueError("'tool_calls' and 'steps' must be lists")

    if sum(len(s.tool_calls) for s in steps) > MAX_TOOL_CALLS:
        raise ValueError(f"more than {MAX_TOOL_CALLS} tool calls")

    # Final answer as the last step
    steps.append(AgentStep(step_index=len(steps) + 1, assistant_message=answer, timestamp=now))

    usage = data.get("usage") if isinstance(data.get("usage"), dict) else {}
    def _int(v: Any) -> int:
        return int(v) if isinstance(v, (int, float)) and not isinstance(v, bool) and v >= 0 else 0
    prompt = _int(usage.get("prompt_tokens"))
    completion = _int(usage.get("completion_tokens"))
    total = _int(usage.get("total_tokens")) or prompt + completion
    cost = data.get("cost_usd")
    cost = float(cost) if isinstance(cost, (int, float)) and not isinstance(cost, bool) and cost >= 0 else 0.0

    return {
        "final_answer": answer,
        "steps": steps,
        "prompt_tokens": prompt,
        "completion_tokens": completion,
        "total_tokens": total,
        "cost": cost,
    }


class HttpAgentClient:
    def __init__(self, endpoint_url: str, api_key_env: Optional[str] = None, timeout_seconds: int = 60):
        self.endpoint_url = validate_endpoint_url(endpoint_url)
        self.api_key_env = validate_key_env_name(api_key_env)
        self.timeout_seconds = max(1, min(int(timeout_seconds or 60), MAX_TIMEOUT_SECONDS))
        self._client: Optional[httpx.Client] = None

    def _get_client(self) -> httpx.Client:
        # One client per agent for a whole run: building one (and its TLS context) per task
        # costs hundreds of milliseconds, and keep-alive reuses the connection.
        if self._client is None:
            self._client = httpx.Client(timeout=self.timeout_seconds, follow_redirects=False, transport=_TEST_TRANSPORT)
        return self._client

    def close(self) -> None:
        if self._client is not None:
            self._client.close()
            self._client = None

    def __enter__(self) -> "HttpAgentClient":
        return self

    def __exit__(self, *exc) -> None:
        self.close()

    def _headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json", "Accept": "application/json", "User-Agent": "agent-evals/1.0"}
        if self.api_key_env:
            key = os.getenv(self.api_key_env, "")
            if not key:
                raise AgentConfigError(f"Environment variable {self.api_key_env} is not set on the server.")
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def run(self, task_id: str, user_input: str, context: Any = None, agent_version: str = "",
            metadata: Optional[Dict[str, Any]] = None) -> AgentTrajectory:
        trajectory = AgentTrajectory(
            task_id=task_id,
            agent_version=agent_version,
            model_name=f"http:{urlsplit(self.endpoint_url).hostname}",
            user_input=user_input,
        )
        start = time.time()
        try:
            headers = self._headers()
            if _TEST_TRANSPORT is None:
                _check_resolved_host(self.endpoint_url)
            payload = {"task_id": task_id, "input": user_input, "context": context, "metadata": metadata or {}}
            with self._get_client().stream("POST", self.endpoint_url, json=payload, headers=headers) as resp:
                body = bytearray()
                for chunk in resp.iter_bytes():
                    body.extend(chunk)
                    if len(body) > MAX_RESPONSE_BYTES:
                        raise ValueError(f"response larger than {MAX_RESPONSE_BYTES // 1_000_000} MB")
                status_code = resp.status_code
            if status_code != 200:
                logger.warning("Agent %s returned HTTP %s: %s", self.endpoint_url, status_code, bytes(body[:500]))
                raise ValueError(f"agent returned HTTP {status_code}")
            try:
                data = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ValueError("agent reply was not valid JSON")
            parsed = parse_agent_response(data)
            trajectory.final_answer = parsed["final_answer"]
            trajectory.steps = parsed["steps"]
            trajectory.tool_calls_sequence = [tc.tool_name for s in parsed["steps"] for tc in s.tool_calls]
            trajectory.prompt_tokens = parsed["prompt_tokens"]
            trajectory.completion_tokens = parsed["completion_tokens"]
            trajectory.total_tokens = parsed["total_tokens"]
            trajectory.estimated_cost = parsed["cost"]
        except httpx.TimeoutException:
            trajectory.is_error = True
            trajectory.error_message = f"Agent did not reply within {self.timeout_seconds}s."
        except httpx.HTTPError as e:
            trajectory.is_error = True
            trajectory.error_message = f"Could not reach the agent ({type(e).__name__})."
        except (AgentConfigError, ValueError) as e:
            trajectory.is_error = True
            trajectory.error_message = f"Agent call failed: {str(e)[:300]}"
        trajectory.latency_ms = round((time.time() - start) * 1000, 2)
        return trajectory
