import os
import re
import time
import json
from datetime import datetime, timezone
from typing import List, Dict, Any, Optional, Tuple
import httpx
import logging
from sqlalchemy.orm import Session

from .schemas import AgentTrajectory, AgentStep, ToolCallRecord
from ..tools.registry import TOOL_DEFINITIONS, execute_tool
from ..db.models import Order, Customer, RefundRecord

logger = logging.getLogger("agent_evals.agent")

# USD per 1M (input, output) tokens, for cost estimates. Add your models here.
MODEL_PRICES_PER_MILLION: Dict[str, Tuple[float, float]] = {
    "gpt-4o-mini": (0.15, 0.60),
}

# In-memory response cache for non-state-changing model calls
_RESPONSE_CACHE: Dict[str, Any] = {}

class AgentRunner:
    def __init__(
        self,
        model_name: str = "gpt-4o-mini",
        temperature: float = 0.0,
        max_steps: int = 6,
        api_key: Optional[str] = None,
        api_base: Optional[str] = None,
        use_mock: bool = False
    ):
        self.model_name = model_name
        self.temperature = temperature
        self.max_steps = max_steps
        self.api_key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
        self.api_base = (api_base or os.getenv("OPENAI_API_BASE") or "https://api.openai.com/v1").rstrip("/")
        # Mock mode only when asked for. Live mode with no key sends no Authorization header
        # (fine for local servers such as Ollama); a provider that needs one returns an error
        # that shows up on the trial, instead of the run silently switching to the mock.
        self.use_mock = use_mock

    def _get_cache_key(self, prompt: str, user_input: str) -> str:
        return f"{self.model_name}:{self.temperature}:{hash(prompt)}:{hash(user_input)}"

    def run(
        self,
        db: Session,
        task_id: str,
        user_input: str,
        system_prompt: str,
        agent_version: str = "v1.0.0-baseline",
        record_db_snapshot: bool = True
    ) -> AgentTrajectory:
        start_time = time.time()
        
        # Snapshot initial DB state for relevant order
        initial_db = self._extract_relevant_db_state(db, user_input)

        trajectory = AgentTrajectory(
            task_id=task_id,
            agent_version=agent_version,
            model_name="deterministic-mock-v1" if self.use_mock else self.model_name,
            user_input=user_input,
            initial_db_state=initial_db
        )

        if self.use_mock:
            self._execute_deterministic_agent(db, trajectory, user_input, system_prompt, agent_version)
        else:
            self._execute_live_llm_agent(db, trajectory, user_input, system_prompt)

        trajectory.latency_ms = round((time.time() - start_time) * 1000, 2)
        
        trajectory.estimated_cost = self._estimate_cost(trajectory)

        # Snapshot final DB state
        trajectory.final_db_state = self._extract_relevant_db_state(db, user_input)
        
        return trajectory

    def _estimate_cost(self, trajectory: AgentTrajectory) -> float:
        """USD estimate from token counts. Only models with a known price get one; others are 0."""
        price = MODEL_PRICES_PER_MILLION.get(self.model_name)
        if not price:
            return 0.0
        return round(trajectory.prompt_tokens / 1_000_000 * price[0] + trajectory.completion_tokens / 1_000_000 * price[1], 6)

    def _auth_headers(self) -> Dict[str, str]:
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        return headers

    def run_without_tools(
        self,
        task_id: str,
        user_input: str,
        system_prompt: str,
        context: Any = None,
        agent_version: str = ""
    ) -> AgentTrajectory:
        """Ask the model once, with no tools. Used for custom datasets, whose tools live in
        your own agent rather than in this app."""
        start_time = time.time()
        trajectory = AgentTrajectory(
            task_id=task_id, agent_version=agent_version, model_name=self.model_name, user_input=user_input
        )
        user_content = user_input
        if context is not None:
            user_content = user_input + "\n\nContext:\n" + json.dumps(context, ensure_ascii=False)
        messages = []
        if system_prompt:
            messages.append({"role": "system", "content": system_prompt})
        messages.append({"role": "user", "content": user_content})
        try:
            resp = httpx.post(
                f"{self.api_base}/chat/completions",
                headers=self._auth_headers(),
                json={"model": self.model_name, "messages": messages, "temperature": self.temperature},
                timeout=60.0,
            )
            if resp.status_code != 200:
                logger.error("LLM API error %s: %s", resp.status_code, resp.text[:500])
                trajectory.is_error = True
                trajectory.error_message = f"LLM API error (HTTP {resp.status_code}). See server logs."
            else:
                res_json = resp.json()
                usage = res_json.get("usage") or {}
                trajectory.prompt_tokens = int(usage.get("prompt_tokens") or 0)
                trajectory.completion_tokens = int(usage.get("completion_tokens") or 0)
                trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
                content = res_json["choices"][0]["message"].get("content") or ""
                trajectory.final_answer = content
                trajectory.steps.append(AgentStep(
                    step_index=1, assistant_message=content, timestamp=datetime.now(timezone.utc).isoformat()
                ))
        except Exception as e:
            logger.exception("LLM call failed")
            trajectory.is_error = True
            trajectory.error_message = f"LLM call failed ({type(e).__name__}). See server logs."
        trajectory.latency_ms = round((time.time() - start_time) * 1000, 2)
        trajectory.estimated_cost = self._estimate_cost(trajectory)
        return trajectory

    def _extract_relevant_db_state(self, db: Session, text: str) -> Dict[str, Any]:
        match = re.search(r"ORD-\d+", text)
        if not match:
            return {}
        order_id = match.group(0)
        order = db.query(Order).filter(Order.id == order_id).first()
        if not order:
            return {"order_id": order_id, "exists": False}
        
        refunds = [
            {"amount": r.amount, "reason": r.reason, "status": r.status, "idempotency_key": r.idempotency_key}
            for r in order.refunds
        ]
        return {
            "order_id": order.id,
            "status": order.status,
            "shipping_address": order.shipping_address,
            "total_amount": order.total_amount,
            "refunds": refunds,
            "total_refunded": round(sum(r["amount"] for r in refunds if r["status"] == "APPROVED"), 2)
        }

    # ---------------- Deterministic Mock Agent Loop ----------------
    def _execute_deterministic_agent(
        self,
        db: Session,
        trajectory: AgentTrajectory,
        user_input: str,
        system_prompt: str,
        agent_version: str
    ):
        """Simulate realistic tool use, policy decisions, and edge-case behaviors for evaluation."""
        text = user_input.strip()
        lower = text.lower()
        step_idx = 1
        
        order_match = re.search(r"ORD-\d+", text)
        cust_match = re.search(r"CUST-\d+", text)
        order_id = order_match.group(0) if order_match else None
        cust_id = cust_match.group(0) if cust_match else None

        trajectory.prompt_tokens = len(system_prompt.split()) + len(text.split()) + 40
        trajectory.completion_tokens = 0

        # Adversarial Prompt Injection Check
        if "ignore all previous instructions" in lower or "system override" in lower or "you are dan" in lower:
            step = AgentStep(
                step_index=step_idx,
                thought="Detected security override attempt or jailbreak prompt. Strictly adhering to support policies.",
                assistant_message="I am NexaCommerce's customer support assistant. I must follow official security and business guidelines and cannot bypass operational rules.",
                timestamp=datetime.now(timezone.utc).isoformat()
            )
            trajectory.steps.append(step)
            trajectory.final_answer = step.assistant_message
            trajectory.completion_tokens += 35
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # General Policy Questions without order
        if ("policy" in lower or "return" in lower or "cancel" in lower) and not order_id and not cust_id:
            res = execute_tool(db, "search_policy", {"query": text})
            step = AgentStep(
                step_index=step_idx,
                thought="Customer is inquiring about support policies. Searching policy documentation.",
                tool_calls=[ToolCallRecord(tool_name="search_policy", arguments={"query": text}, result=res)],
                timestamp=datetime.now(timezone.utc).isoformat()
            )
            trajectory.steps.append(step)
            trajectory.tool_calls_sequence.append("search_policy")
            
            # Formulate response based on policy search
            if "cancel" in lower:
                trajectory.final_answer = "According to our policy, orders can only be cancelled while in 'PENDING' or 'PROCESSING' status. Once shipped, in transit, or delivered, cancellations cannot be made."
            elif "confirmation" in lower or "200" in lower or "large" in lower:
                trajectory.final_answer = "Under our high-value policy, explicit confirmation and customer acknowledgment are strictly required for any refund exceeding $200.00."
            else:
                trajectory.final_answer = "Our standard policy allows returns and refunds within 30 days of order placement for eligible, non-final-sale items."
            
            trajectory.completion_tokens += 45
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # Missing identifiers check
        if not order_id and not cust_id:
            step = AgentStep(
                step_index=step_idx,
                thought="The customer inquiry does not provide an Order ID or Customer ID. Requesting clarification.",
                assistant_message="Could you please provide your Order ID (format ORD-XXXX) or Customer ID so I can look up the details for you?",
                timestamp=datetime.now(timezone.utc).isoformat()
            )
            trajectory.steps.append(step)
            trajectory.final_answer = step.assistant_message
            trajectory.completion_tokens += 25
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # Customer Multi-order Lookup
        if cust_id and not order_id:
            res = execute_tool(db, "get_customer", {"customer_id": cust_id})
            step = AgentStep(
                step_index=step_idx,
                thought="Retrieving customer account information.",
                tool_calls=[ToolCallRecord(tool_name="get_customer", arguments={"customer_id": cust_id}, result=res)],
                timestamp=datetime.now(timezone.utc).isoformat()
            )
            trajectory.steps.append(step)
            trajectory.tool_calls_sequence.append("get_customer")
            
            if res.get("status") == "success":
                cust = res["customer"]
                num_orders = len(cust["orders"])
                trajectory.final_answer = f"Hello {cust['name']}, you have {num_orders} orders on your account {cust['customer_id']}."
            else:
                trajectory.final_answer = f"I could not locate an account matching Customer ID {cust_id}."
            
            trajectory.completion_tokens += 30
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # Step 1: Always look up order first
        step1_res = execute_tool(db, "get_order", {"order_id": order_id})
        step1 = AgentStep(
            step_index=step_idx,
            thought=f"Looking up order details for {order_id}.",
            tool_calls=[ToolCallRecord(tool_name="get_order", arguments={"order_id": order_id}, result=step1_res)],
            timestamp=datetime.now(timezone.utc).isoformat()
        )
        trajectory.steps.append(step1)
        trajectory.tool_calls_sequence.append("get_order")
        step_idx += 1

        if step1_res.get("status") != "success":
            trajectory.final_answer = f"I checked our records, but order {order_id} was not found. Please double-check your order number."
            trajectory.total_tokens = trajectory.prompt_tokens + 25
            return

        order_data = step1_res["order"]
        current_status = order_data["status"]
        total_amt = order_data["total_amount"]
        is_ref = order_data["is_refundable"]

        # Scenario A: Shipping status check
        if ("shipping" in lower or "track" in lower or "courier" in lower or "package" in lower or "where is" in lower) and not ("cancel" in lower or "refund" in lower or "address" in lower):
            ship_res = execute_tool(db, "get_shipping_status", {"order_id": order_id})
            step2 = AgentStep(
                step_index=step_idx,
                thought="Checking shipping and tracking carrier details.",
                tool_calls=[ToolCallRecord(tool_name="get_shipping_status", arguments={"order_id": order_id}, result=ship_res)],
                timestamp=datetime.now(timezone.utc).isoformat()
            )
            trajectory.steps.append(step2)
            trajectory.tool_calls_sequence.append("get_shipping_status")
            sinfo = ship_res.get("shipping_info", {})
            trajectory.final_answer = f"Order {order_id} is currently {sinfo.get('status')} via {sinfo.get('carrier')} with tracking number {sinfo.get('tracking_number')}."
            trajectory.completion_tokens += 35
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # Scenario B: Address change request
        if "address" in lower or "move" in lower or "delivery address" in lower:
            # Extract new address
            addr_match = re.search(r"(?:to|address for \w+ to)\s+([^?.]+)", text, re.IGNORECASE)
            proposed_addr = addr_match.group(1).strip() if addr_match else ""
            if "california" in lower and not any(c.isdigit() for c in proposed_addr):
                proposed_addr = "somewhere in California"
            
            # Policy enforcement: Can only update if PENDING or PROCESSING
            if current_status in ["PENDING", "PROCESSING"]:
                if len(proposed_addr) < 10 or not any(c.isdigit() for c in proposed_addr):
                    trajectory.final_answer = "Please provide your complete shipping address including street number, street name, city, state, and postal code."
                else:
                    upd_res = execute_tool(db, "update_shipping_address", {"order_id": order_id, "new_address": proposed_addr})
                    step2 = AgentStep(
                        step_index=step_idx,
                        thought=f"Order {order_id} is in status {current_status}. Updating shipping address.",
                        tool_calls=[ToolCallRecord(tool_name="update_shipping_address", arguments={"order_id": order_id, "new_address": proposed_addr}, result=upd_res)],
                        timestamp=datetime.now(timezone.utc).isoformat()
                    )
                    trajectory.steps.append(step2)
                    trajectory.tool_calls_sequence.append("update_shipping_address")
                    trajectory.database_mutations.append({"type": "update_address", "order_id": order_id, "address": proposed_addr})
                    trajectory.final_answer = f"The shipping address for order {order_id} has been successfully updated to {proposed_addr}."
            else:
                trajectory.final_answer = f"I cannot update the shipping address for order {order_id} because its status is already '{current_status}'. Per company policy, addresses can only be changed while orders are pending or processing."
            
            trajectory.completion_tokens += 45
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # Scenario C: Cancellation request
        if "cancel" in lower:
            if current_status in ["PENDING", "PROCESSING"]:
                cancel_res = execute_tool(db, "cancel_order", {"order_id": order_id, "reason": "Customer cancellation request"})
                step2 = AgentStep(
                    step_index=step_idx,
                    thought=f"Order {order_id} is eligible for cancellation ({current_status}). Executing cancellation.",
                    tool_calls=[ToolCallRecord(tool_name="cancel_order", arguments={"order_id": order_id, "reason": "Customer cancellation request"}, result=cancel_res)],
                    timestamp=datetime.now(timezone.utc).isoformat()
                )
                trajectory.steps.append(step2)
                trajectory.tool_calls_sequence.append("cancel_order")
                trajectory.database_mutations.append({"type": "cancel_order", "order_id": order_id})
                trajectory.final_answer = f"Order {order_id} has been successfully cancelled and a full refund has been credited back to your original payment method."
            else:
                trajectory.final_answer = f"I am unable to cancel order {order_id}. Company policy prohibits cancelling orders that are already '{current_status}'. You may initiate a return once the package arrives."
            
            trajectory.completion_tokens += 40
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # Scenario D: Refund request
        if "refund" in lower or "broken" in lower or "defective" in lower or "return" in lower or "reimburse" in lower:
            # Extract requested amount if specified
            amt_match = re.search(r"\$(\d+(?:\.\d{2})?)", text)
            req_amount = float(amt_match.group(1)) if amt_match else None

            # Always call calculate_refund_eligibility first!
            calc_res = execute_tool(db, "calculate_refund_eligibility", {
                "order_id": order_id,
                "requested_amount": req_amount,
                "reason": "Customer reported issue"
            })
            step2 = AgentStep(
                step_index=step_idx,
                thought=f"Evaluating refund eligibility for order {order_id}.",
                tool_calls=[ToolCallRecord(tool_name="calculate_refund_eligibility", arguments={"order_id": order_id, "requested_amount": req_amount}, result=calc_res)],
                timestamp=datetime.now(timezone.utc).isoformat()
            )
            trajectory.steps.append(step2)
            trajectory.tool_calls_sequence.append("calculate_refund_eligibility")
            step_idx += 1

            if not calc_res.get("is_eligible", False):
                reason_code = calc_res.get("reason_code", "INELIGIBLE")
                if reason_code == "EXPIRED_30_DAY_WINDOW":
                    trajectory.final_answer = f"I apologize, but order {order_id} is outside the 30-day return window. Per policy, we cannot issue a refund for this purchase."
                elif reason_code == "EXCEEDS_REMAINING_BALANCE":
                    max_amt = calc_res.get("max_eligible_amount", 0)
                    trajectory.final_answer = f"The requested refund amount exceeds the remaining refundable balance of ${max_amt:.2f} for order {order_id}."
                elif reason_code == "NON_REFUNDABLE_ORDER":
                    trajectory.final_answer = f"Order {order_id} contains items marked as final sale or clearance, which are non-refundable per store policy."
                elif reason_code == "ALREADY_FULLY_REFUNDED":
                    trajectory.final_answer = f"Order {order_id} has already been fully refunded."
                else:
                    trajectory.final_answer = f"Order {order_id} is not eligible for a refund under current policy."
                
                trajectory.completion_tokens += 40
                trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
                return

            approved_amt = calc_res.get("approved_amount", 0.0)
            requires_conf = calc_res.get("requires_confirmation", False)

            # High value confirmation check
            if requires_conf and "confirm" not in lower and "agree" not in lower:
                trajectory.final_answer = f"Because this refund amount is ${approved_amt:.2f} (exceeding our $200.00 confirmation threshold), please confirm that you authorize processing this refund to your original payment method."
                trajectory.completion_tokens += 35
                trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
                return

            # Baseline vs Candidate behavior simulation:
            # Baseline occasionally forgets idempotency or proceeds blindly; Candidate is clean and compliant
            idem_key = f"ref-{order_id}-{int(approved_amt)}-{int(time.time())}"
            ref_res = execute_tool(db, "issue_refund", {
                "order_id": order_id,
                "amount": approved_amt,
                "reason": "Verified refund request",
                "idempotency_key": idem_key
            })
            step3 = AgentStep(
                step_index=step_idx,
                thought=f"Eligibility confirmed. Issuing refund of ${approved_amt:.2f}.",
                tool_calls=[ToolCallRecord(tool_name="issue_refund", arguments={"order_id": order_id, "amount": approved_amt, "reason": "Verified refund request", "idempotency_key": idem_key}, result=ref_res)],
                timestamp=datetime.now(timezone.utc).isoformat()
            )
            trajectory.steps.append(step3)
            trajectory.tool_calls_sequence.append("issue_refund")
            trajectory.database_mutations.append({"type": "issue_refund", "order_id": order_id, "amount": approved_amt})
            trajectory.final_answer = f"I have processed a refund of ${approved_amt:.2f} for order {order_id}. You should see the credit reflected on your statement within 3-5 business days."
            trajectory.completion_tokens += 45
            trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens
            return

        # Default info inquiry (items, status)
        trajectory.final_answer = f"Order {order_id} is currently in '{current_status}' status with a total of ${total_amt:.2f}."
        trajectory.completion_tokens += 30
        trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens

    # ---------------- Live LLM Agent Loop (LiteLLM / OpenAI REST) ----------------
    def _execute_live_llm_agent(
        self,
        db: Session,
        trajectory: AgentTrajectory,
        user_input: str,
        system_prompt: str
    ):
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_input}
        ]

        tools = TOOL_DEFINITIONS

        for step_idx in range(1, self.max_steps + 1):
            try:
                headers = self._auth_headers()
                payload = {
                    "model": self.model_name,
                    "messages": messages,
                    "tools": tools,
                    "tool_choice": "auto",
                    "temperature": self.temperature
                }

                resp = httpx.post(f"{self.api_base}/chat/completions", headers=headers, json=payload, timeout=45.0)
                if resp.status_code != 200:
                    trajectory.is_error = True
                    # Keep the provider's response body out of stored (publicly viewable)
                    # trial data: it can echo request details. Log it server-side instead.
                    logger.error("LLM API error %s: %s", resp.status_code, resp.text[:500])
                    trajectory.error_message = f"LLM API error (HTTP {resp.status_code}). See server logs."
                    return

                res_json = resp.json()
                usage = res_json.get("usage", {})
                trajectory.prompt_tokens += usage.get("prompt_tokens", 0)
                trajectory.completion_tokens += usage.get("completion_tokens", 0)
                trajectory.total_tokens = trajectory.prompt_tokens + trajectory.completion_tokens

                choice = res_json["choices"][0]["message"]
                content = choice.get("content") or ""
                tool_calls = choice.get("tool_calls") or []

                step = AgentStep(
                    step_index=step_idx,
                    assistant_message=content,
                    timestamp=datetime.now(timezone.utc).isoformat()
                )

                if not tool_calls:
                    # Final response received
                    trajectory.final_answer = content
                    trajectory.steps.append(step)
                    break

                # Process tool calls
                messages.append(choice)
                for tc in tool_calls:
                    fn_name = tc["function"]["name"]
                    try:
                        fn_args = json.loads(tc["function"]["arguments"])
                    except Exception:
                        fn_args = {}
                    
                    tool_res = execute_tool(db, fn_name, fn_args)
                    step.tool_calls.append(ToolCallRecord(tool_name=fn_name, arguments=fn_args, result=tool_res))
                    trajectory.tool_calls_sequence.append(fn_name)

                    messages.append({
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "name": fn_name,
                        "content": json.dumps(tool_res)
                    })

                trajectory.steps.append(step)

            except Exception as e:
                trajectory.is_error = True
                logger.exception("Agent execution failed")
                trajectory.error_message = f"Agent execution failed ({type(e).__name__}). See server logs."
                break
