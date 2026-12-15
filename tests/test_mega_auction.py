import secrets
import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.auction.category_classifier import classify_player_full
from app.data_ingestion.fetch_cricket_data import CricketDataAdapter
from app.database.connection import session_scope
from app.main import app
from app.models.db_models import AuctionQueueModel, UserModel


def test_classification_nationality_capped_and_ai_ranking_endpoints():
    # 1. Verified Capped vs Uncapped + Indian vs Overseas classification
    kohli = classify_player_full({"name": "Virat Kohli", "nationality": "India", "role": "Batter"})
    assert kohli["nationality_group"] == "Indian"
    assert kohli["capped_status"] == "Capped"
    assert kohli["display_role"] == "Batter"

    cummins = classify_player_full({"name": "Pat Cummins", "nationality": "Australia", "role": "Bowler", "wickets": 60, "balls_bowled": 1200, "economy": 8.4})
    assert cummins["nationality_group"] == "Overseas"
    assert cummins["capped_status"] == "Capped"
    assert cummins["primary_category"] == "Fast Bowler"

    arya = classify_player_full({"name": "Priyansh Arya", "nationality": "India", "role": "Batter"})
    assert arya["nationality_group"] == "Indian"
    assert arya["capped_status"] == "Uncapped"

    # 2. Provider adapter fails gracefully without key & reports configuration cleanly
    adapter = CricketDataAdapter(api_key="")
    assert adapter.fetch_external_player_availability() == {}
    assert adapter.get_provider_info()["external_api_configured"] is False

    with TestClient(app) as client:
        # 3. Sync status & players rankings/categories endpoints
        sync_st = client.get("/api/v1/data/sync-status")
        assert sync_st.status_code == 200
        assert sync_st.json()["total_players"] > 0
        assert "provider" in sync_st.json()
        assert "scheduler" in sync_st.json()

        rk_res = client.get("/api/v1/players/rankings", params={"limit": 30})
        assert rk_res.status_code == 200
        rk_data = rk_res.json()
        assert rk_data["total"] == 30
        first = rk_data["rankings"][0]
        assert first["ranking_position"] == 1
        assert set(first["breakdown"].keys()) == {
            "recent_performance",
            "last_3_seasons",
            "sr_economy",
            "consistency",
            "player_impact",
            "fitness_availability",
        }
        assert first["ranking_explanation"]
        assert first["model_version"]
        assert first["data_freshness"]

        cat_res = client.get("/api/v1/players/categories")
        assert cat_res.status_code == 200
        assert cat_res.json()["status_breakdown"]["capped"] > 0
        assert cat_res.json()["status_breakdown"]["uncapped"] > 0
        assert cat_res.json()["status_breakdown"]["indian"] > 0
        assert cat_res.json()["status_breakdown"]["overseas"] > 0


def test_mega_auction_10_sets_queue_sync_bidding_and_reset():
    suffix = secrets.token_hex(4)
    host_u = f"mega_host_{suffix}"
    guest_u = f"mega_guest_{suffix}"

    # Verify both Light & Dark gradient themes exist cleanly
    theme_src = (ROOT_DIR / "frontend" / "src" / "theme" / "auroraTheme.js").read_text(encoding="utf-8")
    assert "LIGHT_COLORS" in theme_src and "DARK_COLORS" in theme_src

    with TestClient(app) as client:
        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_u, "password": "MegaHostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_u, "password": "MegaGuestPass123"},
        ).json()["access_token"]

        rid = None
        try:
            created = client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": "Mega Auction Simulator",
                    "season": "2026",
                    "auction_type": "Mega Auction",
                    "game_mode": "MULTIPLAYER",
                    "host_name": host_u,
                    "host_team": "CSK",
                    "pool_size": 10,
                    "timer_seconds": 30,
                },
            )
            assert created.status_code == 200
            rid = created.json()["room_id"]
            assert created.json()["ai_bidding_enabled"] is False
            invite_tok = created.json()["invite_token"]

            joined = client.post(
                f"/api/v1/auction/invite/{invite_tok}/join",
                headers={"Authorization": f"Bearer {tok_guest}"},
                json={"username": guest_u, "preferred_team": "MI"},
            )
            assert joined.status_code == 200
            guest_tok = joined.json()["session_token"]
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid}/ready",
                    headers={"X-Auction-Token": guest_tok},
                    json={"is_ready": True},
                ).status_code
                == 200
            )

            # Non-host cannot generate sets
            assert (
                client.post(
                    "/api/v1/auction/sets/generate",
                    headers={"X-Auction-Token": guest_tok},
                    json={"room_id": rid, "top_k": 5},
                ).status_code
                == 403
            )

            # Host generates all 10 sets with configurable top_k=5
            gen_res = client.post(
                "/api/v1/auction/sets/generate",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"room_id": rid, "top_k": 5, "accelerated_limit": 10},
            )
            assert gen_res.status_code == 200
            gen_data = gen_res.json()
            assert gen_data["total_sets"] == 10
            assert [s["set_code"] for s in gen_data["sets"]] == [f"SET_{i:02d}" for i in range(1, 11)]

            # Zero duplicate players across all 10 sets
            all_pids = [p["player_id"] for s in gen_data["sets"] for p in s["players"]]
            assert len(all_pids) == len(set(all_pids))

            # SET_02 (CAPPED BATTERS) mixes Indian & Overseas
            set02 = next(s for s in gen_data["sets"] if s["set_code"] == "SET_02")
            assert set02["indian_count"] > 0 and set02["overseas_count"] > 0

            # GET /sets and GET /sets/{set_id}
            assert len(client.get("/api/v1/auction/sets", params={"room_id": rid}).json()["sets"]) == 10
            assert client.get(f"/api/v1/auction/sets/{set02['set_id']}").status_code == 200

            # Confirm SET_01 + SET_02 cleanly into deterministic persistent queue
            set01_id = gen_data["sets"][0]["set_id"]
            with client.websocket_connect(f"/ws/auction/{rid}?token={guest_tok}") as ws_guest:
                assert ws_guest.receive_json()["event"] == "room_state"
                conf_res = client.post(
                    f"/api/v1/auction/sets/{set01_id}/confirm",
                    headers={"Authorization": f"Bearer {tok_host}"},
                    json={"confirm_all_room_sets": False, "selected_set_ids": [set01_id, set02["set_id"]]},
                )
                assert conf_res.status_code == 200
                conf_data = conf_res.json()
                assert conf_data["confirmed_sets"] == ["SET_01", "SET_02"]
                assert ws_guest.receive_json()["event"] == "categories_updated"

            # Verify persisted auction_queue in DB & GET /rooms/{rid}/queue
            q_res = client.get(f"/api/v1/auction/rooms/{rid}/queue")
            assert q_res.status_code == 200
            q_items = q_res.json()["queue"]
            assert len(q_items) == conf_data["total_queued_players"]
            assert [q["sequence_no"] for q in q_items] == list(range(1, len(q_items) + 1))

            with session_scope() as db:
                db_q_rows = (
                    db.query(AuctionQueueModel)
                    .filter(AuctionQueueModel.room_id == rid)
                    .order_by(AuctionQueueModel.sequence_no.asc())
                    .all()
                )
                assert len(db_q_rows) == len(q_items)

            # Start auction (explicit), verify current_set, place manual bid, finalize SOLD, then /queue/next UNSOLD
            started = client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert started.status_code == 200
            st_data = started.json()
            assert st_data["current_set"]["set_code"] == "SET_01"
            assert st_data["current_player"]["ai_rank"] is not None

            bid1 = client.post(
                f"/api/v1/auction/rooms/{rid}/bids",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"team_code": "CSK", "idempotency_key": f"mega-bid-{suffix}"},
            )
            assert bid1.status_code == 200

            fin1 = client.post(
                f"/api/v1/auction/rooms/{rid}/queue/next",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert fin1.status_code == 200
            assert fin1.json()["finalized"]["status"] == "SOLD"

            # Lot 2 advanced with zero bids -> /queue/next marks UNSOLD cleanly & updates SET progress
            fin2 = client.post(
                f"/api/v1/auction/rooms/{rid}/queue/next",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert fin2.status_code == 200
            assert fin2.json()["finalized"]["status"] == "UNSOLD"
            set01_after = next(s for s in fin2.json()["state"]["auction_sets"] if s["set_code"] == "SET_01")
            assert set01_after["sold_count"] == 1
            assert set01_after["unsold_count"] == 1
            assert set01_after["progress_pct"] > 0

            # Refresh / reconnect preserves sequence & set progress
            refreshed = client.get(
                f"/api/v1/auction/rooms/{rid}",
                headers={"Authorization": f"Bearer {tok_guest}"},
            ).json()
            assert refreshed["current_player_index"] == 2
            assert len(refreshed["results"]) == 2

            # Queue reset restores clean waiting state
            rst = client.post(
                f"/api/v1/auction/rooms/{rid}/queue/reset",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"confirm": True},
            )
            assert rst.status_code == 200
            assert rst.json()["status"] == "waiting"
            assert rst.json()["current_player_index"] == 0
        finally:
            if rid:
                client.post(f"/api/v1/auction/rooms/{rid}/end", headers={"Authorization": f"Bearer {tok_host}"})
                client.delete(f"/api/v1/auction/rooms/{rid}", headers={"Authorization": f"Bearer {tok_host}"})
            with session_scope() as db:
                db.query(UserModel).filter(
                    UserModel.username.in_([host_u, guest_u])
                ).delete(synchronize_session=False)
                db.commit()


def test_manual_bidding_controls_unassigned_franchise_claim_and_ws_broadcast():
    """
    Verify:
      1. LiveAuctionArena keeps manual bidding buttons visible (+0.50 Cr, +1.00 Cr, Bid Current Price)
         and offers inline franchise selection when unassigned.
      2. Authenticated room creator receives viewer.assigned_team cleanly without X-Auction-Token.
      3. Unassigned participant can claim an unclaimed franchise live, but cannot switch away mid-auction.
      4. Manual bids submit exactly once, reject duplicate idempotency / over-purse bids, and broadcast live.
    """
    arena_src = (ROOT_DIR / "frontend" / "src" / "pages" / "LiveAuctionArena.jsx").read_text(encoding="utf-8")
    assert "Manual Bidding Controls" in arena_src
    assert "Claim Franchise to Bid" in arena_src
    assert "+ ₹0.50 Cr" in arena_src and "+ ₹1.00 Cr" in arena_src

    suffix = secrets.token_hex(4)
    host_u = f"mb_host_{suffix}"
    guest_u = f"mb_guest_{suffix}"

    with TestClient(app) as client:
        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_u, "password": "MbHostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_u, "password": "MbGuestPass123"},
        ).json()["access_token"]

        rid = None
        try:
            created = client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": "Manual Bid Arena",
                    "season": "2026",
                    "auction_type": "Mega Auction",
                    "game_mode": "HUMAN_VS_AI",
                    "host_name": host_u,
                    "host_team": "CSK",
                    "pool_size": 5,
                    "timer_seconds": 30,
                },
            )
            assert created.status_code == 200
            rid = created.json()["room_id"]
            invite_tok = created.json()["invite_token"]

            # Guest joins WITHOUT selecting a team yet
            joined = client.post(
                f"/api/v1/auction/invite/{invite_tok}/join",
                headers={"Authorization": f"Bearer {tok_guest}"},
                json={"username": guest_u, "preferred_team": None},
            )
            assert joined.status_code == 200
            guest_tok = joined.json()["session_token"]
            assert joined.json()["viewer"]["assigned_team"] is None

            # Bearer-only state fetch still resolves creator's assigned_team cleanly
            host_state = client.get(
                f"/api/v1/auction/rooms/{rid}",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert host_state.status_code == 200
            assert host_state.json()["viewer"]["assigned_team"] == "CSK"

            # Start live auction
            started = client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert started.status_code == 200
            base_cr = float(started.json()["current_player"]["base_price_cr"])

            # Unassigned guest cannot bid before claiming a franchise
            no_team_bid = client.post(
                f"/api/v1/auction/rooms/{rid}/bids",
                headers={"X-Auction-Token": guest_tok},
                json={"team_code": "MI"},
            )
            assert no_team_bid.status_code == 403

            # Unassigned guest claims MI right on the live auction screen
            claimed = client.post(
                f"/api/v1/auction/rooms/{rid}/select-team",
                headers={"X-Auction-Token": guest_tok},
                json={"team_code": "MI"},
            )
            assert claimed.status_code == 200
            assert claimed.json()["viewer"]["assigned_team"] == "MI"

            # Already-assigned guest cannot switch away to RCB mid-auction
            switch_denied = client.post(
                f"/api/v1/auction/rooms/{rid}/select-team",
                headers={"X-Auction-Token": guest_tok},
                json={"team_code": "RCB"},
            )
            assert switch_denied.status_code == 400

            with client.websocket_connect(f"/ws/auction/{rid}?token={guest_tok}") as ws_guest:
                assert ws_guest.receive_json()["event"] == "room_state"

                # 1. Host (CSK) clicks Bid Current Price
                b1 = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"Authorization": f"Bearer {tok_host}"},
                    json={"team_code": "CSK", "idempotency_key": f"mb-1-{suffix}", "expected_sequence": 0},
                )
                assert b1.status_code == 200
                assert b1.json()["bid"]["bid_amount_cr"] == base_cr
                assert b1.json()["state"]["current_highest_team"] == "CSK"
                assert b1.json()["state"]["bid_sequence"] == 1

                ws_evt1 = ws_guest.receive_json()
                assert ws_evt1["event"] == "bid_placed"
                assert ws_evt1["state"]["current_highest_team"] == "CSK"

                # Duplicate click with same idempotency_key does NOT raise bid
                b1_dup = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"Authorization": f"Bearer {tok_host}"},
                    json={"team_code": "CSK", "idempotency_key": f"mb-1-{suffix}"},
                )
                assert b1_dup.status_code == 200
                assert b1_dup.json()["bid"]["duplicate"] is True
                assert b1_dup.json()["state"]["bid_sequence"] == 1

                # 2. Guest (MI) clicks +0.50 Cr / +1.00 Cr over min_next
                min_next = float(b1.json()["state"]["min_next_bid_cr"])
                b2_amount = round(min_next + 1.0, 2)
                b2 = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"X-Auction-Token": guest_tok},
                    json={"team_code": "MI", "bid_amount_cr": b2_amount, "idempotency_key": f"mb-2-{suffix}"},
                )
                assert b2.status_code == 200
                assert b2.json()["bid"]["bid_amount_cr"] == b2_amount
                assert b2.json()["state"]["current_highest_team"] == "MI"
                assert b2.json()["state"]["bid_sequence"] == 2

                ws_evt2 = ws_guest.receive_json()
                assert ws_evt2["event"] == "bid_placed"
                assert ws_evt2["state"]["current_bid_cr"] == b2_amount

                # Over-purse bid rejected (400)
                over_bid = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"Authorization": f"Bearer {tok_host}"},
                    json={"team_code": "CSK", "bid_amount_cr": 999.0},
                )
                assert over_bid.status_code == 400
        finally:
            if rid:
                client.post(f"/api/v1/auction/rooms/{rid}/end", headers={"Authorization": f"Bearer {tok_host}"})
                client.delete(f"/api/v1/auction/rooms/{rid}", headers={"Authorization": f"Bearer {tok_host}"})
            with session_scope() as db:
                db.query(UserModel).filter(
                    UserModel.username.in_([host_u, guest_u])
                ).delete(synchronize_session=False)
                db.commit()
