import os
import json
import time
import uuid
import copy
from pathlib import Path
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
import numpy as np
from sqlalchemy.orm import Session

from ..db.database import SessionLocal, sandbox_session
from ..db.models import EvaluationRun, TrialResult, AgentVersion, Order, RefundRecord, Customer
from ..agent.runner import AgentRunner
from ..agent.http_agent import HttpAgentClient
from ..graders.generic import evaluate_custom_trial
from ..graders.composite import EvaluationAggregator
from ..analytics.statistics import (
    compute_pass_at_k,
    compute_pass_all_k,
    compute_bootstrap_confidence_interval
)

# Kept for backward compatibility: older code imports load_tasks/TASKS_PATH from here.
from .datasets import load_tasks, TASKS_PATH, BUILTIN_DATASET_ID, is_builtin  # noqa: E402,F401


class EvaluationEngine:
    def __init__(self, db: Session = None):
        self.db = db or SessionLocal()
        self.aggregator = EvaluationAggregator()

    def create_run(
        self,
        run_name: str,
        agent_version_id: str,
        split: str = "dev",
        trials_per_task: int = 4,
        dataset_version: str = "v1.0",
        dataset_id: str = BUILTIN_DATASET_ID
    ) -> EvaluationRun:
        run_id = f"run-{uuid.uuid4().hex[:8]}"
        eval_run = EvaluationRun(
            id=run_id,
            run_name=run_name,
            agent_version_id=agent_version_id,
            dataset_version=dataset_version,
            dataset_id=dataset_id,
            split=split,
            total_tasks=0,
            completed_tasks=0,
            trials_per_task=trials_per_task,
            status="PENDING",
            summary_stats={}
        )
        self.db.add(eval_run)
        self.db.commit()
        self.db.refresh(eval_run)
        return eval_run

    def execute_run(
        self,
        run_id: str,
        task_limit: Optional[int] = None,
        use_mock: bool = True
    ) -> EvaluationRun:
        eval_run = self.db.query(EvaluationRun).filter(EvaluationRun.id == run_id).first()
        if not eval_run:
            raise ValueError(f"Run {run_id} not found.")

        agent_version = self.db.query(AgentVersion).filter(AgentVersion.id == eval_run.agent_version_id).first()
        if not agent_version:
            raise ValueError(f"Agent version {eval_run.agent_version_id} not found.")

        eval_run.status = "RUNNING"
        self.db.commit()

        dataset_id = eval_run.dataset_id or BUILTIN_DATASET_ID
        builtin = is_builtin(dataset_id)
        tasks = load_tasks(split=eval_run.split, dataset_id=dataset_id, db=self.db)
        if task_limit:
            tasks = tasks[:task_limit]

        eval_run.total_tasks = len(tasks)
        self.db.commit()

        agent_type = agent_version.agent_type or "llm"
        if agent_type == "http":
            if builtin:
                raise ValueError("HTTP agents can't run the built-in support dataset (it needs this app's own tools).")
            http_client = HttpAgentClient(
                endpoint_url=agent_version.endpoint_url,
                api_key_env=agent_version.api_key_env,
                timeout_seconds=agent_version.timeout_seconds or 60,
            )
            agent_runner = None
        else:
            if use_mock and not builtin:
                raise ValueError("The mock agent only knows the built-in support dataset.")
            http_client = None
            api_key = None
            if agent_version.api_key_env:
                api_key = os.getenv(agent_version.api_key_env, "")
            agent_runner = AgentRunner(
                model_name=agent_version.model_name,
                temperature=agent_version.temperature,
                max_steps=agent_version.max_steps or 6,
                api_key=api_key,
                api_base=agent_version.api_base,
                use_mock=use_mock
            )

        # Execute trials
        all_trials_by_task: Dict[str, List[bool]] = {}
        trial_records: List[TrialResult] = []

        for task in tasks:
            task_id = task["id"]
            all_trials_by_task[task_id] = []

            for trial_idx in range(1, eval_run.trials_per_task + 1):
                if builtin:
                    # Every trial runs in a sandbox that is rolled back afterwards, so each one
                    # starts from the same database state (the support tools commit their writes).
                    with sandbox_session() as trial_db:
                        initial_db = agent_runner._extract_relevant_db_state(trial_db, task["input"])
                        trajectory = agent_runner.run(
                            db=trial_db,
                            task_id=task_id,
                            user_input=task["input"],
                            system_prompt=agent_version.prompt_template,
                            agent_version=agent_version.version_tag
                        )
                        final_db = agent_runner._extract_relevant_db_state(trial_db, task["input"])
                        eval_res = self.aggregator.evaluate_trial(
                            db=trial_db,
                            task=task,
                            trajectory=trajectory,
                            initial_db=initial_db,
                            final_db=final_db
                        )
                else:
                    final_db = {}
                    if http_client is not None:
                        trajectory = http_client.run(
                            task_id=task_id,
                            user_input=task["input"],
                            context=task.get("context"),
                            agent_version=agent_version.version_tag,
                            metadata={"dataset_id": dataset_id, "trial": trial_idx, "run_id": run_id},
                        )
                    else:
                        trajectory = agent_runner.run_without_tools(
                            task_id=task_id,
                            user_input=task["input"],
                            system_prompt=agent_version.prompt_template,
                            context=task.get("context"),
                            agent_version=agent_version.version_tag,
                        )
                    eval_res = evaluate_custom_trial(task, trajectory, judge=self.aggregator.judge)

                trial_id = f"trial-{run_id}-{task_id}-{trial_idx}"
                trial_obj = TrialResult(
                    id=trial_id,
                    run_id=run_id,
                    task_id=task_id,
                    task_split=task.get("split", "dev"),
                    trial_index=trial_idx,
                    success=eval_res["is_success"],
                    latency_ms=trajectory.latency_ms,
                    total_tokens=trajectory.total_tokens,
                    estimated_cost=trajectory.estimated_cost,
                    trajectory=[s.model_dump() for s in trajectory.steps],
                    final_answer=trajectory.final_answer,
                    actual_db_state=final_db,
                    grader_results=eval_res,
                    claims_analysis=eval_res["hallucination_analysis"],
                    failure_category=eval_res["failure_category"],
                    is_reviewed=False
                )
                self.db.add(trial_obj)
                trial_records.append(trial_obj)
                all_trials_by_task[task_id].append(eval_res["is_success"])

            eval_run.completed_tasks += 1
            self.db.commit()

        if http_client is not None:
            http_client.close()

        # Compute summary stats
        eval_run.summary_stats = self._compute_summary_stats(trial_records, all_trials_by_task, tasks)
        eval_run.status = "COMPLETED"
        eval_run.completed_at = datetime.now(timezone.utc)
        self.db.commit()
        self.db.refresh(eval_run)
        return eval_run

    def _compute_summary_stats(
        self,
        trials: List[TrialResult],
        trials_by_task: Dict[str, List[bool]],
        tasks: List[Dict[str, Any]]
    ) -> Dict[str, Any]:
        total_trials = len(trials)
        if total_trials == 0:
            return {}

        successful_trials = sum(1 for t in trials if t.success)
        success_rate = round(successful_trials / total_trials, 4)

        # Task-level mean success rates for bootstrap CI
        task_mean_scores = [np.mean(outcomes) for outcomes in trials_by_task.values() if outcomes]
        mean_s, ci_low, ci_high = compute_bootstrap_confidence_interval(task_mean_scores)

        # pass@k and pass^k (for k=1, 2, 4)
        trials_matrix = list(trials_by_task.values())
        pass_at_1 = compute_pass_at_k(trials_matrix, k=1)
        pass_at_2 = compute_pass_at_k(trials_matrix, k=2)
        pass_at_4 = compute_pass_at_k(trials_matrix, k=4)
        pass_all_2 = compute_pass_all_k(trials_matrix, k=2)
        pass_all_4 = compute_pass_all_k(trials_matrix, k=4)

        # Latencies & costs
        latencies = [t.latency_ms for t in trials]
        p50_lat = float(np.percentile(latencies, 50))
        p90_lat = float(np.percentile(latencies, 90))
        p99_lat = float(np.percentile(latencies, 99))

        costs = [t.estimated_cost for t in trials]
        total_cost = sum(costs)
        cost_per_task = total_cost / max(len(trials_by_task), 1)
        cost_per_success = total_cost / max(successful_trials, 1)

        # Hallucination & Policy metrics
        hallucination_trials = sum(1 for t in trials if (t.claims_analysis or {}).get("has_hallucination", False))
        hallucination_rate = round(hallucination_trials / total_trials, 4)

        policy_violations = sum(
            1 for t in trials
            if not ((t.grader_results or {}).get("trajectory_grader", {}).get("policy_compliant", True))
        )
        policy_violation_rate = round(policy_violations / total_trials, 4)

        # Tool precision & recall
        precisions = [
            (t.grader_results or {}).get("trajectory_grader", {}).get("tool_precision", 1.0)
            for t in trials
        ]
        recalls = [
            (t.grader_results or {}).get("trajectory_grader", {}).get("tool_recall", 1.0)
            for t in trials
        ]

        # Failure category breakdown
        failures: Dict[str, int] = {}
        for t in trials:
            if not t.success and t.failure_category:
                cat = t.failure_category
                failures[cat] = failures.get(cat, 0) + 1

        # Success rate by category and difficulty
        task_meta = {t["id"]: t for t in tasks}
        diff_stats: Dict[str, List[bool]] = {}
        cat_stats: Dict[str, List[bool]] = {}
        for tr in trials:
            meta = task_meta.get(tr.task_id, {})
            diff = meta.get("difficulty", "medium")
            tags = meta.get("tags", ["general"])
            primary_tag = tags[0] if tags else "general"

            diff_stats.setdefault(diff, []).append(tr.success)
            cat_stats.setdefault(primary_tag, []).append(tr.success)

        success_by_difficulty = {k: round(float(np.mean(v)), 4) for k, v in diff_stats.items()}
        success_by_category = {k: round(float(np.mean(v)), 4) for k, v in cat_stats.items()}

        return {
            "total_tasks": len(trials_by_task),
            "total_trials": total_trials,
            "overall_success_rate": success_rate,
            "confidence_interval_95": {"mean": mean_s, "lower": ci_low, "upper": ci_high},
            "pass_at_k": {"k1": round(pass_at_1, 4), "k2": round(pass_at_2, 4), "k4": round(pass_at_4, 4)},
            "pass_all_k": {"k2": round(pass_all_2, 4), "k4": round(pass_all_4, 4)},
            "hallucination_rate": hallucination_rate,
            "policy_violation_rate": policy_violation_rate,
            "tool_precision": round(float(np.mean(precisions)), 4),
            "tool_recall": round(float(np.mean(recalls)), 4),
            "latency_p50_ms": round(p50_lat, 2),
            "latency_p90_ms": round(p90_lat, 2),
            "latency_p99_ms": round(p99_lat, 2),
            "cost_per_task": round(cost_per_task, 6),
            "cost_per_successful_task": round(cost_per_success, 6),
            "total_cost": round(total_cost, 6),
            "failure_taxonomy_distribution": failures,
            "success_by_difficulty": success_by_difficulty,
            "success_by_category": success_by_category
        }
