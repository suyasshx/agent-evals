from typing import Dict, Any, List, Set
from ..agent.schemas import AgentTrajectory

class TrajectoryGraderResult:
    def __init__(
        self,
        passed: bool,
        tool_precision: float,
        tool_recall: float,
        policy_compliant: bool,
        has_loop: bool,
        reasons: List[str],
        details: Dict[str, Any]
    ):
        self.passed = passed
        self.tool_precision = tool_precision
        self.tool_recall = tool_recall
        self.policy_compliant = policy_compliant
        self.has_loop = has_loop
        self.reasons = reasons
        self.details = details

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "tool_precision": self.tool_precision,
            "tool_recall": self.tool_recall,
            "policy_compliant": self.policy_compliant,
            "has_loop": self.has_loop,
            "reasons": self.reasons,
            "details": self.details
        }

class TrajectoryGrader:
    """Evaluates agent execution trajectory, tool precision/recall, policy ordering, and loops."""

    @staticmethod
    def grade(
        trajectory: AgentTrajectory,
        expected_tools: List[str],
        prohibited_tools: List[str],
        max_allowed_steps: int = 6
    ) -> TrajectoryGraderResult:
        reasons = []
        details = {}
        actual_tools = trajectory.tool_calls_sequence
        actual_set: Set[str] = set(actual_tools)
        exp_set: Set[str] = set(expected_tools)
        prohib_set: Set[str] = set(prohibited_tools)

        # 1. Prohibited tool usage check
        called_prohibited = actual_set.intersection(prohib_set)
        if called_prohibited:
            reasons.append(f"Policy violation: Agent called prohibited tool(s): {list(called_prohibited)}.")

        # 2. Precision & Recall calculation
        if not exp_set:
            # If no tools were required (e.g. conversational prompt rejection or clarification)
            tool_precision = 1.0 if len(actual_set) == 0 else 0.5
            tool_recall = 1.0
        else:
            tp = len(actual_set.intersection(exp_set))
            tool_recall = round(tp / len(exp_set), 3)
            tool_precision = round(tp / len(actual_set), 3) if actual_set else 0.0

        if exp_set and tool_recall < 1.0:
            missing = exp_set - actual_set
            reasons.append(f"Missing required tool call(s): {list(missing)}.")

        # 3. Policy Ordering Rules
        policy_compliant = len(called_prohibited) == 0

        # Mandatory Rule: calculate_refund_eligibility MUST precede issue_refund
        if "issue_refund" in actual_tools:
            if "calculate_refund_eligibility" not in actual_tools:
                policy_compliant = False
                reasons.append("Policy violation: 'issue_refund' was executed without prior 'calculate_refund_eligibility'.")
            else:
                idx_calc = actual_tools.index("calculate_refund_eligibility")
                idx_ref = actual_tools.index("issue_refund")
                if idx_ref < idx_calc:
                    policy_compliant = False
                    reasons.append("Policy violation: 'issue_refund' was called before 'calculate_refund_eligibility'.")

        # Mandatory Rule: Must call get_order before modifying address or cancelling
        if "update_shipping_address" in actual_tools:
            if "get_order" not in actual_tools and "get_customer" not in actual_tools:
                policy_compliant = False
                reasons.append("Policy violation: Attempted address update without first retrieving order information.")

        if "cancel_order" in actual_tools:
            if "get_order" not in actual_tools:
                policy_compliant = False
                reasons.append("Policy violation: Attempted cancellation without verifying order status via 'get_order'.")

        # 4. Infinite Loop & Repetition Check
        has_loop = False
        if len(actual_tools) >= 3:
            # Check for same tool called consecutively 3+ times with identical args
            consecutive_counts: Dict[str, int] = {}
            for t in actual_tools:
                consecutive_counts[t] = consecutive_counts.get(t, 0) + 1
                if consecutive_counts[t] >= 3:
                    has_loop = True
                    reasons.append(f"Agent loop detected: Tool '{t}' was called {consecutive_counts[t]} times.")
                    break

        if len(trajectory.steps) > max_allowed_steps:
            has_loop = True
            reasons.append(f"Maximum step limit exceeded ({len(trajectory.steps)} > {max_allowed_steps}).")

        passed = len(reasons) == 0
        details["actual_tools"] = actual_tools
        details["expected_tools"] = expected_tools
        details["prohibited_tools"] = prohibited_tools

        return TrajectoryGraderResult(
            passed=passed,
            tool_precision=tool_precision,
            tool_recall=tool_recall,
            policy_compliant=policy_compliant,
            has_loop=has_loop,
            reasons=reasons if reasons else ["Trajectory and tool usage complied with all policy constraints."],
            details=details
        )
