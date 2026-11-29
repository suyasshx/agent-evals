import os
import logging
import hmac
import hashlib
import base64
import json
import time
import secrets
from typing import Optional, Dict, Any, Tuple
from fastapi import HTTPException, Security, status, Depends
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from sqlalchemy import Column, String, Integer, DateTime, Boolean
from sqlalchemy.orm import Session
from ..db.database import Base, get_db

from datetime import datetime, timezone

logger = logging.getLogger("agent_evals.auth")

# Token signing key. Must be set in production; otherwise a random per-process key is
# generated, so tokens stop working whenever the server restarts.
SECRET_KEY = os.getenv("AUTH_SECRET_KEY", "").strip()
if len(SECRET_KEY) < 32:
    if SECRET_KEY:
        logger.warning("AUTH_SECRET_KEY is shorter than 32 characters; ignoring it and using a random key.")
    else:
        logger.warning("AUTH_SECRET_KEY is not set; using a random key (all tokens expire on restart).")
    SECRET_KEY = secrets.token_hex(32)
TOKEN_EXPIRY_SECONDS = 86400  # 24 hours

# Security Bearer Scheme
security_scheme = HTTPBearer(auto_error=False)

# ----------------- User Model -----------------
class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(64), unique=True, nullable=False, index=True)
    password_hash = Column(String(256), nullable=False)
    salt = Column(String(64), nullable=False)
    role = Column(String(32), default="viewer")  # admin, reviewer, viewer
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=lambda: datetime.now(timezone.utc))


# ----------------- Password Hashing (PBKDF2-HMAC-SHA256) -----------------
# OWASP (2023+) recommends at least 600,000 iterations for PBKDF2-HMAC-SHA256.
PBKDF2_ITERATIONS = 600_000
LEGACY_PBKDF2_ITERATIONS = 100_000  # hashes stored without a "pbkdf2_sha256$" prefix
_HASH_PREFIX = "pbkdf2_sha256"


def _pbkdf2(password: str, salt: str, iterations: int) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), iterations).hex()


def hash_password(password: str) -> Tuple[str, str]:
    """Hashes a password with PBKDF2-HMAC-SHA256 and a random 16-byte salt.

    Returns (stored_hash, salt). stored_hash is "pbkdf2_sha256$<iterations>$<hex digest>".
    """
    salt = secrets.token_hex(16)
    return f"{_HASH_PREFIX}${PBKDF2_ITERATIONS}${_pbkdf2(password, salt, PBKDF2_ITERATIONS)}", salt


def _parse_hash(password_hash: str) -> Tuple[int, str]:
    if password_hash.startswith(_HASH_PREFIX + "$"):
        _, iterations, digest = password_hash.split("$", 2)
        return int(iterations), digest
    return LEGACY_PBKDF2_ITERATIONS, password_hash


def verify_password(plain_password: str, password_hash: str, salt: str) -> bool:
    """Verifies a password against the stored hash and salt in constant time."""
    iterations, digest = _parse_hash(password_hash)
    return hmac.compare_digest(_pbkdf2(plain_password, salt, iterations), digest)


def needs_rehash(password_hash: str) -> bool:
    """True if the hash uses fewer iterations than the current setting."""
    return _parse_hash(password_hash)[0] < PBKDF2_ITERATIONS


def is_legacy_hash(password_hash: str) -> bool:
    return not password_hash.startswith(_HASH_PREFIX + "$")


# A fixed hash checked when a username doesn't exist, so a failed login takes the same
# time either way and can't be used to discover valid usernames.
_DUMMY_SALT = secrets.token_hex(16)
_DUMMY_HASH = f"{_HASH_PREFIX}${PBKDF2_ITERATIONS}${_pbkdf2(secrets.token_hex(16), _DUMMY_SALT, PBKDF2_ITERATIONS)}"


def verify_dummy_password(plain_password: str) -> None:
    verify_password(plain_password, _DUMMY_HASH, _DUMMY_SALT)


# ----------------- Cryptographic Bearer Token Signing & Verification -----------------
def password_fingerprint(password_hash: str) -> str:
    """Short keyed fingerprint of the current password hash, embedded in tokens so that
    changing a password invalidates every token issued before the change."""
    return hmac.new(SECRET_KEY.encode("utf-8"), password_hash.encode("utf-8"), hashlib.sha256).hexdigest()[:16]


def create_access_token(user_id: int, username: str, role: str, password_hash: str) -> str:
    """Creates a signed HMAC-SHA256 token."""
    now = int(time.time())
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "pwv": password_fingerprint(password_hash),
        "iat": now,
        "exp": now + TOKEN_EXPIRY_SECONDS
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("utf-8").rstrip("=")

    signature = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{signature}"

def decode_access_token(token: str) -> Dict[str, Any]:
    """Verifies token signature and checks expiration."""
    try:
        if len(token) > 4096:
            raise ValueError("Token too long.")
        parts = token.split(".")
        if len(parts) != 2:
            raise ValueError("Malformed token format.")

        payload_b64, signature = parts
        expected_sig = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected_sig):
            raise ValueError("Invalid signature.")

        # Add padding back if necessary
        padding = "=" * ((4 - len(payload_b64) % 4) % 4)
        payload_json = base64.urlsafe_b64decode(payload_b64 + padding).decode("utf-8")
        payload = json.loads(payload_json)

        if not isinstance(payload, dict) or not isinstance(payload.get("sub"), int):
            raise ValueError("Malformed payload.")
        if not isinstance(payload.get("exp"), int) or payload["exp"] < int(time.time()):
            raise ValueError("Token expired.")

        return payload
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"}
        )


# ----------------- Authentication Dependencies -----------------
def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_scheme),
    db: Session = Depends(get_db)
) -> User:
    """Dependency to retrieve the authenticated user from the bearer token."""
    if not credentials or not credentials.credentials:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization token.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    payload = decode_access_token(credentials.credentials)
    user = db.query(User).filter(User.id == payload.get("sub"), User.is_active == True).first()
    # Reject tokens issued before the user's last password change
    if not user or not hmac.compare_digest(str(payload.get("pwv", "")), password_fingerprint(user.password_hash)):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired token.",
            headers={"WWW-Authenticate": "Bearer"}
        )
    return user

def get_optional_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_scheme),
    db: Session = Depends(get_db)
) -> Optional[User]:
    """The signed-in user, or None for anonymous visitors (and for invalid tokens)."""
    if not credentials or not credentials.credentials:
        return None
    try:
        return get_current_user(credentials, db)
    except HTTPException:
        return None

def require_admin(user: User = Depends(get_current_user)) -> User:
    """Dependency restricting endpoint to users with admin role."""
    if user.role != "admin":
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Admin role required for this action."
        )
    return user

def require_reviewer(user: User = Depends(get_current_user)) -> User:
    """Dependency allowing admins and reviewers."""
    if user.role not in ["admin", "reviewer"]:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Forbidden: Reviewer or Admin role required."
        )
    return user
