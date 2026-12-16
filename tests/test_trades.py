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


def test_register_missing_player_and_team_intelligence_summary():
    with TestClient(app) as client:
        # Register a brand-new player directly into Team Intelligence as a Trade into CSK
        reg_resp = client.post(
            "/api/v1/trades/players",
            json={
                "name": "Test Overseas Recruit",
                "role": "All-Rounder",
                "nationality": "Australia",
                "team_code": "CSK",
                "previous_team": "SRH",
                "transaction_type": "Trade",
                "base_price_cr": 1.5,
                "source": "Automated Test Registry",
            },
        )
        assert reg_resp.status_code == 200
        reg_data = reg_resp.json()
        assert reg_data["created"] is True
        pid = reg_data["player"]["player_id"]
        tx_id = reg_data["transaction"]["id"]

        # Verify player is searchable, in CSK roster, and appears in trades_summary
        search_resp = client.get("/api/v1/players?search=Test%20Overseas%20Recruit")
        assert search_resp.status_code == 200
        assert any(p["player_id"] == pid for p in search_resp.json()["players"])

        csk_detail = client.get("/api/v1/teams/CSK").json()
        assert any(p["player_id"] == pid for p in csk_detail["roster"])
        assert any(tx["player_id"] == pid for tx in csk_detail["trades_summary"]["traded_in"])

        # Filter trades by tx_type=Trade cleanly
        trade_list = client.get("/api/v1/trades?team=CSK&tx_type=Trade").json()
        assert any(tx["player_id"] == pid for tx in trade_list["transactions"])

        # Verify Franchise Fit prediction works even for newly registered 0-season player
        pred_resp = client.post(
            "/api/v1/predictions/predict",
            json={"player_id": pid, "venue_profile": "balanced", "season": "2025"},
        )
        assert pred_resp.status_code == 200
        assert pred_resp.json()["best_team"]

        # Cleanup created test rows from local test DB
        from app.database.connection import session_scope
        from app.models.db_models import (
            AiPlayerRankingModel,
            PlayerModel,
            PlayerRoleModel,
            PlayerStatisticsModel,
            PlayerStatusModel,
            PlayerTransactionModel,
            PredictionHistoryModel,
            SquadSnapshotModel,
        )

        with session_scope() as db:
            db.query(PredictionHistoryModel).filter(PredictionHistoryModel.player_id == pid).delete()
            db.query(AiPlayerRankingModel).filter(AiPlayerRankingModel.player_id == pid).delete()
            db.query(PlayerStatisticsModel).filter(PlayerStatisticsModel.player_id == pid).delete()
            db.query(PlayerStatusModel).filter(PlayerStatusModel.player_id == pid).delete()
            db.query(PlayerRoleModel).filter(PlayerRoleModel.player_id == pid).delete()
            db.query(SquadSnapshotModel).filter(SquadSnapshotModel.player_id == pid).delete()
            db.query(PlayerTransactionModel).filter(PlayerTransactionModel.id == tx_id).delete()
            db.query(PlayerModel).filter(PlayerModel.player_id == pid).delete()
