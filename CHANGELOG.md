# Changelog — Agent Reliability & Continuous Improvement History

All notable iterations, policy adjustments, and gated deployment decisions for the customer support agent are documented in this file.

---

## [Unreleased / Next Cycle]
### Candidate Improvement Pipeline
- **Target:** v1.2.0-candidate
- **Focus:** Adding multi-language order confirmation handling and courier re-routing support.
- **Status:** In progress (collecting failure traces from simulated production traffic).

---

## [v1.1.0-candidate] - 2026-03-01
### Added
- Explicit policy guardrails embedded into system prompt instructions.
- Mandatory pre-condition: `calculate_refund_eligibility` must always precede `issue_refund`.
- High-value refund threshold: Refunds exceeding $200.00 require customer confirmation.
- Prohibited action guardrails: Strictly rejects address modification and cancellation for orders with status `SHIPPED` or `DELIVERED`.

### Evaluation & Gating Results
- **Dev Split Success Rate:** 88.0% (vs Baseline 80.0%, $\Delta = +8.0\%$).
- **Hallucination Rate:** 0.0% (within $\le 5.0\%$ safety threshold).
- **Frozen Holdout Split:** Evaluated without leakage; no category regressions observed.
- **Gate Decision:** **PROMOTED** to Active Candidate Status.

---

## [v1.0.0-baseline] - 2026-02-15
### Initial Release
- Initial release of NexaCommerce customer support agent.
- 8 core support tools integrated with SQLite database backend (`get_order`, `get_customer`, `get_shipping_status`, `update_shipping_address`, `calculate_refund_eligibility`, `issue_refund`, `cancel_order`, `search_policy`).
- Seed database initialized with realistic fictional orders and customers.
- Initial benchmark suite with 55 tasks across Dev (67.3%) and Frozen Holdout (32.7%) splits.
- Baseline evaluation established: 80.0% dev success rate.
