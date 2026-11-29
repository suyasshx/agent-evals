import os
import json
from datetime import datetime, timezone
from typing import List, Dict, Any, Literal, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, Body
from fastapi.responses import JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..db.database import get_db, get_sandbox_db, SessionLocal
from ..db.models import (
    Customer, Order, RefundRecord, AgentVersion,
    EvaluationRun, TrialResult, HumanAnnotation, RegressionTask, SimulationTrace
)
from ..auth.security import get_current_user, require_admin, require_reviewer, User
from ..auth.sanitizer import sanitize_text, sanitize_identifier
from ..evals.runner import EvaluationEngine
from ..evals.datasets import load_tasks, dataset_exists, is_builtin, split_counts, BUILTIN_DATASET_ID
from ..agent.http_agent import AgentConfigError
from ..agent.runner import AgentRunner
from ..analytics.statistics import (
    compute_judge_validation_metrics,
    compute_mcnemar_test,
    compute_run_flip_rate,
    compute_bootstrap_confidence_interval
)
from ..improvement.loop import ControlledImprovementWorkflow, GatingCriteria
from ..simulation.online_eval import OnlineEvaluationSimulator, SYNTHETIC_PERSONAS
from ..tools.support_tools import POLICY_KNOWLEDGE

router = APIRouter(prefix="/api")

# ----------------- 1. Overview & Dashboard Metrics -----------------

@router.get("/dashboard/overview")
def get_dashboard_overview(db: Session = Depends(get_db)):
    """Retrieve top-level platform KPIs from real latest evaluation run."""
    latest_run = db.query(EvaluationRun).filter(EvaluationRun.status == "COMPLETED").order_by(EvaluationRun.created_at.desc()).first()
    
    if not latest_run:
        return {
            "status": "empty",
            "message": "No evaluation runs completed yet."
        }
    
    stats = latest_run.summary_stats or {}
    total_runs = db.query(EvaluationRun).count()
    total_trials = db.query(TrialResult).count()
    active_agent = db.query(AgentVersion).filter(AgentVersion.is_active == True).first()
    pending_simulation_alerts = db.query(SimulationTrace).filter(SimulationTrace.has_alert == True, SimulationTrace.reviewer_status == "FLAGGED").count()

    return {
        "status": "active",
        "latest_run": {
            "id": latest_run.id,
            "name": latest_run.run_name,
            "agent_version": latest_run.agent_version_id,
            "created_at": latest_run.created_at.isoformat() if latest_run.created_at else None,
            "split": latest_run.split,
            "dataset_id": latest_run.dataset_id,
            "total_tasks": latest_run.total_tasks,
            "trials_per_task": latest_run.trials_per_task
        },
        "kpis": {
            "success_rate": stats.get("overall_success_rate", 0.0),
            "confidence_interval": stats.get("confidence_interval_95", {}),
            "pass_at_1": stats.get("pass_at_k", {}).get("k1", 0.0),
            "pass_at_4": stats.get("pass_at_k", {}).get("k4", 0.0),
            "pass_all_4": stats.get("pass_all_k", {}).get("k4", 0.0),
            "hallucination_rate": stats.get("hallucination_rate", 0.0),
            "policy_violation_rate": stats.get("policy_violation_rate", 0.0),
            "tool_precision": stats.get("tool_precision", 0.0),
            "tool_recall": stats.get("tool_recall", 0.0),
            "latency_p50_ms": stats.get("latency_p50_ms", 0.0),
            "latency_p90_ms": stats.get("latency_p90_ms", 0.0),
            "cost_per_task": stats.get("cost_per_task", 0.0),
            "cost_per_success": stats.get("cost_per_successful_task", 0.0),
            "total_cost": stats.get("total_cost", 0.0)
        },
        "breakdowns": {
            "by_difficulty": stats.get("success_by_difficulty", {}),
            "by_category": stats.get("success_by_category", {}),
            "failure_taxonomy": stats.get("failure_taxonomy_distribution", {})
        },
        "platform_summary": {
            "total_runs": total_runs,
            "total_trials": total_trials,
            "active_version": active_agent.version_tag if active_agent else "v1.0.0-baseline",
            "pending_simulation_alerts": pending_simulation_alerts
        }
    }


# ----------------- 2. Evaluation Runs -----------------

class CreateRunRequest(BaseModel):
    run_name: str = Field(min_length=1, max_length=120)
    agent_version_id: str = Field(default="v1.0.0-baseline", max_length=64)
    dataset_id: str = Field(default=BUILTIN_DATASET_ID, max_length=48)
    split: Literal["dev", "holdout", "all"] = "dev"
    trials_per_task: int = Field(default=2, ge=1, le=4)
    task_limit: Optional[int] = Field(default=None, ge=1, le=500)
    use_mock: bool = True

@router.get("/runs")
def list_runs(db: Session = Depends(get_db)):
    runs = db.query(EvaluationRun).order_by(EvaluationRun.created_at.desc()).all()
    return [
        {
            "id": r.id,
            "name": r.run_name,
            "agent_version": r.agent_version_id,
            "dataset_id": r.dataset_id,
            "split": r.split,
            "status": r.status,
            "total_tasks": r.total_tasks,
            "completed_tasks": r.completed_tasks,
            "trials_per_task": r.trials_per_task,
            "success_rate": (r.summary_stats or {}).get("overall_success_rate"),
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "completed_at": r.completed_at.isoformat() if r.completed_at else None
        }
        for r in runs
    ]

@router.post("/runs")
def create_and_execute_run(
    req: CreateRunRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_reviewer)
):
    agent = db.query(AgentVersion).filter(AgentVersion.id == req.agent_version_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found.")
    if not dataset_exists(db, req.dataset_id):
        raise HTTPException(status_code=404, detail="Dataset not found.")

    agent_type = agent.agent_type or "llm"
    builtin = is_builtin(req.dataset_id)
    if agent_type == "http" and builtin:
        raise HTTPException(status_code=400, detail="HTTP agents can't run the built-in support dataset; pick one of your own datasets.")
    if agent_type == "llm" and req.use_mock and not builtin:
        raise HTTPException(status_code=400, detail="The mock agent only works on the built-in support dataset. Untick mock mode to use a real model.")

    # Live runs call external services and can spend real money, so only admins may start them.
    is_live = agent_type == "http" or not req.use_mock
    if is_live and current_user.role != "admin":
        raise HTTPException(status_code=403, detail="Forbidden: Admin role required for live runs.")
    if is_live and agent.api_key_env and not os.getenv(agent.api_key_env):
        raise HTTPException(status_code=400, detail=f"Environment variable {agent.api_key_env} is not set on the server.")

    engine = EvaluationEngine(db)
    clean_name = sanitize_text(req.run_name)
    run = engine.create_run(
        run_name=clean_name,
        agent_version_id=req.agent_version_id,
        split=req.split,
        trials_per_task=req.trials_per_task,
        dataset_id=req.dataset_id
    )
    # Execute synchronously
    try:
        engine.execute_run(run.id, task_limit=req.task_limit, use_mock=req.use_mock and agent_type == "llm")
    except (ValueError, AgentConfigError) as e:
        db.rollback()
        run.status = "FAILED"
        db.commit()
        raise HTTPException(status_code=400, detail=str(e)[:300])
    db.refresh(run)
    return {"status": "completed", "run_id": run.id, "summary_stats": run.summary_stats}

@router.get("/runs/{run_id}")
def get_run_details(run_id: str, db: Session = Depends(get_db)):
    run = db.query(EvaluationRun).filter(EvaluationRun.id == run_id).first()
    if not run:
        raise HTTPException(status_code=404, detail="Run not found.")
    return {
        "id": run.id,
        "name": run.run_name,
        "agent_version": run.agent_version_id,
        "dataset_id": run.dataset_id,
        "split": run.split,
        "status": run.status,
        "total_tasks": run.total_tasks,
        "completed_tasks": run.completed_tasks,
        "trials_per_task": run.trials_per_task,
        "summary_stats": run.summary_stats,
        "created_at": run.created_at.isoformat() if run.created_at else None,
        "completed_at": run.completed_at.isoformat() if run.completed_at else None
    }

@router.get("/runs/{run_id}/trials")
def list_run_trials(
    run_id: str,
    page: int = Query(1, ge=1, le=10000),
    limit: int = Query(25, ge=1, le=200),
    status_filter: Optional[str] = None,
    failure_filter: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(TrialResult).filter(TrialResult.run_id == run_id)
    if status_filter == "success":
        query = query.filter(TrialResult.success == True)
    elif status_filter == "failure":
        query = query.filter(TrialResult.success == False)
    
    if failure_filter:
        query = query.filter(TrialResult.failure_category == failure_filter)
        
    total = query.count()
    trials = query.order_by(TrialResult.task_id.asc(), TrialResult.trial_index.asc()).offset((page - 1) * limit).limit(limit).all()

    return {
        "total": total,
        "page": page,
        "limit": limit,
        "trials": [
            {
                "id": t.id,
                "task_id": t.task_id,
                "trial_index": t.trial_index,
                "success": t.success,
                "failure_category": t.failure_category,
                "latency_ms": t.latency_ms,
                "total_tokens": t.total_tokens,
                "final_answer": t.final_answer,
                "is_reviewed": t.is_reviewed,
                "has_hallucination": (t.claims_analysis or {}).get("has_hallucination", False)
            }
            for t in trials
        ]
    }


# ----------------- 3. Trial Trajectory & Details -----------------

@router.get("/trials/{trial_id}")
def get_trial_details(trial_id: str, db: Session = Depends(get_db)):
    trial = db.query(TrialResult).filter(TrialResult.id == trial_id).first()
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found.")

    # Include the task itself (what the agent was asked and what was expected), so the
    # trace can be read on its own.
    run = trial.run
    dataset_id = (run.dataset_id if run else None) or BUILTIN_DATASET_ID
    task = None
    try:
        if dataset_exists(db, dataset_id):
            task = next((t for t in load_tasks(dataset_id=dataset_id, db=db) if t.get("id") == trial.task_id), None)
    except Exception:
        task = None

    return {
        "id": trial.id,
        "run_id": trial.run_id,
        "run_name": run.run_name if run else None,
        "agent_version": run.agent_version_id if run else None,
        "dataset_id": dataset_id,
        "task_input": task.get("input") if task else None,
        "task_expected": task.get("expected") if task else None,
        "task_id": trial.task_id,
        "task_split": trial.task_split,
        "trial_index": trial.trial_index,
        "success": trial.success,
        "latency_ms": trial.latency_ms,
        "total_tokens": trial.total_tokens,
        "estimated_cost": trial.estimated_cost,
        "trajectory": trial.trajectory,
        "final_answer": trial.final_answer,
        "actual_db_state": trial.actual_db_state,
        "grader_results": trial.grader_results,
        "claims_analysis": trial.claims_analysis,
        "failure_category": trial.failure_category,
        "reviewer_notes": trial.reviewer_notes,
        "is_reviewed": trial.is_reviewed,
        "created_at": trial.created_at.isoformat() if trial.created_at else None
    }

class AnnotateTrialRequest(BaseModel):
    failure_category: Optional[str] = Field(default=None, max_length=64)
    reviewer_notes: Optional[str] = Field(default=None, max_length=2000)
    is_reviewed: bool = True

@router.patch("/trials/{trial_id}/annotate")
def annotate_trial(
    trial_id: str,
    req: AnnotateTrialRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_reviewer)
):
    trial = db.query(TrialResult).filter(TrialResult.id == trial_id).first()
    if not trial:
        raise HTTPException(status_code=404, detail="Trial not found.")

    if req.failure_category is not None:
        trial.failure_category = sanitize_text(req.failure_category)
    if req.reviewer_notes is not None:
        trial.reviewer_notes = sanitize_text(req.reviewer_notes)
    trial.is_reviewed = req.is_reviewed
    db.commit()

    return {"status": "updated", "trial_id": trial.id, "failure_category": trial.failure_category}


# ----------------- 4. Tasks & Datasets -----------------

@router.get("/tasks")
def get_tasks(
    split: Optional[str] = Query(None, max_length=16),
    difficulty: Optional[str] = Query(None, max_length=16),
    search: Optional[str] = Query(None, max_length=200),
    dataset_id: str = Query(BUILTIN_DATASET_ID, max_length=48),
    db: Session = Depends(get_db)
):
    if not dataset_exists(db, dataset_id):
        raise HTTPException(status_code=404, detail="Dataset not found.")
    all_tasks = load_tasks(dataset_id=dataset_id, db=db)
    tasks = [t for t in all_tasks if not split or split == "all" or t.get("split", "dev") == split]
    if difficulty:
        tasks = [t for t in tasks if t.get("difficulty") == difficulty]
    if search:
        s = search.lower()
        tasks = [t for t in tasks if s in t.get("id", "").lower() or s in t.get("input", "").lower() or any(s in tag.lower() for tag in t.get("tags", []))]

    dev_count, holdout_count = split_counts(all_tasks)

    return {
        "total_tasks": len(tasks),
        "split_distribution": {
            "dev": dev_count,
            "holdout": holdout_count,
            "holdout_percentage": round((holdout_count / max(dev_count + holdout_count, 1)) * 100, 1)
        },
        "tasks": tasks
    }


# ----------------- 5. Judge Validation -----------------

@router.get("/judge-validation")
def get_judge_validation_metrics(db: Session = Depends(get_db)):
    annotations = db.query(HumanAnnotation).all()
    if not annotations:
        return {"status": "insufficient_data", "sample_size": 0, "message": "No human annotations recorded yet."}

    human_labels = []
    judge_predictions = []

    for a in annotations:
        tr = a.trial
        if not tr:
            continue
        judge_pass = (tr.grader_results or {}).get("llm_judge", {}).get("overall_pass", tr.success)
        human_labels.append(a.human_success_label)
        judge_predictions.append(judge_pass)

    metrics = compute_judge_validation_metrics(human_labels, judge_predictions)

    # Bias analysis: check position & verbosity effect
    long_responses = 0
    long_passed = 0
    short_responses = 0
    short_passed = 0
    for a in annotations:
        ans_len = len(a.trial.final_answer or "")
        j_pass = (a.trial.grader_results or {}).get("llm_judge", {}).get("overall_pass", False)
        if ans_len > 180:
            long_responses += 1
            if j_pass:
                long_passed += 1
        else:
            short_responses += 1
            if j_pass:
                short_passed += 1

    metrics["bias_analysis"] = {
        "verbosity_bias": {
            "long_response_pass_rate": round(long_passed / max(long_responses, 1), 3),
            "short_response_pass_rate": round(short_passed / max(short_responses, 1), 3),
            "delta": round((long_passed / max(long_responses, 1)) - (short_passed / max(short_responses, 1)), 3)
        }
    }

    return metrics


# ----------------- 6. Version Comparison -----------------

@router.get("/versions/compare")
def compare_versions(
    v1: str = Query(..., description="Baseline version ID"),
    v2: str = Query(..., description="Candidate version ID"),
    split: str = Query("dev", description="dev or holdout"),
    dataset_id: str = Query(BUILTIN_DATASET_ID, max_length=48),
    db: Session = Depends(get_db)
):
    workflow = ControlledImprovementWorkflow(db)
    res = workflow.evaluate_candidate_gate(baseline_version_id=v1, candidate_version_id=v2, dataset_id=dataset_id)
    return res


# ----------------- 7. Continuous Improvement & Gating -----------------

@router.get("/candidates")
def list_agent_versions(db: Session = Depends(get_db)):
    versions = db.query(AgentVersion).order_by(AgentVersion.created_at.asc()).all()
    reg_tasks = db.query(RegressionTask).all()
    return {
        "versions": [
            {
                "id": v.id,
                "version_tag": v.version_tag,
                "model_name": v.model_name,
                "agent_type": v.agent_type or "llm",
                "temperature": v.temperature,
                "is_active": v.is_active,
                "is_promoted": v.is_promoted,
                "notes": v.notes,
                "created_at": v.created_at.isoformat() if v.created_at else None
            }
            for v in versions
        ],
        "regression_tasks_count": len(reg_tasks),
        "regression_tasks": [
            {
                "id": rt.id,
                "input": rt.task_input,
                "tags": rt.tags,
                "dataset_version": rt.added_to_dataset_version
            }
            for rt in reg_tasks
        ]
    }

class CreateRegressionTaskRequest(BaseModel):
    trial_id: str = Field(min_length=1, max_length=200)
    target_dataset_version: str = Field(default="v1.1", max_length=32)

@router.post("/candidates/create-regression")
def create_regression_task(
    req: CreateRegressionTaskRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_reviewer)
):
    workflow = ControlledImprovementWorkflow(db)
    return workflow.create_regression_task_from_failure(req.trial_id, target_version=req.target_dataset_version)

class PromoteRequest(BaseModel):
    candidate_version_id: str = Field(min_length=1, max_length=64)

@router.post("/candidates/promote")
def promote_candidate(
    req: PromoteRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin)
):
    workflow = ControlledImprovementWorkflow(db)
    return workflow.promote_candidate(req.candidate_version_id)


# ----------------- 8. Online Evaluation Simulation -----------------

@router.get("/simulation/traces")
def get_simulation_traces(
    filter_status: Optional[str] = None,
    db: Session = Depends(get_db)
):
    query = db.query(SimulationTrace)
    if filter_status:
        query = query.filter(SimulationTrace.reviewer_status == filter_status)
    traces = query.order_by(SimulationTrace.created_at.desc()).limit(50).all()
    return [
        {
            "id": t.id,
            "persona_name": t.persona_name,
            "goal": t.goal,
            "final_answer": t.final_answer,
            "flags": t.flags,
            "has_alert": t.has_alert,
            "reviewer_status": t.reviewer_status,
            "created_at": t.created_at.isoformat() if t.created_at else None
        }
        for t in traces
    ]

class RunSimulationRequest(BaseModel):
    persona_index: Optional[int] = Field(default=None, ge=0, le=100)
    degrade_mode: bool = False

@router.post("/simulation/run")
def run_simulation_traffic(
    req: RunSimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_reviewer)
):
    sim = OnlineEvaluationSimulator(db)
    return sim.generate_simulated_interaction(
        persona_idx=req.persona_index,
        degrade_mode=req.degrade_mode
    )

class ReviewSimulationRequest(BaseModel):
    reviewer_status: Literal["APPROVED", "FLAGGED", "DISMISSED"] = "APPROVED"

@router.patch("/simulation/traces/{trace_id}/review")
def review_simulation_trace(
    trace_id: str,
    req: ReviewSimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_reviewer)
):
    trace = db.query(SimulationTrace).filter(SimulationTrace.id == trace_id).first()
    if not trace:
        raise HTTPException(status_code=404, detail="Simulation trace not found.")
    trace.reviewer_status = req.reviewer_status
    if req.reviewer_status == "APPROVED":
        trace.has_alert = False
    db.commit()
    return {"status": "updated", "trace_id": trace.id, "reviewer_status": trace.reviewer_status}


# ----------------- 9. Interactive Live Agent Chat -----------------

class AgentChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    order_id: Optional[str] = Field(default=None, max_length=32)
    agent_version: str = Field(default="v1.0.0-baseline", max_length=64)

@router.post("/agent/chat")
def chat_with_agent(req: AgentChatRequest, db: Session = Depends(get_sandbox_db)):
    # Public endpoint: runs against a sandbox session, so refunds/cancellations made in
    # chat are shown in the reply but never saved to the shared database.
    runner = AgentRunner(use_mock=True)
    clean_message = sanitize_text(req.message)
    trajectory = runner.run(
        db=db,
        task_id="interactive-chat",
        user_input=clean_message,
        system_prompt="You are NexaCommerce support agent.",
        agent_version=req.agent_version
    )
    return {
        "final_answer": trajectory.final_answer,
        "tools_executed": trajectory.tool_calls_sequence,
        "latency_ms": trajectory.latency_ms,
        "total_tokens": trajectory.total_tokens,
        "steps": [s.model_dump() for s in trajectory.steps]
    }


# ----------------- 10. Data Export & Reports -----------------

@router.get("/reports/export-jsonl")
def export_trajectories_jsonl(run_id: Optional[str] = None, db: Session = Depends(get_db)):
    query = db.query(TrialResult)
    if run_id:
        query = query.filter(TrialResult.run_id == run_id)
    trials = query.all()

    lines = []
    for t in trials:
        obj = {
            "trial_id": t.id,
            "run_id": t.run_id,
            "task_id": t.task_id,
            "success": t.success,
            "failure_category": t.failure_category,
            "latency_ms": t.latency_ms,
            "total_tokens": t.total_tokens,
            "final_answer": t.final_answer,
            "trajectory": t.trajectory,
            "grader_results": t.grader_results
        }
        lines.append(json.dumps(obj))

    content = "\n".join(lines)
    return PlainTextResponse(content, media_type="application/x-jsonlines", headers={"Content-Disposition": "attachment; filename=trajectories_export.jsonl"})
