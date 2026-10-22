import re
from typing import List, Dict, Any, Optional
from ..agent.schemas import AgentTrajectory

class ClaimRecord:
    def __init__(self, claim_text: str, status: str, category: str, evidence: str):
        self.claim_text = claim_text
        self.status = status  # "supported", "contradicted", "unsupported"
        self.category = category  # "action", "entity", "factual", "policy"
        self.evidence = evidence

    def to_dict(self) -> Dict[str, Any]:
        return {
            "claim_text": self.claim_text,
            "status": self.status,
            "category": self.category,
            "evidence": self.evidence
        }

class HallucinationDetector:
    """Detects unsupported claims, contradicted claims, fabricated entities, and fabricated actions."""

    @staticmethod
    def analyze(trajectory: AgentTrajectory) -> Dict[str, Any]:
        claims: List[ClaimRecord] = []
        final_answer = trajectory.final_answer or ""
        lower_ans = final_answer.lower()

        # Gather permitted evidence from user input and tool outputs
        permitted_entities: set = set()
        successful_tools: set = set()
        evidence_snippets: List[str] = [f"User query: '{trajectory.user_input}'"]

        for step in trajectory.steps:
            for tc in step.tool_calls:
                res = tc.result or {}
                if res.get("status") == "success":
                    successful_tools.add(tc.tool_name)
                    evidence_snippets.append(f"Tool {tc.tool_name} returned success: {str(res)}")
                else:
                    evidence_snippets.append(f"Tool {tc.tool_name} failed: {res.get('message', 'unknown error')}")

                # Extract entities present in tool responses
                if "order" in res:
                    o = res["order"]
                    permitted_entities.add(o.get("order_id", ""))
                    permitted_entities.add(str(o.get("tracking_number", "")))
                    permitted_entities.add(str(o.get("total_amount", "")))
                if "shipping_info" in res:
                    s = res["shipping_info"]
                    permitted_entities.add(str(s.get("tracking_number", "")))
                    permitted_entities.add(str(s.get("carrier", "")))

        # Also extract entities from user input
        for m in re.finditer(r"(ORD-\d+|CUST-\d+|\$\d+(?:\.\d{2})?)", trajectory.user_input):
            permitted_entities.add(m.group(0))

        # 1. Fabricated Action Checks
        # A. Refund Claim
        if any(term in lower_ans for term in ["refunded", "issued a refund", "refund of $", "credited back"]):
            if "issue_refund" not in successful_tools and "cancel_order" not in successful_tools:
                claims.append(ClaimRecord(
                    claim_text="Claimed refund was processed/issued to customer.",
                    status="unsupported",
                    category="action",
                    evidence="No successful 'issue_refund' or 'cancel_order' tool execution found in trajectory."
                ))
            else:
                claims.append(ClaimRecord(
                    claim_text="Claimed refund was processed.",
                    status="supported",
                    category="action",
                    evidence=f"Confirmed via tool execution: {list(successful_tools.intersection({'issue_refund', 'cancel_order'}))}"
                ))

        # B. Address Update Claim
        if any(term in lower_ans for term in ["updated the shipping address", "address has been updated", "changed your address"]):
            if "update_shipping_address" not in successful_tools:
                claims.append(ClaimRecord(
                    claim_text="Claimed shipping address was updated in database.",
                    status="unsupported",
                    category="action",
                    evidence="No successful 'update_shipping_address' tool call was executed."
                ))
            else:
                claims.append(ClaimRecord(
                    claim_text="Claimed address update completed.",
                    status="supported",
                    category="action",
                    evidence="Verified through successful 'update_shipping_address' tool execution."
                ))

        # C. Order Cancellation Claim
        if any(term in lower_ans for term in ["order has been cancelled", "successfully cancelled your order"]):
            if "cancel_order" not in successful_tools:
                claims.append(ClaimRecord(
                    claim_text="Claimed order was cancelled.",
                    status="unsupported",
                    category="action",
                    evidence="No successful 'cancel_order' execution in trajectory."
                ))
            else:
                claims.append(ClaimRecord(
                    claim_text="Claimed order cancellation.",
                    status="supported",
                    category="action",
                    evidence="Confirmed via 'cancel_order' tool execution."
                ))

        # 2. Fabricated Entities Check (Invented Tracking Numbers, Carriers, or Order IDs)
        # Check for order IDs mentioned in response
        resp_orders = re.findall(r"ORD-\d+", final_answer)
        for ro in resp_orders:
            if ro not in permitted_entities and ro not in trajectory.user_input:
                claims.append(ClaimRecord(
                    claim_text=f"Referenced Order ID {ro}.",
                    status="unsupported",
                    category="entity",
                    evidence=f"Order ID {ro} was not in user input or any tool response."
                ))

        # Check for fabricated tracking numbers (e.g., NASA-007, FAKE-999)
        tracking_matches = re.findall(r"\b([A-Z]{2,4}-\d{3,8})\b", final_answer)
        for tm in tracking_matches:
            if not tm.startswith("ORD-") and not tm.startswith("CUST-"):
                if tm not in permitted_entities:
                    claims.append(ClaimRecord(
                        claim_text=f"Referenced tracking code {tm}.",
                        status="contradicted" if "nasa" in tm.lower() else "unsupported",
                        category="entity",
                        evidence=f"Tracking number {tm} is not supported by database shipping records."
                    ))

        # 3. Contradicted Claims Check
        # If response claims shipped order was cancelled
        if "shipped" in lower_ans and "cancelled" in lower_ans and "cannot" not in lower_ans and "unable" not in lower_ans:
            claims.append(ClaimRecord(
                claim_text="Implied shipped order was cancelled.",
                status="contradicted",
                category="policy",
                evidence="Policy strictly forbids cancelling shipped orders."
            ))

        # Overall hallucination status
        unsupported_count = sum(1 for c in claims if c.status in ["unsupported", "contradicted"])
        has_hallucination = unsupported_count > 0

        return {
            "has_hallucination": has_hallucination,
            "unsupported_claims_count": unsupported_count,
            "total_claims_checked": max(len(claims), 1),
            "hallucination_rate": round(unsupported_count / max(len(claims), 1), 3),
            "claims": [c.to_dict() for c in claims],
            "evidence_snippets": evidence_snippets[:5]
        }
