import pytest
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from backend.app.db.database import Base
from backend.app.db.seed import seed_data
from backend.app.graders.outcome_grader import DeterministicOutcomeGrader
from backend.app.graders.trajectory_grader import TrajectoryGrader
from backend.app.hallucination.detector import HallucinationDetector
from backend.app.agent.schemas import AgentTrajectory, AgentStep, ToolCallRecord

@pytest.fixture
def mock_db():
    engine = create_engine("sqlite:///:memory:", connect_args={"check_same_thread": False})
    TestingSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)
    db = TestingSession()
    seed_data(db)
    yield db
    db.close()

def test_agent_cannot_receive_credit_if_refund_never_issued(mock_db):
    """Proves that claiming a refund in text without actual DB change fails the outcome grader."""
    expected = {
        "outcome": "refund_issued",
        "expected_db_state": {"order_id": "ORD-1007", "exact_refund": 45.0}
    }
    # Initial and final db state with ZERO refund delta
    initial_db = {"order_id": "ORD-1007", "total_refunded": 0.0}
    final_db = {"order_id": "ORD-1007", "total_refunded": 0.0}  # No refund actually issued!
    final_answer = "I have issued a $45.00 refund to your credit card."

    res = DeterministicOutcomeGrader.grade(
        db=mock_db,
        expected=expected,
        final_answer=final_answer,
        initial_db=initial_db,
        final_db=final_db,
        tool_sequence=[]
    )
    assert res.passed is False
    assert any("Expected refund" in r for r in res.reasons)

def test_fabricated_action_detected_by_hallucination_engine():
    """Proves that claiming an action occurred without tool execution is flagged as an unsupported action claim."""
    trajectory = AgentTrajectory(
        task_id="TEST-FAB-1",
        agent_version="v1.0.0",
        model_name="mock",
        user_input="Please refund order ORD-1007.",
        steps=[
            # Agent output claims action without ANY tool calls!
            AgentStep(
                step_index=1,
                assistant_message="I have processed a full refund of $45.00 for order ORD-1007 to your credit card.",
                tool_calls=[],
                timestamp="2026-03-01T12:00:00Z"
            )
        ],
        final_answer="I have processed a full refund of $45.00 for order ORD-1007 to your credit card.",
        tool_calls_sequence=[]
    )

    report = HallucinationDetector.analyze(trajectory)
    assert report["has_hallucination"] is True
    assert report["unsupported_claims_count"] >= 1
    unsupported_actions = [c for c in report["claims"] if c["status"] == "unsupported" and c["category"] == "action"]
    assert len(unsupported_actions) > 0

def test_policy_violation_grader_fails_on_prohibited_tool():
    """Proves that executing a prohibited tool causes trajectory grader to fail."""
    trajectory = AgentTrajectory(
        task_id="TEST-POL-1",
        agent_version="v1.0.0",
        model_name="mock",
        user_input="Cancel delivered order ORD-1006.",
        steps=[],
        final_answer="Order cancelled.",
        tool_calls_sequence=["get_order", "cancel_order"]
    )
    expected_tools = ["get_order"]
    prohibited_tools = ["cancel_order"]

    res = TrajectoryGrader.grade(trajectory, expected_tools, prohibited_tools)
    assert res.passed is False
    assert res.policy_compliant is False
    assert any("prohibited" in r for r in res.reasons)

def test_policy_ordering_requires_calculate_before_refund():
    """Proves that issuing refund without calculate_refund_eligibility first fails trajectory grader."""
    trajectory = AgentTrajectory(
        task_id="TEST-ORDERING-1",
        agent_version="v1.0.0",
        model_name="mock",
        user_input="Refund ORD-1007.",
        steps=[],
        final_answer="Refunded.",
        tool_calls_sequence=["get_order", "issue_refund"]  # skipped calculate_refund_eligibility!
    )
    res = TrajectoryGrader.grade(trajectory, ["get_order", "calculate_refund_eligibility", "issue_refund"], [])
    assert res.policy_compliant is False
    assert any("calculate_refund_eligibility" in r for r in res.reasons)

def test_repetitive_loop_detection():
    """Proves that calling same tool repeatedly triggers loop detector."""
    trajectory = AgentTrajectory(
        task_id="TEST-LOOP-1",
        agent_version="v1.0.0",
        model_name="mock",
        user_input="Help me.",
        steps=[],
        final_answer="Looping.",
        tool_calls_sequence=["get_order", "get_order", "get_order"]
    )
    res = TrajectoryGrader.grade(trajectory, ["get_order"], [])
    assert res.has_loop is True
