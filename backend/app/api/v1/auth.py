import hmac
import secrets
from datetime import datetime, timedelta, timezone
from typing import Optional

from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import (
    extract_bearer_token,
    generate_bearer_token,
    hash_bearer_token,
    hash_user_password,
    require_current_user,
    verify_user_password,
)
from app.database.connection import get_db
from app.models.db_models import UserModel, UserSessionModel

router = APIRouter(prefix="/auth", tags=["Authentication"])


class AuthCredentialsRequest(BaseModel):
    username: str = Field(..., min_length=2, max_length=40)
    password: str = Field(..., min_length=4, max_length=128)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


def _issue_session(db: Session, user: UserModel) -> dict:
    raw_token = generate_bearer_token()
    now = _utcnow()
    session_row = UserSessionModel(
        user_id=user.user_id,
        token_hash=hash_bearer_token(raw_token),
        expires_at=(now + timedelta(days=14)).isoformat(),
        created_at=now.isoformat(),
    )
    user.last_seen_at = now.isoformat()
    db.add(session_row)
    db.commit()
    return {
        "access_token": raw_token,
        "token_type": "bearer",
        "user": {
            "user_id": user.user_id,
            "username": user.username,
            "role": user.role,
        },
    }


@router.post("/register")
def register_user(payload: AuthCredentialsRequest, db: Session = Depends(get_db)):
    clean_username = " ".join(payload.username.strip().split())
    if len(clean_username) < 2:
        raise HTTPException(status_code=400, detail="Username must be at least 2 characters.")

    existing = (
        db.query(UserModel)
        .filter(UserModel.username.ilike(clean_username))
        .first()
    )
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Username '{clean_username}' is already registered.",
        )

    now_iso = _utcnow().isoformat()
    user = UserModel(
        user_id=f"usr-{secrets.token_hex(6)}",
        username=clean_username,
        role="user",
        password_hash=hash_user_password(payload.password),
        created_at=now_iso,
        last_seen_at=now_iso,
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _issue_session(db, user)


@router.post("/login")
def login_user(payload: AuthCredentialsRequest, db: Session = Depends(get_db)):
    clean_username = " ".join(payload.username.strip().split())

    # Env-configured administrator authentication (verified strictly server-side)
    env_admin_user = settings.ADMIN_USERNAME.strip()
    env_admin_pass = settings.ADMIN_PASSWORD
    if (
        env_admin_user
        and env_admin_pass
        and hmac.compare_digest(clean_username, env_admin_user)
        and hmac.compare_digest(payload.password, env_admin_pass)
    ):
        user = db.query(UserModel).filter(UserModel.username == env_admin_user).first()
        now_iso = _utcnow().isoformat()
        if not user:
            user = UserModel(
                user_id=f"usr-{secrets.token_hex(6)}",
                username=env_admin_user,
                role="admin",
                password_hash=hash_user_password(env_admin_pass),
                created_at=now_iso,
                last_seen_at=now_iso,
            )
            db.add(user)
        else:
            user.role = "admin"
        db.commit()
        db.refresh(user)
        return _issue_session(db, user)

    user = (
        db.query(UserModel)
        .filter(UserModel.username.ilike(clean_username))
        .first()
    )
    if not user or not verify_user_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid username or password.",
        )

    return _issue_session(db, user)


@router.get("/me")
def get_me(current_user: UserModel = Depends(require_current_user)):
    return {
        "user_id": current_user.user_id,
        "username": current_user.username,
        "role": current_user.role,
    }


@router.post("/logout")
def logout_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
):
    raw_token = extract_bearer_token(authorization)
    if raw_token:
        db.query(UserSessionModel).filter(
            UserSessionModel.token_hash == hash_bearer_token(raw_token)
        ).delete(synchronize_session=False)
        db.commit()
    return {"status": "logged_out"}
