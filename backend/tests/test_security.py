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
    token = create_access_token(user_id=42, username="alice", role="reviewer")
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
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "AdminPass123!Secure"})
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
    viewer_token = create_access_token(user_id=demo_user.id, username=demo_user.username, role="viewer")
    headers_viewer = {"Authorization": f"Bearer {viewer_token}"}

    # Attempt promote with viewer role -> must return 403 Forbidden
    resp = client.post("/api/candidates/promote", json={"candidate_version_id": "v1.1.0-candidate"}, headers=headers_viewer)
    assert resp.status_code == 403
    assert "Admin role required" in resp.json()["detail"]

    # Admin token
    admin_token = create_access_token(user_id=admin_user.id, username=admin_user.username, role="admin")
    headers_admin = {"Authorization": f"Bearer {admin_token}"}
    resp_admin = client.post("/api/candidates/promote", json={"candidate_version_id": "v1.1.0-candidate"}, headers=headers_admin)
    assert resp_admin.status_code == 200
    db.close()

def test_security_headers_present_on_responses(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.headers.get("x-content-type-options") == "nosniff"
    assert resp.headers.get("x-frame-options") == "DENY"
    assert resp.headers.get("x-xss-protection") == "1; mode=block"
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
