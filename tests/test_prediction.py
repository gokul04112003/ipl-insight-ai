import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient
from app.main import app


def test_prediction_auction_and_comparison():
    with TestClient(app) as client:
        players_resp = client.get("/api/v1/players?limit=5&sort_by=impact_score")
        assert players_resp.status_code == 200
        players = players_resp.json()["players"]
        assert len(players) >= 2

        p1, p2 = players[0]["player_id"], players[1]["player_id"]

        pred_resp = client.post(
            "/api/v1/predictions/predict",
            json={
                "player_id": p1,
                "venue_profile": "balanced",
                "target_role": None,
                "season": "2025",
            },
        )
        assert pred_resp.status_code == 200
        pred = pred_resp.json()
        assert len(pred["team_rankings"]) == 10
        assert len(pred["shap_contributions"]) > 0
        assert 0.0 < pred["confidence"] <= 1.0
        assert pred["expected_range"]["low"] <= pred["expected_range"]["high"]

        comp_resp = client.get(f"/api/v1/players/compare?player_a={p1}&player_b={p2}")
        assert comp_resp.status_code == 200
        assert "similarity_score" in comp_resp.json()

        auction_resp = client.post(
            "/api/v1/auction/simulate",
            json={
                "team_code": "RCB",
                "remaining_purse_cr": 40.0,
                "target_role": None,
                "limit": 6,
            },
        )
        assert auction_resp.status_code == 200
        auc = auction_resp.json()
        assert auc["projected_spend_cr"] <= 40.0
        assert len(auc["recommendations"]) > 0
