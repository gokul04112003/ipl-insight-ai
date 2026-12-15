import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

import pandas as pd
from app.data_ingestion.fetch_ipl_data import normalize_season, normalize_team_code
from ml_engine.preprocessing.clean_data import clean_and_aggregate_ipl_data, classify_player_role
from ml_engine.preprocessing.feature_engineering import build_temporal_training_dataset


def test_normalize_team_and_season():
    assert normalize_team_code("Delhi Daredevils") == "DC"
    assert normalize_team_code("Royal Challengers Bangalore") == "RCB"
    assert normalize_team_code("Kings XI Punjab") == "PBKS"
    assert normalize_season("2007/08") == "2008"
    assert normalize_season("2020/21") == "2020"


def test_classify_player_role():
    assert classify_player_role(10, 300, 0, 0, 420, 0) == "Batter"
    assert classify_player_role(2, 18, 12, 260, 12, 18) == "Bowler"
    assert classify_player_role(12, 240, 12, 240, 310, 14) == "All-Rounder"


def test_clean_and_temporal_feature_pipeline():
    # Minimal synthetic deliveries strictly for pipeline transformation unit testing
    rows = []
    for season in ["2022", "2023", "2024"]:
        for ball_idx in range(1, 7):
            rows.append(
                {
                    "match_id": f"m_{season}",
                    "season": season,
                    "venue": "Wankhede Stadium",
                    "innings": 1,
                    "ball": float(f"0.{ball_idx}"),
                    "batting_team": "Mumbai Indians",
                    "bowling_team": "Chennai Super Kings",
                    "batting_team_code": "MI",
                    "bowling_team_code": "CSK",
                    "striker": "Test Batter",
                    "non_striker": "Partner Batter",
                    "bowler": "Test Bowler",
                    "runs_off_bat": 4 if ball_idx % 2 == 0 else 1,
                    "extras": 0,
                    "wides": 0,
                    "noballs": 0,
                    "byes": 0,
                    "legbyes": 0,
                    "penalty": 0,
                    "wicket_type": "bowled" if ball_idx == 6 else "",
                    "player_dismissed": "Test Batter" if ball_idx == 6 else "",
                }
            )
    raw_df = pd.DataFrame(rows)
    cleaned = clean_and_aggregate_ipl_data(raw_df, save_outputs=False)
    ps = cleaned["player_season_stats"]
    career = cleaned["player_career_stats"]

    assert not ps.empty
    assert not career.empty

    X, y, seasons = build_temporal_training_dataset(ps, career)
    assert len(X) == len(y)
    # 2022 cannot appear as a target season because it has no prior seasons (< 2022)
    assert 2022 not in set(seasons)
