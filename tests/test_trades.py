import secrets
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi.testclient import TestClient
from app.core.config import settings
from app.main import app


def _admin_headers(client: TestClient, monkeypatch) -> dict:
    monkeypatch.setattr(settings, "ADMIN_USERNAME", "test_admin_operator")
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "AdminTestPass!99")
    resp = client.post(
        "/api/v1/auth/login",
        json={"username": "test_admin_operator", "password": "AdminTestPass!99"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["user"]["role"] == "admin"
    return {"Authorization": f"Bearer {data['access_token']}"}


def test_khaleel_ahmed_lookup_and_atomic_trade_lifecycle(monkeypatch):
    with TestClient(app) as client:
        admin_hdrs = _admin_headers(client, monkeypatch)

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

        # 2. Record & confirm atomic trade as admin
        tx_resp = client.post(
            "/api/v1/trades",
            headers=admin_hdrs,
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
            headers=admin_hdrs,
            json={
                "transaction_status": "reverted",
                "source": "Automated Test Cleanup",
            },
        )
        assert revert_resp.status_code == 200
        restored = client.get("/api/v1/players/kk-ahmed").json()
        assert restored["current_team"] == orig_team


def test_register_missing_player_and_team_intelligence_summary(monkeypatch):
    with TestClient(app) as client:
        admin_hdrs = _admin_headers(client, monkeypatch)

        # Register a brand-new player directly into Team Intelligence as a Trade into CSK
        reg_resp = client.post(
            "/api/v1/trades/players",
            headers=admin_hdrs,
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

        # Admin DELETE endpoint cleans up player & dependent rows cleanly
        del_resp = client.delete(f"/api/v1/players/{pid}", headers=admin_hdrs)
        assert del_resp.status_code == 200
        assert client.get(f"/api/v1/players/{pid}").status_code == 404


def test_only_admin_can_add_edit_and_delete_players(monkeypatch):
    with TestClient(app) as client:
        # 1. Anonymous user blocked (401)
        assert client.post("/api/v1/players", json={"name": "Anon Recruit"}).status_code == 401
        assert client.patch("/api/v1/players/v-kohli", json={"base_price_cr": 2.0}).status_code == 401
        assert client.delete("/api/v1/players/v-kohli").status_code == 401
        assert client.post("/api/v1/trades/players", json={"name": "Anon Recruit"}).status_code == 401
        assert (
            client.post("/api/v1/trades", json={"player_id": "kk-ahmed", "new_team": "MI"}).status_code
            == 401
        )

        # 2. Regular signed-in user blocked (403)
        reg_user = f"scout_{secrets.token_hex(4)}"
        u_resp = client.post("/api/v1/auth/register", json={"username": reg_user, "password": "UserPass!123"})
        assert u_resp.status_code == 200
        user_hdrs = {"Authorization": f"Bearer {u_resp.json()['access_token']}"}
        assert client.post("/api/v1/players", headers=user_hdrs, json={"name": "User Recruit"}).status_code == 403
        assert (
            client.patch("/api/v1/players/v-kohli", headers=user_hdrs, json={"base_price_cr": 2.0}).status_code
            == 403
        )
        assert client.delete("/api/v1/players/v-kohli", headers=user_hdrs).status_code == 403
        assert (
            client.post("/api/v1/trades/players", headers=user_hdrs, json={"name": "User Recruit"}).status_code
            == 403
        )
        assert (
            client.post(
                "/api/v1/trades", headers=user_hdrs, json={"player_id": "kk-ahmed", "new_team": "MI"}
            ).status_code
            == 403
        )

        # 3. Admin succeeds on Add -> Edit -> Delete player
        admin_hdrs = _admin_headers(client, monkeypatch)
        pname = f"Admin Managed {secrets.token_hex(3)}"
        add_resp = client.post(
            "/api/v1/players",
            headers=admin_hdrs,
            json={
                "name": pname,
                "role": "Batter",
                "nationality": "India",
                "current_team": "RCB",
                "base_price_cr": 1.0,
            },
        )
        assert add_resp.status_code == 200
        pid = add_resp.json()["player"]["player_id"]

        edit_resp = client.patch(
            f"/api/v1/players/{pid}",
            headers=admin_hdrs,
            json={
                "role": "All-Rounder",
                "nationality": "England",
                "current_team": "CSK",
                "base_price_cr": 2.5,
            },
        )
        assert edit_resp.status_code == 200
        updated = edit_resp.json()
        assert updated["role"] == "All-Rounder"
        assert updated["nationality"] == "England"
        assert updated["is_overseas"] is True
        assert updated["current_team"] == "CSK"
        assert updated["base_price_cr"] == 2.5

        del_resp = client.delete(f"/api/v1/players/{pid}", headers=admin_hdrs)
        assert del_resp.status_code == 200
        assert client.get(f"/api/v1/players/{pid}").status_code == 404
