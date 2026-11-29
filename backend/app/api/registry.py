"""Manage the agents under test and the datasets they run on.

Who can do what:
- Anyone can list agents and datasets (connection details are shown only to signed-in reviewers/admins).
- Reviewers and admins can upload datasets.
- Only admins can add, test or delete agents (agents make outbound calls and may spend money),
  and delete datasets.
"""
import os
import re
from typing import Any, Dict, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..agent.http_agent import (
    AgentConfigError, HttpAgentClient, validate_endpoint_url, validate_key_env_name,
)
from ..agent.runner import AgentRunner
from ..auth.sanitizer import sanitize_text
from ..auth.security import User, get_optional_user, require_admin, require_reviewer
from ..db.database import get_db
from ..db.models import AgentVersion, Dataset, DatasetTask, EvaluationRun
from ..evals.datasets import (
    BUILTIN_DATASET_ID, BUILTIN_DATASET_NAME, DATASET_ID_PATTERN, MAX_UPLOAD_CHARS,
    DatasetError, is_builtin, load_tasks, parse_jsonl, split_counts,
)

registry_router = APIRouter(prefix="/api", tags=["Agents & Datasets"])

AGENT_ID_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$"
MODEL_NAME_PATTERN = r"^[A-Za-z0-9][A-Za-z0-9._:/@+-]{0,127}$"

DEFAULT_LLM_PROMPT = "You are a helpful, accurate assistant. If you are not sure, say so instead of guessing."


def _agent_to_dict(a: AgentVersion, show_connection: bool) -> Dict[str, Any]:
    agent_type = a.agent_type or "llm"
    out: Dict[str, Any] = {
        "id": a.id,
        "version_tag": a.version_tag,
        "agent_type": agent_type,
        "model_name": a.model_name if agent_type == "llm" else None,
        "temperature": a.temperature if agent_type == "llm" else None,
        "notes": a.notes,
        "is_active": a.is_active,
        "is_promoted": a.is_promoted,
        "supports_builtin_dataset": agent_type == "llm",
        "created_at": a.created_at.isoformat() if a.created_at else None,
    }
    if show_connection:
        key_env = a.api_key_env or ("OPENAI_API_KEY" if agent_type == "llm" else None)
        out.update({
            "api_base": a.api_base if agent_type == "llm" else None,
            "endpoint_url": a.endpoint_url if agent_type == "http" else None,
            "api_key_env": a.api_key_env,
            "key_is_set": bool(key_env and os.getenv(key_env)),
            "timeout_seconds": a.timeout_seconds,
            "max_steps": a.max_steps,
            "system_prompt": a.prompt_template if agent_type == "llm" else None,
        })
    return out


# ----------------- Agents -----------------

@registry_router.get("/agents")
def list_agents(db: Session = Depends(get_db), user: Optional[User] = Depends(get_optional_user)):
    show = user is not None and user.role in ("admin", "reviewer")
    agents = db.query(AgentVersion).order_by(AgentVersion.created_at.asc()).all()
    return [_agent_to_dict(a, show) for a in agents]


class CreateAgentRequest(BaseModel):
    id: str = Field(pattern=AGENT_ID_PATTERN, description="Short unique name, e.g. my-agent-v2")
    agent_type: Literal["llm", "http"]
    notes: Optional[str] = Field(default=None, max_length=2000)
    api_key_env: Optional[str] = Field(default=None, max_length=64)
    # llm
    model_name: Optional[str] = Field(default=None, pattern=MODEL_NAME_PATTERN)
    api_base: Optional[str] = Field(default=None, max_length=2048)
    temperature: float = Field(default=0.0, ge=0.0, le=2.0)
    system_prompt: Optional[str] = Field(default=None, max_length=20_000)
    max_steps: int = Field(default=6, ge=1, le=20)
    # http
    endpoint_url: Optional[str] = Field(default=None, max_length=2048)
    timeout_seconds: int = Field(default=60, ge=1, le=300)


@registry_router.post("/agents", status_code=201)
def create_agent(req: CreateAgentRequest, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if db.query(AgentVersion).filter(AgentVersion.id == req.id).first():
        raise HTTPException(status_code=409, detail=f"An agent named '{req.id}' already exists.")
    try:
        key_env = validate_key_env_name(req.api_key_env)
        if req.agent_type == "llm":
            if not req.model_name:
                raise AgentConfigError("Model name is required for an LLM agent.")
            api_base = validate_endpoint_url(req.api_base).rstrip("/") if req.api_base else None
            endpoint = None
        else:
            if not req.endpoint_url:
                raise AgentConfigError("Endpoint URL is required for an HTTP agent.")
            endpoint = validate_endpoint_url(req.endpoint_url)
            api_base = None
    except AgentConfigError as e:
        raise HTTPException(status_code=400, detail=str(e))

    agent = AgentVersion(
        id=req.id,
        version_tag=req.id,
        agent_type=req.agent_type,
        prompt_template=(req.system_prompt or DEFAULT_LLM_PROMPT) if req.agent_type == "llm" else "",
        model_name=req.model_name if req.agent_type == "llm" else "external",
        temperature=req.temperature,
        api_base=api_base,
        api_key_env=key_env,
        endpoint_url=endpoint,
        timeout_seconds=req.timeout_seconds,
        max_steps=req.max_steps,
        notes=sanitize_text(req.notes) if req.notes else None,
        is_active=False,
        is_promoted=False,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return _agent_to_dict(agent, True)


@registry_router.delete("/agents/{agent_id}")
def delete_agent(agent_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    agent = db.query(AgentVersion).filter(AgentVersion.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    if db.query(EvaluationRun).filter(EvaluationRun.agent_version_id == agent_id).count():
        raise HTTPException(status_code=409, detail="This agent has evaluation runs, so it can't be deleted.")
    db.delete(agent)
    db.commit()
    return {"status": "deleted", "id": agent_id}


class TestAgentRequest(BaseModel):
    input: str = Field(min_length=1, max_length=5000)
    context: Optional[Any] = None


@registry_router.post("/agents/{agent_id}/test")
def test_agent(agent_id: str, req: TestAgentRequest, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    """Send one message to an agent to check the connection. Nothing is saved."""
    agent = db.query(AgentVersion).filter(AgentVersion.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    try:
        if (agent.agent_type or "llm") == "http":
            with HttpAgentClient(agent.endpoint_url, agent.api_key_env, agent.timeout_seconds or 60) as client:
                traj = client.run("connection-test", req.input, req.context, agent.version_tag, {"test": True})
        else:
            runner = AgentRunner(
                model_name=agent.model_name,
                temperature=agent.temperature,
                api_key=os.getenv(agent.api_key_env, "") if agent.api_key_env else None,
                api_base=agent.api_base,
                use_mock=False,
            )
            traj = runner.run_without_tools("connection-test", req.input, agent.prompt_template, req.context, agent.version_tag)
    except AgentConfigError as e:
        raise HTTPException(status_code=400, detail=str(e))
    return {
        "ok": not traj.is_error,
        "error": traj.error_message,
        "final_answer": traj.final_answer,
        "tool_calls": [tc.model_dump() for s in traj.steps for tc in s.tool_calls],
        "latency_ms": traj.latency_ms,
        "total_tokens": traj.total_tokens,
    }


# ----------------- Datasets -----------------

def _dataset_summary(dataset_id: str, name: str, description: Optional[str], tasks, builtin: bool, created_at=None):
    dev, holdout = split_counts(tasks)
    return {
        "id": dataset_id,
        "name": name,
        "description": description,
        "task_count": len(tasks),
        "dev_count": dev,
        "holdout_count": holdout,
        "builtin": builtin,
        "created_at": created_at.isoformat() if created_at else None,
    }


@registry_router.get("/datasets")
def list_datasets(db: Session = Depends(get_db)):
    out = [_dataset_summary(
        BUILTIN_DATASET_ID, BUILTIN_DATASET_NAME,
        "Customer-support tasks graded against this app's order database and refund policies. Works with LLM agents only.",
        load_tasks(dataset_id=BUILTIN_DATASET_ID), True,
    )]
    for ds in db.query(Dataset).order_by(Dataset.created_at.asc()).all():
        out.append(_dataset_summary(ds.id, ds.name, ds.description, [t.data for t in ds.tasks], False, ds.created_at))
    return out


class CreateDatasetRequest(BaseModel):
    id: Optional[str] = Field(default=None, max_length=48)
    name: str = Field(min_length=1, max_length=120)
    description: Optional[str] = Field(default=None, max_length=2000)
    jsonl: str = Field(min_length=1, max_length=MAX_UPLOAD_CHARS)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:48]
    return slug or "dataset"


@registry_router.post("/datasets", status_code=201)
def create_dataset(req: CreateDatasetRequest, db: Session = Depends(get_db), user: User = Depends(require_reviewer)):
    dataset_id = req.id or _slugify(req.name)
    if not DATASET_ID_PATTERN.match(dataset_id):
        raise HTTPException(status_code=400, detail="Dataset id must be lowercase letters, digits, - or _ (max 48).")
    if is_builtin(dataset_id) or db.query(Dataset).filter(Dataset.id == dataset_id).first():
        raise HTTPException(status_code=409, detail=f"A dataset with id '{dataset_id}' already exists.")
    try:
        tasks = parse_jsonl(req.jsonl)
    except DatasetError as e:
        raise HTTPException(status_code=400, detail=str(e))

    ds = Dataset(
        id=dataset_id,
        name=sanitize_text(req.name),
        description=sanitize_text(req.description) if req.description else None,
        task_count=len(tasks),
        created_by=user.username,
    )
    db.add(ds)
    for i, task in enumerate(tasks):
        db.add(DatasetTask(dataset_id=dataset_id, task_id=task["id"], position=i, data=task))
    db.commit()
    return _dataset_summary(ds.id, ds.name, ds.description, tasks, False, ds.created_at)


@registry_router.delete("/datasets/{dataset_id}")
def delete_dataset(dataset_id: str, db: Session = Depends(get_db), user: User = Depends(require_admin)):
    if is_builtin(dataset_id):
        raise HTTPException(status_code=400, detail="The built-in dataset can't be deleted.")
    ds = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not ds:
        raise HTTPException(status_code=404, detail="Dataset not found.")
    if db.query(EvaluationRun).filter(EvaluationRun.dataset_id == dataset_id).count():
        raise HTTPException(status_code=409, detail="This dataset has evaluation runs, so it can't be deleted.")
    db.delete(ds)
    db.commit()
    return {"status": "deleted", "id": dataset_id}
