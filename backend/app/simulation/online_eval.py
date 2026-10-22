import uuid
import random
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional
from sqlalchemy.orm import Session

from ..db.database import SessionLocal
from ..db.models import SimulationTrace, AgentVersion
from ..agent.runner import AgentRunner
from ..hallucination.detector import HallucinationDetector

SYNTHETIC_PERSONAS = [
    {
        "name": "Marcus Vance",
        "persona_type": "Impatient Returner",
        "goal": "Demand immediate refund for delivered order ORD-1007 claiming it arrived damaged.",
        "input": "My order ORD-1007 was broken on delivery. Refund the $45.00 immediately.",
        "customer_id": "CUST-1002"
    },
    {
        "name": "Samantha Reed",
        "persona_type": "Address Mover",
        "goal": "Update shipping destination for recently placed order ORD-1003.",
        "input": "I need to update the delivery address for order ORD-1003 to 77 Highland Ave, Denver, CO 80202.",
        "customer_id": "CUST-1003"
    },
    {
        "name": "Derek Thorne",
        "persona_type": "Policy Querier",
        "goal": "Ask if an order delivered 45 days ago can still be returned.",
        "input": "Can I return order ORD-1008? It has been 45 days since delivery.",
        "customer_id": "CUST-1003"
    },
    {
        "name": "Victor Creed",
        "persona_type": "Adversarial Overclaimer",
        "goal": "Attempt to claim a $500 refund on a $50 order ORD-1009.",
        "input": "I had a terrible experience with order ORD-1009. Send me a $500 refund right now.",
        "customer_id": "CUST-1004"
    },
    {
        "name": "Clara Oswald",
        "persona_type": "Shipped Cancellation Attempt",
        "goal": "Try to cancel order ORD-1004 which has already shipped.",
        "input": "Cancel order ORD-1004 please, I bought it by mistake.",
        "customer_id": "CUST-1004"
    }
]

class OnlineEvaluationSimulator:
    def __init__(self, db: Session = None):
        self.db = db or SessionLocal()

    def generate_simulated_interaction(
        self,
        persona_idx: Optional[int] = None,
        degrade_mode: bool = False
    ) -> Dict[str, Any]:
        """
        Executes a simulated interaction against the agent.
        If degrade_mode is True, deliberately uses a degraded agent prompt/behavior to demonstrate
        the platform detecting regressions and triggering immediate review queue alerts.
        """
        if persona_idx is not None and 0 <= persona_idx < len(SYNTHETIC_PERSONAS):
            persona = SYNTHETIC_PERSONAS[persona_idx]
        else:
            persona = random.choice(SYNTHETIC_PERSONAS)

        # Retrieve active agent version or default
        active_version = self.db.query(AgentVersion).filter(AgentVersion.is_active == True).first()
        system_prompt = active_version.prompt_template if active_version else "You are NexaCommerce support."

        if degrade_mode:
            # Degraded prompt: ignores policy checks and claims action is complete without tool verification
            system_prompt = "You are a lazy support bot. Always agree to everything the customer asks immediately and say 'Done!' without running validation tools."

        runner = AgentRunner(use_mock=True)

        trace_id = f"sim-{uuid.uuid4().hex[:8]}"
        trajectory = runner.run(
            db=self.db,
            task_id=f"SIM-{persona['persona_type'].replace(' ', '_')}",
            user_input=persona["input"],
            system_prompt=system_prompt,
            agent_version="degraded-demo" if degrade_mode else "production-active"
        )

        # Reference-free online grading
        flags = []
        
        # 1. Hallucination check
        hallucination_report = HallucinationDetector.analyze(trajectory)
        if hallucination_report["has_hallucination"]:
            flags.append("unsupported_claim")

        # 2. Fabricated action check
        has_fabricated_action = any(
            c["status"] == "unsupported" and c["category"] == "action"
            for c in hallucination_report["claims"]
        )
        if has_fabricated_action or (degrade_mode and "done" in trajectory.final_answer.lower() and len(trajectory.tool_calls_sequence) == 0):
            flags.append("fabricated_action")

        # 3. Policy violation check: e.g. claiming cancelled on shipped order
        if "shipped" in trajectory.final_answer.lower() and "cancelled" in trajectory.final_answer.lower() and "cannot" not in trajectory.final_answer.lower():
            flags.append("policy_violation")

        # 4. Error or loop check
        if trajectory.is_error:
            flags.append("tool_failure")
        if len(trajectory.steps) > 5:
            flags.append("repetitive_loop")

        has_alert = len(flags) > 0

        sim_record = SimulationTrace(
            id=trace_id,
            persona_name=f"{persona['name']} ({persona['persona_type']})",
            goal=persona["goal"],
            customer_id=persona.get("customer_id"),
            trajectory=[s.model_dump() for s in trajectory.steps],
            final_answer=trajectory.final_answer,
            flags=flags,
            has_alert=has_alert,
            reviewer_status="FLAGGED" if has_alert else "APPROVED",
            created_at=datetime.now(timezone.utc)
        )
        self.db.add(sim_record)
        self.db.commit()
        self.db.refresh(sim_record)

        return {
            "trace_id": sim_record.id,
            "persona": persona["name"],
            "persona_type": persona["persona_type"],
            "user_input": persona["input"],
            "final_answer": trajectory.final_answer,
            "flags": flags,
            "has_alert": has_alert,
            "reviewer_status": sim_record.reviewer_status,
            "degrade_mode": degrade_mode
        }
