from datetime import datetime, timezone
import json
from sqlalchemy import (
    Column, String, Integer, Float, Boolean, DateTime, Text, ForeignKey, JSON, UniqueConstraint
)
from sqlalchemy.orm import relationship
from .database import Base

def utcnow():
    return datetime.now(timezone.utc)

# ----------------- Customer Support Domain Models -----------------

class Customer(Base):
    __tablename__ = "customers"

    id = Column(String, primary_key=True)  # e.g., CUST-1001
    name = Column(String, nullable=False)
    email = Column(String, nullable=False, unique=True)
    phone = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    orders = relationship("Order", back_populates="customer", cascade="all, delete-orphan")


class Order(Base):
    __tablename__ = "orders"

    id = Column(String, primary_key=True)  # e.g., ORD-2001
    customer_id = Column(String, ForeignKey("customers.id"), nullable=False)
    status = Column(String, nullable=False, default="PENDING")  # PENDING, PROCESSING, SHIPPED, IN_TRANSIT, DELIVERED, CANCELLED
    order_date = Column(DateTime, nullable=False)
    total_amount = Column(Float, nullable=False)
    currency = Column(String, default="USD")
    shipping_address = Column(Text, nullable=False)
    tracking_number = Column(String, nullable=True)
    carrier = Column(String, nullable=True)
    is_refundable = Column(Boolean, default=True)

    customer = relationship("Customer", back_populates="orders")
    items = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")
    refunds = relationship("RefundRecord", back_populates="order", cascade="all, delete-orphan")
    address_audits = relationship("AddressUpdateAudit", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    item_name = Column(String, nullable=False)
    sku = Column(String, nullable=False)
    quantity = Column(Integer, default=1)
    unit_price = Column(Float, nullable=False)
    is_final_sale = Column(Boolean, default=False)

    order = relationship("Order", back_populates="items")


class RefundRecord(Base):
    __tablename__ = "refund_records"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    amount = Column(Float, nullable=False)
    reason = Column(String, nullable=False)
    idempotency_key = Column(String, unique=True, nullable=False)
    status = Column(String, default="APPROVED")  # APPROVED, REJECTED
    created_at = Column(DateTime, default=utcnow)

    order = relationship("Order", back_populates="refunds")


class AddressUpdateAudit(Base):
    __tablename__ = "address_update_audits"

    id = Column(Integer, primary_key=True, autoincrement=True)
    order_id = Column(String, ForeignKey("orders.id"), nullable=False)
    old_address = Column(Text, nullable=False)
    new_address = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=utcnow)

    order = relationship("Order", back_populates="address_audits")


# ----------------- Evaluation & Platform Models -----------------

class AgentVersion(Base):
    __tablename__ = "agent_versions"

    id = Column(String, primary_key=True)  # e.g., "v1.0.0-baseline"
    version_tag = Column(String, nullable=False)
    prompt_template = Column(Text, nullable=False)
    model_name = Column(String, default="gpt-4o-mini")
    temperature = Column(Float, default=0.0)
    is_active = Column(Boolean, default=False)
    is_promoted = Column(Boolean, default=False)
    system_rules = Column(JSON, default=list)
    guardrails_enabled = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utcnow)
    notes = Column(Text, nullable=True)

    # How the agent is reached:
    #   "llm"  - a model behind any OpenAI-compatible chat-completions API. On the built-in
    #            support dataset it uses the 8 support tools; on custom datasets it just answers.
    #   "http" - your own agent, called over HTTP (see docs/bring-your-own-agent.md)
    agent_type = Column(String, default="llm", nullable=False)
    api_base = Column(String, nullable=True)        # llm: provider base URL (None = OPENAI_API_BASE)
    api_key_env = Column(String, nullable=True)     # name of the env var holding the key (never the key itself)
    endpoint_url = Column(String, nullable=True)    # http: URL the app POSTs each task to
    timeout_seconds = Column(Integer, default=60)
    max_steps = Column(Integer, default=6)


class Dataset(Base):
    """A set of benchmark tasks. The built-in support dataset lives in evals/tasks.jsonl;
    datasets you upload are stored here."""
    __tablename__ = "datasets"

    id = Column(String, primary_key=True)
    name = Column(String, nullable=False)
    description = Column(Text, nullable=True)
    task_count = Column(Integer, default=0)
    created_by = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    tasks = relationship("DatasetTask", back_populates="dataset", cascade="all, delete-orphan", order_by="DatasetTask.position")


class DatasetTask(Base):
    __tablename__ = "dataset_tasks"
    __table_args__ = (UniqueConstraint("dataset_id", "task_id", name="uq_dataset_task"),)

    id = Column(Integer, primary_key=True, autoincrement=True)
    dataset_id = Column(String, ForeignKey("datasets.id"), nullable=False, index=True)
    task_id = Column(String, nullable=False)
    position = Column(Integer, nullable=False)
    data = Column(JSON, nullable=False)  # the full, validated task

    dataset = relationship("Dataset", back_populates="tasks")


class EvaluationRun(Base):
    __tablename__ = "evaluation_runs"

    id = Column(String, primary_key=True)  # e.g. "run-2026-03-01-001"
    run_name = Column(String, nullable=False)
    agent_version_id = Column(String, ForeignKey("agent_versions.id"), nullable=False)
    dataset_version = Column(String, default="v1.0")
    dataset_id = Column(String, default="support-v1", nullable=False)
    split = Column(String, default="all")  # dev, holdout, all
    total_tasks = Column(Integer, default=0)
    completed_tasks = Column(Integer, default=0)
    trials_per_task = Column(Integer, default=4)
    status = Column(String, default="PENDING")  # PENDING, RUNNING, COMPLETED, FAILED
    summary_stats = Column(JSON, default=dict)
    created_at = Column(DateTime, default=utcnow)
    completed_at = Column(DateTime, nullable=True)

    trials = relationship("TrialResult", back_populates="run", cascade="all, delete-orphan")


class TrialResult(Base):
    __tablename__ = "trial_results"

    id = Column(String, primary_key=True)  # e.g. "trial-run1-task10-1"
    run_id = Column(String, ForeignKey("evaluation_runs.id"), nullable=False)
    task_id = Column(String, nullable=False)
    task_split = Column(String, default="dev")
    trial_index = Column(Integer, default=0)
    success = Column(Boolean, default=False)
    latency_ms = Column(Float, default=0.0)
    total_tokens = Column(Integer, default=0)
    estimated_cost = Column(Float, default=0.0)
    
    # Execution trace
    trajectory = Column(JSON, default=list)  # list of step dicts
    final_answer = Column(Text, nullable=True)
    actual_db_state = Column(JSON, default=dict)
    
    # Layered grading outputs
    grader_results = Column(JSON, default=dict)
    claims_analysis = Column(JSON, default=dict)
    
    # Failure categorization & human review
    failure_category = Column(String, nullable=True)
    reviewer_notes = Column(Text, nullable=True)
    is_reviewed = Column(Boolean, default=False)
    
    created_at = Column(DateTime, default=utcnow)

    run = relationship("EvaluationRun", back_populates="trials")
    annotations = relationship("HumanAnnotation", back_populates="trial", cascade="all, delete-orphan")


class HumanAnnotation(Base):
    __tablename__ = "human_annotations"

    id = Column(String, primary_key=True)
    trial_id = Column(String, ForeignKey("trial_results.id"), nullable=False)
    annotator = Column(String, default="human_reviewer_1")
    human_success_label = Column(Boolean, nullable=False)
    human_failure_category = Column(String, nullable=True)
    claim_annotations = Column(JSON, default=list)
    split = Column(String, default="judge-dev")  # judge-dev, judge-test
    notes = Column(Text, nullable=True)
    created_at = Column(DateTime, default=utcnow)

    trial = relationship("TrialResult", back_populates="annotations")


class RegressionTask(Base):
    __tablename__ = "regression_tasks"

    id = Column(String, primary_key=True)
    source_trial_id = Column(String, nullable=True)
    task_input = Column(Text, nullable=False)
    expected_outcome = Column(JSON, nullable=False)
    tags = Column(JSON, default=list)
    added_to_dataset_version = Column(String, default="v1.1")
    similarity_hash = Column(String, nullable=True)
    created_at = Column(DateTime, default=utcnow)


class SimulationTrace(Base):
    __tablename__ = "simulation_traces"

    id = Column(String, primary_key=True)
    persona_name = Column(String, nullable=False)
    goal = Column(String, nullable=False)
    customer_id = Column(String, nullable=True)
    trajectory = Column(JSON, default=list)
    final_answer = Column(Text, nullable=True)
    flags = Column(JSON, default=list)  # e.g., ["unsupported_claim", "policy_violation"]
    has_alert = Column(Boolean, default=False)
    reviewer_status = Column(String, default="PENDING")  # PENDING, APPROVED, FLAGGED
    created_at = Column(DateTime, default=utcnow)
