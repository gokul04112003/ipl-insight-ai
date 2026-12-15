import hashlib
from pathlib import Path
from typing import Dict, Tuple

import numpy as np
import pandas as pd

from app.core.config import ML_ENGINE_DIR
from app.core.security import make_stable_id
from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES, normalize_team_code

INTERIM_DIR = ML_ENGINE_DIR / "data" / "interim"
PROCESSED_DIR = ML_ENGINE_DIR / "data" / "processed"

VENUE_ALIAS_MAP: Dict[str, str] = {
    "M Chinnaswamy Stadium": "M Chinnaswamy Stadium, Bengaluru",
    "M.Chinnaswamy Stadium": "M Chinnaswamy Stadium, Bengaluru",
    "M Chinnaswamy Stadium, Bangalore": "M Chinnaswamy Stadium, Bengaluru",
    "Wankhede Stadium": "Wankhede Stadium, Mumbai",
    "MA Chidambaram Stadium, Chepauk": "MA Chidambaram Stadium, Chennai",
    "MA Chidambaram Stadium": "MA Chidambaram Stadium, Chennai",
    "MA Chidambaram Stadium, Chepauk, Chennai": "MA Chidambaram Stadium, Chennai",
    "Eden Gardens": "Eden Gardens, Kolkata",
    "Feroz Shah Kotla": "Arun Jaitley Stadium, Delhi",
    "Arun Jaitley Stadium": "Arun Jaitley Stadium, Delhi",
    "Sawai Mansingh Stadium": "Sawai Mansingh Stadium, Jaipur",
    "Rajiv Gandhi International Stadium, Uppal": "Rajiv Gandhi Intl Stadium, Hyderabad",
    "Rajiv Gandhi International Stadium": "Rajiv Gandhi Intl Stadium, Hyderabad",
    "Rajiv Gandhi International Stadium, Uppal, Hyderabad": "Rajiv Gandhi Intl Stadium, Hyderabad",
    "Punjab Cricket Association IS Bindra Stadium, Mohali": "PCA Stadium, Mohali",
    "Punjab Cricket Association Stadium, Mohali": "PCA Stadium, Mohali",
    "Narendra Modi Stadium, Ahmedabad": "Narendra Modi Stadium, Ahmedabad",
    "Sardar Patel Stadium, Motera": "Narendra Modi Stadium, Ahmedabad",
    "Bharat Ratna Shri Atal Bihari Vajpayee Ekana Cricket Stadium, Lucknow": "BRSABV Ekana Cricket Stadium, Lucknow",
}


def normalize_venue(venue: str) -> str:
    if not isinstance(venue, str) or not venue.strip():
        return "Unknown Venue"
    v = " ".join(venue.strip().split())
    return VENUE_ALIAS_MAP.get(v, v)


def _safe_div(num: pd.Series | float, den: pd.Series | float, mult: float = 1.0) -> pd.Series | float:
    return np.where(den > 0, (num / den) * mult, 0.0)


def _compute_impact_score(
    runs: float,
    balls_faced: float,
    strike_rate: float,
    batting_avg: float,
    wickets: float,
    balls_bowled: float,
    economy: float,
    matches: float,
) -> float:
    """
    Composite T20 impact index (0-100 scale) grounded in real batting & bowling production,
    efficiency (SR / Economy), and sample-size reliability.
    """
    if matches <= 0:
        return 0.0
    runs_pm = runs / matches
    wkts_pm = wickets / matches

    bat_component = 0.0
    if balls_faced >= 12:
        sr_bonus = np.clip((strike_rate - 105.0) / 70.0, 0.0, 1.3) * 28.0
        vol_bonus = np.clip(runs_pm / 38.0, 0.0, 1.3) * 28.0
        avg_bonus = np.clip(batting_avg / 42.0, 0.0, 1.2) * 18.0
        bat_component = sr_bonus + vol_bonus + avg_bonus

    bowl_component = 0.0
    if balls_bowled >= 18:
        wkt_bonus = np.clip(wkts_pm / 1.5, 0.0, 1.35) * 34.0
        econ_bonus = np.clip((9.6 - economy) / 3.2, 0.0, 1.3) * 34.0
        bowl_component = wkt_bonus + econ_bonus

    if bat_component > 0 and bowl_component > 0:
        raw = 0.58 * max(bat_component, bowl_component) + 0.52 * min(bat_component, bowl_component)
    else:
        raw = max(bat_component, bowl_component)

    reliability = min(1.0, (matches / 20.0) ** 0.55)
    return float(np.clip(raw * (0.45 + 0.55 * reliability), 5.0, 99.0))


def classify_player_role(
    innings_batted: int,
    balls_faced: int,
    innings_bowled: int,
    balls_bowled: int,
    runs: int,
    wickets: int,
) -> str:
    bat_active = balls_faced >= 120 or runs >= 150
    bowl_active = balls_bowled >= 120 or wickets >= 8
    if bat_active and bowl_active:
        return "All-Rounder"
    if bowl_active and balls_bowled >= balls_faced * 0.85:
        return "Bowler"
    if balls_bowled > balls_faced * 1.4 and wickets > 0:
        return "Bowler"
    if innings_batted == 0 and innings_bowled > 0:
        return "Bowler"
    return "Batter"


def clean_and_aggregate_ipl_data(
    raw_df: pd.DataFrame,
    roster_df: pd.DataFrame | None = None,
    save_outputs: bool = True,
) -> Dict[str, pd.DataFrame]:
    """
    Cleans ball-by-ball IPL deliveries and generates processed analytical datasets:
    - player_career_stats
    - player_season_stats
    - player_phase_stats
    - season_trends
    - venue_stats
    """
    INTERIM_DIR.mkdir(parents=True, exist_ok=True)
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    df = raw_df.copy()
    for col in ["runs_off_bat", "extras", "wides", "noballs", "byes", "legbyes", "penalty"]:
        if col in df.columns:
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(0.0)
        else:
            df[col] = 0.0

    df["ball"] = pd.to_numeric(df["ball"], errors="coerce").fillna(0.0)
    df["over_num"] = np.floor(df["ball"]).astype(int) + 1
    df["phase"] = np.where(
        df["over_num"] <= 6,
        "Powerplay (1-6)",
        np.where(df["over_num"] <= 15, "Middle (7-15)", "Death (16-20)"),
    )
    df["venue_clean"] = df["venue"].apply(normalize_venue)
    df["is_legal_bat_ball"] = (df["wides"] == 0).astype(int)
    df["is_legal_bowl_ball"] = ((df["wides"] == 0) & (df["noballs"] == 0)).astype(int)
    df["is_four"] = (df["runs_off_bat"] == 4).astype(int)
    df["is_six"] = (df["runs_off_bat"] == 6).astype(int)
    df["is_boundary"] = ((df["runs_off_bat"] == 4) | (df["runs_off_bat"] == 6)).astype(int)
    df["bowler_runs"] = df["runs_off_bat"] + df["wides"] + df["noballs"]
    df["is_dot"] = ((df["bowler_runs"] == 0) & (df["is_legal_bowl_ball"] == 1)).astype(int)

    # Bowler credited wickets exclude run outs / retired hurt / obstructing field
    non_bowler_wickets = {"run out", "retired hurt", "retired out", "obstructing the field", ""}
    df["wicket_type_clean"] = df["wicket_type"].fillna("").astype(str).str.lower().str.strip()
    df["is_bowler_wicket"] = (~df["wicket_type_clean"].isin(non_bowler_wickets)).astype(int)
    df["is_batting_out"] = (df["player_dismissed"].fillna("").astype(str).str.strip() != "").astype(int)

    # Filter out super-over innings (>2) for standard season/career aggregates
    std = df[pd.to_numeric(df["innings"], errors="coerce").fillna(1) <= 2].copy()
    if save_outputs:
        std.to_csv(INTERIM_DIR / "deliveries_clean.csv", index=False)

    # 1. Batting per (player, season)
    bat_season = (
        std.groupby(["striker", "season"], as_index=False)
        .agg(
            bat_team=("batting_team_code", lambda s: s.mode().iloc[0] if not s.empty else "IPL"),
            bat_matches=("match_id", "nunique"),
            runs=("runs_off_bat", "sum"),
            balls_faced=("is_legal_bat_ball", "sum"),
            fours=("is_four", "sum"),
            sixes=("is_six", "sum"),
        )
    )
    dismissals_season = (
        std[std["is_batting_out"] == 1]
        .groupby(["player_dismissed", "season"], as_index=False)
        .agg(dismissals=("match_id", "count"))
        .rename(columns={"player_dismissed": "striker"})
    )
    bat_season = bat_season.merge(dismissals_season, on=["striker", "season"], how="left")
    bat_season["dismissals"] = bat_season["dismissals"].fillna(0)
    bat_season = bat_season.rename(columns={"striker": "name"})

    # 2. Bowling per (player, season)
    bowl_season = (
        std.groupby(["bowler", "season"], as_index=False)
        .agg(
            bowl_team=("bowling_team_code", lambda s: s.mode().iloc[0] if not s.empty else "IPL"),
            bowl_matches=("match_id", "nunique"),
            balls_bowled=("is_legal_bowl_ball", "sum"),
            runs_conceded=("bowler_runs", "sum"),
            wickets=("is_bowler_wicket", "sum"),
            dots_bowled=("is_dot", "sum"),
        )
        .rename(columns={"bowler": "name"})
    )

    # Combine batting + bowling per (player, season)
    ps = pd.merge(bat_season, bowl_season, on=["name", "season"], how="outer")
    for col in ["bat_matches", "runs", "balls_faced", "fours", "sixes", "dismissals",
                "bowl_matches", "balls_bowled", "runs_conceded", "wickets", "dots_bowled"]:
        ps[col] = ps[col].fillna(0).astype(int)

    ps["team"] = ps["bat_team"].fillna(ps["bowl_team"]).fillna("IPL")
    ps["matches"] = np.maximum(ps["bat_matches"], ps["bowl_matches"])
    ps["player_id"] = ps["name"].apply(make_stable_id)
    ps["strike_rate"] = np.where(ps["balls_faced"] > 0, (ps["runs"] / ps["balls_faced"]) * 100.0, 0.0)
    ps["batting_average"] = np.where(
        ps["dismissals"] > 0, ps["runs"] / ps["dismissals"], ps["runs"].astype(float)
    )
    ps["economy"] = np.where(ps["balls_bowled"] > 0, (ps["runs_conceded"] / ps["balls_bowled"]) * 6.0, 0.0)
    ps["dot_ball_pct"] = np.where(ps["balls_bowled"] > 0, (ps["dots_bowled"] / ps["balls_bowled"]) * 100.0, 0.0)
    ps["boundary_pct"] = np.where(
        ps["balls_faced"] > 0, ((ps["fours"] + ps["sixes"]) / ps["balls_faced"]) * 100.0, 0.0
    )

    ps["impact_score"] = ps.apply(
        lambda r: _compute_impact_score(
            r["runs"], r["balls_faced"], r["strike_rate"], r["batting_average"],
            r["wickets"], r["balls_bowled"], r["economy"], r["matches"],
        ),
        axis=1,
    )

    # Phase splits (career)
    bat_phase = (
        std.groupby(["striker", "phase"], as_index=False)
        .agg(
            runs=("runs_off_bat", "sum"),
            balls_faced=("is_legal_bat_ball", "sum"),
            boundaries=("is_boundary", "sum"),
        )
        .rename(columns={"striker": "name"})
    )
    bowl_phase = (
        std.groupby(["bowler", "phase"], as_index=False)
        .agg(
            wickets=("is_bowler_wicket", "sum"),
            balls_bowled=("is_legal_bowl_ball", "sum"),
            runs_conceded=("bowler_runs", "sum"),
        )
        .rename(columns={"bowler": "name"})
    )
    phase_df = pd.merge(bat_phase, bowl_phase, on=["name", "phase"], how="outer").fillna(0)
    phase_df["player_id"] = phase_df["name"].apply(make_stable_id)
    phase_df["strike_rate"] = np.where(
        phase_df["balls_faced"] > 0, (phase_df["runs"] / phase_df["balls_faced"]) * 100.0, 0.0
    )
    phase_df["boundary_pct"] = np.where(
        phase_df["balls_faced"] > 0, (phase_df["boundaries"] / phase_df["balls_faced"]) * 100.0, 0.0
    )
    phase_df["economy"] = np.where(
        phase_df["balls_bowled"] > 0, (phase_df["runs_conceded"] / phase_df["balls_bowled"]) * 6.0, 0.0
    )

    # Death-over features per (player, season) for ML feature engineering
    death_bat = (
        std[std["phase"] == "Death (16-20)"]
        .groupby(["striker", "season"], as_index=False)
        .agg(death_runs=("runs_off_bat", "sum"), death_bat_balls=("is_legal_bat_ball", "sum"))
        .rename(columns={"striker": "name"})
    )
    death_bowl = (
        std[std["phase"] == "Death (16-20)"]
        .groupby(["bowler", "season"], as_index=False)
        .agg(death_runs_conc=("bowler_runs", "sum"), death_bowl_balls=("is_legal_bowl_ball", "sum"))
        .rename(columns={"bowler": "name"})
    )
    ps = ps.merge(death_bat, on=["name", "season"], how="left").merge(death_bowl, on=["name", "season"], how="left")
    for c in ["death_runs", "death_bat_balls", "death_runs_conc", "death_bowl_balls"]:
        ps[c] = ps[c].fillna(0)
    ps["death_sr"] = np.where(ps["death_bat_balls"] > 0, (ps["death_runs"] / ps["death_bat_balls"]) * 100.0, ps["strike_rate"])
    ps["death_economy"] = np.where(ps["death_bowl_balls"] > 0, (ps["death_runs_conc"] / ps["death_bowl_balls"]) * 6.0, ps["economy"])

    # 3. Career aggregates
    ps_sorted = ps.sort_values(["player_id", "season"])
    career_rows = []
    for pid, grp in ps_sorted.groupby("player_id"):
        name = grp["name"].iloc[0]
        seasons_list = sorted(grp["season"].astype(str).unique())
        teams_list = [t for t in grp["team"].astype(str).unique() if t]
        # Prefer latest active IPL franchise if played for one recently
        latest_team = grp.sort_values("season")["team"].iloc[-1]
        if latest_team not in ACTIVE_FRANCHISES:
            active_played = [t for t in teams_list if t in ACTIVE_FRANCHISES]
            if active_played:
                latest_team = active_played[-1]

        matches = int(grp["matches"].sum())
        runs = int(grp["runs"].sum())
        balls_faced = int(grp["balls_faced"].sum())
        fours = int(grp["fours"].sum())
        sixes = int(grp["sixes"].sum())
        dismissals = int(grp["dismissals"].sum())
        balls_bowled = int(grp["balls_bowled"].sum())
        runs_conceded = int(grp["runs_conceded"].sum())
        wickets = int(grp["wickets"].sum())
        dots_bowled = int(grp["dots_bowled"].sum())
        innings_batted = int((grp["balls_faced"] > 0).sum())
        innings_bowled = int((grp["balls_bowled"] > 0).sum())

        sr = (runs / balls_faced * 100.0) if balls_faced > 0 else 0.0
        bat_avg = (runs / dismissals) if dismissals > 0 else float(runs)
        econ = (runs_conceded / balls_bowled * 6.0) if balls_bowled > 0 else 0.0
        bowl_avg = (runs_conceded / wickets) if wickets > 0 else 0.0
        dot_pct = (dots_bowled / balls_bowled * 100.0) if balls_bowled > 0 else 0.0
        boundary_pct = ((fours + sixes) / balls_faced * 100.0) if balls_faced > 0 else 0.0

        recent_grp = grp.tail(3)
        weights = np.arange(1, len(recent_grp) + 1, dtype=float)
        recent_form = float(np.average(recent_grp["impact_score"].values, weights=weights))
        impact_std = float(grp["impact_score"].std(ddof=0)) if len(grp) > 1 else 8.0
        consistency = float(np.clip(100.0 - impact_std * 1.8, 25.0, 96.0))
        career_impact = _compute_impact_score(runs, balls_faced, sr, bat_avg, wickets, balls_bowled, econ, matches)
        # Blend career baseline and recent trajectory
        blended_impact = round(0.62 * career_impact + 0.38 * recent_form, 2)

        role = classify_player_role(innings_batted, balls_faced, innings_bowled, balls_bowled, runs, wickets)

        career_rows.append(
            {
                "player_id": pid,
                "name": name,
                "normalized_name": name.lower(),
                "role": role,
                "current_team": latest_team,
                "teams_played": ", ".join(teams_list),
                "seasons_active": f"{seasons_list[0]}–{seasons_list[-1]}" if len(seasons_list) > 1 else seasons_list[0],
                "latest_season": seasons_list[-1],
                "matches": matches,
                "innings_batted": innings_batted,
                "runs": runs,
                "balls_faced": balls_faced,
                "fours": fours,
                "sixes": sixes,
                "batting_average": round(bat_avg, 2),
                "strike_rate": round(sr, 2),
                "boundary_pct": round(boundary_pct, 2),
                "innings_bowled": innings_bowled,
                "balls_bowled": balls_bowled,
                "runs_conceded": runs_conceded,
                "wickets": wickets,
                "economy": round(econ, 2),
                "bowling_average": round(bowl_avg, 2),
                "dot_ball_pct": round(dot_pct, 2),
                "recent_form_score": round(recent_form, 2),
                "consistency_score": round(consistency, 2),
                "impact_score": blended_impact,
            }
        )

    career_df = pd.DataFrame(career_rows)

    # 4. Season Trends
    season_trends = (
        std.groupby("season", as_index=False)
        .agg(
            matches=("match_id", "nunique"),
            total_runs=("runs_off_bat", "sum"),
            total_extras=("extras", "sum"),
            legal_balls=("is_legal_bowl_ball", "sum"),
            sixes=("is_six", "sum"),
            boundaries=("is_boundary", "sum"),
            total_wickets=("is_bowler_wicket", "sum"),
        )
        .sort_values("season")
    )
    season_trends["avg_run_rate"] = np.where(
        season_trends["legal_balls"] > 0,
        ((season_trends["total_runs"] + season_trends["total_extras"]) / season_trends["legal_balls"]) * 6.0,
        0.0,
    ).round(2)
    season_trends["sixes_per_match"] = np.where(
        season_trends["matches"] > 0,
        season_trends["sixes"] / season_trends["matches"],
        0.0,
    ).round(1)
    season_trends["boundary_pct"] = np.where(
        season_trends["legal_balls"] > 0,
        (season_trends["boundaries"] / season_trends["legal_balls"]) * 100.0,
        0.0,
    ).round(2)

    # 5. Venue Stats
    venue_stats = (
        std.groupby("venue_clean", as_index=False)
        .agg(
            matches=("match_id", "nunique"),
            total_runs=("runs_off_bat", "sum"),
            total_extras=("extras", "sum"),
            legal_balls=("is_legal_bowl_ball", "sum"),
            boundaries=("is_boundary", "sum"),
            dots=("is_dot", "sum"),
            wickets=("is_bowler_wicket", "sum"),
        )
        .rename(columns={"venue_clean": "venue"})
    )
    venue_stats = venue_stats[venue_stats["matches"] >= 5].copy()
    venue_stats["avg_run_rate"] = (
        (venue_stats["total_runs"] + venue_stats["total_extras"]) / venue_stats["legal_balls"] * 6.0
    ).round(2)
    venue_stats["boundary_pct"] = (venue_stats["boundaries"] / venue_stats["legal_balls"] * 100.0).round(1)
    venue_stats["dot_ball_pct"] = (venue_stats["dots"] / venue_stats["legal_balls"] * 100.0).round(1)
    venue_stats["wickets_per_match"] = (venue_stats["wickets"] / venue_stats["matches"]).round(1)
    venue_stats["surface_profile"] = np.where(
        venue_stats["avg_run_rate"] >= 8.45,
        "High-Scoring Batting",
        np.where(venue_stats["avg_run_rate"] <= 7.75, "Bowling Assist", "Balanced Surface"),
    )
    venue_stats["short_name"] = venue_stats["venue"].apply(lambda x: x.split(",")[0][:24])
    venue_stats = venue_stats.sort_values("matches", ascending=False)

    # Save processed datasets
    if save_outputs:
        ps.to_csv(PROCESSED_DIR / "player_season_stats.csv", index=False)
        career_df.to_csv(PROCESSED_DIR / "player_career_stats.csv", index=False)
        phase_df.to_csv(PROCESSED_DIR / "player_phase_stats.csv", index=False)
        season_trends.to_csv(PROCESSED_DIR / "season_trends.csv", index=False)
        venue_stats.to_csv(PROCESSED_DIR / "venue_stats.csv", index=False)

    return {
        "player_season_stats": ps,
        "player_career_stats": career_df,
        "player_phase_stats": phase_df,
        "season_trends": season_trends,
        "venue_stats": venue_stats,
    }
