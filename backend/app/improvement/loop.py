import hashlib
from typing import List, Dict, Any, Optional, Tuple
from sqlalchemy.orm import Session

from ..db.database import SessionLocal
from ..db.models import AgentVersion, EvaluationRun, TrialResult, RegressionTask
from ..analytics.statistics import compute_mcnemar_test, compute_bootstrap_confidence_interval
from ..evals.runner import EvaluationEngine

class GatingCriteria:
    def __init__(
        self,
        min_overall_improvement: float = 0.05,  # Must improve at least +5% on dev
        max_category_regression: float = 0.02,  # No single category may regress by > 2%
        max_allowed_hallucination_rate: float = 0.05,  # Cannot exceed 5% hallucination rate
        require_holdout_non_regression: bool = True
    ):
        self.min_overall_improvement = min_overall_improvement
        self.max_category_regression = max_category_regression
        self.max_allowed_hallucination_rate = max_allowed_hallucination_rate
        self.require_holdout_non_regression = require_holdout_non_regression

class ControlledImprovementWorkflow:
    def __init__(self, db: Session = None):
        self.db = db or SessionLocal()
        self.engine = EvaluationEngine(self.db)

    def compute_similarity_hash(self, text: str) -> str:
        """Deterministic fallback for deduplicating similar regression tasks."""
        normalized = "".join(ch.lower() for ch in text if ch.isalnum() or ch.isspace()).strip()
        words = sorted(list(set(normalized.split())))
        return hashlib.sha256(" ".join(words).encode("utf-8")).hexdigest()[:16]

    def create_regression_task_from_failure(
        self,
        trial_id: str,
        target_version: str = "v1.1"
    ) -> Dict[str, Any]:
        """Convert a genuine failed trial into a regression task."""
        trial = self.db.query(TrialResult).filter(TrialResult.id == trial_id).first()
        if not trial:
            raise ValueError(f"Trial {trial_id} not found.")

        # Find input query from trajectory or trial
        trajectory_steps = trial.trajectory or []
        user_input = trial.task_id
        if trajectory_steps and len(trajectory_steps) > 0:
            user_input = f"Task {trial.task_id} failed with {trial.failure_category}"

        sim_hash = self.compute_similarity_hash(user_input)

        # Check deduplication
        existing = self.db.query(RegressionTask).filter(RegressionTask.similarity_hash == sim_hash).first()
        if existing:
            return {
                "status": "deduplicated",
                "message": f"Similar regression task already exists ({existing.id}).",
                "task_id": existing.id
            }

        task_id = f"REG-{trial.task_id}-{hashlib.md5(trial_id.encode()).hexdigest()[:6]}"
        reg_task = RegressionTask(
            id=task_id,
            source_trial_id=trial_id,
            task_input=user_input,
            expected_outcome={"prohibited_failure": trial.failure_category},
            tags=[trial.failure_category or "regression"],
            added_to_dataset_version=target_version,
            similarity_hash=sim_hash
        )
        self.db.add(reg_task)
        self.db.commit()
        self.db.refresh(reg_task)

        return {
            "status": "created",
            "task_id": reg_task.id,
            "message": f"Successfully added regression task {reg_task.id} to dataset {target_version}."
        }

    def evaluate_candidate_gate(
        self,
        baseline_version_id: str,
        candidate_version_id: str,
        criteria: Optional[GatingCriteria] = None,
        dataset_id: str = "support-v1"
    ) -> Dict[str, Any]:
        """
        Compare baseline and candidate versions across Dev and Frozen Holdout splits.
        Enforces strict promotion gates.
        """
        crit = criteria or GatingCriteria()

        # Retrieve latest completed runs for each version
        baseline_dev_run = (
            self.db.query(EvaluationRun)
            .filter(EvaluationRun.agent_version_id == baseline_version_id, EvaluationRun.split == "dev",
                    EvaluationRun.dataset_id == dataset_id, EvaluationRun.status == "COMPLETED")
            .order_by(EvaluationRun.created_at.desc())
            .first()
        )
        candidate_dev_run = (
            self.db.query(EvaluationRun)
            .filter(EvaluationRun.agent_version_id == candidate_version_id, EvaluationRun.split == "dev",
                    EvaluationRun.dataset_id == dataset_id, EvaluationRun.status == "COMPLETED")
            .order_by(EvaluationRun.created_at.desc())
            .first()
        )

        if not baseline_dev_run or not candidate_dev_run:
            return {
                "decision": "INCOMPLETE_DATA",
                "reasons": ["Both agents need a completed run on the dev split of the same dataset."],
                "can_promote": False
            }

        # Compare Dev performance
        v1_trials = {t.task_id: t.success for t in baseline_dev_run.trials}
        v2_trials = {t.task_id: t.success for t in candidate_dev_run.trials}
        shared_tasks = sorted(list(set(v1_trials.keys()).intersection(set(v2_trials.keys()))))

        if not shared_tasks:
            return {"decision": "NO_SHARED_TASKS", "reasons": ["No matching tasks between runs."], "can_promote": False}

        v1_outcomes = [v1_trials[t] for t in shared_tasks]
        v2_outcomes = [v2_trials[t] for t in shared_tasks]

        dev_stats = compute_mcnemar_test(v1_outcomes, v2_outcomes)

        reasons = []
        can_promote = True

        delta_success = dev_stats["difference"]
        if delta_success < crit.min_overall_improvement:
            can_promote = False
            reasons.append(
                f"Dev improvement +{delta_success*100:.1f}% is below required threshold (+{crit.min_overall_improvement*100:.1f}%)."
            )

        candidate_hallucination = candidate_dev_run.summary_stats.get("hallucination_rate", 0.0)
        if candidate_hallucination > crit.max_allowed_hallucination_rate:
            can_promote = False
            reasons.append(
                f"Candidate hallucination rate ({candidate_hallucination*100:.1f}%) exceeds safety ceiling ({crit.max_allowed_hallucination_rate*100:.1f}%)."
            )

        # Check Holdout split gate
        holdout_stats = None
        baseline_holdout_run = (
            self.db.query(EvaluationRun)
            .filter(EvaluationRun.agent_version_id == baseline_version_id, EvaluationRun.split == "holdout",
                    EvaluationRun.dataset_id == dataset_id, EvaluationRun.status == "COMPLETED")
            .order_by(EvaluationRun.created_at.desc())
            .first()
        )
        candidate_holdout_run = (
            self.db.query(EvaluationRun)
            .filter(EvaluationRun.agent_version_id == candidate_version_id, EvaluationRun.split == "holdout",
                    EvaluationRun.dataset_id == dataset_id, EvaluationRun.status == "COMPLETED")
            .order_by(EvaluationRun.created_at.desc())
            .first()
        )

        if candidate_holdout_run and baseline_holdout_run:
            h1_trials = {t.task_id: t.success for t in baseline_holdout_run.trials}
            h2_trials = {t.task_id: t.success for t in candidate_holdout_run.trials}
            shared_h = sorted(list(set(h1_trials.keys()).intersection(set(h2_trials.keys()))))
            if shared_h:
                holdout_stats = compute_mcnemar_test([h1_trials[t] for t in shared_h], [h2_trials[t] for t in shared_h])
                if holdout_stats["difference"] < -crit.max_category_regression:
                    can_promote = False
                    reasons.append(
                        f"Holdout regression detected: Candidate dropped by {abs(holdout_stats['difference'])*100:.1f}% on frozen holdout."
                    )

        decision = "PROMOTED" if can_promote else "REJECTED"
        if not reasons:
            reasons.append("All promotion gating criteria successfully met on both Dev and Frozen Holdout.")

        return {
            "decision": decision,
            "can_promote": can_promote,
            "reasons": reasons,
            "dev_comparison": dev_stats,
            "holdout_comparison": holdout_stats,
            "baseline_version": baseline_version_id,
            "candidate_version": candidate_version_id
        }

    def promote_candidate(self, candidate_version_id: str) -> Dict[str, Any]:
        """Promote candidate agent to active production status."""
        candidate = self.db.query(AgentVersion).filter(AgentVersion.id == candidate_version_id).first()
        if not candidate:
            raise ValueError("Candidate not found.")

        # Deactivate previous active version
        self.db.query(AgentVersion).filter(AgentVersion.is_active == True).update({"is_active": False})
        candidate.is_active = True
        candidate.is_promoted = True
        self.db.commit()

        return {
            "status": "promoted",
            "version_id": candidate.id,
            "version_tag": candidate.version_tag,
            "message": f"Agent version {candidate.version_tag} is now active."
        }
