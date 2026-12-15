import hashlib
import hmac
import secrets
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from fastapi import HTTPException, status

from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES


def generate_secure_token(n_bytes: int = 24) -> str:
    return secrets.token_urlsafe(n_bytes)


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def hash_password(password: Optional[str]) -> Optional[str]:
    if not password or not password.strip():
        return None
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000).hex()
    return f"{salt}${digest}"


def verify_password(password: Optional[str], stored_hash: Optional[str]) -> bool:
    if not stored_hash:
        return True
    if not password:
        return False
    try:
        salt, expected_digest = stored_hash.split("$", 1)
        actual_digest = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), salt.encode("utf-8"), 100_000
        ).hex()
        return hmac.compare_digest(actual_digest, expected_digest)
    except Exception:
        return False


def validate_invite_access(room: Any, password: Optional[str] = None) -> None:
    if not room:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Invalid or unknown invitation link.",
        )
    if int(room.invite_revoked or 0) == 1:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="This invitation link has been revoked by the host.",
        )
    if room.invite_expires_at:
        exp = datetime.fromisoformat(room.invite_expires_at)
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        if datetime.now(timezone.utc) > exp:
            raise HTTPException(
                status_code=status.HTTP_410_GONE,
                detail="This invitation link has expired.",
            )
    if room.status == "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="This auction room has already completed.",
        )
    if not verify_password(password, room.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Incorrect room password.",
        )


def validate_bid_rules(
    room_status: str,
    game_mode: str,
    squad_limit: int,
    overseas_limit: int,
    bid_increment_cr: float,
    current_player: Optional[Dict[str, Any]],
    current_bid_cr: float,
    current_highest_team: Optional[str],
    team_code: str,
    team_state: Dict[str, Any],
    requested_amount_cr: Optional[float],
    already_sold_player_ids: set[str],
    is_human: bool,
    participant_assigned_team: Optional[str] = None,
) -> float:
    if room_status != "live":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot place bid while auction is '{room_status}'.",
        )
    if not current_player:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No active player on the auction block.",
        )
    if team_code not in ACTIVE_FRANCHISES:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown franchise code '{team_code}'.",
        )
    if is_human:
        if game_mode == "AI_VS_AI":
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Manual bids are disabled in AI vs AI mode.",
            )
        if participant_assigned_team != team_code:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="You can only submit bids for your assigned franchise.",
            )

    pid = current_player["player_id"]
    if pid in already_sold_player_ids:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This player has already been sold in this auction.",
        )

    if not is_human and current_highest_team == team_code:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{team_code} already holds the highest bid.",
        )

    base_price = float(current_player.get("base_price_cr", 1.0))
    min_next_bid = (
        base_price
        if current_highest_team is None
        else round(float(current_bid_cr) + float(bid_increment_cr), 2)
    )
    bid_amount = round(float(requested_amount_cr), 2) if requested_amount_cr is not None else min_next_bid

    if bid_amount + 1e-6 < min_next_bid or (
        current_highest_team is not None and bid_amount <= float(current_bid_cr) + 1e-6
    ):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Bid ₹{bid_amount:.2f} Cr is below minimum required ₹{min_next_bid:.2f} Cr.",
        )

    purse = float(team_state.get("remaining_purse_cr", 0.0))
    if bid_amount > purse + 1e-6:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{team_code} has insufficient purse (₹{purse:.2f} Cr remaining).",
        )

    squad = team_state.get("squad", [])
    if len(squad) >= squad_limit:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{team_code} has reached the squad limit of {squad_limit} players.",
        )

    if current_player.get("is_overseas") and int(team_state.get("overseas_count", 0)) >= overseas_limit:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"{team_code} has reached the overseas player limit of {overseas_limit}.",
        )

    return bid_amount
