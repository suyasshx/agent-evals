"""Self sign-up and admin user management."""
import pytest
from fastapi.testclient import TestClient

from backend.app.main import app
from backend.app.auth.rate_limiter import RateLimiterMiddleware


@pytest.fixture
def client():
    from backend.app.db.seed import seed_data
    seed_data()
    RateLimiterMiddleware.clear_history()
    yield TestClient(app)
    RateLimiterMiddleware.clear_history()


def _admin(client):
    import os
    r = client.post("/api/auth/login", json={"username": "admin", "password": os.environ["ADMIN_PASSWORD"]})
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_signup_creates_signed_in_viewer(client):
    r = client.post("/api/auth/signup", json={"username": "newperson", "password": "a-long-password-1"})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["role"] == "viewer" and body["username"] == "newperson"
    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['access_token']}"})
    assert me.json()["role"] == "viewer"
    # A viewer can't start runs
    run = client.post("/api/runs", json={"run_name": "x", "task_limit": 1}, headers={"Authorization": f"Bearer {body['access_token']}"})
    assert run.status_code == 403


def test_signup_validation(client):
    assert client.post("/api/auth/signup", json={"username": "shorty", "password": "short"}).status_code == 422
    assert client.post("/api/auth/signup", json={"username": "bad name!", "password": "a-long-password-1"}).status_code == 422
    # Case-insensitive duplicate of a built-in account
    r = client.post("/api/auth/signup", json={"username": "ADMIN", "password": "a-long-password-1"})
    assert r.status_code == 409


def test_signup_cannot_choose_role(client):
    r = client.post("/api/auth/signup", json={"username": "sneaky", "password": "a-long-password-1", "role": "admin"})
    assert r.status_code == 201 and r.json()["role"] == "viewer"


def test_signup_can_be_turned_off(client, monkeypatch):
    monkeypatch.setenv("ALLOW_SIGNUP", "false")
    assert client.get("/api/auth/config").json()["allow_signup"] is False
    assert client.post("/api/auth/signup", json={"username": "blocked1", "password": "a-long-password-1"}).status_code == 403


def test_admin_can_promote_and_deactivate(client):
    r = client.post("/api/auth/signup", json={"username": "promoteme", "password": "a-long-password-1"})
    token = {"Authorization": f"Bearer {r.json()['access_token']}"}
    admin = _admin(client)
    users = client.get("/api/auth/users", headers=admin).json()
    uid = next(u["id"] for u in users if u["username"] == "promoteme")

    assert client.patch(f"/api/auth/users/{uid}", json={"role": "reviewer"}, headers=admin).json()["role"] == "reviewer"
    assert client.get("/api/auth/me", headers=token).json()["role"] == "reviewer"

    assert client.patch(f"/api/auth/users/{uid}", json={"is_active": False}, headers=admin).status_code == 200
    assert client.get("/api/auth/me", headers=token).status_code == 401  # deactivated: token stops working


def test_only_admins_manage_users(client):
    r = client.post("/api/auth/signup", json={"username": "nosy", "password": "a-long-password-1"})
    viewer = {"Authorization": f"Bearer {r.json()['access_token']}"}
    assert client.get("/api/auth/users").status_code == 401
    assert client.get("/api/auth/users", headers=viewer).status_code == 403
    assert client.patch("/api/auth/users/1", json={"role": "admin"}, headers=viewer).status_code == 403


def test_admin_cannot_lock_themselves_out(client):
    admin = _admin(client)
    me = client.get("/api/auth/me", headers=admin).json()
    assert client.patch(f"/api/auth/users/{me['id']}", json={"role": "viewer"}, headers=admin).status_code == 400
    assert client.patch(f"/api/auth/users/{me['id']}", json={"is_active": False}, headers=admin).status_code == 400


def test_signup_is_rate_limited(client):
    codes = [client.post("/api/auth/signup", json={"username": f"flood{i}", "password": "short"}).status_code for i in range(16)]
    assert codes[-1] == 429
