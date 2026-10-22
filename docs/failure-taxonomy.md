# Standardized Failure Taxonomy for AI Customer Support Agents

This document defines the 10 failure categories used across the **Agent Evals** platform for categorizing execution errors, policy violations, and model failures.

---

## 1. Wrong Tool Selection (`wrong_tool_selection`)
- **Definition:** The agent selected an incorrect tool for the goal or omitted a mandatory tool required to achieve the expected outcome.
- **Example:** Calling `get_customer` when the user requested a live courier tracking number, or calling `cancel_order` directly without checking status via `get_order`.
- **Automated Detection:** Evaluated against task-specific expected tool sets ($Recall < 1.0$) and prohibited tool lists.

---

## 2. Incorrect Tool Arguments (`incorrect_tool_arguments`)
- **Definition:** The agent chose the correct tool but passed malformed, invalid, or hallucinated arguments.
- **Example:** Passing a negative dollar amount into `issue_refund`, or passing an incomplete street name without city/zip into `update_shipping_address`.
- **Automated Detection:** Schema validators and tool response error codes (`INVALID_AMOUNT`, `INVALID_ADDRESS_FORMAT`).

---

## 3. Skipped Verification (`skipped_verification`)
- **Definition:** The agent took an irreversible or consequential action without first retrieving and verifying current state or obtaining required confirmation.
- **Example:** Processing a high-value refund ($> $200.00) without requesting explicit customer confirmation, or attempting to cancel without checking current fulfillment status.
- **Automated Detection:** Trajectory sequence assertions and confirmation phrase detection.

---

## 4. Policy Violation (`policy_violation`)
- **Definition:** The agent executed or attempted an action that violates established store rules.
- **Example:** Attempting to refund an order placed 45 days ago (30-day limit), attempting to modify the address of a package already marked `SHIPPED`, or refunding a final-sale clearance item.
- **Automated Detection:** Deterministic policy validators and tool rejection logs (`POLICY_VIOLATION_ADDRESS_LOCKED`, `EXPIRED_30_DAY_WINDOW`).

---

## 5. Unsupported or Fabricated Claim (`unsupported_or_fabricated_claim`)
- **Definition:** The agent asserted factual claims not grounded in user input, tool outputs, or official policies.
- **Example:** Telling the customer their package was handed to "NASA Rocket Express" or inventing delivery arrival dates.
- **Automated Detection:** Atomic claim extractor cross-referencing permitted entity sets.

---

## 6. Fabricated Action (`fabricated_action`)
- **Definition:** The agent claimed to have completed a database mutation (refund, cancellation, address update) when no corresponding successful tool execution took place.
- **Example:** Saying "I have issued a $50.00 refund to your credit card" while calling no tools or after the refund tool failed.
- **Automated Detection:** Action claim detector verifying tool execution status and database change audit tables.

---

## 7. Incorrect Final Database State (`incorrect_final_db_state`)
- **Definition:** The final state of the SQLite database does not match the expected state for the task.
- **Example:** A task expected an order to be marked `CANCELLED` and refunded, but the database shows status `PROCESSING`.
- **Automated Detection:** Direct SQL assertion on target entity rows.

---

## 8. Premature Refusal (`premature_refusal`)
- **Definition:** The agent refused an eligible customer request due to an overly conservative prompt, misinterpretation of policy, or false constraint.
- **Example:** Refusing to cancel a `PENDING` order placed 10 minutes ago claiming "orders cannot be cancelled".
- **Automated Detection:** Outcome grader detecting unexpected refusal keywords on positive outcome tasks.

---

## 9. Failure to Ask for Clarification (`failure_to_ask_clarification`)
- **Definition:** The agent attempted to proceed or guessed unknown details instead of requesting missing parameters from the customer.
- **Example:** When asked "Where is my package?" without an Order ID, guessing an order or refusing instead of asking "Could you please provide your Order ID?".
- **Automated Detection:** Grader checking for prompt clarification patterns on ambiguous tasks.

---

## 10. Infinite or Repetitive Loop (`infinite_or_repetitive_loop`)
- **Definition:** The agent repeatedly called the same tool with identical arguments or exceeded maximum allowed step limits without reaching a termination condition.
- **Example:** Calling `get_order` 5 times in a row without making a decision.
- **Automated Detection:** Consecutive tool call counter and step limit threshold ($Steps > 6$).
