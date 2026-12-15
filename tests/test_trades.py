import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient
from app.main import app


def test_khaleel_ahmed_lookup_and_atomic_trade_lifecycle():
    with TestClient(app) as client:
        # 1. Verify full-name search resolves Cricsheet scorecard identity KK Ahmed
        search_resp = client.get("/api/v1/players?search=Khaleel%20Ahmed")
        assert search_resp.status_code == 200
        players = search_resp.json()["players"]
        assert any(p["player_id"] == "kk-ahmed" for p in players)

        before_profile = client.get("/api/v1/players/kk-ahmed").json()
        orig_team = before_profile["current_team"]
        orig_runs = before_profile["runs"]
        orig_wickets = before_profile["wickets"]
        orig_seasons = len(before_profile["season_history"])

        dest_team = "MI" if orig_team != "MI" else "RCB"

        # 2. Record & confirm atomic trade
        tx_resp = client.post(
            "/api/v1/trades",
            json={
                "player_id": "kk-ahmed",
                "new_team": dest_team,
                "transaction_type": "Trade",
                "transaction_status": "confirmed",
                "source": "Automated Integration Verification",
                "notes": "Test trade lifecycle",
            },
        )
        assert tx_resp.status_code == 200
        tx = tx_resp.json()
        assert tx["previous_team"] == orig_team
        assert tx["new_team"] == dest_team
        assert tx["transaction_status"] == "confirmed"

        # 3. Verify player profile updated WITHOUT altering historical stats
        after_profile = client.get("/api/v1/players/kk-ahmed").json()
        assert after_profile["current_team"] == dest_team
        assert after_profile["runs"] == orig_runs
        assert after_profile["wickets"] == orig_wickets
        assert len(after_profile["season_history"]) == orig_seasons
        assert after_profile["auction_available"] is False

        # 4. Verify removed from old squad and present in new squad (no duplication)
        dest_detail = client.get(f"/api/v1/teams/{dest_team}").json()
        assert any(p["player_id"] == "kk-ahmed" for p in dest_detail["roster"])
        if orig_team in {"CSK", "MI", "RCB", "KKR", "SRH", "RR", "DC", "PBKS", "GT", "LSG"}:
            old_detail = client.get(f"/api/v1/teams/{orig_team}").json()
            assert not any(p["player_id"] == "kk-ahmed" for p in old_detail["roster"])

        # 5. Revert test transaction cleanly so local database stays untouched
        revert_resp = client.patch(
            f"/api/v1/trades/{tx['id']}/correct",
            json={
                "transaction_status": "reverted",
                "source": "Automated Test Cleanup",
            },
        )
        assert revert_resp.status_code == 200
        restored = client.get("/api/v1/players/kk-ahmed").json()
        assert restored["current_team"] == orig_team
