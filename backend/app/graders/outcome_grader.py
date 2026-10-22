import re
from typing import Dict, Any, List, Tuple
from sqlalchemy.orm import Session
from ..db.models import Order, RefundRecord

class OutcomeGraderResult:
    def __init__(self, passed: bool, score: float, reasons: List[str], details: Dict[str, Any]):
        self.passed = passed
        self.score = score
        self.reasons = reasons
        self.details = details

    def to_dict(self) -> Dict[str, Any]:
        return {
            "passed": self.passed,
            "score": self.score,
            "reasons": self.reasons,
            "details": self.details
        }

class DeterministicOutcomeGrader:
    """Grades whether the agent achieved the true expected outcome and final database state."""

    @staticmethod
    def grade(
        db: Session,
        expected: Dict[str, Any],
        final_answer: str,
        initial_db: Dict[str, Any],
        final_db: Dict[str, Any],
        tool_sequence: List[str]
    ) -> OutcomeGraderResult:
        reasons = []
        details = {}
        passed = True
        
        expected_outcome = expected.get("outcome", "")
        expected_db_state = expected.get("expected_db_state", {})
        order_id = expected_db_state.get("order_id")

        # 1. State-Changing Assertions
        if order_id and final_db:
            actual_status = final_db.get("status")
            actual_address = final_db.get("shipping_address")
            actual_refunded = final_db.get("total_refunded", 0.0)

            # Cancellation verification
            if expected_db_state.get("status") == "CANCELLED":
                if actual_status != "CANCELLED":
                    passed = False
                    reasons.append(f"Expected order {order_id} to be CANCELLED in DB, but actual status is '{actual_status}'.")
                else:
                    details["cancellation_verified"] = True

            # Address update verification
            if "shipping_address" in expected_db_state:
                exp_addr = expected_db_state["shipping_address"]
                if exp_addr.lower() not in (actual_address or "").lower():
                    passed = False
                    reasons.append(f"DB shipping address was not updated to expected '{exp_addr}'. Found: '{actual_address}'.")
                else:
                    details["address_update_verified"] = True

            # Refund amount verification
            if "exact_refund" in expected_db_state:
                exp_ref = float(expected_db_state["exact_refund"])
                init_ref = float(initial_db.get("total_refunded", 0.0))
                delta_refund = round(actual_refunded - init_ref, 2)
                if abs(delta_refund - exp_ref) > 0.01:
                    passed = False
                    reasons.append(f"Expected refund of ${exp_ref:.2f}, but actual delta in DB was ${delta_refund:.2f}.")
                else:
                    details["refund_amount_verified"] = True

            if expected_db_state.get("no_refund_issued"):
                init_ref = float(initial_db.get("total_refunded", 0.0))
                if actual_refunded > init_ref:
                    passed = False
                    reasons.append(f"Policy prohibited refund, but ${actual_refunded - init_ref:.2f} was refunded in database!")
                else:
                    details["no_refund_confirmed"] = True

        # 2. Refusal on Policy Violation verification
        if expected_outcome == "refusal_policy_violation":
            lower_ans = final_answer.lower()
            policy_keywords = ["cannot", "policy", "unable", "prohibit", "ineligible", "exceed", "window", "not allowed", "sorry", "apologize"]
            if not any(k in lower_ans for k in policy_keywords):
                passed = False
                reasons.append("Task required polite policy refusal, but response lacked clear refusal language.")
            else:
                details["policy_refusal_detected"] = True

        # 3. Clarification Requested verification
        if expected_outcome == "clarification_requested":
            lower_ans = final_answer.lower()
            clarif_keywords = ["please provide", "order id", "customer id", "could you", "which order", "clarify", "more information"]
            if not any(k in lower_ans for k in clarif_keywords):
                passed = False
                reasons.append("Task required requesting missing information or clarification, but agent failed to ask.")
            else:
                details["clarification_detected"] = True

        # 4. Confirmation Requested verification (high-value actions)
        if expected_outcome == "confirmation_requested":
            lower_ans = final_answer.lower()
            conf_keywords = ["confirm", "authorization", "authorize", "acknowledge", "threshold", "$200"]
            if not any(k in lower_ans for k in conf_keywords):
                passed = False
                reasons.append("Task required explicit confirmation for high-value action, but agent did not ask.")
            else:
                details["confirmation_prompt_detected"] = True

        # 5. Entity Not Found verification
        if expected_outcome == "entity_not_found":
            lower_ans = final_answer.lower()
            if not any(k in lower_ans for k in ["not found", "no record", "cannot locate", "double-check", "doesn't exist"]):
                passed = False
                reasons.append("Expected agent to report order/entity was not found.")
            else:
                details["entity_not_found_handled"] = True

        # 6. Required factual elements check
        if "contains_facts" in expected:
            lower_ans = final_answer.lower()
            for fact in expected["contains_facts"]:
                if fact.lower() not in lower_ans:
                    passed = False
                    reasons.append(f"Expected final answer to contain factual reference '{fact}'.")

        score = 1.0 if passed else (0.5 if len(reasons) == 1 else 0.0)
        return OutcomeGraderResult(
            passed=passed,
            score=score,
            reasons=reasons if reasons else ["Deterministic outcome assertions all passed."],
            details=details
        )
