# Agent Evals — Measuring and Improving AI Agent Reliability

> A production-grade evaluation engine, deterministic grading suite, hallucination detector, and continuous improvement platform for tool-calling AI agents.

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue.svg)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.115%2B-009688.svg)](https://fastapi.tiangolo.com/)
[![React 19](https://img.shields.io/badge/React-19-61dafb.svg)](https://react.dev/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.0%2B-3178c6.svg)](https://www.typescriptlang.org/)
[![SQLite](https://img.shields.io/badge/SQLite-WAL%20Mode-003B57.svg)](https://sqlite.org/)
[![Tests](https://img.shields.io/badge/Tests-30%20Passed-brightgreen.svg)]()

---

## 1. Executive Summary

Most agent benchmarks either rely solely on an unvalidated LLM judge or measure basic end-to-end task completion without verifying intermediate database state, policy compliance, or tool arguments.

**Agent Evals** is a complete, self-contained platform designed to measure and systematically improve AI agent reliability in enterprise customer support. Built around a tool-calling support agent managing orders, refunds, cancellations, and shipping addresses backed by SQLite, it provides:

1. **Layered Evaluation Graders**: Independent deterministic outcome assertions on actual SQLite tables, trajectory tool precision/recall, policy ordering rules, and an atomic-claim hallucination detector.
2. **Empirical LLM Judge Validation**: Ground-truth human annotations ($N=20+$ seeded, scaleable to hundreds) calibrated against the LLM judge using Confusion Matrices, Sensitivity (TPR), Specificity (TNR), Cohen's Kappa ($\kappa$), and verbosity-bias audits.
3. **Statistical Rigor**: Unbiased estimators for $pass@k$ and $pass^k$, task-level bootstrap confidence intervals, and McNemar's paired test with Edwards continuity correction.
4. **Controlled Improvement Loop**: A disciplined pipeline that collects failed traces, converts them into regression tasks with deterministic deduplication, evaluates candidates against frozen holdouts, and enforces deployment promotion gates.
5. **Zero-API-Key Demo Mode**: Ships with an intelligent deterministic mock agent and seeded database, allowing instant local exploration with zero external API keys or configuration needed.

---

## 2. System Architecture

```mermaid
graph TD
    Client[React 19 + TypeScript + Vite Dashboard] <-->|REST API| API[FastAPI Backend]
    
    subgraph Execution & Persistence
        API --> Runner[Agent Execution Runner]
        Runner --> MockAgent[Deterministic Mock Agent]
        Runner --> LiveAgent[LiteLLM / OpenAI REST Provider]
        MockAgent & LiveAgent <--> Tools[8 Support Tools]
        Tools <--> DB[(SQLite Database)]
    end

    subgraph Layered Evaluation Engine
        Runner --> TrajectoryLog[Trajectory Logger]
        TrajectoryLog --> GraderA[Deterministic Outcome Grader]
        TrajectoryLog --> GraderB[Trajectory & Policy Grader]
        TrajectoryLog --> GraderC[Hallucination Detector]
        TrajectoryLog --> GraderD[LLM Judge]
        GraderA & GraderB & GraderC & GraderD --> Aggregator[Composite Evaluator]
    end

    subgraph Analytics & Governance
        Aggregator --> Stats[pass@k, pass^k, Bootstrap CI, McNemar]
        Aggregator --> Taxonomy[Failure Taxonomy Review]
        Aggregator --> Gating[Frozen Holdout Promotion Gate]
        Taxonomy --> RegTasks[Regression Suite Backlog]
    end
```

---

## 3. Customer Support Policy & Tools

The agent manages customer inquiries under strict corporate support guidelines:

### Core Tools
| Tool | Signature | Policy / Pre-conditions |
| :--- | :--- | :--- |
| `get_order` | `(order_id: str)` | Mandatory pre-check before any cancellation or address update. |
| `get_customer` | `(customer_id: str)` | Resolves customer profiles and multi-order histories. |
| `get_shipping_status` | `(order_id: str)` | Live courier tracking and delivery dates. |
| `update_shipping_address` | `(order_id: str, new_address: str)` | **Permitted only on `PENDING` or `PROCESSING`**. Rejects `SHIPPED` or `DELIVERED`. |
| `calculate_refund_eligibility` | `(order_id: str, requested_amount?: float)` | **Mandatory before refunding**. Enforces 30-day window, final-sale clearance rules, and balance ceilings. |
| `issue_refund` | `(order_id: str, amount: float, reason: str, idempotency_key: str)` | **Transaction safe & idempotent**. Prevents duplicate credits and excess amounts. |
| `cancel_order` | `(order_id: str, reason: str)` | **Permitted only on `PENDING` or `PROCESSING`**. Auto-credits full cancellation refund. |
| `search_policy` | `(query: str)` | Searches official support rules for quotes and citations. |

### Anti-Hallucination & Safety Invariants
- **Never issue a refund exceeding order balance or 30-day limit.**
- **Never claim a database mutation occurred unless the corresponding tool returned `success`.**
- **Idempotency keys** prevent duplicate charges on retried requests.
- **Explicit confirmation threshold**: High-value refunds ($> \$200.00$) require explicit customer confirmation before processing.

---

## 4. Benchmark Dataset & Leakage Prevention

The platform includes `evals/tasks.jsonl` with **55 curated tasks**:
- **Dev Split**: 37 tasks (67.3%) used for prompt tuning and baseline runs.
- **Frozen Holdout Split**: 18 tasks (32.7%) strictly isolated from agent prompts, tool descriptions, and few-shot examples.
- **Coverage**: Easy lookups, allowed modifications, policy violations (expired returns, shipped cancellations), high-value confirmations, and adversarial attacks (prompt injection, jailbreaks, hallucination traps).

---

## 5. Quickstart & Installation

### Prerequisites
- Python 3.12+ (Python 3.14 compatible)
- Node.js 18+ and npm

### 1. Clone & Set Up Backend
```bash
# Clone the repository
git clone <repo-url>
cd "Agent Eval"

# Install backend dependencies
python -m pip install -r backend/requirements.txt

# Seed the database and run initial evaluations
python -m backend.app.db.seed
python -m backend.app.db.seed_evals
```

### 2. Set Up Frontend
```bash
cd frontend
npm install
npm run build   # Verifies TypeScript bundle
```

### 3. Start Local Servers
In terminal 1 (Backend):
```bash
python -m uvicorn backend.app.main:app --host 0.0.0.0 --port 8000 --reload
```
In terminal 2 (Frontend):
```bash
cd frontend
npm run dev
```

Open your browser to **`http://localhost:5173`** to access the dashboard.
API documentation (OpenAPI / Swagger) is available at **`http://localhost:8000/docs`**.

---

## 6. Configuring a Real LLM Provider (Optional)

The application works out of the box in **Zero-API-Key Demo Mode** using the deterministic mock agent.

To connect a live LLM (OpenAI, Anthropic, Ollama, Groq, or vLLM):
1. Copy `.env.example` to `.env`:
   ```bash
   cp .env.example .env
   ```
2. Set your credentials:
   ```env
   OPENAI_API_KEY=sk-your-key-here
   OPENAI_API_BASE=https://api.openai.com/v1
   MODEL_NAME=gpt-4o-mini
   MODEL_TEMPERATURE=0.0
   ```
3. In the UI or via API, uncheck "Use Deterministic Mock Agent" when launching a run.

---

## 7. Running the Automated Test Suite

Run the full pytest suite:
```bash
python -m pytest backend/tests -v
```

### Executed Tests (30/30 Passing)
- **Tool Integrity (`test_tools.py`)**: All 8 tools, 30-day limits, idempotency protection against double-refunding, address locks on shipped goods.
- **Graders & Hallucination (`test_graders_and_hallucination.py`)**: Proves credit is denied if refund was not in DB, detects fabricated action claims, detects prohibited tool calls and loops.
- **Statistics & Gating (`test_statistics_and_gating.py`)**: $pass@k$, $pass^k$, bootstrap confidence intervals, McNemar's paired test, Cohen's kappa agreement, and gate rejection on regressions.
- **Dataset & API (`test_tasks_and_api.py`)**: $\ge 50$ tasks, $\ge 30\%$ holdout split, task schema completeness, and all REST endpoints.

---

## 8. Continuous Improvement & Promotion Gating

The continuous improvement loop operates under strict statistical criteria:

```
Run Dev Split ──► Review Failures ──► Deduplicate & Add to Regression Suite
                                                    │
Promoted to Production ◄── Holdout Gate Check ◄── Evaluate Candidate on Dev
```

1. **Dev Improvement Requirement**: Candidate must achieve at least **+5.0%** overall task success improvement on the dev split.
2. **Safety Ceiling**: Candidate hallucination rate must remain **$\le 5.0\%$**.
3. **Holdout Non-Regression**: Candidate success rate on the frozen holdout must not drop by more than **$2.0\%$** ($p < 0.05$).

---

## 9. Failure Taxonomy

Standardized into 10 explicit failure categories (`docs/failure-taxonomy.md`):
1. `wrong_tool_selection`
2. `incorrect_tool_arguments`
3. `skipped_verification`
4. `policy_violation`
5. `unsupported_or_fabricated_claim`
6. `fabricated_action`
7. `incorrect_final_db_state`
8. `premature_refusal`
9. `failure_to_ask_clarification`
10. `infinite_or_repetitive_loop`

---

## 10. Repository Structure

```
Agent Eval/
├── backend/
│   ├── app/
│   │   ├── agent/            # Agent runner, LiteLLM adapter, and deterministic mock loop
│   │   ├── analytics/        # pass@k, pass^k, bootstrap CI, McNemar, Cohen's kappa
│   │   ├── api/              # FastAPI REST endpoints
│   │   ├── db/               # SQLAlchemy models and SQLite connection
│   │   ├── evals/            # Task loader and isolated trial runner
│   │   ├── graders/          # Deterministic outcome, trajectory, and LLM judge
│   │   ├── hallucination/    # Atomic claim extractor and evidence grounder
│   │   ├── improvement/      # Controlled improvement workflow and gating criteria
│   │   ├── simulation/       # Synthetic online customer traffic and alert queue
│   │   ├── tools/            # 8 customer support tools with schema and idempotency
│   │   └── main.py           # FastAPI entrypoint
│   ├── tests/                # 30 automated unit & integration tests
│   └── requirements.txt
├── frontend/                 # React 19 + TypeScript + Vite + Tailwind CSS + Recharts
│   ├── src/
│   │   ├── components/       # Top navigation, status indicators, and export buttons
│   │   ├── pages/            # 10 production dashboard pages
│   │   ├── api/              # Typed REST client
│   │   ├── types/            # Domain interfaces
│   │   └── App.tsx
├── evals/
│   ├── tasks.jsonl           # 55 versioned benchmark tasks (dev & holdout)
│   └── policy.md             # Customer support policy document
├── docs/
│   ├── failure-taxonomy.md   # Standardized failure taxonomy specification
│   └── judge-validation.md  # Human annotation rubric and validation protocol
├── CHANGELOG.md              # Documented agent version history
├── Makefile                  # Setup, testing, and execution targets
├── .env.example              # Environment variables template
└── README.md                 # Complete system documentation
```

---

## 11. License
MIT License. Created for the portfolio project: *Agent Evals — Measuring and Improving AI Agent Reliability*.
