import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.core.config import settings
from app.database.connection import get_db
from app.models.db_models import UserModel, UserSessionModel


def verify_optional_api_token(x_api_token: str | None = Header(default=None)) -> None:
    """Validates X-API-Token if API_AUTH_TOKEN is configured in the environment."""
    expected = settings.API_AUTH_TOKEN.strip()
    if not expected:
        return
    if not x_api_token or not hmac.compare_digest(x_api_token, expected):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing API token",
        )


def is_authorized_admin(token: str | None) -> bool:
    """Returns True only when API_AUTH_TOKEN is configured and matches the provided token."""
    expected = settings.API_AUTH_TOKEN.strip()
    if not expected or not token:
        return False
    return hmac.compare_digest(token.strip(), expected)


def hash_user_password(password: str) -> str:
    """Hashes a user password using a random 16-byte salt and PBKDF2-HMAC-SHA256."""
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return f"pbkdf2${salt}${digest.hex()}"


def verify_user_password(password: str, stored_hash: str) -> bool:
    """Verifies a plaintext password against a stored PBKDF2 salted hash."""
    if not stored_hash or not stored_hash.startswith("pbkdf2$"):
        return False
    parts = stored_hash.split("$", 2)
    if len(parts) != 3:
        return False
    _, salt, expected_hex = parts
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 120_000)
    return hmac.compare_digest(digest.hex(), expected_hex)


def generate_bearer_token() -> str:
    return secrets.token_urlsafe(32)


def hash_bearer_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def extract_bearer_token(authorization: Optional[str]) -> Optional[str]:
    if not authorization:
        return None
    parts = authorization.strip().split(" ", 1)
    if len(parts) != 2 or parts[0].lower() != "bearer" or not parts[1].strip():
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Authorization header format. Expected Bearer token.",
        )
    return parts[1].strip()


def get_optional_current_user(
    authorization: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> Optional[UserModel]:
    """
    Resolves the authenticated user strictly from the server-side Bearer token
    in user_sessions. Never reads or trusts any client-supplied user_id or role.
    """
    raw_token = extract_bearer_token(authorization)
    if not raw_token:
        return None

    token_hash = hash_bearer_token(raw_token)
    session = (
        db.query(UserSessionModel)
        .filter(UserSessionModel.token_hash == token_hash)
        .first()
    )
    if not session:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or revoked user session token.",
        )

    exp = datetime.fromisoformat(session.expires_at)
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    if datetime.now(timezone.utc) > exp:
        db.delete(session)
        db.commit()
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="User session has expired. Please sign in again.",
        )

    user = db.query(UserModel).filter(UserModel.user_id == session.user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authenticated user record not found.",
        )
    return user


def require_current_user(
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
) -> UserModel:
    if not current_user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Please sign in.",
        )
    return current_user


def is_user_admin(user: Optional[UserModel]) -> bool:
    """Returns True only when the server-verified user record holds the ADMIN role."""
    if user is None:
        return False
    return str(user.role or "").strip().lower() == "admin"


def require_admin_user(
    x_api_token: Optional[str] = Header(default=None),
    x_admin_token: Optional[str] = Header(default=None),
    current_user: Optional[UserModel] = Depends(get_optional_current_user),
) -> Optional[UserModel]:
    """Enforces administrator authorization via server-verified admin session or API token."""
    if is_authorized_admin(x_api_token or x_admin_token) or is_user_admin(current_user):
        return current_user
    if current_user is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Administrator sign-in required to add, edit, or delete players.",
        )
    raise HTTPException(
        status_code=status.HTTP_403_FORBIDDEN,
        detail="Only administrators can add, edit, or delete players.",
    )


def make_stable_id(value: str) -> str:
    """Creates a deterministic URL-safe slug identifier from a normalized player name."""
    cleaned = "".join(ch.lower() if ch.isalnum() else "-" for ch in value.strip())
    collapsed = "-".join(part for part in cleaned.split("-") if part)
    if collapsed:
        return collapsed
    return hashlib.sha256(value.encode("utf-8")).hexdigest()[:12]
