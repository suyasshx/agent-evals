from fastapi import APIRouter, Depends, HTTPException, status
from typing import Literal
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from ..db.database import get_db
from .security import (
    User, hash_password, verify_password, create_access_token,
    get_current_user, require_admin, needs_rehash, verify_dummy_password
)
from .sanitizer import sanitize_text

auth_router = APIRouter(prefix="/api/auth", tags=["Authentication"])

class LoginRequest(BaseModel):
    username: str = Field(min_length=1, max_length=64)
    # Upper bound stops very long passwords being used to tie up the CPU in hashing
    password: str = Field(min_length=1, max_length=128)

class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    username: str
    role: str

class UserProfileResponse(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool

class RegisterRequest(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=12, max_length=128)
    role: Literal["admin", "reviewer", "viewer"] = "viewer"

@auth_router.post("/login", response_model=LoginResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)):
    clean_username = sanitize_text(req.username)
    user = db.query(User).filter(User.username == clean_username).first()
    
    if user is None:
        verify_dummy_password(req.password)  # same timing as a wrong password
    if not user or not verify_password(req.password, user.password_hash, user.salt):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect username or password.",
            headers={"WWW-Authenticate": "Bearer"}
        )
    
    if not user.is_active:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Account is deactivated.")

    # Upgrade hashes made with an older, weaker iteration count
    if needs_rehash(user.password_hash):
        user.password_hash, user.salt = hash_password(req.password)
        db.commit()

    token = create_access_token(user_id=user.id, username=user.username, role=user.role, password_hash=user.password_hash)
    return LoginResponse(
        access_token=token,
        token_type="bearer",
        username=user.username,
        role=user.role
    )

@auth_router.get("/me", response_model=UserProfileResponse)
def get_me(user: User = Depends(get_current_user)):
    return UserProfileResponse(
        id=user.id,
        username=user.username,
        role=user.role,
        is_active=user.is_active
    )

@auth_router.post("/register", response_model=UserProfileResponse)
def register_user(req: RegisterRequest, db: Session = Depends(get_db), current_admin: User = Depends(require_admin)):
    clean_username = sanitize_text(req.username)
    existing = db.query(User).filter(User.username == clean_username).first()
    if existing:
        raise HTTPException(status_code=400, detail="Username already exists.")

    pwd_hash, salt = hash_password(req.password)
    user = User(
        username=clean_username,
        password_hash=pwd_hash,
        salt=salt,
        role=req.role,
        is_active=True
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return UserProfileResponse(id=user.id, username=user.username, role=user.role, is_active=user.is_active)
