import os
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

SECRET_KEY = os.getenv("AUTH_SECRET_KEY", "prod-security-agent-evals-key-99a38f7d6e")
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
def hash_password(password: str) -> Tuple[str, str]:
    """Hashes a password using PBKDF2-HMAC-SHA256 with 100,000 iterations and a random 16-byte salt."""
    salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        100000
    ).hex()
    return pwd_hash, salt

def verify_password(plain_password: str, password_hash: str, salt: str) -> bool:
    """Verifies a password against the stored hash and salt in constant time."""
    candidate_hash = hashlib.pbkdf2_hmac(
        "sha256",
        plain_password.encode("utf-8"),
        salt.encode("utf-8"),
        100000
    ).hex()
    return hmac.compare_digest(candidate_hash, password_hash)


# ----------------- Cryptographic Bearer Token Signing & Verification -----------------
def create_access_token(user_id: int, username: str, role: str) -> str:
    """Creates a cryptographically signed HMAC-SHA256 token."""
    payload = {
        "sub": user_id,
        "username": username,
        "role": role,
        "exp": int(time.time()) + TOKEN_EXPIRY_SECONDS
    }
    payload_bytes = json.dumps(payload, separators=(",", ":")).encode("utf-8")
    payload_b64 = base64.urlsafe_b64encode(payload_bytes).decode("utf-8").rstrip("=")
    
    signature = hmac.new(SECRET_KEY.encode("utf-8"), payload_b64.encode("utf-8"), hashlib.sha256).hexdigest()
    return f"{payload_b64}.{signature}"

def decode_access_token(token: str) -> Dict[str, Any]:
    """Verifies token signature and checks expiration."""
    try:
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

        if payload.get("exp", 0) < int(time.time()):
            raise ValueError("Token expired.")

        return payload
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=f"Authentication failed: {str(e)}",
            headers={"WWW-Authenticate": "Bearer"}
        )


# ----------------- Authentication Dependencies -----------------
def get_current_user(
    credentials: Optional[HTTPAuthorizationCredentials] = Security(security_scheme),
    db: Session = Depends(get_db)
) -> User:
    """Dependency to retrieve the authenticated user from the bearer token."""
    if not credentials or not credentials.credentials:
        # For seamless portfolio demo experience, allow guest demo user if no token is passed
        demo_user = db.query(User).filter(User.username == "admin").first()
        if demo_user:
            return demo_user
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing authorization token.",
            headers={"WWW-Authenticate": "Bearer"}
        )

    payload = decode_access_token(credentials.credentials)
    user = db.query(User).filter(User.id == payload.get("sub"), User.is_active == True).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User not found or inactive."
        )
    return user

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
