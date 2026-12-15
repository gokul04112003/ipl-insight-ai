import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient
from app.main import app


def test_api_endpoints_end_to_end():
    with TestClient(app) as client:
        health = client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        players_resp = client.get("/api/v1/players?limit=10")
        assert players_resp.status_code == 200
        players_data = players_resp.json()
        assert players_data["total"] > 0
        assert len(players_data["players"]) > 0

        first_id = players_data["players"][0]["player_id"]
        profile_resp = client.get(f"/api/v1/players/{first_id}")
        assert profile_resp.status_code == 200
        assert profile_resp.json()["player_id"] == first_id

        teams_resp = client.get("/api/v1/teams")
        assert teams_resp.status_code == 200
        assert len(teams_resp.json()["teams"]) == 10

        overview_resp = client.get("/api/v1/analytics/overview")
        assert overview_resp.status_code == 200
        assert overview_resp.json()["summary"]["total_players"] > 0

        status_resp = client.get("/api/v1/data/status")
        assert status_resp.status_code == 200
        assert status_resp.json()["total_players"] > 0
