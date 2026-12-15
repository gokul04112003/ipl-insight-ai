from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from ml_engine.explainability.shap_explainer import compute_shap_contributions
from ml_engine.models.model_evaluation import load_model_metrics
from ml_engine.models.performance_model import load_performance_models, predict_player_performance
from ml_engine.models.suitability_model import SUITABILITY_FEATURES, load_suitability_model
from ml_engine.preprocessing.feature_engineering import extract_player_inference_features
from ml_engine.recommendation.team_matcher import (
    compute_franchise_squad_metrics,
    compute_venue_compatibility,
    find_similar_players,
)


def _derive_strengths_and_weaknesses(player_row: pd.Series, effective_role: str) -> tuple[List[str], List[str]]:
    strengths: List[str] = []
    weaknesses: List[str] = []

    sr = float(player_row.get("strike_rate", 0))
    bat_avg = float(player_row.get("batting_average", 0))
    b_pct = float(player_row.get("boundary_pct", 0))
    econ = float(player_row.get("economy", 0))
    dot_pct = float(player_row.get("dot_ball_pct", 0))
    form = float(player_row.get("recent_form_score", 0))
    consistency = float(player_row.get("consistency_score", 0))
    matches = int(player_row.get("matches", 0))

    if effective_role in {"Batter", "Wicketkeeper", "All-Rounder"}:
        if sr >= 138:
            strengths.append(f"High-tempo scoring rate ({sr:.1f} SR)")
        elif sr > 0 and sr < 118:
            weaknesses.append(f"Moderate scoring tempo ({sr:.1f} SR)")
        if b_pct >= 16.5:
            strengths.append(f"Strong boundary conversion ({b_pct:.1f}% balls hit for 4/6)")
        if bat_avg >= 30:
            strengths.append(f"Reliable batting average ({bat_avg:.1f})")
        elif 0 < bat_avg < 19:
            weaknesses.append(f"Dismissal risk / low batting average ({bat_avg:.1f})")

    if effective_role in {"Bowler", "All-Rounder"} and float(player_row.get("balls_bowled", 0)) >= 24:
        if econ <= 7.6:
            strengths.append(f"Restrictive bowling economy ({econ:.2f} RPO)")
        elif econ >= 9.0:
            weaknesses.append(f"Expensive economy profile ({econ:.2f} RPO)")
        if dot_pct >= 36:
            strengths.append(f"High dot-ball pressure ({dot_pct:.1f}%)")

    if form >= 65:
        strengths.append(f"Upward recent form trajectory ({form:.1f} index)")
    elif form < 45:
        weaknesses.append(f"Sub-par recent seasonal form ({form:.1f} index)")

    if consistency >= 75:
        strengths.append("Low season-to-season variance")
    elif consistency < 52:
        weaknesses.append("High year-over-year performance volatility")

    if matches < 12:
        weaknesses.append(f"Limited IPL sample size ({matches} matches)")

    if not strengths:
        strengths.append("Balanced multi-phase T20 utility")
    if not weaknesses:
        weaknesses.append("No major statistical red flags in verified IPL history")

    return strengths[:4], weaknesses[:3]


def generate_player_recommendation(
    player_career_row: pd.Series,
    player_seasons_df: pd.DataFrame,
    career_df: pd.DataFrame,
    squad_df: pd.DataFrame,
    venue_profile: str = "balanced",
    target_role: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Runs end-to-end ML inference + SHAP attribution + 10-franchise suitability ranking.
    """
    rf_model, xgb_model = load_performance_models()
    suitability_model = load_suitability_model()
    metrics = load_model_metrics()
    residual_std = float(metrics.get("residual_std", 8.5))

    features_df = extract_player_inference_features(player_career_row, player_seasons_df)
    perf = predict_player_performance(features_df, rf_model, xgb_model, residual_std=residual_std)
    shap_contributions = compute_shap_contributions(xgb_model, features_df, top_k=8)

    natural_role = str(player_career_row["role"])
    effective_role = target_role if target_role else natural_role
    # Map Wicketkeeper slot into Batter squad share when checking role needs
    need_lookup_role = "Batter" if effective_role == "Wicketkeeper" else effective_role

    squad_metrics = compute_franchise_squad_metrics(squad_df)
    recent_form = float(player_career_row["recent_form_score"])
    predicted_perf = float(perf["predicted_performance_score"])

    rankings: List[Dict[str, Any]] = []
    for code, tmeta in squad_metrics.items():
        deficit = float(tmeta["role_deficits"].get(need_lookup_role, 0.0))
        role_need_score = float(np.clip(72.0 + deficit * 145.0, 38.0, 98.0))

        # Check how squad balance improves if player joins
        total = max(1, tmeta["squad_size"])
        new_counts = dict(tmeta["role_counts"])
        new_counts[need_lookup_role] = new_counts.get(need_lookup_role, 0) + 1
        new_total = total + 1
        new_dev = sum(
            abs((new_counts.get(k, 0) / new_total) - s)
            for k, s in {"Batter": 0.36, "Bowler": 0.36, "All-Rounder": 0.28}.items()
        )
        squad_balance_score = float(np.clip(95.0 - new_dev * 110.0, 42.0, 97.0))

        venue_fit = compute_venue_compatibility(
            player_career_row,
            effective_role=effective_role,
            franchise_bias=tmeta["venue_bias"],
            selected_venue_profile=venue_profile,
        )

        # Blend ML Suitability Regressor with deterministic squad/venue alignment
        suit_input = pd.DataFrame(
            [
                {
                    "player_impact": predicted_perf,
                    "role_need_score": role_need_score,
                    "squad_balance_score": squad_balance_score,
                    "recent_form_score": recent_form,
                    "venue_compatibility_score": venue_fit,
                }
            ],
            columns=SUITABILITY_FEATURES,
        )
        ml_suit = float(suitability_model.predict(suit_input)[0])
        composite_suit = (
            0.35 * ml_suit
            + 0.25 * role_need_score
            + 0.16 * squad_balance_score
            + 0.14 * venue_fit
            + 0.10 * recent_form
        )
        # Small continuity bonus if player already fits the franchise's core system
        if str(player_career_row.get("current_team", "")) == code:
            composite_suit += 1.5

        suitability_score = round(float(np.clip(composite_suit, 25.0, 98.5)), 2)

        rationale = (
            f"{tmeta['name']} needs {tmeta['top_need_role']} depth; "
            f"{effective_role} slot yields {role_need_score:.0f}% role fit & {venue_fit:.0f}% venue match at {tmeta['home_venue'].split(',')[0]}."
        )

        rankings.append(
            {
                "team_code": code,
                "team_name": tmeta["name"],
                "suitability_score": suitability_score,
                "performance_component": round(predicted_perf, 1),
                "role_fit": round(role_need_score, 1),
                "squad_balance": round(squad_balance_score, 1),
                "recent_form": round(recent_form, 1),
                "venue_fit": round(venue_fit, 1),
                "top_need_role": tmeta["top_need_role"],
                "snapshot_season": tmeta["snapshot_season"],
                "rationale": rationale,
            }
        )

    rankings.sort(key=lambda r: r["suitability_score"], reverse=True)
    best = rankings[0]

    role_compat = (
        f"Optimal {effective_role} Fit"
        if effective_role == natural_role
        else f"Adapted {effective_role} (Primary: {natural_role})"
    )

    strengths, weaknesses = _derive_strengths_and_weaknesses(player_career_row, effective_role)
    similar_players = find_similar_players(str(player_career_row["player_id"]), career_df, top_k=4)

    squad_analysis = (
        f"{best['team_name']} (IPL {best['snapshot_season']} verified squad) exhibits a "
        f"{best['role_fit']:.0f}% positional demand score for a {effective_role}, raising post-addition squad balance to {best['squad_balance']:.0f}/100."
    )
    form_analysis = (
        f"Weighted 3-season form index stands at {recent_form:.1f}/100 with "
        f"{float(player_career_row['consistency_score']):.1f}/100 consistency across {int(player_career_row['matches'])} IPL matches."
    )
    rec_summary = (
        f"Primary recommendation: {best['team_name']} ({best['suitability_score']:.1f}% suitability). "
        f"Projected impact range is {perf['expected_low']:.0f}–{perf['expected_high']:.0f} "
        f"(confidence {round(perf['confidence'] * 100)}%), anchored by {shap_contributions[0]['label'].lower()}."
    )

    return {
        "player_id": str(player_career_row["player_id"]),
        "player_name": str(player_career_row["name"]),
        "natural_role": natural_role,
        "evaluated_role": effective_role,
        "role_compatibility": role_compat,
        "best_team": best["team_code"],
        "best_team_name": best["team_name"],
        "best_suitability_score": best["suitability_score"],
        "predicted_performance_score": perf["predicted_performance_score"],
        "expected_range": {"low": perf["expected_low"], "high": perf["expected_high"]},
        "confidence": perf["confidence"],
        "model_breakdown": {
            "xgb_prediction": perf["xgb_prediction"],
            "rf_prediction": perf["rf_prediction"],
        },
        "team_rankings": rankings,
        "shap_contributions": shap_contributions,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "squad_requirement_analysis": squad_analysis,
        "recent_form_analysis": form_analysis,
        "recommendation_summary": rec_summary,
        "similar_players": similar_players,
    }
