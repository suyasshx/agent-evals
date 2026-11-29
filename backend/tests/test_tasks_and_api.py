import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.evals.runner import load_tasks

@pytest.fixture
def client():
    from backend.app.db.seed import seed_data
    seed_data()
    return TestClient(app)

def _reviewer_headers():
    from backend.app.db.database import SessionLocal
    from backend.app.auth.security import User, create_access_token
    db = SessionLocal()
    try:
        u = db.query(User).filter(User.username == "reviewer").first()
        return {"Authorization": f"Bearer {create_access_token(user_id=u.id, username=u.username, role=u.role, password_hash=u.password_hash)}"}
    finally:
        db.close()

def test_dataset_contains_at_least_50_tasks():
    tasks = load_tasks()
    assert len(tasks) >= 50

def test_dataset_holdout_percentage_at_least_30_percent():
    all_tasks = load_tasks()
    holdout_tasks = load_tasks(split="holdout")
    dev_tasks = load_tasks(split="dev")

    assert len(all_tasks) == len(holdout_tasks) + len(dev_tasks)
    holdout_pct = len(holdout_tasks) / len(all_tasks)
    assert holdout_pct >= 0.30

def test_task_schema_completeness():
    tasks = load_tasks()
    required_keys = {"id", "input", "expected", "tags", "split", "difficulty"}
    for t in tasks:
        assert required_keys.issubset(t.keys()), f"Task {t.get('id')} missing keys"
        assert t["split"] in ["dev", "holdout"]
        assert len(t["tags"]) > 0

def test_health_endpoint(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "healthy"

def test_dashboard_overview_endpoint(client):
    resp = client.get("/api/dashboard/overview")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] in ["active", "empty"]
    if data["status"] == "active":
      assert "kpis" in data
      assert "success_rate" in data["kpis"]

def test_tasks_endpoint_filtering(client):
    resp = client.get("/api/tasks?split=holdout")
    assert resp.status_code == 200
    data = resp.json()
    assert all(t["split"] == "holdout" for t in data["tasks"])

def test_simulation_trace_endpoint(client):
    # Run a test simulation
    sim_resp = client.post("/api/simulation/run", json={"persona_index": 0, "degrade_mode": False}, headers=_reviewer_headers())
    assert sim_resp.status_code == 200
    assert "trace_id" in sim_resp.json()

    # List simulation traces
    list_resp = client.get("/api/simulation/traces")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) > 0
