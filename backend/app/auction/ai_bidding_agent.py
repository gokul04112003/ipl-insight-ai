import hashlib
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from ml_engine.recommendation.team_matcher import FRANCHISE_HOME_PROFILES

# Distinct strategic profiles for the 10 franchises so AI competitors behave organically
TEAM_BIDDING_STRATEGIES: Dict[str, Dict[str, Any]] = {
    "CSK": {"label": "Veteran Value & Spin", "aggression": 0.96, "role_bonus": {"All-Rounder": 1.16, "Bowler": 1.04}},
    "MI":  {"label": "Core Power & Death Pace", "aggression": 1.08, "role_bonus": {"Batter": 1.10, "Bowler": 1.12}},
    "RCB": {"label": "Explosive Top-Order", "aggression": 1.14, "role_bonus": {"Batter": 1.16, "All-Rounder": 1.06}},
    "KKR": {"label": "High-Impact All-Rounders", "aggression": 1.06, "role_bonus": {"All-Rounder": 1.18, "Bowler": 1.05}},
    "SRH": {"label": "Powerplay Strike & Pace", "aggression": 1.10, "role_bonus": {"Batter": 1.12, "Bowler": 1.10}},
    "RR":  {"label": "Balanced Youth & Spin", "aggression": 0.98, "role_bonus": {"Bowler": 1.10, "Batter": 1.06}},
    "DC":  {"label": "Aggressive Core Rebuild", "aggression": 1.04, "role_bonus": {"Batter": 1.08, "All-Rounder": 1.08}},
    "PBKS":{"label": "Marquee Purse Striker", "aggression": 1.16, "role_bonus": {"All-Rounder": 1.12, "Batter": 1.10}},
    "GT":  {"label": "Disciplined Bowling Depth", "aggression": 0.95, "role_bonus": {"Bowler": 1.15, "All-Rounder": 1.08}},
    "LSG": {"label": "Middle-Order & All-Round", "aggression": 1.02, "role_bonus": {"All-Rounder": 1.14, "Batter": 1.05}},
}

IDEAL_ROLE_SHARES = {"Batter": 0.36, "Bowler": 0.36, "All-Rounder": 0.28}


def _deterministic_jitter(room_id: str, team_code: str, player_id: str) -> float:
    """Deterministic per-(room, team, player) valuation variance in [0.82, 1.18]."""
    digest = hashlib.sha256(f"{room_id}:{team_code}:{player_id}".encode("utf-8")).hexdigest()
    frac = int(digest[:8], 16) / 0xFFFFFFFF
    return 0.82 + frac * 0.36


def estimate_expected_value_cr(player: Dict[str, Any]) -> float:
    impact = float(player.get("impact_score", 40.0))
    form = float(player.get("recent_form_score", impact))
    matches = int(player.get("matches", 10))
    base = float(player.get("base_price_cr", 1.0))

    composite = 0.62 * impact + 0.38 * form
    sample_factor = min(1.0, (max(1, matches) / 14.0) ** 0.38)
    raw = ((composite / 100.0) ** 2.05) * 18.0 * sample_factor
    return round(float(max(base, np.clip(raw, base, 20.0))), 2)


def evaluate_team_max_bid(
    room_id: str,
    team_code: str,
    team_state: Dict[str, Any],
    player: Dict[str, Any],
    remaining_queue: List[Dict[str, Any]],
    squad_limit: int,
    overseas_limit: int,
) -> float:
    """
    Computes an AI franchise's maximum willingness-to-pay (in Cr) for `player`.
    Returns 0.0 if the franchise chooses not to bid.
    """
    purse = float(team_state.get("remaining_purse_cr", 0.0))
    squad = team_state.get("squad", [])
    overseas_count = int(team_state.get("overseas_count", 0))
    base_price = float(player.get("base_price_cr", 1.0))

    if len(squad) >= squad_limit or purse < base_price:
        return 0.0
    if player.get("is_overseas") and overseas_count >= overseas_limit:
        return 0.0

    # Reserve budget for remaining minimum squad slots (at least 14 players target)
    target_min_squad = min(squad_limit, 14)
    slots_to_reserve = max(0, target_min_squad - len(squad) - 1)
    safe_spendable = max(0.0, purse - slots_to_reserve * 0.55)
    if safe_spendable < base_price:
        return 0.0

    # Squad role balance evaluation
    role_counts = {"Batter": 0, "Bowler": 0, "All-Rounder": 0}
    for member in squad:
        r = member.get("role", "Batter")
        role_counts[r] = role_counts.get(r, 0) + 1
    total_sq = max(1, len(squad))
    p_role = player.get("role", "Batter")
    lookup_role = "Batter" if p_role == "Wicketkeeper" else p_role
    current_share = role_counts.get(lookup_role, 0) / total_sq if len(squad) > 0 else 0.0
    role_deficit = IDEAL_ROLE_SHARES.get(lookup_role, 0.33) - current_share
    need_mult = float(np.clip(1.0 + role_deficit * 0.95, 0.72, 1.32))

    # Compare player against remaining comparable players in the queue
    same_role_remaining = [
        float(q.get("impact_score", 40.0))
        for q in remaining_queue[1:]
        if q.get("role") == p_role
    ]
    scarcity_mult = 1.08 if len(same_role_remaining) <= 3 else (
        1.10 if float(player.get("impact_score", 40.0)) >= max(same_role_remaining or [0.0]) else 0.96
    )

    strategy = TEAM_BIDDING_STRATEGIES.get(team_code, {"aggression": 1.0, "role_bonus": {}})
    strat_role_mult = strategy["role_bonus"].get(lookup_role, 1.0)
    home_bias = FRANCHISE_HOME_PROFILES.get(team_code, {}).get("bias", "balanced")

    venue_mult = 1.0
    if home_bias == "batting_friendly" and float(player.get("strike_rate", 0)) >= 140:
        venue_mult = 1.08
    elif home_bias == "spin_friendly" and float(player.get("economy", 9.0)) <= 7.6 and float(player.get("balls_bowled", 0)) >= 30:
        venue_mult = 1.10

    expected_val = estimate_expected_value_cr(player)
    jitter = _deterministic_jitter(room_id, team_code, player["player_id"])

    # Deliberately skip ~25% of non-priority low-need players so teams don't blindly bid on everyone
    if jitter < 0.89 and role_deficit < 0.05 and float(player.get("impact_score", 0)) < 58:
        return 0.0

    max_bid = expected_val * need_mult * scarcity_mult * strategy["aggression"] * strat_role_mult * venue_mult * jitter
    max_bid = min(max_bid, safe_spendable, purse * 0.45 if len(squad) < 4 else safe_spendable)
    if max_bid < base_price:
        return 0.0
    return round(float(max_bid), 2)


def select_next_ai_bidder(
    room_id: str,
    team_states: Dict[str, Dict[str, Any]],
    ai_teams: List[str],
    current_player: Dict[str, Any],
    current_bid_cr: float,
    current_highest_team: Optional[str],
    bid_increment_cr: float,
    remaining_queue: List[Dict[str, Any]],
    squad_limit: int,
    overseas_limit: int,
) -> Optional[Tuple[str, float]]:
    """
    Polls all AI-controlled franchises and picks the single franchise most willing
    to place the next incremental bid.
    """
    next_bid = (
        float(current_player.get("base_price_cr", 1.0))
        if current_highest_team is None
        else round(float(current_bid_cr) + float(bid_increment_cr), 2)
    )

    candidates: List[Tuple[float, str]] = []
    for code in ai_teams:
        if code == current_highest_team or code not in ACTIVE_FRANCHISES:
            continue
        t_state = team_states.get(code)
        if not t_state:
            continue
        ceiling = evaluate_team_max_bid(
            room_id=room_id,
            team_code=code,
            team_state=t_state,
            player=current_player,
            remaining_queue=remaining_queue,
            squad_limit=squad_limit,
            overseas_limit=overseas_limit,
        )
        if ceiling >= next_bid:
            margin = ceiling - next_bid
            candidates.append((margin, code))

    if not candidates:
        return None
    candidates.sort(key=lambda item: item[0], reverse=True)
    chosen_team = candidates[0][1]
    return chosen_team, next_bid


def recommend_players_for_team(
    room_id: str,
    team_code: str,
    team_state: Dict[str, Any],
    candidate_players: List[Dict[str, Any]],
    squad_limit: int,
    overseas_limit: int,
    limit: int = 5,
) -> Dict[str, Any]:
    """
    Ranks remaining auction pool players for a franchise based on missing categories/roles,
    remaining purse, overseas headroom, batting/bowling balance, and player statistics.
    """
    from app.auction.category_classifier import classify_player_categories

    purse = float(team_state.get("remaining_purse_cr", 0.0))
    squad = team_state.get("squad", [])
    overseas_count = int(team_state.get("overseas_count", 0))
    overseas_left = max(0, overseas_limit - overseas_count)
    slots_left = max(0, squad_limit - len(squad))

    cat_counts = {
        "Batsman": 0,
        "Wicketkeeper": 0,
        "Fast Bowler": 0,
        "Spin Bowler": 0,
        "All-Rounder": 0,
    }
    for member in squad:
        cat = member.get("primary_category") or classify_player_categories(member)["primary_category"]
        if cat in cat_counts:
            cat_counts[cat] += 1

    # Target ideal baseline mix for a balanced T20 squad
    ideal_mins = {
        "Batsman": 4,
        "Wicketkeeper": 2,
        "Fast Bowler": 4,
        "Spin Bowler": 3,
        "All-Rounder": 3,
    }
    missing_roles = [role for role, target in ideal_mins.items() if cat_counts.get(role, 0) < target]
    bat_total = cat_counts["Batsman"] + cat_counts["Wicketkeeper"] + cat_counts["All-Rounder"]
    bowl_total = cat_counts["Fast Bowler"] + cat_counts["Spin Bowler"] + cat_counts["All-Rounder"]

    scored: List[Dict[str, Any]] = []
    for idx, p in enumerate(candidate_players):
        base = float(p.get("base_price_cr", 1.0))
        is_os = bool(p.get("is_overseas"))
        if slots_left <= 0 or purse < base or (is_os and overseas_left <= 0):
            continue

        cat_info = (
            {
                "primary_category": p.get("primary_category"),
                "subcategory": p.get("subcategory"),
                "category_tags": p.get("category_tags"),
            }
            if p.get("primary_category")
            else classify_player_categories(p)
        )
        p_cat = cat_info["primary_category"]
        p_sub = cat_info["subcategory"]

        max_bid = evaluate_team_max_bid(
            room_id=room_id,
            team_code=team_code,
            team_state=team_state,
            player=p,
            remaining_queue=candidate_players[idx:],
            squad_limit=squad_limit,
            overseas_limit=overseas_limit,
        )

        impact = float(p.get("impact_score", 40.0))
        form = float(p.get("recent_form_score", impact))
        need_bonus = 18.0 if p_cat in missing_roles else 4.0
        balance_bonus = 0.0
        if p_cat in ("Fast Bowler", "Spin Bowler") and bowl_total < bat_total:
            balance_bonus = 8.0
        elif p_cat in ("Batsman", "Wicketkeeper") and bat_total <= bowl_total:
            balance_bonus = 7.0

        fit_score = round(float(np.clip(0.55 * impact + 0.25 * form + need_bonus + balance_bonus, 25.0, 99.0)), 1)
        reasons = []
        if p_cat in missing_roles:
            reasons.append(f"Addresses {p_cat} squad deficit ({cat_counts.get(p_cat, 0)}/{ideal_mins[p_cat]})")
        else:
            reasons.append(f"Adds {p_sub} quality")
        if impact >= 58:
            reasons.append(f"High IPL impact ({impact:.1f})")
        if float(p.get("strike_rate", 0)) >= 138:
            reasons.append(f"Explosive SR {float(p['strike_rate']):.1f}")
        elif float(p.get("economy", 9.0)) > 0 and float(p.get("economy", 9.0)) <= 7.6 and p.get("wickets", 0) >= 15:
            reasons.append(f"Economical {float(p['economy']):.2f} RPO")
        if is_os:
            reasons.append(f"Fits {overseas_left} OS slot(s) left")

        scored.append(
            {
                "player_id": p["player_id"],
                "name": p.get("full_name") or p["name"],
                "primary_category": p_cat,
                "subcategory": p_sub,
                "is_overseas": is_os,
                "base_price_cr": base,
                "impact_score": impact,
                "fit_score": fit_score,
                "recommended_max_bid_cr": max(base, max_bid) if max_bid > 0 else base,
                "reasons": reasons,
            }
        )

    scored.sort(key=lambda item: (item["fit_score"], item["impact_score"]), reverse=True)
    return {
        "team_code": team_code,
        "team_name": ACTIVE_FRANCHISES.get(team_code, team_code),
        "remaining_purse_cr": round(purse, 2),
        "slots_remaining": slots_left,
        "overseas_slots_remaining": overseas_left,
        "category_counts": cat_counts,
        "missing_roles": missing_roles,
        "balance_summary": f"Batting core {bat_total} · Bowling core {bowl_total}",
        "recommendations": scored[:limit],
    }
