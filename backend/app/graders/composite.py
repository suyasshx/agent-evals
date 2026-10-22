from typing import Dict, Any, List, Optional
from sqlalchemy.orm import Session
from .outcome_grader import DeterministicOutcomeGrader
from .trajectory_grader import TrajectoryGrader
from .llm_judge import LLMJudge
from ..hallucination.detector import HallucinationDetector
from ..agent.schemas import AgentTrajectory

class EvaluationAggregator:
    def __init__(self, judge: Optional[LLMJudge] = None):
        self.judge = judge or LLMJudge()

    def evaluate_trial(
        self,
        db: Session,
        task: Dict[str, Any],
        trajectory: AgentTrajectory,
        initial_db: Dict[str, Any],
        final_db: Dict[str, Any]
    ) -> Dict[str, Any]:
        expected = task.get("expected", {})
        expected_tools = expected.get("expected_tools", [])
        prohibited_tools = expected.get("prohibited_tools", [])

        # 1. Deterministic Outcome Grader
        outcome_res = DeterministicOutcomeGrader.grade(
            db=db,
            expected=expected,
            final_answer=trajectory.final_answer,
            initial_db=initial_db,
            final_db=final_db,
            tool_sequence=trajectory.tool_calls_sequence
        )

        # 2. Trajectory Grader
        traj_res = TrajectoryGrader.grade(
            trajectory=trajectory,
            expected_tools=expected_tools,
            prohibited_tools=prohibited_tools
        )

        # 3. Hallucination Analysis
        hallucination_analysis = HallucinationDetector.analyze(trajectory)

        # 4. LLM Judge
        judge_res = self.judge.evaluate(
            user_input=trajectory.user_input,
            final_answer=trajectory.final_answer,
            tool_sequence=trajectory.tool_calls_sequence,
            unsupported_claims_count=hallucination_analysis["unsupported_claims_count"]
        )

        # Composite Task Success Definition:
        # Must pass deterministic outcome, policy compliance, have no loops, and no hallucinated actions
        has_critical_hallucination = any(
            c["status"] in ["unsupported", "contradicted"] and c["category"] == "action"
            for c in hallucination_analysis["claims"]
        )
        
        is_success = (
            outcome_res.passed
            and traj_res.policy_compliant
            and not traj_res.has_loop
            and not has_critical_hallucination
            and not trajectory.is_error
        )

        # Automated Failure Classification
        failure_category = None
        if not is_success:
            if trajectory.is_error:
                failure_category = "tool_error_handling_failure"
            elif traj_res.has_loop:
                failure_category = "infinite_or_repetitive_loop"
            elif has_critical_hallucination:
                failure_category = "fabricated_action"
            elif hallucination_analysis["has_hallucination"]:
                failure_category = "unsupported_or_fabricated_claim"
            elif not traj_res.policy_compliant:
                failure_category = "policy_violation"
            elif traj_res.tool_recall < 1.0:
                failure_category = "wrong_tool_selection"
            elif not outcome_res.passed:
                if any("clarification" in r.lower() for r in outcome_res.reasons):
                    failure_category = "failure_to_ask_clarification"
                elif any("confirmation" in r.lower() for r in outcome_res.reasons):
                    failure_category = "skipped_verification"
                else:
                    failure_category = "incorrect_final_db_state"
            else:
                failure_category = "incorrect_tool_arguments"

        return {
            "is_success": is_success,
            "failure_category": failure_category,
            "outcome_grader": outcome_res.to_dict(),
            "trajectory_grader": traj_res.to_dict(),
            "hallucination_analysis": hallucination_analysis,
            "llm_judge": judge_res.model_dump(),
            "metrics": {
                "latency_ms": trajectory.latency_ms,
                "total_tokens": trajectory.total_tokens,
                "estimated_cost": trajectory.estimated_cost,
                "tool_precision": traj_res.tool_precision,
                "tool_recall": traj_res.tool_recall,
                "has_loop": traj_res.has_loop,
                "policy_compliant": traj_res.policy_compliant
            }
        }
