import os
import pytest
from fastapi.testclient import TestClient
from backend.app.main import app
from backend.app.auth.security import (
    hash_password, verify_password, create_access_token, decode_access_token
)
from backend.app.auth.sanitizer import sanitize_text, sanitize_identifier
from backend.app.db.database import engine

from backend.app.db.seed import seed_data

@pytest.fixture
def client():
    seed_data()
    return TestClient(app)

def test_password_hashing_and_constant_time_verification():
    raw_pwd = "SuperSecretPassword123!"
    hash1, salt1 = hash_password(raw_pwd)
    hash2, salt2 = hash_password(raw_pwd)

    # Hashes must differ due to unique cryptographically random salts
    assert hash1 != hash2
    assert salt1 != salt2

    # Verification must succeed for correct password
    assert verify_password(raw_pwd, hash1, salt1) is True
    assert verify_password(raw_pwd, hash2, salt2) is True

    # Verification must fail for wrong password
    assert verify_password("WrongPassword123!", hash1, salt1) is False

def test_token_signing_and_tamper_detection():
    token = create_access_token(user_id=42, username="alice", role="reviewer", password_hash="h")
    payload = decode_access_token(token)
    assert payload["sub"] == 42
    assert payload["username"] == "alice"
    assert payload["role"] == "reviewer"

    # Tamper with token signature
    parts = token.split(".")
    tampered = f"{parts[0]}.0000000000000000000000000000000000000000000000000000000000000000"
    with pytest.raises(Exception):
        decode_access_token(tampered)

def test_auth_login_endpoint(client):
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    RateLimiterMiddleware.clear_history()

    # Test valid admin login
    resp = client.post("/api/auth/login", json={"username": "admin", "password": os.environ["ADMIN_PASSWORD"]})
    assert resp.status_code == 200
    data = resp.json()
    assert "access_token" in data
    assert data["role"] == "admin"

    # Test invalid password rejection
    bad_resp = client.post("/api/auth/login", json={"username": "admin", "password": "WrongPassword"})
    assert bad_resp.status_code == 401

def test_rbac_admin_route_protection(client):
    from backend.app.db.database import SessionLocal
    from backend.app.auth.security import User
    db = SessionLocal()
    demo_user = db.query(User).filter(User.username == "demo_user").first()
    admin_user = db.query(User).filter(User.username == "admin").first()

    # Viewer token (real user with role viewer)
    viewer_token = create_access_token(user_id=demo_user.id, username=demo_user.username, role="viewer", password_hash=demo_user.password_hash)
    headers_viewer = {"Authorization": f"Bearer {viewer_token}"}

    # Attempt promote with viewer role -> must return 403 Forbidden
    resp = client.post("/api/candidates/promote", json={"candidate_version_id": "v1.1.0-candidate"}, headers=headers_viewer)
    assert resp.status_code == 403
    assert "Admin role required" in resp.json()["detail"]

    # Admin token
    admin_token = create_access_token(user_id=admin_user.id, username=admin_user.username, role="admin", password_hash=admin_user.password_hash)
    headers_admin = {"Authorization": f"Bearer {admin_token}"}
    resp_admin = client.post("/api/candidates/promote", json={"candidate_version_id": "v1.1.0-candidate"}, headers=headers_admin)
    assert resp_admin.status_code == 200
    db.close()

def test_security_headers_present_on_responses(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("x-xss-protection") == "0"
    assert "strict-transport-security" in resp.headers
    assert "content-security-policy" in resp.headers

def test_input_sanitizer_removes_xss_and_script_injections():
    malicious_input = "<script>alert('xss')</script>Hello <b>World</b> javascript:evil()"
    cleaned = sanitize_text(malicious_input)
    assert "<script>" not in cleaned
    assert "javascript:" not in cleaned
    assert "<b>" not in cleaned
    assert "Hello" in cleaned

def test_rate_limiting_enforcement(client):
    # Rapidly call login with invalid attempts to trigger rate limit (15 requests/min)
    for _ in range(16):
        resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    
    assert resp.status_code == 429
    assert "Retry-After" in resp.headers
    # Clean up rate limiter history
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    RateLimiterMiddleware.clear_history()

def test_database_sqlite_security_pragmas():
    with engine.connect() as conn:
        fk_status = conn.exec_driver_sql("PRAGMA foreign_keys").scalar()
        assert fk_status == 1, "SQLite foreign_keys must be active"
        journal_mode = conn.exec_driver_sql("PRAGMA journal_mode").scalar()
        assert journal_mode.lower() == "wal", "SQLite journal_mode must be WAL"


def _token_for(username: str) -> dict:
    from backend.app.db.database import SessionLocal
    from backend.app.auth.security import User
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == username).first()
        return {"Authorization": f"Bearer {create_access_token(user_id=user.id, username=user.username, role=user.role, password_hash=user.password_hash)}"}
    finally:
        db.close()

def test_protected_routes_reject_requests_without_token(client):
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    RateLimiterMiddleware.clear_history()
    assert client.post("/api/candidates/promote", json={"candidate_version_id": "v1.1.0-candidate"}).status_code == 401
    assert client.post("/api/runs", json={"run_name": "x", "task_limit": 1}).status_code == 401
    assert client.post("/api/simulation/run", json={"persona_index": 0}).status_code == 401
    assert client.get("/api/auth/me").status_code == 401

def test_forged_token_with_old_default_key_is_rejected(client):
    import base64, hashlib, hmac, json, time
    payload = base64.urlsafe_b64encode(json.dumps({"sub": 1, "username": "admin", "role": "admin", "exp": int(time.time()) + 3600}).encode()).decode().rstrip("=")
    sig = hmac.new(b"prod-security-agent-evals-key-99a38f7d6e", payload.encode(), hashlib.sha256).hexdigest()
    resp = client.get("/api/auth/me", headers={"Authorization": f"Bearer {payload}.{sig}"})
    assert resp.status_code == 401

def test_live_llm_runs_require_admin(client):
    resp = client.post("/api/runs", json={"run_name": "live", "use_mock": False, "task_limit": 1}, headers=_token_for("reviewer"))
    assert resp.status_code == 403

def test_legacy_default_passwords_are_rotated(monkeypatch):
    from backend.app.db.database import SessionLocal
    from backend.app.db.seed import sync_builtin_accounts
    from backend.app.auth.security import User
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "reviewer").first()
        # Old databases stored the hard-coded password as a 100k-iteration hash with no prefix
        import hashlib
        user.password_hash = hashlib.pbkdf2_hmac("sha256", b"ReviewerPass123!", user.salt.encode(), 100000).hex()
        db.commit()
        monkeypatch.delenv("REVIEWER_PASSWORD")
        sync_builtin_accounts(db)
        db.refresh(user)
        assert not verify_password("ReviewerPass123!", user.password_hash, user.salt)
        # Setting the env var again puts the chosen password back
        monkeypatch.setenv("REVIEWER_PASSWORD", "Test-Reviewer-Password-1")
        sync_builtin_accounts(db)
        db.refresh(user)
        assert verify_password("Test-Reviewer-Password-1", user.password_hash, user.salt)
    finally:
        db.close()

def test_live_chat_changes_are_not_saved(client):
    from backend.app.db.database import SessionLocal
    from backend.app.db.models import Order
    def status():
        db = SessionLocal()
        try:
            return db.query(Order).filter(Order.id == "ORD-1001").first().status
        finally:
            db.close()
    before = status()
    resp = client.post("/api/agent/chat", json={"message": "Please cancel order ORD-1001, I changed my mind."})
    assert resp.status_code == 200
    assert status() == before

def test_login_rate_limit_is_separate_from_browsing(client):
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    RateLimiterMiddleware.clear_history()
    for _ in range(20):
        client.get("/api/tasks")
    resp = client.post("/api/auth/login", json={"username": "admin", "password": os.environ["ADMIN_PASSWORD"]})
    assert resp.status_code == 200
    RateLimiterMiddleware.clear_history()


def test_new_hashes_use_600k_iterations_and_legacy_hashes_still_verify():
    import hashlib
    from backend.app.auth.security import needs_rehash
    stored, salt = hash_password("Correct-Horse-1")
    assert stored.startswith("pbkdf2_sha256$600000$")
    assert not needs_rehash(stored)
    legacy = hashlib.pbkdf2_hmac("sha256", b"Correct-Horse-1", salt.encode(), 100000).hex()
    assert verify_password("Correct-Horse-1", legacy, salt)
    assert not verify_password("wrong", legacy, salt)
    assert needs_rehash(legacy)

def test_login_upgrades_legacy_hash(client):
    import hashlib
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    from backend.app.db.database import SessionLocal
    from backend.app.auth.security import User
    RateLimiterMiddleware.clear_history()
    pw = os.environ["DEMO_USER_PASSWORD"]
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "demo_user").first()
        user.password_hash = hashlib.pbkdf2_hmac("sha256", pw.encode(), user.salt.encode(), 100000).hex()
        db.commit()
        assert client.post("/api/auth/login", json={"username": "demo_user", "password": pw}).status_code == 200
        db.refresh(user)
        assert user.password_hash.startswith("pbkdf2_sha256$600000$")
        assert verify_password(pw, user.password_hash, user.salt)
    finally:
        db.close()

def test_password_change_invalidates_old_tokens(client):
    from backend.app.db.database import SessionLocal
    from backend.app.auth.security import User
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.username == "demo_user").first()
        headers = _token_for("demo_user")
        assert client.get("/api/auth/me", headers=headers).status_code == 200
        original = (user.password_hash, user.salt)
        user.password_hash, user.salt = hash_password("A-Brand-New-Password-1")
        db.commit()
        assert client.get("/api/auth/me", headers=headers).status_code == 401
        user.password_hash, user.salt = original
        db.commit()
    finally:
        db.close()

def test_login_rejects_oversized_input_and_unknown_users(client):
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    RateLimiterMiddleware.clear_history()
    assert client.post("/api/auth/login", json={"username": "admin", "password": "x" * 10000}).status_code == 422
    assert client.post("/api/auth/login", json={"username": "nobody", "password": "whatever"}).status_code == 401
    RateLimiterMiddleware.clear_history()

def test_register_validates_role_and_password(client):
    headers = _token_for("admin")
    weak = client.post("/api/auth/register", json={"username": "newbie", "password": "short", "role": "viewer"}, headers=headers)
    assert weak.status_code == 422
    bad_role = client.post("/api/auth/register", json={"username": "newbie", "password": "Long-Enough-Pass-1", "role": "superuser"}, headers=headers)
    assert bad_role.status_code == 422
    as_reviewer = client.post("/api/auth/register", json={"username": "newbie", "password": "Long-Enough-Pass-1"}, headers=_token_for("reviewer"))
    assert as_reviewer.status_code == 403

def test_invalid_simulation_review_status_rejected(client):
    resp = client.patch("/api/simulation/traces/anything/review", json={"reviewer_status": "<script>"}, headers=_token_for("reviewer"))
    assert resp.status_code == 422


def test_csp_is_strict_and_api_responses_are_not_cached(client):
    resp = client.get("/api/tasks")
    csp = resp.headers["content-security-policy"]
    assert "script-src 'self';" in csp
    assert "unsafe-eval" not in csp
    assert "object-src 'none'" in csp
    assert resp.headers["cache-control"] == "no-store"

def test_api_docs_disabled_by_default(client):
    assert client.get("/openapi.json").status_code == 404
    assert client.get("/docs").status_code == 404

def test_cors_allows_only_listed_origins(client):
    ok = client.options("/api/tasks", headers={"Origin": "http://localhost:5173", "Access-Control-Request-Method": "GET"})
    assert ok.headers.get("access-control-allow-origin") == "http://localhost:5173"
    evil = client.options("/api/tasks", headers={"Origin": "https://evil.example", "Access-Control-Request-Method": "GET"})
    assert "access-control-allow-origin" not in evil.headers
    assert "access-control-allow-credentials" not in ok.headers

def test_rate_limited_responses_still_have_security_headers(client):
    from backend.app.auth.rate_limiter import RateLimiterMiddleware
    RateLimiterMiddleware.clear_history()
    for _ in range(16):
        resp = client.post("/api/auth/login", json={"username": "admin", "password": "wrong"})
    assert resp.status_code == 429
    assert resp.headers.get("x-content-type-options") == "nosniff"
    RateLimiterMiddleware.clear_history()
