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
from app.services.neon_services import (
    get_neon_auth_status,
    neon_auth_get_session,
    neon_auth_signin,
    neon_auth_signup,
)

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


class NeonEmailAuthRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=120)
    password: str = Field(..., min_length=8, max_length=128)
    name: Optional[str] = Field(default=None, max_length=60)


class NeonSessionRequest(BaseModel):
    session_token: str = Field(..., min_length=8)


def _sync_neon_user(db: Session, neon_user: dict) -> dict:
    email = str(neon_user.get("email") or "").strip().lower()
    display_name = str(neon_user.get("name") or email or "Neon User").strip()[:40]
    neon_id = str(neon_user.get("id") or "").strip()
    user = db.query(UserModel).filter(UserModel.username.ilike(email or display_name)).first()
    now_iso = _utcnow().isoformat()
    if not user:
        user = UserModel(
            user_id=f"neon-{neon_id[:16]}" if neon_id else f"usr-{secrets.token_hex(6)}",
            username=email or display_name,
            role="user",
            password_hash=hash_user_password(secrets.token_urlsafe(24)),
            created_at=now_iso,
            last_seen_at=now_iso,
        )
        db.add(user)
        db.commit()
        db.refresh(user)
    issued = _issue_session(db, user)
    issued["neon_auth_verified"] = True
    issued["neon_user"] = {"id": neon_id, "email": email, "name": display_name}
    return issued


@router.get("/neon/status")
def neon_auth_status():
    return get_neon_auth_status()


@router.post("/neon/register")
def neon_register_user(payload: NeonEmailAuthRequest, db: Session = Depends(get_db)):
    display_name = (payload.name or payload.email.split("@")[0]).strip()
    try:
        res = neon_auth_signup(email=payload.email.strip(), password=payload.password, name=display_name)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    if not res.get("user"):
        raise HTTPException(status_code=502, detail="Neon Auth did not return a user record.")
    out = _sync_neon_user(db, res["user"])
    if res.get("token"):
        out["neon_session_token"] = res["token"]
    return out


@router.post("/neon/login")
def neon_login_user(payload: NeonEmailAuthRequest, db: Session = Depends(get_db)):
    try:
        res = neon_auth_signin(email=payload.email.strip(), password=payload.password)
    except ValueError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except PermissionError as exc:
        raise HTTPException(status_code=401, detail=str(exc))
    if not res.get("user"):
        raise HTTPException(status_code=401, detail="Invalid Neon Auth credentials.")
    out = _sync_neon_user(db, res["user"])
    if res.get("token"):
        out["neon_session_token"] = res["token"]
    return out


@router.post("/neon/session")
def neon_exchange_session(payload: NeonSessionRequest, db: Session = Depends(get_db)):
    session_data = neon_auth_get_session(payload.session_token)
    if not session_data or not session_data.get("user"):
        raise HTTPException(status_code=401, detail="Invalid or expired Neon Auth session.")
    return _sync_neon_user(db, session_data["user"])
