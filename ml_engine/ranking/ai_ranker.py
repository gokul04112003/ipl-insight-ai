"""
Explainable AI Player Ranking Engine using Pandas, NumPy, Scikit-learn, and optional
trained XGBoost/RandomForest artifacts.

Weights:
  - Recent Performance:          30%
  - Last 2-3 Seasons Statistics: 25%
  - Strike Rate / Economy:       15%
  - Consistency:                 15%
  - Player Impact:               10%
  - Fitness / Availability:       5%
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd
from sklearn.preprocessing import MinMaxScaler

from app.auction.category_classifier import classify_player_full
from ml_engine.models.performance_model import (
    RF_MODEL_PATH,
    XGB_MODEL_PATH,
    load_performance_models,
)
from ml_engine.preprocessing.feature_engineering import FEATURE_COLUMNS

RANKING_WEIGHTS = {
    "recent_performance": 0.30,
    "last_3_seasons": 0.25,
    "sr_economy": 0.15,
    "consistency": 0.15,
    "player_impact": 0.10,
    "fitness_availability": 0.05,
}


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        v = float(val)
        return v if np.isfinite(v) else default
    except Exception:
        return default


def _compute_last3_season_metrics(seasons: Sequence[Any]) -> Dict[str, Any]:
    if not seasons:
        return {
            "recent_matches": 0,
            "recent_runs": 0,
            "recent_wickets": 0,
            "recent_strike_rate": 0.0,
            "recent_economy": 0.0,
            "last3_seasons_score": 0.0,
            "active_recent_season": False,
        }

    ordered = sorted(seasons, key=lambda s: str(getattr(s, "season", "")), reverse=True)
    top3 = ordered[:3]
    latest_season = str(getattr(top3[0], "season", ""))

    matches = sum(int(getattr(s, "matches", 0) or 0) for s in top3)
    runs = sum(int(getattr(s, "runs", 0) or 0) for s in top3)
    bf = sum(int(getattr(s, "balls_faced", 0) or 0) for s in top3)
    wkts = sum(int(getattr(s, "wickets", 0) or 0) for s in top3)
    bb = sum(int(getattr(s, "balls_bowled", 0) or 0) for s in top3)
    rc = sum(int(getattr(s, "runs_conceded", 0) or 0) for s in top3)

    sr = (runs * 100.0 / bf) if bf > 0 else 0.0
    econ = (rc * 6.0 / bb) if bb > 0 else 0.0
    imp_avg = float(np.mean([_safe_float(getattr(s, "impact_score", 0.0)) for s in top3]))
    vol_boost = min(22.0, (matches / 36.0) * 22.0)
    last3_score = float(np.clip(imp_avg * 0.78 + vol_boost, 10.0, 99.0))

    return {
        "recent_matches": matches,
        "recent_runs": runs,
        "recent_wickets": wkts,
        "recent_strike_rate": round(sr, 2),
        "recent_economy": round(econ, 2),
        "last3_seasons_score": round(last3_score, 2),
        "active_recent_season": latest_season in {"2024", "2025", "2026"},
    }


def _role_rate_subscore(player: Any, primary_category: str, recent_meta: Dict[str, Any]) -> float:
    sr = _safe_float(getattr(player, "strike_rate", 0.0))
    bat_avg = _safe_float(getattr(player, "batting_average", 0.0))
    runs = _safe_float(getattr(player, "runs", 0.0))
    wkts = _safe_float(getattr(player, "wickets", 0.0))
    econ = _safe_float(getattr(player, "economy", 0.0))
    bowl_avg = _safe_float(getattr(player, "bowling_average", 0.0))
    bb = _safe_float(getattr(player, "balls_bowled", 0.0))
    dot_pct = _safe_float(getattr(player, "dot_ball_pct", 0.0))

    bat_score = float(
        np.clip(
            (sr / 160.0) * 52.0 + (bat_avg / 42.0) * 33.0 + min(15.0, (runs / 2500.0) * 15.0),
            12.0,
            99.0,
        )
    )
    bowl_sr = (bb / max(1.0, wkts)) if bb > 0 and wkts > 0 else 28.0
    bowl_score = float(
        np.clip(
            ((10.2 - (econ if econ > 0 else 9.0)) / 4.2) * 44.0
            + ((38.0 - min(38.0, bowl_avg if bowl_avg > 0 else 32.0)) / 24.0) * 26.0
            + ((28.0 - min(28.0, bowl_sr)) / 14.0) * 16.0
            + (dot_pct / 45.0) * 14.0,
            12.0,
            99.0,
        )
    )

    if primary_category in {"Fast Bowler", "Spin Bowler"}:
        return round(bowl_score, 2)
    if primary_category == "All-Rounder":
        # Independent batting & bowling evaluation
        return round(0.50 * bat_score + 0.50 * bowl_score, 2)
    if primary_category == "Wicketkeeper":
        wk_bonus = 6.0 if _safe_float(getattr(player, "matches", 0)) >= 20 else 3.0
        return round(min(99.0, bat_score + wk_bonus), 2)
    return round(bat_score, 2)


def compute_player_rankings(
    players: Sequence[Any],
    seasons_by_player: Dict[str, List[Any]],
    data_freshness: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Computes normalized, explainable AI player rankings across all eligible players.
    Returns a sorted list (best overall first) with role ranks and component breakdowns.
    """
    if not players:
        return []

    freshness = data_freshness or datetime.now(timezone.utc).isoformat()
    trained_rf = trained_xgb = None
    model_version = "aurora-ai-ranker-v2.0-calibrated"
    if RF_MODEL_PATH.exists() and XGB_MODEL_PATH.exists():
        try:
            trained_rf, trained_xgb = load_performance_models()
            model_version = "aurora-ai-ranker-v2.0+xgb-rf"
        except Exception:
            trained_rf = trained_xgb = None

    records: List[Dict[str, Any]] = []
    for p in players:
        cls_info = classify_player_full(p)
        seasons = seasons_by_player.get(p.player_id, [])
        recent_meta = _compute_last3_season_metrics(seasons)

        recent_perf = float(
            np.clip(
                0.65 * _safe_float(getattr(p, "recent_form_score", 45.0))
                + 0.35 * recent_meta["last3_seasons_score"],
                10.0,
                99.0,
            )
        )
        last3_stat = recent_meta["last3_seasons_score"] or float(
            np.clip(_safe_float(getattr(p, "impact_score", 40.0)), 10.0, 99.0)
        )
        sr_econ_score = _role_rate_subscore(p, cls_info["primary_category"], recent_meta)
        consistency = float(
            np.clip(
                0.75 * _safe_float(getattr(p, "consistency_score", 45.0))
                + 0.25 * min(100.0, (_safe_float(getattr(p, "matches", 0)) / 80.0) * 100.0),
                10.0,
                99.0,
            )
        )
        base_impact = _safe_float(getattr(p, "impact_score", 45.0))

        # Blend trained XGBoost + RandomForest historical forecast if model artifacts exist
        ml_signal = base_impact
        if trained_xgb is not None and trained_rf is not None:
            try:
                feat_row = pd.DataFrame(
                    [
                        {
                            "matches": _safe_float(getattr(p, "matches", 0)),
                            "runs": _safe_float(getattr(p, "runs", 0)),
                            "batting_average": _safe_float(getattr(p, "batting_average", 0)),
                            "strike_rate": _safe_float(getattr(p, "strike_rate", 0)),
                            "boundary_pct": _safe_float(getattr(p, "boundary_pct", 0)),
                            "wickets": _safe_float(getattr(p, "wickets", 0)),
                            "economy": _safe_float(getattr(p, "economy", 0)),
                            "dot_ball_pct": _safe_float(getattr(p, "dot_ball_pct", 0)),
                            "recent_form_score": _safe_float(getattr(p, "recent_form_score", 0)),
                            "consistency_score": _safe_float(getattr(p, "consistency_score", 0)),
                            "prev_impact_score": base_impact,
                            "rolling_3_impact": last3_stat,
                            "cumulative_matches": _safe_float(getattr(p, "matches", 0)),
                            "season_num": 2026.0,
                        }
                    ]
                )
                cols = [c for c in FEATURE_COLUMNS if c in feat_row.columns]
                if len(cols) == len(FEATURE_COLUMNS):
                    xgb_p = float(trained_xgb.predict(feat_row[FEATURE_COLUMNS])[0])
                    rf_p = float(trained_rf.predict(feat_row[FEATURE_COLUMNS])[0])
                    ml_signal = float(np.clip(0.55 * base_impact + 0.25 * xgb_p + 0.20 * rf_p, 10.0, 99.0))
            except Exception:
                ml_signal = base_impact

        is_avail = int(getattr(p, "auction_available", 1) if getattr(p, "auction_available", 1) is not None else 1)
        fitness_score = 100.0 if (is_avail and recent_meta["active_recent_season"]) else (82.0 if is_avail else 45.0)
        sample_penalty = min(1.0, (max(1, int(getattr(p, "matches", 1))) / 12.0) ** 0.25)

        raw_composite = (
            RANKING_WEIGHTS["recent_performance"] * recent_perf
            + RANKING_WEIGHTS["last_3_seasons"] * last3_stat
            + RANKING_WEIGHTS["sr_economy"] * sr_econ_score
            + RANKING_WEIGHTS["consistency"] * consistency
            + RANKING_WEIGHTS["player_impact"] * ml_signal
            + RANKING_WEIGHTS["fitness_availability"] * fitness_score
        ) * (0.72 + 0.28 * sample_penalty)

        records.append(
            {
                "player_id": p.player_id,
                "name": getattr(p, "full_name", None) or p.name,
                "primary_category": cls_info["primary_category"],
                "display_role": cls_info["display_role"],
                "subcategory": cls_info["subcategory"],
                "nationality": cls_info["nationality"],
                "nationality_group": cls_info["nationality_group"],
                "is_overseas": cls_info["is_overseas"],
                "capped_status": cls_info["capped_status"],
                "raw_composite": round(float(raw_composite), 3),
                "recent_meta": recent_meta,
                "breakdown": {
                    "recent_performance": round(recent_perf, 1),
                    "last_3_seasons": round(last3_stat, 1),
                    "sr_economy": round(sr_econ_score, 1),
                    "consistency": round(consistency, 1),
                    "player_impact": round(ml_signal, 1),
                    "fitness_availability": round(fitness_score, 1),
                },
                "matches": int(getattr(p, "matches", 0) or 0),
                "runs": int(getattr(p, "runs", 0) or 0),
                "wickets": int(getattr(p, "wickets", 0) or 0),
                "strike_rate": round(_safe_float(getattr(p, "strike_rate", 0.0)), 1),
                "economy": round(_safe_float(getattr(p, "economy", 0.0)), 2),
                "data_freshness": freshness,
                "model_version": model_version,
                "classification": cls_info,
            }
        )

    df = pd.DataFrame(records)
    # Role-normalized role_score via Scikit-learn MinMaxScaler within comparable roles
    role_scores = np.zeros(len(df), dtype=float)
    for role_name, grp in df.groupby("primary_category"):
        vals = grp["raw_composite"].to_numpy().reshape(-1, 1)
        if len(vals) >= 2 and float(np.ptp(vals)) > 1e-6:
            scaled = MinMaxScaler(feature_range=(35.0, 98.5)).fit_transform(vals).ravel()
        else:
            scaled = np.clip(vals.ravel(), 35.0, 98.5)
        role_scores[grp.index.to_numpy()] = np.round(scaled, 2)

    df["role_score"] = role_scores
    # Overall score blends calibrated raw composite (70%) + role-normalized percentile (30%)
    all_raw = df["raw_composite"].to_numpy().reshape(-1, 1)
    if len(all_raw) >= 2 and float(np.ptp(all_raw)) > 1e-6:
        overall_scaled = MinMaxScaler(feature_range=(32.0, 99.0)).fit_transform(all_raw).ravel()
    else:
        overall_scaled = np.clip(all_raw.ravel(), 32.0, 99.0)
    df["overall_score"] = np.round(0.70 * overall_scaled + 0.30 * df["role_score"], 2)

    df = df.sort_values(by=["overall_score", "raw_composite", "matches"], ascending=[False, False, False]).reset_index(drop=True)
    df["ranking_position"] = np.arange(1, len(df) + 1)

    # Compute rank within primary_category
    role_counters: Dict[str, int] = {}
    role_ranks: List[int] = []
    for cat in df["primary_category"]:
        role_counters[cat] = role_counters.get(cat, 0) + 1
        role_ranks.append(role_counters[cat])
    df["role_rank"] = role_ranks

    results: List[Dict[str, Any]] = []
    for row in df.to_dict(orient="records"):
        bd = row["breakdown"]
        rm = row["recent_meta"]
        if row["primary_category"] in {"Fast Bowler", "Spin Bowler"}:
            perf_note = f"{row['wickets']} career wkts at Econ {row['economy']}"
        elif row["primary_category"] == "All-Rounder":
            perf_note = f"{row['runs']} runs & {row['wickets']} wkts across balanced phases"
        else:
            perf_note = f"{row['runs']} career runs at SR {row['strike_rate']}"

        explanation = (
            f"Ranked #{row['ranking_position']} overall (#{row['role_rank']} {row['display_role']}, "
            f"{row['capped_status']} {row['nationality_group']}): {perf_note}; "
            f"Recent form {bd['recent_performance']}/100, Last-3-seasons {bd['last_3_seasons']}/100 "
            f"({rm['recent_matches']} recent matches)."
        )
        row["ranking_explanation"] = explanation
        results.append(row)

    return results
