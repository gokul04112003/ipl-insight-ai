from typing import Any, Dict, List, Optional

import httpx
from sqlalchemy import text

from app.core.config import settings
from app.database.connection import DATABASE_URL, IS_SQLITE, engine


def _trusted_origin() -> str:
    origins = settings.cors_origin_list
    return origins[0] if origins else "http://localhost:5173"


def build_neon_function_url(slug: str = "hello") -> Optional[str]:
    branch_id = settings.NEON_BRANCH_ID.strip()
    suffix = settings.NEON_FUNCTION_HOST_SUFFIX.strip()
    if not branch_id or not suffix:
        return None
    if not suffix.startswith("."):
        suffix = f".{suffix}"
    return f"https://{branch_id}-{slug}{suffix}"


def get_neon_postgres_status() -> Dict[str, Any]:
    pooled_configured = bool(settings.DATABASE_URL.strip()) and not IS_SQLITE
    unpooled_configured = bool(settings.DATABASE_URL_UNPOOLED.strip())
    scheme = DATABASE_URL.split("://", 1)[0]
    try:
        with engine.connect() as conn:
            row = conn.execute(text("SELECT 1")).scalar()
            db_name = None
            if not IS_SQLITE:
                db_name = conn.execute(text("SELECT current_database()")).scalar()
        return {
            "ok": row == 1,
            "dialect": scheme,
            "is_neon_postgres": not IS_SQLITE,
            "pooled_configured": pooled_configured,
            "unpooled_migrations_configured": unpooled_configured,
            "database": db_name or "sqlite",
            "branch": settings.NEON_BRANCH or None,
            "branch_id": settings.NEON_BRANCH_ID or None,
        }
    except Exception as exc:
        return {
            "ok": False,
            "dialect": scheme,
            "is_neon_postgres": not IS_SQLITE,
            "pooled_configured": pooled_configured,
            "unpooled_migrations_configured": unpooled_configured,
            "error": str(exc),
        }


def ping_neon_function(slug: str = "hello") -> Dict[str, Any]:
    url = build_neon_function_url(slug)
    if not url:
        return {"configured": False, "ok": False, "url": None, "detail": "Neon Functions env vars not configured."}
    try:
        resp = httpx.get(f"{url}/", timeout=12.0)
        payload = resp.json() if "application/json" in resp.headers.get("content-type", "") else resp.text
        return {
            "configured": True,
            "url": url,
            "status_code": resp.status_code,
            "ok": resp.is_success,
            "response": payload,
        }
    except Exception as exc:
        return {
            "configured": True,
            "url": url,
            "status_code": None,
            "ok": False,
            "error": str(exc),
        }


def get_neon_auth_status() -> Dict[str, Any]:
    base_url = settings.NEON_AUTH_BASE_URL.strip().rstrip("/")
    jwks_url = settings.NEON_AUTH_JWKS_URL.strip()
    if not base_url or not jwks_url:
        return {"configured": False, "ok": False, "base_url": None, "jwks_url": None}
    try:
        resp = httpx.get(jwks_url, timeout=12.0)
        data = resp.json() if resp.is_success else {}
        keys = data.get("keys", []) if isinstance(data, dict) else []
        return {
            "configured": True,
            "ok": resp.is_success and len(keys) > 0,
            "status_code": resp.status_code,
            "base_url": base_url,
            "jwks_url": jwks_url,
            "keys_count": len(keys),
        }
    except Exception as exc:
        return {
            "configured": True,
            "ok": False,
            "base_url": base_url,
            "jwks_url": jwks_url,
            "error": str(exc),
        }


def neon_auth_signup(email: str, password: str, name: str) -> Dict[str, Any]:
    base_url = settings.NEON_AUTH_BASE_URL.strip().rstrip("/")
    if not base_url:
        raise ValueError("NEON_AUTH_BASE_URL is not configured.")
    resp = httpx.post(
        f"{base_url}/sign-up/email",
        json={"email": email, "password": password, "name": name},
        headers={"Origin": _trusted_origin()},
        timeout=15.0,
    )
    data = resp.json() if "application/json" in resp.headers.get("content-type", "") else {"message": resp.text}
    if not resp.is_success:
        detail = data.get("message") or data.get("error") or f"Neon Auth sign-up failed ({resp.status_code})"
        raise PermissionError(detail)
    return {
        "user": data.get("user") if isinstance(data, dict) else None,
        "token": data.get("token") if isinstance(data, dict) else None,
        "cookies": dict(resp.cookies),
    }


def neon_auth_signin(email: str, password: str) -> Dict[str, Any]:
    base_url = settings.NEON_AUTH_BASE_URL.strip().rstrip("/")
    if not base_url:
        raise ValueError("NEON_AUTH_BASE_URL is not configured.")
    resp = httpx.post(
        f"{base_url}/sign-in/email",
        json={"email": email, "password": password},
        headers={"Origin": _trusted_origin()},
        timeout=15.0,
    )
    data = resp.json() if "application/json" in resp.headers.get("content-type", "") else {"message": resp.text}
    if not resp.is_success:
        detail = data.get("message") or data.get("error") or f"Neon Auth sign-in failed ({resp.status_code})"
        raise PermissionError(detail)
    return {
        "user": data.get("user") if isinstance(data, dict) else None,
        "token": data.get("token") if isinstance(data, dict) else None,
        "cookies": dict(resp.cookies),
    }


def neon_auth_get_session(session_token: str) -> Optional[Dict[str, Any]]:
    base_url = settings.NEON_AUTH_BASE_URL.strip().rstrip("/")
    if not base_url or not session_token:
        return None
    resp = httpx.get(
        f"{base_url}/get-session",
        headers={
            "Origin": _trusted_origin(),
            "Authorization": f"Bearer {session_token}",
        },
        cookies={"__Secure-neon-auth.session_token": session_token, "better-auth.session_token": session_token},
        timeout=12.0,
    )
    if not resp.is_success:
        return None
    data = resp.json()
    return data if isinstance(data, dict) and data.get("user") else None


def list_ai_gateway_models() -> Dict[str, Any]:
    base_url = settings.NEON_AI_GATEWAY_BASE_URL.strip().rstrip("/")
    token = settings.NEON_AI_GATEWAY_TOKEN.strip()
    if not base_url or not token:
        return {"configured": False, "ok": False, "base_url": None, "models": []}
    try:
        resp = httpx.get(
            f"{base_url}/v1/models",
            headers={"Authorization": f"Bearer {token}"},
            timeout=15.0,
        )
        payload = resp.json() if "application/json" in resp.headers.get("content-type", "") else {}
        raw_models: List[Dict[str, Any]] = payload.get("data", []) if isinstance(payload, dict) else []
        enabled_models = [m.get("id") for m in raw_models if m.get("enabled") is True and m.get("id")]
        first_unavailable = next((m for m in raw_models if m.get("enabled") is False), None)
        return {
            "configured": True,
            "ok": resp.is_success,
            "status_code": resp.status_code,
            "base_url": base_url,
            "total_models": len(raw_models),
            "enabled_count": len(enabled_models),
            "enabled_models": enabled_models[:12],
            "unavailable_reason": first_unavailable.get("unavailable_reason") if first_unavailable else None,
            "recovery_url": first_unavailable.get("recovery_url") if first_unavailable else None,
            "sample_models": [m.get("id") for m in raw_models[:8] if m.get("id")],
        }
    except Exception as exc:
        return {
            "configured": True,
            "ok": False,
            "base_url": base_url,
            "models": [],
            "error": str(exc),
        }


def generate_ai_gateway_scouting_brief(
    player_name: str,
    role: str,
    stats_summary: str,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    base_url = settings.NEON_AI_GATEWAY_BASE_URL.strip().rstrip("/")
    token = settings.NEON_AI_GATEWAY_TOKEN.strip()
    fallback_brief = (
        f"{player_name} ({role}) scouting summary: {stats_summary}. "
        "Evaluated via verified Cricsheet IPL career metrics and ML suitability scoring."
    )
    if not base_url or not token:
        return {
            "configured": False,
            "ok": False,
            "source": "local_ml_fallback",
            "brief": fallback_brief,
        }

    chosen_model = (model or "").strip()
    if not chosen_model:
        catalog = list_ai_gateway_models()
        enabled = catalog.get("enabled_models") or []
        if catalog.get("ok") and not enabled:
            return {
                "configured": True,
                "ok": False,
                "status_code": 403,
                "source": "local_ml_fallback",
                "model": None,
                "unavailable_reason": catalog.get("unavailable_reason") or "paid_plan_required",
                "recovery_url": catalog.get("recovery_url"),
                "brief": fallback_brief,
            }
        chosen_model = enabled[0] if enabled else "gpt-5-mini"

    try:
        resp = httpx.post(
            f"{base_url}/v1/chat/completions",
            headers={
                "Authorization": f"Bearer {token}",
                "Content-Type": "application/json",
            },
            json={
                "model": chosen_model,
                "messages": [
                    {
                        "role": "system",
                        "content": "You are an IPL cricket scouting analyst. Write a concise 2-sentence auction scouting brief.",
                    },
                    {
                        "role": "user",
                        "content": f"Player: {player_name} ({role}). Verified stats: {stats_summary}",
                    },
                ],
                "max_tokens": 140,
            },
            timeout=20.0,
        )
        data = resp.json() if "application/json" in resp.headers.get("content-type", "") else {}
        if resp.is_success:
            choices = data.get("choices") or []
            text_out = (
                choices[0].get("message", {}).get("content")
                if choices and isinstance(choices[0], dict)
                else None
            )
            return {
                "configured": True,
                "ok": True,
                "source": "neon_ai_gateway",
                "model": chosen_model,
                "brief": text_out or fallback_brief,
            }
        err_obj = data.get("error", data) if isinstance(data, dict) else {}
        return {
            "configured": True,
            "ok": False,
            "status_code": resp.status_code,
            "source": "local_ml_fallback",
            "model": chosen_model,
            "unavailable_reason": err_obj.get("unavailable_reason") or err_obj.get("code"),
            "recovery_url": err_obj.get("recovery_url"),
            "brief": fallback_brief,
        }
    except Exception as exc:
        return {
            "configured": True,
            "ok": False,
            "source": "local_ml_fallback",
            "model": chosen_model,
            "error": str(exc),
            "brief": fallback_brief,
        }


def check_neon_services_status() -> Dict[str, Any]:
    return {
        "branch": settings.NEON_BRANCH or None,
        "branch_id": settings.NEON_BRANCH_ID or None,
        "postgres": get_neon_postgres_status(),
        "auth": get_neon_auth_status(),
        "ai_gateway": list_ai_gateway_models(),
        "functions": ping_neon_function("hello"),
    }
