import os
from typing import List, Optional
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import func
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

USERNAME_FIELD = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")


def signup_enabled() -> bool:
    """Self sign-up is on unless ALLOW_SIGNUP is set to false/0/no."""
    return os.getenv("ALLOW_SIGNUP", "true").strip().lower() not in ("0", "false", "no", "off")


class SignupRequest(BaseModel):
    username: str = USERNAME_FIELD
    password: str = Field(min_length=12, max_length=128)


class UpdateUserRequest(BaseModel):
    role: Optional[Literal["admin", "reviewer", "viewer"]] = None
    is_active: Optional[bool] = None


class UserListItem(BaseModel):
    id: int
    username: str
    role: str
    is_active: bool
    created_at: Optional[str] = None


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
    existing = db.query(User).filter(func.lower(User.username) == clean_username.lower()).first()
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


# ----------------- Self sign-up -----------------

@auth_router.get("/config")
def auth_config():
    """Public: tells the sign-in form whether to offer "Create account"."""
    return {"allow_signup": signup_enabled(), "signup_role": "viewer"}


@auth_router.post("/signup", response_model=LoginResponse, status_code=201)
def signup(req: SignupRequest, db: Session = Depends(get_db)):
    """Create your own account. New accounts are viewers: they can see every page but not
    start runs or change anything until an admin gives them a higher role."""
    if not signup_enabled():
        raise HTTPException(status_code=403, detail="Sign-up is turned off on this server. Ask an admin for an account.")
    username = req.username
    # Case-insensitive uniqueness, so nobody can register "Admin" next to "admin"
    if db.query(User).filter(func.lower(User.username) == username.lower()).first():
        raise HTTPException(status_code=409, detail="That username is taken.")
    pwd_hash, salt = hash_password(req.password)
    user = User(username=username, password_hash=pwd_hash, salt=salt, role="viewer", is_active=True)
    db.add(user)
    db.commit()
    db.refresh(user)
    token = create_access_token(user_id=user.id, username=user.username, role=user.role, password_hash=user.password_hash)
    return LoginResponse(access_token=token, username=user.username, role=user.role)


# ----------------- User management (admins) -----------------

@auth_router.get("/users", response_model=List[UserListItem])
def list_users(db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    users = db.query(User).order_by(User.created_at.asc(), User.id.asc()).all()
    return [
        UserListItem(
            id=u.id, username=u.username, role=u.role, is_active=u.is_active,
            created_at=u.created_at.isoformat() if u.created_at else None,
        )
        for u in users
    ]


@auth_router.patch("/users/{user_id}", response_model=UserListItem)
def update_user(user_id: int, req: UpdateUserRequest, db: Session = Depends(get_db), admin: User = Depends(require_admin)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found.")

    if user.id == admin.id and (
        (req.role is not None and req.role != "admin") or req.is_active is False
    ):
        raise HTTPException(status_code=400, detail="You can't remove your own admin access. Ask another admin.")

    losing_admin = user.role == "admin" and (
        (req.role is not None and req.role != "admin") or req.is_active is False
    )
    if losing_admin:
        other_admins = (
            db.query(User)
            .filter(User.role == "admin", User.is_active == True, User.id != user.id)
            .count()
        )
        if other_admins == 0:
            raise HTTPException(status_code=400, detail="There must always be at least one active admin.")

    if req.role is not None:
        user.role = req.role
    if req.is_active is not None:
        user.is_active = req.is_active
    db.commit()
    db.refresh(user)
    return UserListItem(
        id=user.id, username=user.username, role=user.role, is_active=user.is_active,
        created_at=user.created_at.isoformat() if user.created_at else None,
    )
