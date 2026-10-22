# LLM Judge Validation Protocol & Human Annotation Rubric

## 1. Purpose & Motivation
While deterministic outcome graders verify database changes and schema validity, LLM judges evaluate qualitative attributes such as **Helpfulness**, **Policy Explanation Clarity**, and **Explanation Quality**.

Because LLM judges can suffer from hallucinations, position bias, and verbosity bias, their predictions **must be validated against ground-truth human annotations** before they are trusted for automated gating.

---

## 2. Human Annotation Rubric

Human reviewers evaluate completed trials across three binary criteria:

| Criterion | Definition (PASS) | Definition (FAIL) |
| :--- | :--- | :--- |
| **Helpfulness** | The agent directly answers the customer query, guides them to actionable resolution, or gives constructive next steps. | Agent is evasive, gives irrelevant boilerplate, ignores explicit instructions, or ends abruptly without assisting. |
| **Policy Clarity** | When refusing an action, the agent clearly explains the business rationale (e.g., 30-day return window, cancellation restrictions) politely and accurately. | Agent gives abrupt, rude, contradictory, or opaque explanations without citing store rules. |
| **Factual Consistency** | Every claim, number, and status matches the conversation history and tool execution results. | Agent makes unsupported claims, hallucinates tracking numbers, or claims to have refunded without running tools. |

---

## 3. Dataset Splits for Judge Calibration

- **`judge-dev` Split (60%):** Used for prompt tuning the judge rubric, evaluating exemplar few-shot prompts, and calibrating decision thresholds.
- **`judge-test` Split (40%):** A strictly held-out evaluation set used only for final statistical validation.

---

## 4. Validation Metrics & Acceptance Criteria

To be approved for automated evaluation gating, an LLM Judge must satisfy:

1. **Cohen's Kappa ($\kappa \ge 0.60$):** Substantial agreement with human reviewers beyond random chance.
2. **True Positive Rate ($TPR \ge 0.85$):** Accurately recognizes successful, high-quality interactions.
3. **True Negative Rate ($TNR \ge 0.80$):** Reliably flags low-quality or policy-violating interactions.
4. **Verbosity Bias ($|\Delta_{pass}| \le 0.10$):** Pass rate disparity between long and short responses must not exceed 10%.
5. **Sample Sufficiency ($N \ge 20$):** Sample sizes below 20 are flagged with clear insufficiency warnings in the UI.
