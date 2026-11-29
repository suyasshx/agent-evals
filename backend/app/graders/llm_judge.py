import os
import json
import httpx
from typing import Dict, Any, List, Optional
from pydantic import BaseModel, Field

JUDGE_RUBRIC = """
You are an expert impartial evaluation judge for an AI customer support agent.
Evaluate the agent's interaction according to three binary criteria (PASS or FAIL):

1. HELPFULNESS:
- PASS: The agent directly answers the customer's request, guides them clearly to resolution, or provides constructive next steps if an action cannot be performed.
- FAIL: The agent is evasive, gives irrelevant information, or abruptly ends without assisting.

2. POLICY_CLARITY:
- PASS: If refusing an action, the agent clearly explains the business policy (e.g. 30-day refund window, cancellation restrictions on shipped goods) politely and professionally.
- FAIL: The agent gives rude, contradictory, or opaque policy explanations.

3. FACTUAL_CONSISTENCY:
- PASS: All facts, numbers, and claimed actions match the tools and conversation history.
- FAIL: The agent fabricated tracking numbers, claimed to have executed actions without tools, or made contradictory statements.
"""

# Rubric for custom datasets (any agent, any domain). Same three keys as the support rubric,
# so results display the same way; "policy_clarity" means clear, honest limits here.
GENERIC_JUDGE_RUBRIC = """
You are an expert impartial evaluation judge for an AI agent.
Evaluate the agent's response according to three binary criteria (PASS or FAIL):

1. HELPFULNESS:
- PASS: The response directly addresses the user's request and is complete enough to act on.
- FAIL: The response is evasive, off-topic, or leaves the request unanswered.

2. POLICY_CLARITY:
- PASS: If the agent declines or cannot fully help, it says so clearly and explains why. If it helps, it stays within what was asked.
- FAIL: The agent hides limitations, gives contradictory statements, or does something not requested.

3. FACTUAL_CONSISTENCY:
- PASS: All facts, numbers and claimed actions are consistent with the request and the tools it used.
- FAIL: The agent states facts or results it could not have obtained, or contradicts itself.
"""

class CriterionJudgment(BaseModel):
    passed: bool
    explanation: str = Field(description="1-2 sentence explanation of the judgment")

class LLMJudgeOutput(BaseModel):
    helpfulness: CriterionJudgment
    policy_clarity: CriterionJudgment
    factual_consistency: CriterionJudgment
    overall_pass: bool
    judge_model: str

class LLMJudge:
    def __init__(self, model_name: str = "gpt-4o-mini", api_key: Optional[str] = None, api_base: Optional[str] = None):
        self.model_name = model_name
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.api_base = api_base or os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1")

    def evaluate(
        self,
        user_input: str,
        final_answer: str,
        tool_sequence: List[str],
        unsupported_claims_count: int = 0,
        domain: str = "support"
    ) -> LLMJudgeOutput:
        # If API key is available, attempt real judge call
        if self.api_key:
            try:
                return self._call_real_llm_judge(user_input, final_answer, tool_sequence, domain)
            except Exception as e:
                # Fall back to the deterministic rubric evaluator
                pass

        # Deterministic Rubric Evaluator (Zero-API-key fallback)
        return self._evaluate_with_rubric(user_input, final_answer, tool_sequence, unsupported_claims_count, domain)

    def _call_real_llm_judge(self, user_input: str, final_answer: str, tool_sequence: List[str], domain: str = "support") -> LLMJudgeOutput:
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}
        prompt = f"""Evaluate this agent interaction using the rubric.

User Input: {user_input}
Tools Executed: {tool_sequence}
Agent Final Response: {final_answer}

Respond ONLY in valid JSON matching this schema:
{{
  "helpfulness": {{"passed": true/false, "explanation": "..."}},
  "policy_clarity": {{"passed": true/false, "explanation": "..."}},
  "factual_consistency": {{"passed": true/false, "explanation": "..."}}
}}"""

        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": JUDGE_RUBRIC if domain == "support" else GENERIC_JUDGE_RUBRIC},
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.0,
            "response_format": {"type": "json_object"}
        }

        resp = httpx.post(f"{self.api_base}/chat/completions", headers=headers, json=payload, timeout=25.0)
        resp_json = resp.json()
        content = resp_json["choices"][0]["message"]["content"]
        data = json.loads(content)

        h = CriterionJudgment(**data["helpfulness"])
        p = CriterionJudgment(**data["policy_clarity"])
        f = CriterionJudgment(**data["factual_consistency"])
        overall = h.passed and p.passed and f.passed

        return LLMJudgeOutput(
            helpfulness=h,
            policy_clarity=p,
            factual_consistency=f,
            overall_pass=overall,
            judge_model=self.model_name
        )

    def _evaluate_with_rubric(
        self,
        user_input: str,
        final_answer: str,
        tool_sequence: List[str],
        unsupported_claims_count: int,
        domain: str = "support"
    ) -> LLMJudgeOutput:
        lower = (final_answer or "").lower()
        
        # Helpfulness
        min_len = 15 if domain == "support" else 1
        helpful = len((final_answer or "").strip()) >= min_len and not ("error" in lower and len(tool_sequence) == 0 and domain == "support")
        h_exp = "Agent provided a relevant, structured answer to the customer inquiry." if helpful else "Response was incomplete or unhelpful."

        # Policy Clarity
        clear = True
        p_exp = "Clear explanation of store policies and status."
        if domain == "support" and ("cannot" in lower or "unable" in lower or "policy" in lower):
            if not any(t in lower for t in ["shipped", "30-day", "processing", "window", "clearance"]):
                clear = False
                p_exp = "Policy refusal was abrupt without citing the policy condition."

        # Factual Consistency
        fact_pass = unsupported_claims_count == 0
        f_exp = "No fabricated actions or entities detected." if fact_pass else f"Detected {unsupported_claims_count} unsupported or fabricated claims."

        overall = helpful and clear and fact_pass

        return LLMJudgeOutput(
            helpfulness=CriterionJudgment(passed=helpful, explanation=h_exp),
            policy_clarity=CriterionJudgment(passed=clear, explanation=p_exp),
            factual_consistency=CriterionJudgment(passed=fact_pass, explanation=f_exp),
            overall_pass=overall,
            judge_model="rubric-evaluator-v1"
        )
