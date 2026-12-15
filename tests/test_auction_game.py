import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (str(ROOT_DIR), str(BACKEND_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import HTTPException
from fastapi.testclient import TestClient
import pytest
from app.auction.ai_bidding_agent import evaluate_team_max_bid
from app.auction.auction_validator import validate_bid_rules
from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from app.main import app


def test_all_10_ai_franchises_evaluate_bids_independently():
    sample_player = {
        "player_id": "v-kohli",
        "role": "Batter",
        "is_overseas": False,
        "base_price_cr": 2.0,
        "impact_score": 78.0,
        "recent_form_score": 75.0,
        "matches": 200,
        "strike_rate": 142.0,
        "economy": 0.0,
        "balls_bowled": 0,
    }
    ceilings = {}
    for code in ACTIVE_FRANCHISES.keys():
        ceilings[code] = evaluate_team_max_bid(
            room_id="unit-test-room",
            team_code=code,
            team_state={"remaining_purse_cr": 100.0, "squad": [], "overseas_count": 0},
            player=sample_player,
            remaining_queue=[sample_player],
            squad_limit=25,
            overseas_limit=8,
        )
    assert len(ceilings) == 10
    assert all(val >= 2.0 for val in ceilings.values())


def test_multiplayer_invite_team_limits_bidding_and_websocket():
    with TestClient(app) as client:
        # 1. Create a password-protected multiplayer room with tight squad/overseas limits for testing
        create_resp = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Integration Test Arena",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "MULTIPLAYER",
                "host_name": "HostDirector",
                "host_team": "CSK",
                "max_participants": 3,
                "expire_hours": 24,
                "password": "secret-pass",
                "default_purse_cr": 25.0,
                "squad_limit": 2,
                "overseas_limit": 1,
                "bid_increment_cr": 0.5,
                "timer_seconds": 15,
                "anti_snipe_seconds": 6,
                "pool_size": 6,
            },
        )
        assert create_resp.status_code == 200
        room = create_resp.json()
        room_id = room["room_id"]
        invite_token = room["invite_token"]
        host_token = room["session_token"]

        # 2. Invite preview & wrong password rejection
        preview = client.get(f"/api/v1/auction/invite/{invite_token}")
        assert preview.status_code == 200
        assert preview.json()["requires_password"] is True

        bad_join = client.post(
            f"/api/v1/auction/invite/{invite_token}/join",
            json={"username": "GuestOne", "password": "wrong"},
        )
        assert bad_join.status_code == 401

        # 3. Valid join & duplicate team prevention
        join_resp = client.post(
            f"/api/v1/auction/invite/{invite_token}/join",
            json={"username": "GuestOne", "password": "secret-pass"},
        )
        assert join_resp.status_code == 200
        guest_token = join_resp.json()["session_token"]

        dup_team = client.post(
            f"/api/v1/auction/rooms/{room_id}/select-team",
            headers={"X-Auction-Token": guest_token},
            json={"team_code": "CSK"},
        )
        assert dup_team.status_code == 409

        pick_mi = client.post(
            f"/api/v1/auction/rooms/{room_id}/select-team",
            headers={"X-Auction-Token": guest_token},
            json={"team_code": "MI"},
        )
        assert pick_mi.status_code == 200

        # Host cannot start until guest marks ready
        premature_start = client.post(
            f"/api/v1/auction/rooms/{room_id}/start",
            headers={"X-Auction-Token": host_token},
        )
        assert premature_start.status_code == 400

        # Guest cannot start (host-only authorization)
        client.post(
            f"/api/v1/auction/rooms/{room_id}/ready",
            headers={"X-Auction-Token": guest_token},
            json={"is_ready": True},
        )
        guest_start = client.post(
            f"/api/v1/auction/rooms/{room_id}/start",
            headers={"X-Auction-Token": guest_token},
        )
        assert guest_start.status_code == 403

        # 4. Host starts live auction
        start_resp = client.post(
            f"/api/v1/auction/rooms/{room_id}/start",
            headers={"X-Auction-Token": host_token},
        )
        assert start_resp.status_code == 200
        started = start_resp.json()
        assert started["status"] == "live"
        first_player = started["current_player"]
        base_price = first_player["base_price_cr"]

        # 5. WebSocket connects and receives room_state; host places bid & guest outbids
        with client.websocket_connect(f"/ws/auction/{room_id}?token={guest_token}") as ws:
            init_msg = ws.receive_json()
            assert init_msg["event"] == "room_state"

            # Wrong team bid rejected
            bad_team_bid = client.post(
                f"/api/v1/auction/rooms/{room_id}/bids",
                headers={"X-Auction-Token": guest_token},
                json={"team_code": "CSK"},
            )
            assert bad_team_bid.status_code == 403

            # Host (CSK) opens bid
            bid1 = client.post(
                f"/api/v1/auction/rooms/{room_id}/bids",
                headers={"X-Auction-Token": host_token},
                json={"team_code": "CSK", "bid_amount_cr": base_price},
            )
            assert bid1.status_code == 200
            ws_msg = ws.receive_json()
            assert ws_msg["event"] == "bid_placed"
            assert ws_msg["bid"]["team_code"] == "CSK"

            # Excessive bid > purse rejected
            over_purse = client.post(
                f"/api/v1/auction/rooms/{room_id}/bids",
                headers={"X-Auction-Token": guest_token},
                json={"team_code": "MI", "bid_amount_cr": 99.0},
            )
            assert over_purse.status_code == 400

            # Guest (MI) outbids validly
            bid2 = client.post(
                f"/api/v1/auction/rooms/{room_id}/bids",
                headers={"X-Auction-Token": guest_token},
                json={"team_code": "MI"},
            )
            assert bid2.status_code == 200
            expected_bid2 = round(base_price + 0.5, 2)
            assert bid2.json()["bid"]["bid_amount_cr"] == expected_bid2

        # 6. Host finalizes SOLD lot -> MI purse deducted & squad updated
        fin = client.post(
            f"/api/v1/auction/rooms/{room_id}/finalize",
            headers={"X-Auction-Token": host_token},
        )
        assert fin.status_code == 200
        fin_data = fin.json()
        assert fin_data["finalized"]["status"] == "SOLD"
        assert fin_data["finalized"]["winning_team"] == "MI"
        mi_state = next(t for t in fin_data["state"]["teams"] if t["team_code"] == "MI")
        assert mi_state["remaining_purse_cr"] == round(25.0 - expected_bid2, 2)
        assert mi_state["squad_count"] == 1

        # 7. Next player marked UNSOLD cleanly
        unsold = client.post(
            f"/api/v1/auction/rooms/{room_id}/mark-unsold",
            headers={"X-Auction-Token": host_token},
        )
        assert unsold.status_code == 200
        assert unsold.json()["finalized"]["status"] == "UNSOLD"

        # 8. Concurrent bid safety check
        def attempt_bid(token, team):
            return client.post(
                f"/api/v1/auction/rooms/{room_id}/bids",
                headers={"X-Auction-Token": token},
                json={"team_code": team},
            ).status_code

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(attempt_bid, host_token, "CSK")
            f2 = pool.submit(attempt_bid, guest_token, "MI")
            codes = [f1.result(), f2.result()]
        assert 200 in codes

        # 9. AI step works for unassigned AI franchises & Reset restores purses
        ai_step = client.post(f"/api/v1/auction/rooms/{room_id}/ai-step")
        assert ai_step.status_code == 200

        # 10. Revoke invite blocks future joins & Reset restores purses
        rev = client.post(
            f"/api/v1/auction/rooms/{room_id}/invite/revoke",
            headers={"X-Auction-Token": host_token},
        )
        assert rev.status_code == 200
        blocked = client.post(
            f"/api/v1/auction/invite/{invite_token}/join",
            json={"username": "LateUser", "password": "secret-pass"},
        )
        assert blocked.status_code == 403

        reset = client.post(
            f"/api/v1/auction/rooms/{room_id}/reset",
            headers={"X-Auction-Token": host_token},
            json={"confirm": True},
        )
        assert reset.status_code == 200
        reset_mi = next(t for t in reset.json()["teams"] if t["team_code"] == "MI")
        assert reset_mi["remaining_purse_cr"] == 25.0
        assert reset_mi["squad_count"] == 0

        # Clean up test room from database
        assert client.delete(
            f"/api/v1/auction/rooms/{room_id}",
            headers={"X-Auction-Token": host_token},
        ).status_code == 200


def test_squad_overseas_and_duplicate_purchase_validation():
    player = {"player_id": "rashid-khan", "is_overseas": True, "base_price_cr": 2.0}

    # Squad limit reached
    with pytest.raises(HTTPException) as exc_sq:
        validate_bid_rules(
            room_status="live",
            game_mode="MULTIPLAYER",
            squad_limit=2,
            overseas_limit=1,
            bid_increment_cr=0.5,
            current_player=player,
            current_bid_cr=0.0,
            current_highest_team=None,
            team_code="CSK",
            team_state={"remaining_purse_cr": 50.0, "squad": [{"player_id": "a"}, {"player_id": "b"}], "overseas_count": 0},
            requested_amount_cr=2.0,
            already_sold_player_ids=set(),
            is_human=True,
            participant_assigned_team="CSK",
        )
    assert exc_sq.value.status_code == 400

    # Overseas limit reached
    with pytest.raises(HTTPException) as exc_os:
        validate_bid_rules(
            room_status="live",
            game_mode="MULTIPLAYER",
            squad_limit=5,
            overseas_limit=1,
            bid_increment_cr=0.5,
            current_player=player,
            current_bid_cr=0.0,
            current_highest_team=None,
            team_code="CSK",
            team_state={"remaining_purse_cr": 50.0, "squad": [{"player_id": "a"}], "overseas_count": 1},
            requested_amount_cr=2.0,
            already_sold_player_ids=set(),
            is_human=True,
            participant_assigned_team="CSK",
        )
    assert exc_os.value.status_code == 400

    # Duplicate purchase prevented
    with pytest.raises(HTTPException) as exc_dup:
        validate_bid_rules(
            room_status="live",
            game_mode="MULTIPLAYER",
            squad_limit=5,
            overseas_limit=2,
            bid_increment_cr=0.5,
            current_player=player,
            current_bid_cr=0.0,
            current_highest_team=None,
            team_code="CSK",
            team_state={"remaining_purse_cr": 50.0, "squad": [], "overseas_count": 0},
            requested_amount_cr=2.0,
            already_sold_player_ids={"rashid-khan"},
            is_human=True,
            participant_assigned_team="CSK",
        )
    assert exc_dup.value.status_code == 409


def test_explicit_bidding_ai_controls_idempotency_and_timer_finalize():
    """
    Verifies all critical automatic-bidding fixes and concurrency controls:
    1. AI auto-bidding is OFF by default in newly created & started rooms.
    2. Waiting through server background loop ticks does NOT change price or sequence.
    3. Explicit click increments bid_sequence once; duplicate idempotency_key is ignored.
    4. Stale expected_sequence returns 409 Conflict.
    5. Human-owned teams are NEVER controlled by AI even if listed in ai_selected_teams.
    6. AI pause/disable stops all AI bids immediately; selected-team AI restricts AI to selected codes.
    7. Timer expiry finalizes UNSOLD cleanly when 0 bids exist, and SOLD cleanly when bid exists.
    """
    import time

    with TestClient(app) as client:
        # 1. Create room without enabling AI (default must be OFF)
        create_resp = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Explicit Bid Verification Arena",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": "ManualCaptain",
                "host_team": "CSK",
                "default_purse_cr": 100.0,
                "squad_limit": 25,
                "overseas_limit": 8,
                "bid_increment_cr": 0.5,
                "timer_seconds": 6,
                "anti_snipe_seconds": 3,
                "pool_size": 5,
            },
        )
        assert create_resp.status_code == 200
        room = create_resp.json()
        room_id = room["room_id"]
        host_token = room["session_token"]

        assert room["ai_bidding_enabled"] is False
        assert room["ai_unassigned_enabled"] is False
        assert room["ai_selected_teams"] == []
        assert room["bid_sequence"] == 0

        # Start auction
        start_resp = client.post(
            f"/api/v1/auction/rooms/{room_id}/start",
            headers={"X-Auction-Token": host_token},
        )
        assert start_resp.status_code == 200
        started = start_resp.json()
        assert started["current_bid_cr"] == 0.0
        assert started["bid_sequence"] == 0
        first_player = started["current_player"]

        # 2. Wait across background ticks & receive WebSocket room_state/timer_tick without bidding
        with client.websocket_connect(f"/ws/auction/{room_id}?token={host_token}") as ws:
            init_msg = ws.receive_json()
            assert init_msg["event"] == "room_state"
            assert init_msg["state"]["current_bid_cr"] == 0.0

            # Trigger ai-step explicitly while AI is OFF -> must do nothing
            no_ai = client.post(f"/api/v1/auction/rooms/{room_id}/ai-step")
            assert no_ai.status_code == 200
            assert no_ai.json()["bid"] is None

            time.sleep(1.5)
            refreshed = client.get(f"/api/v1/auction/rooms/{room_id}", headers={"X-Auction-Token": host_token})
            assert refreshed.status_code == 200
            ref_data = refreshed.json()
            assert ref_data["current_bid_cr"] == 0.0
            assert ref_data["current_highest_team"] is None
            assert ref_data["bid_sequence"] == 0

        # 3. Wait past 6s timer on lot 1 with zero bids -> background loop marks lot 1 UNSOLD without creating any bids
        time.sleep(5.4)
        after_timer = client.get(f"/api/v1/auction/rooms/{room_id}", headers={"X-Auction-Token": host_token}).json()
        assert len(after_timer["results"]) == 1
        assert after_timer["results"][0]["status"] == "UNSOLD"
        assert after_timer["results"][0]["player_id"] == first_player["player_id"]
        assert after_timer["current_bid_cr"] == 0.0
        seq_lot2 = after_timer["bid_sequence"]

        # 4. Pause countdown momentarily via long timer or fresh room? Extend timer with explicit click on lot 2
        lot2_base = after_timer["current_player"]["base_price_cr"]
        idem_key = f"test-idem-{room_id}-1"
        bid_ok = client.post(
            f"/api/v1/auction/rooms/{room_id}/bids",
            headers={"X-Auction-Token": host_token},
            json={
                "team_code": "CSK",
                "bid_amount_cr": lot2_base,
                "idempotency_key": idem_key,
                "expected_sequence": seq_lot2,
            },
        )
        assert bid_ok.status_code == 200
        bid_payload = bid_ok.json()
        assert bid_payload["bid"]["duplicate"] is False
        assert bid_payload["state"]["bid_sequence"] == seq_lot2 + 1
        assert bid_payload["state"]["current_bid_cr"] == lot2_base

        # Duplicate request with same idempotency_key must NOT create a second bid
        bid_dup = client.post(
            f"/api/v1/auction/rooms/{room_id}/bids",
            headers={"X-Auction-Token": host_token},
            json={
                "team_code": "CSK",
                "bid_amount_cr": lot2_base + 0.5,
                "idempotency_key": idem_key,
                "expected_sequence": seq_lot2,
            },
        )
        assert bid_dup.status_code == 200
        assert bid_dup.json()["bid"]["duplicate"] is True
        assert bid_dup.json()["state"]["bid_sequence"] == seq_lot2 + 1
        assert bid_dup.json()["state"]["current_bid_cr"] == lot2_base

        # Stale expected_sequence with a fresh key must fail with 409
        bid_stale = client.post(
            f"/api/v1/auction/rooms/{room_id}/bids",
            headers={"X-Auction-Token": host_token},
            json={
                "team_code": "CSK",
                "bid_amount_cr": lot2_base + 0.5,
                "idempotency_key": f"test-idem-{room_id}-stale",
                "expected_sequence": seq_lot2,
            },
        )
        assert bid_stale.status_code == 409

        # 5. Pause auction so timer doesn't expire while we verify AI settings, then test AI rules
        client.post(f"/api/v1/auction/rooms/{room_id}/pause", headers={"X-Auction-Token": host_token})

        # Enable AI ONLY for selected team RR (and attempt to include human-owned CSK -> must be stripped!)
        ai_cfg = client.patch(
            f"/api/v1/auction/rooms/{room_id}/ai-settings",
            headers={"X-Auction-Token": host_token},
            json={
                "ai_bidding_enabled": True,
                "ai_unassigned_enabled": False,
                "ai_selected_teams": ["CSK", "RR"],
                "ai_paused": False,
            },
        )
        assert ai_cfg.status_code == 200
        cfg_data = ai_cfg.json()
        assert cfg_data["ai_bidding_enabled"] is True
        assert "CSK" not in cfg_data["ai_selected_teams"]
        assert cfg_data["ai_selected_teams"] == ["RR"]

        # Resume and test one ai-step -> if an AI bid occurs it MUST be RR only
        client.post(f"/api/v1/auction/rooms/{room_id}/resume", headers={"X-Auction-Token": host_token})
        ai_res = client.post(f"/api/v1/auction/rooms/{room_id}/ai-step")
        assert ai_res.status_code == 200
        if ai_res.json()["bid"] is not None:
            assert ai_res.json()["bid"]["team_code"] == "RR"

        # Pause AI bidding -> ai-step must return None
        ai_pause = client.patch(
            f"/api/v1/auction/rooms/{room_id}/ai-settings",
            headers={"X-Auction-Token": host_token},
            json={
                "ai_bidding_enabled": True,
                "ai_unassigned_enabled": False,
                "ai_selected_teams": ["RR"],
                "ai_paused": True,
            },
        )
        assert ai_pause.status_code == 200
        assert ai_pause.json()["ai_paused"] is True
        paused_ai_step = client.post(f"/api/v1/auction/rooms/{room_id}/ai-step")
        assert paused_ai_step.status_code == 200
        assert paused_ai_step.json()["bid"] is None

        # 6. Wait for 6s timer to expire with valid highest bid -> finalized SOLD cleanly once
        lot2_results = []
        sold_state = None
        for _ in range(18):
            time.sleep(0.5)
            sold_state = client.get(f"/api/v1/auction/rooms/{room_id}", headers={"X-Auction-Token": host_token}).json()
            lot2_results = [r for r in sold_state["results"] if r["status"] == "SOLD"]
            if lot2_results:
                break
        assert len(lot2_results) == 1
        won_team = lot2_results[0]["winning_team"]
        won_price = lot2_results[0]["winning_bid_cr"]
        team_obj = next(t for t in sold_state["teams"] if t["team_code"] == won_team)
        assert team_obj["squad_count"] == 1
        assert team_obj["remaining_purse_cr"] == round(100.0 - won_price, 2)

        # Clean up test room cleanly (end if still live, then delete)
        client.post(f"/api/v1/auction/rooms/{room_id}/end", headers={"X-Auction-Token": host_token})
        assert client.delete(
            f"/api/v1/auction/rooms/{room_id}",
            headers={"X-Auction-Token": host_token},
        ).status_code == 200


def test_delete_auction_room_authorization_live_guard_and_cascade(monkeypatch):
    """
    Verifies complete auction room deletion requirements:
    1. Unauthenticated delete fails (401).
    2. Non-host participant delete fails (403).
    3. Live auction deletion is blocked (409) until ended.
    4. Host deletion removes room, participants, invites, bids, and results transactionally.
    5. Other rooms and global player records are preserved untouched.
    6. Authorized administrator token (API_AUTH_TOKEN) can also delete a non-live room.
    """
    from app.core.config import settings
    from app.database.connection import session_scope
    from app.models.db_models import (
        AuctionBidModel,
        AuctionParticipantModel,
        AuctionResultModel,
        AuctionRoomModel,
        PlayerModel,
    )

    with TestClient(app) as client:
        with session_scope() as db:
            initial_player_count = db.query(PlayerModel).count()
        assert initial_player_count > 0

        # Create Room A (target for deletion) and Room B (must remain untouched)
        room_a = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Delete Target Room A",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "MULTIPLAYER",
                "host_name": "HostA",
                "host_team": "CSK",
                "pool_size": 5,
            },
        ).json()
        room_b = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Preserved Room B",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": "HostB",
                "host_team": "MI",
                "pool_size": 5,
            },
        ).json()

        rid_a, host_tok_a, invite_a = room_a["room_id"], room_a["session_token"], room_a["invite_token"]
        rid_b, host_tok_b = room_b["room_id"], room_b["session_token"]

        # Join guest in Room A and mark ready
        guest_a = client.post(
            f"/api/v1/auction/invite/{invite_a}/join",
            json={"username": "GuestDelA", "preferred_team": "RCB"},
        ).json()
        guest_tok_a = guest_a["session_token"]
        client.post(
            f"/api/v1/auction/rooms/{rid_a}/ready",
            headers={"X-Auction-Token": guest_tok_a},
            json={"is_ready": True},
        )

        # Start Room A, place a bid, and finalize one lot so bids & results exist
        started_a = client.post(
            f"/api/v1/auction/rooms/{rid_a}/start",
            headers={"X-Auction-Token": host_tok_a},
        ).json()
        client.post(
            f"/api/v1/auction/rooms/{rid_a}/bids",
            headers={"X-Auction-Token": host_tok_a},
            json={"team_code": "CSK", "bid_amount_cr": started_a["current_player"]["base_price_cr"]},
        )
        client.post(
            f"/api/v1/auction/rooms/{rid_a}/finalize",
            headers={"X-Auction-Token": host_tok_a},
        )

        # 1. Unauthenticated delete fails (401)
        unauth = client.delete(f"/api/v1/auction/rooms/{rid_a}")
        assert unauth.status_code == 401

        # 2. Normal participant delete fails (403)
        guest_del = client.delete(
            f"/api/v1/auction/rooms/{rid_a}",
            headers={"X-Auction-Token": guest_tok_a},
        )
        assert guest_del.status_code == 403

        # 3. Live auction deletion blocked until ended (409)
        live_del = client.delete(
            f"/api/v1/auction/rooms/{rid_a}",
            headers={"X-Auction-Token": host_tok_a},
        )
        assert live_del.status_code == 409

        # End Room A -> now host can delete it
        ended_a = client.post(
            f"/api/v1/auction/rooms/{rid_a}/end",
            headers={"X-Auction-Token": host_tok_a},
        )
        assert ended_a.status_code == 200
        assert ended_a.json()["status"] == "completed"

        del_ok = client.delete(
            f"/api/v1/auction/rooms/{rid_a}",
            headers={"X-Auction-Token": host_tok_a},
        )
        assert del_ok.status_code == 200
        del_payload = del_ok.json()
        assert del_payload["status"] == "deleted"
        assert del_payload["room_id"] == rid_a
        assert del_payload["deleted_counts"]["bids"] >= 1
        assert del_payload["deleted_counts"]["results"] >= 1
        assert del_payload["deleted_counts"]["participants"] == 2

        # 4. Verify Room A & all dependents + invite are gone, while Room B & global players remain intact
        assert client.get(f"/api/v1/auction/rooms/{rid_a}").status_code == 404
        assert client.get(f"/api/v1/auction/invite/{invite_a}").status_code == 404

        rooms_list = client.get("/api/v1/auction/rooms").json()["rooms"]
        listed_ids = {r["room_id"] for r in rooms_list}
        assert rid_a not in listed_ids
        assert rid_b in listed_ids

        with session_scope() as db:
            assert db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == rid_a).count() == 0
            assert db.query(AuctionParticipantModel).filter(AuctionParticipantModel.room_id == rid_a).count() == 0
            assert db.query(AuctionBidModel).filter(AuctionBidModel.room_id == rid_a).count() == 0
            assert db.query(AuctionResultModel).filter(AuctionResultModel.room_id == rid_a).count() == 0
            assert db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == rid_b).count() == 1
            assert db.query(PlayerModel).count() == initial_player_count

        # 5. Server-side admin API token still works cleanly on backend (bad token 401, valid token 200)
        monkeypatch.setattr(settings, "API_AUTH_TOKEN", "super-secret-admin-key")
        bad_admin = client.delete(
            f"/api/v1/auction/rooms/{rid_b}",
            headers={"X-Admin-Token": "wrong-key"},
        )
        assert bad_admin.status_code == 401

        good_admin = client.delete(
            f"/api/v1/auction/rooms/{rid_b}",
            headers={"X-Admin-Token": "super-secret-admin-key"},
        )
        assert good_admin.status_code == 200
        assert good_admin.json()["status"] == "deleted"
        assert client.get(f"/api/v1/auction/rooms/{rid_b}").status_code == 404


def test_role_based_ownership_user_auth_delete(monkeypatch):
    """
    Tests end-to-end role-based & ownership authorization:
    1. Room Creator (authenticated via Bearer user token, NO Admin Token and NO X-Auction-Token) can delete their own room.
    2. Another signed-in participant/non-owner gets 403 Forbidden.
    3. Unauthenticated request gets 401 Unauthorized.
    4. Server-authenticated Admin user (role=='admin') can delete any non-live room.
    """
    import secrets
    from app.core.config import settings
    from app.database.connection import session_scope
    from app.models.db_models import UserModel

    suffix = secrets.token_hex(4)
    user_a_name = f"creator_{suffix}"
    user_b_name = f"participant_{suffix}"
    admin_name = f"admin_{suffix}"
    monkeypatch.setattr(settings, "ADMIN_USERNAME", admin_name)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "AdminPass!2026")

    with TestClient(app) as client:
        # 1. Register creator (User A) and normal participant (User B)
        reg_a = client.post(
            "/api/v1/auth/register",
            json={"username": user_a_name, "password": "UserAPass123"},
        )
        assert reg_a.status_code == 200
        tok_a = reg_a.json()["access_token"]
        uid_a = reg_a.json()["user"]["user_id"]
        assert reg_a.json()["user"]["role"] == "user"

        reg_b = client.post(
            "/api/v1/auth/register",
            json={"username": user_b_name, "password": "UserBPass123"},
        )
        assert reg_b.status_code == 200
        tok_b = reg_b.json()["access_token"]
        assert reg_b.json()["user"]["role"] == "user"

        # Invalid bearer rejected with 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": "Bearer invalid-tok"}).status_code == 401
        assert client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {tok_a}"}).json()["user_id"] == uid_a

        # 2. User A creates Room 1
        r1 = client.post(
            "/api/v1/auction/rooms",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "title": "User A Owned Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "MULTIPLAYER",
                "host_name": user_a_name,
                "host_team": "CSK",
                "pool_size": 5,
            },
        )
        assert r1.status_code == 200
        rid_1 = r1.json()["room_id"]
        invite_1 = r1.json()["invite_token"]

        # User B joins Room 1 as normal participant
        join_b = client.post(
            f"/api/v1/auction/invite/{invite_1}/join",
            headers={"Authorization": f"Bearer {tok_b}"},
            json={"username": user_b_name, "preferred_team": "MI"},
        )
        assert join_b.status_code == 200
        guest_session_b = join_b.json()["session_token"]

        # 3. Unauthenticated delete fails (401)
        assert client.delete(f"/api/v1/auction/rooms/{rid_1}").status_code == 401

        # 3b. Creator A can inspect room state (is_host=True) and regenerate invite link using Bearer token only; guest B gets 403
        creator_state = client.get(
            f"/api/v1/auction/rooms/{rid_1}",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert creator_state.status_code == 200
        assert creator_state.json()["viewer"]["is_host"] is True
        regen_ok = client.post(
            f"/api/v1/auction/rooms/{rid_1}/invite/revoke?regenerate=true",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert regen_ok.status_code == 200
        assert regen_ok.json()["invite_token"]
        assert (
            client.post(
                f"/api/v1/auction/rooms/{rid_1}/invite/revoke?regenerate=true",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 403
        )

        # 4. Participant B fails with 403 (both via Bearer and via Participant session token)
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{rid_1}",
                headers={"Authorization": f"Bearer {tok_b}"},
            ).status_code
            == 403
        )
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{rid_1}",
                headers={"Authorization": f"Bearer {tok_b}", "X-Auction-Token": guest_session_b},
            ).status_code
            == 403
        )

        # 5. Creator A deletes their own room using ONLY their authenticated Bearer token (no Admin Token, no X-Auction-Token)
        del_owner = client.delete(
            f"/api/v1/auction/rooms/{rid_1}",
            headers={"Authorization": f"Bearer {tok_a}"},
        )
        assert del_owner.status_code == 200
        assert del_owner.json()["status"] == "deleted"
        assert client.get(f"/api/v1/auction/rooms/{rid_1}").status_code == 404

        # 6. User A creates Room 2 -> Server-verified Admin logs in & deletes Room 2
        r2 = client.post(
            "/api/v1/auction/rooms",
            headers={"Authorization": f"Bearer {tok_a}"},
            json={
                "title": "Admin Cleanup Room 2",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": user_a_name,
                "host_team": "RCB",
                "pool_size": 5,
            },
        )
        assert r2.status_code == 200
        rid_2 = r2.json()["room_id"]

        login_admin = client.post(
            "/api/v1/auth/login",
            json={"username": admin_name, "password": "AdminPass!2026"},
        )
        assert login_admin.status_code == 200
        assert login_admin.json()["user"]["role"] == "admin"
        tok_admin = login_admin.json()["access_token"]

        del_admin = client.delete(
            f"/api/v1/auction/rooms/{rid_2}",
            headers={"Authorization": f"Bearer {tok_admin}"},
        )
        assert del_admin.status_code == 200
        assert del_admin.json()["status"] == "deleted"
        assert client.get(f"/api/v1/auction/rooms/{rid_2}").status_code == 404

        # Clean up test users
        with session_scope() as db:
            db.query(UserModel).filter(
                UserModel.username.in_([user_a_name, user_b_name, admin_name])
            ).delete(synchronize_session=False)
            db.commit()


def test_ownership_repair_and_consistent_id_matching():
    """
    Verifies safe deterministic ownership repair:
    1. Room created with missing created_by_user_id but valid host participant user_id (or matching unique username)
       is safely repaired without affecting generic/unowned rooms.
    2. ID comparison handles leading/trailing whitespace & string normalization consistently.
    3. Re-verified creator can delete the repaired room cleanly.
    """
    import secrets
    from app.auction.ownership_repair import repair_room_ownership
    from app.database.connection import session_scope
    from app.models.db_models import AuctionParticipantModel, AuctionRoomModel, UserModel

    suffix = secrets.token_hex(4)
    owner_name = f"repair_owner_{suffix}"

    with TestClient(app) as client:
        reg = client.post(
            "/api/v1/auth/register",
            json={"username": owner_name, "password": "RepairPass123"},
        )
        assert reg.status_code == 200
        tok = reg.json()["access_token"]
        uid = reg.json()["user"]["user_id"]

        # Create room as anonymous host whose host_name matches owner_name, AND an unrelated generic room
        r_match = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Repairable Legacy Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": owner_name,
                "host_team": "CSK",
                "pool_size": 5,
            },
        ).json()
        r_generic = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Unowned Generic Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": "GenericAnonDirector",
                "host_team": "MI",
                "pool_size": 5,
            },
        ).json()

        rid_match = r_match["room_id"]
        rid_generic = r_generic["room_id"]
        tok_generic = r_generic["session_token"]

        with session_scope() as db:
            repair_room_ownership(db)
            repaired_room = db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == rid_match).first()
            generic_room = db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == rid_generic).first()
            repaired_host = (
                db.query(AuctionParticipantModel)
                .filter(
                    AuctionParticipantModel.room_id == rid_match,
                    AuctionParticipantModel.role == "host",
                )
                .first()
            )
            assert repaired_room.created_by_user_id == uid
            assert repaired_host.user_id == uid
            # Generic unowned room MUST NOT be blindly assigned to owner_name
            assert generic_room.created_by_user_id is None

            # Simulate padded whitespace ID in DB to ensure consistent string matching
            repaired_room.created_by_user_id = f"  {uid}  "
            db.commit()

        # Owner deletes repaired room with Bearer token ONLY
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{rid_match}",
                headers={"Authorization": f"Bearer {tok}"},
            ).status_code
            == 200
        )

        # Owner CANNOT delete unrelated generic room (403 Forbidden)
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{rid_generic}",
                headers={"Authorization": f"Bearer {tok}"},
            ).status_code
            == 403
        )

        # Clean up generic room via its own host session & delete test user
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{rid_generic}",
                headers={"X-Auction-Token": tok_generic},
            ).status_code
            == 200
        )

        with session_scope() as db:
            db.query(UserModel).filter(UserModel.user_id == uid).delete(synchronize_session=False)
            db.commit()


def test_admin_unrestricted_deletion_across_states_and_owners(monkeypatch):
    """
    Verifies ADMIN unrestricted deletion:
    1. Admin deletes own room -> 200 OK.
    2. Admin (who never joined) deletes another user's waiting, completed, cancelled, and legacy unowned rooms
       (even if a stale X-Auction-Token is sent) -> 200 OK.
    3. Case-insensitive 'ADMIN' role is honored.
    4. Host deletes own room -> 200 OK; normal participant -> 403; unauthenticated -> 401.
    5. Global players count remains intact.
    """
    import secrets
    from app.core.config import settings
    from app.database.connection import session_scope
    from app.models.db_models import AuctionRoomModel, PlayerModel, UserModel

    suffix = secrets.token_hex(4)
    host_name = f"host_{suffix}"
    guest_name = f"guest_{suffix}"
    admin_name = f"superadmin_{suffix}"
    monkeypatch.setattr(settings, "ADMIN_USERNAME", admin_name)
    monkeypatch.setattr(settings, "ADMIN_PASSWORD", "AdminPower!2026")

    with TestClient(app) as client:
        with session_scope() as db:
            initial_players = db.query(PlayerModel).count()

        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_name, "password": "HostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_name, "password": "GuestPass123"},
        ).json()["access_token"]
        tok_admin = client.post(
            "/api/v1/auth/login",
            json={"username": admin_name, "password": "AdminPower!2026"},
        ).json()["access_token"]

        # Test case-insensitive ADMIN role in DB
        with session_scope() as db:
            adm = db.query(UserModel).filter(UserModel.username == admin_name).first()
            adm.role = "ADMIN"
            db.commit()

        # 1. Admin creates and deletes own room
        r_admin_own = client.post(
            "/api/v1/auction/rooms",
            headers={"Authorization": f"Bearer {tok_admin}"},
            json={
                "title": "Admin Own Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": admin_name,
                "host_team": "CSK",
                "pool_size": 5,
            },
        ).json()
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{r_admin_own['room_id']}",
                headers={"Authorization": f"Bearer {tok_admin}"},
            ).status_code
            == 200
        )

        # 2. Host creates waiting, completed, cancelled rooms + anonymous legacy room
        def make_host_room(title):
            return client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": title,
                    "season": "2026",
                    "auction_type": "Mega Auction",
                    "game_mode": "MULTIPLAYER",
                    "host_name": host_name,
                    "host_team": "MI",
                    "pool_size": 5,
                },
            ).json()

        r_wait = make_host_room("Other Waiting Room")
        r_comp = make_host_room("Other Completed Room")
        r_canc = make_host_room("Other Cancelled Room")
        r_host_own = make_host_room("Host Self Delete Room")
        r_anon = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Unclaimed Legacy Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": "Nobody",
                "host_team": "RR",
                "pool_size": 5,
            },
        ).json()

        # Guest joins r_wait
        client.post(
            f"/api/v1/auction/invite/{r_wait['invite_token']}/join",
            headers={"Authorization": f"Bearer {tok_guest}"},
            json={"username": guest_name, "preferred_team": "RCB"},
        )

        with session_scope() as db:
            db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == r_comp["room_id"]).update({"status": "completed"})
            db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == r_canc["room_id"]).update({"status": "cancelled"})
            db.commit()

        # Unauthenticated -> 401
        assert client.delete(f"/api/v1/auction/rooms/{r_wait['room_id']}").status_code == 401
        # Normal participant -> 403
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{r_wait['room_id']}",
                headers={"Authorization": f"Bearer {tok_guest}"},
            ).status_code
            == 403
        )
        # Host deletes own room -> 200
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{r_host_own['room_id']}",
                headers={"Authorization": f"Bearer {tok_host}"},
            ).status_code
            == 200
        )

        # Admin (never joined, no Admin Token, even with stale X-Auction-Token) deletes waiting/completed/cancelled/unowned rooms -> ALL 200
        for target_id in (r_wait["room_id"], r_comp["room_id"], r_canc["room_id"], r_anon["room_id"]):
            res = client.delete(
                f"/api/v1/auction/rooms/{target_id}",
                headers={"Authorization": f"Bearer {tok_admin}", "X-Auction-Token": "stale-token"},
            )
            assert res.status_code == 200
            assert res.json()["status"] == "deleted"
            assert client.get(f"/api/v1/auction/rooms/{target_id}").status_code == 404

        with session_scope() as db:
            assert db.query(PlayerModel).count() == initial_players
            db.query(UserModel).filter(
                UserModel.username.in_([host_name, guest_name, admin_name])
            ).delete(synchronize_session=False)
            db.commit()


def test_private_legacy_cleanup_script_transactional_and_idempotent():
    """
    Tests backend/scripts/cleanup_legacy_rooms.py using temporary test rooms only:
    1. Dry-run previews without modifying database.
    2. Wrong confirmation phrase aborts cleanly.
    3. Executing cleanup removes ONLY selected rooms and dependents (participants, bids, results).
    4. Unselected rooms and global players remain intact.
    5. Repeated run on deleted IDs is idempotent (noop).
    """
    from scripts.cleanup_legacy_rooms import cleanup_rooms_by_ids
    from app.database.connection import session_scope
    from app.models.db_models import (
        AuctionBidModel,
        AuctionParticipantModel,
        AuctionResultModel,
        AuctionRoomModel,
        PlayerModel,
    )

    with TestClient(app) as client:
        with session_scope() as db:
            initial_players = db.query(PlayerModel).count()

        r_target = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Legacy Cleanup Target",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": "AnonLegacy",
                "host_team": "CSK",
                "pool_size": 5,
            },
        ).json()
        r_keep = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Unselected Keep Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": "AnonKeep",
                "host_team": "MI",
                "pool_size": 5,
            },
        ).json()

        tid = r_target["room_id"]
        ttok = r_target["session_token"]
        kid = r_keep["room_id"]
        ktok = r_keep["session_token"]

        # Create participant, bid, and result on target room
        started = client.post(
            f"/api/v1/auction/rooms/{tid}/start",
            headers={"X-Auction-Token": ttok},
        ).json()
        client.post(
            f"/api/v1/auction/rooms/{tid}/bids",
            headers={"X-Auction-Token": ttok},
            json={"team_code": "CSK", "bid_amount_cr": started["current_player"]["base_price_cr"]},
        )
        client.post(
            f"/api/v1/auction/rooms/{tid}/finalize",
            headers={"X-Auction-Token": ttok},
        )
        client.post(
            f"/api/v1/auction/rooms/{tid}/end",
            headers={"X-Auction-Token": ttok},
        )

        # 1. Dry-run leaves target room intact
        dry = cleanup_rooms_by_ids([tid], execute=False)
        assert dry["status"] == "dry_run"
        assert dry["candidate_room_ids"] == [tid]
        assert client.get(f"/api/v1/auction/rooms/{tid}").status_code == 200

        # 2. Execute selective transactional cleanup with explicit confirmation phrase
        res = cleanup_rooms_by_ids([tid], execute=True, confirm_phrase="DELETE 1 ROOMS")
        assert res["status"] == "deleted"
        assert res["deleted_room_ids"] == [tid]
        assert res["deleted_counts"]["rooms"] == 1
        assert res["deleted_counts"]["bids"] >= 1
        assert res["deleted_counts"]["results"] >= 1

        # 3. Verify target + dependents deleted, unselected room & players preserved
        with session_scope() as db:
            assert db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == tid).count() == 0
            assert db.query(AuctionParticipantModel).filter(AuctionParticipantModel.room_id == tid).count() == 0
            assert db.query(AuctionBidModel).filter(AuctionBidModel.room_id == tid).count() == 0
            assert db.query(AuctionResultModel).filter(AuctionResultModel.room_id == tid).count() == 0
            assert db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == kid).count() == 1
            assert db.query(PlayerModel).count() == initial_players

        # 4. Idempotent repeat run on already-deleted ID
        repeat = cleanup_rooms_by_ids([tid], execute=True, confirm_phrase="DELETE 1 ROOMS")
        assert repeat["status"] == "noop"
        assert tid in repeat["skipped_room_ids"]

        # Clean up temporary unselected keep room via its own host token
        assert client.delete(
            f"/api/v1/auction/rooms/{kid}",
            headers={"X-Auction-Token": ktok},
        ).status_code == 200


def test_participant_session_creation_restoration_and_cross_browser():
    """
    Verifies end-to-end participant session lifecycle:
    1. Logged-in host creates room -> session token issued.
    2. Logged-in participant joins via invite -> session token issued.
    3. Opening lobby without X-Auction-Token (cross-browser / after localStorage clear) restores
       existing participant session via Bearer auth without creating duplicate participants.
    4. Lobby operations (ready, select-team, start, WebSocket) work cleanly with restored session.
    5. Re-opening invite link as already-joined user refreshes session without 409 or duplicates.
    6. Outsider / unauthenticated / invalid token calls are properly rejected (401/403/4401).
    """
    import secrets
    from starlette.websockets import WebSocketDisconnect
    from app.database.connection import session_scope
    from app.models.db_models import UserModel

    suffix = secrets.token_hex(4)
    host_u = f"sess_host_{suffix}"
    guest_u = f"sess_guest_{suffix}"
    outsider_u = f"sess_out_{suffix}"

    with TestClient(app) as client:
        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_u, "password": "SessHostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_u, "password": "SessGuestPass123"},
        ).json()["access_token"]
        tok_outsider = client.post(
            "/api/v1/auth/register",
            json={"username": outsider_u, "password": "SessOutPass123"},
        ).json()["access_token"]

        # 1. Host creates room
        created = client.post(
            "/api/v1/auction/rooms",
            headers={"Authorization": f"Bearer {tok_host}"},
            json={
                "title": "Session Restoration Arena",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "MULTIPLAYER",
                "host_name": host_u,
                "host_team": "CSK",
                "pool_size": 5,
            },
        )
        assert created.status_code == 200
        rid = created.json()["room_id"]
        invite_tok = created.json()["invite_token"]
        host_pid = created.json()["participant_id"]

        # 2. Guest joins via invite
        joined = client.post(
            f"/api/v1/auction/invite/{invite_tok}/join",
            headers={"Authorization": f"Bearer {tok_guest}"},
            json={"username": guest_u, "preferred_team": "MI"},
        )
        assert joined.status_code == 200
        guest_pid = joined.json()["participant_id"]
        assert joined.json()["session_token"]

        # 3. Cross-browser / localStorage-cleared session restoration using ONLY Bearer token
        restored_host = client.post(
            f"/api/v1/auction/rooms/{rid}/session",
            headers={"Authorization": f"Bearer {tok_host}"},
        )
        assert restored_host.status_code == 200
        assert restored_host.json()["participant_id"] == host_pid
        assert restored_host.json()["is_host"] is True
        new_host_session = restored_host.json()["session_token"]

        restored_guest = client.post(
            f"/api/v1/auction/rooms/{rid}/session",
            headers={"Authorization": f"Bearer {tok_guest}"},
        )
        assert restored_guest.status_code == 200
        assert restored_guest.json()["participant_id"] == guest_pid
        assert restored_guest.json()["is_host"] is False
        new_guest_session = restored_guest.json()["session_token"]

        # 4. Refresh / re-open invite link as already-joined guest -> restores cleanly, NO duplicate participant!
        rejoined = client.post(
            f"/api/v1/auction/invite/{invite_tok}/join",
            headers={"Authorization": f"Bearer {tok_guest}"},
            json={"username": guest_u},
        )
        assert rejoined.status_code == 200
        assert rejoined.json()["participant_id"] == guest_pid
        assert len(rejoined.json()["participants"]) == 2
        latest_guest_session = rejoined.json()["session_token"]

        # 5. Lobby operations work both via Bearer auth alone AND via restored X-Auction-Token + WebSocket
        ready_res = client.post(
            f"/api/v1/auction/rooms/{rid}/ready",
            headers={"Authorization": f"Bearer {tok_guest}"},
            json={"is_ready": True},
        )
        assert ready_res.status_code == 200
        assert ready_res.json()["viewer"]["is_ready"] is True

        with client.websocket_connect(f"/ws/auction/{rid}?token={latest_guest_session}") as ws:
            msg = ws.receive_json()
            assert msg["event"] == "room_state"
            assert msg["state"]["viewer"]["participant_id"] == guest_pid

        # Host starts auction cleanly with restored session token
        assert (
            client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"X-Auction-Token": new_host_session},
            ).status_code
            == 200
        )

        # 6. Outsider (403), unauthenticated (401), and invalid WS token (4401) rejected
        assert (
            client.post(
                f"/api/v1/auction/rooms/{rid}/session",
                headers={"Authorization": f"Bearer {tok_outsider}"},
            ).status_code
            == 403
        )
        assert (
            client.post(
                f"/api/v1/auction/rooms/{rid}/ready",
                headers={"Authorization": f"Bearer {tok_outsider}"},
                json={"is_ready": True},
            ).status_code
            == 403
        )
        assert client.post(f"/api/v1/auction/rooms/{rid}/session").status_code == 401
        assert (
            client.post(
                f"/api/v1/auction/rooms/{rid}/ready",
                headers={"X-Auction-Token": new_guest_session},
                json={"is_ready": False},
            ).status_code
            == 401
        )
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(f"/ws/auction/{rid}?token=invalid-bad-token") as ws_bad:
                ws_bad.receive_json()

        # Clean up test room & users
        client.post(f"/api/v1/auction/rooms/{rid}/end", headers={"Authorization": f"Bearer {tok_host}"})
        assert (
            client.delete(
                f"/api/v1/auction/rooms/{rid}",
                headers={"Authorization": f"Bearer {tok_host}"},
            ).status_code
            == 200
        )
        with session_scope() as db:
            db.query(UserModel).filter(
                UserModel.username.in_([host_u, guest_u, outsider_u])
            ).delete(synchronize_session=False)
            db.commit()


def test_player_category_selection_sync_lock_unsold_round_and_recommendations():
    """
    Verify:
      1. Category catalog exposes all 5 categories and 17 subcategories from verified DB records.
      2. Non-host participant cannot update room categories (403).
      3. Host selects categories -> deduplicated pool built, WS broadcast sent, persisted on refresh.
      4. Starting auction locks categories (subsequent POST returns 409 Conflict).
      5. Sold player is never re-queued; unsold player triggers Unsold Round (#1); AI recommendations score targets.
    """
    import secrets
    from app.database.connection import session_scope
    from app.models.db_models import UserModel

    suffix = secrets.token_hex(4)
    host_u = f"cat_host_{suffix}"
    guest_u = f"cat_guest_{suffix}"

    with TestClient(app) as client:
        # 1. Verify category catalog
        cat_res = client.get("/api/v1/auction/categories")
        assert cat_res.status_code == 200
        cat_data = cat_res.json()
        assert cat_data["total_players"] > 0
        assert len(cat_data["categories"]) == 5
        total_subcats = sum(len(c["subcategories"]) for c in cat_data["categories"])
        assert total_subcats == 17
        assert {c["id"] for c in cat_data["categories"]} == {
            "Batsman",
            "Wicketkeeper",
            "Fast Bowler",
            "Spin Bowler",
            "All-Rounder",
        }

        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_u, "password": "CatHostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_u, "password": "CatGuestPass123"},
        ).json()["access_token"]

        rid = None
        try:
            created = client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": "Category Selection Arena",
                    "season": "2026",
                    "auction_type": "Mega Auction",
                    "game_mode": "MULTIPLAYER",
                    "host_name": host_u,
                    "host_team": "CSK",
                    "pool_size": 5,
                    "timer_seconds": 30,
                },
            )
            assert created.status_code == 200
            rid = created.json()["room_id"]
            invite_tok = created.json()["invite_token"]

            joined = client.post(
                f"/api/v1/auction/invite/{invite_tok}/join",
                headers={"Authorization": f"Bearer {tok_guest}"},
                json={"username": guest_u, "preferred_team": "MI"},
            )
            assert joined.status_code == 200
            guest_session = joined.json()["session_token"]

            # 2. Non-host cannot configure categories
            forbidden = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"X-Auction-Token": guest_session},
                json={
                    "selected_categories": ["Batsman"],
                    "selected_subcategories": [],
                    "max_pool_size": 3,
                },
            )
            assert forbidden.status_code == 403

            # 3. Host selects Wicketkeeper + Spin Bowler while guest listens on WS
            with client.websocket_connect(f"/ws/auction/{rid}?token={guest_session}") as ws_guest:
                init_evt = ws_guest.receive_json()
                assert init_evt["event"] == "room_state"

                updated = client.post(
                    f"/api/v1/auction/rooms/{rid}/categories",
                    headers={"Authorization": f"Bearer {tok_host}"},
                    json={
                        "selected_categories": ["Wicketkeeper", "Spin Bowler"],
                        "selected_subcategories": [],
                        "max_pool_size": 3,
                    },
                )
                assert updated.status_code == 200
                upd_state = updated.json()
                assert upd_state["selected_categories"] == ["Wicketkeeper", "Spin Bowler"]
                assert upd_state["category_selection_locked"] is False
                assert 1 <= upd_state["total_players"] <= 3
                pool_ids = [p["player_id"] for p in upd_state["category_player_pool"]]
                assert len(pool_ids) == len(set(pool_ids))

                ws_evt = ws_guest.receive_json()
                assert ws_evt["event"] == "categories_updated"
                assert ws_evt["state"]["selected_categories"] == ["Wicketkeeper", "Spin Bowler"]

            # Persisted across state refresh
            refreshed = client.get(
                f"/api/v1/auction/rooms/{rid}",
                headers={"Authorization": f"Bearer {tok_guest}"},
            )
            assert refreshed.status_code == 200
            assert refreshed.json()["selected_categories"] == ["Wicketkeeper", "Spin Bowler"]
            assert len(refreshed.json()["category_player_pool"]) == upd_state["total_players"]

            # 4. Guest readies up, host starts auction -> categories become locked
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid}/ready",
                    headers={"X-Auction-Token": guest_session},
                    json={"is_ready": True},
                ).status_code
                == 200
            )
            started = client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert started.status_code == 200
            assert started.json()["category_selection_locked"] is True

            locked_resp = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "selected_categories": ["Batsman"],
                    "selected_subcategories": [],
                    "max_pool_size": 3,
                },
            )
            assert locked_resp.status_code == 409

            # 5. Bid & sell Lot 1, leave Lot 2 (and any remaining) unsold -> test AI recommendations & Unsold Round
            lot1 = started.json()["current_player"]
            bid1 = client.post(
                f"/api/v1/auction/rooms/{rid}/bids",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"team_code": "CSK", "idempotency_key": f"cat-bid-{suffix}"},
            )
            assert bid1.status_code == 200

            fin1 = client.post(
                f"/api/v1/auction/rooms/{rid}/finalize",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert fin1.status_code == 200
            assert fin1.json()["finalized"]["status"] == "SOLD"
            sold_id = lot1["player_id"]

            # AI recommendations before remaining lots finish
            rec_res = client.get(
                f"/api/v1/auction/rooms/{rid}/recommendations",
                params={"team_code": "MI", "limit": 3},
                headers={"Authorization": f"Bearer {tok_guest}"},
            )
            assert rec_res.status_code == 200
            rec_body = rec_res.json()
            assert rec_body["team_code"] == "MI"
            assert "balance_summary" in rec_body
            assert isinstance(rec_body["recommendations"], list)

            # Finalize remaining lots without bids so they go UNSOLD and auction reaches completed
            cur_state = fin1.json()["state"]
            while cur_state["status"] == "live" and cur_state.get("current_player"):
                fin_next = client.post(
                    f"/api/v1/auction/rooms/{rid}/finalize",
                    headers={"Authorization": f"Bearer {tok_host}"},
                )
                assert fin_next.status_code == 200
                cur_state = fin_next.json()["state"]

            assert cur_state["category_progress"]["can_start_unsold_round"] is True
            assert cur_state["category_progress"]["sold"] == 1
            assert cur_state["category_progress"]["unsold"] >= 1
            assert sum(cp["sold"] for cp in cur_state["category_progress"]["by_category"]) == 1
            assert sum(cp["unsold"] for cp in cur_state["category_progress"]["by_category"]) >= 1

            # Launch Unsold Player Round
            unsold_rnd = client.post(
                f"/api/v1/auction/rooms/{rid}/unsold-round",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert unsold_rnd.status_code == 200
            rnd_state = unsold_rnd.json()
            assert rnd_state["status"] == "live"
            assert rnd_state["unsold_round_number"] == 1
            assert rnd_state["total_players"] == upd_state["total_players"] - 1
            assert rnd_state["current_player"]["player_id"] != sold_id
            assert rnd_state["category_progress"]["sold"] == 1
            assert rnd_state["category_progress"]["unsold"] == 0
            assert rnd_state["category_progress"]["pending"] >= 1
        finally:
            if rid:
                client.post(f"/api/v1/auction/rooms/{rid}/end", headers={"Authorization": f"Bearer {tok_host}"})
                client.delete(f"/api/v1/auction/rooms/{rid}", headers={"Authorization": f"Bearer {tok_host}"})
            with session_scope() as db:
                db.query(UserModel).filter(
                    UserModel.username.in_([host_u, guest_u])
                ).delete(synchronize_session=False)
                db.commit()


def test_realtime_chat_category_sidebar_isolation_and_rate_limiting():
    """
    Verify:
      1. Two live sessions exchange text, emoji, quick chat, and host announcements via HTTP & WebSocket.
      2. Chat NEVER triggers bids or increments bid_sequence.
      3. Strict room isolation: messages in Room A never appear in Room B.
      4. Unauthorized requests, non-host announcements, over-limit payloads, and message bursts are rejected.
      5. System chat notifications record join, player intro, highest bid, sold/unsold, and disconnect,
         and full chat history + all 5 category sidebar stats persist across reconnects.
    """
    import secrets
    from app.database.connection import session_scope
    from app.models.db_models import UserModel

    suffix = secrets.token_hex(4)
    host_u = f"chat_host_{suffix}"
    guest_u = f"chat_guest_{suffix}"

    with TestClient(app) as client:
        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_u, "password": "ChatHostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_u, "password": "ChatGuestPass123"},
        ).json()["access_token"]

        rid_a = None
        rid_b = None
        try:
            room_a = client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": "Chat Arena A",
                    "season": "2026",
                    "auction_type": "Mega Auction",
                    "game_mode": "MULTIPLAYER",
                    "host_name": host_u,
                    "host_team": "CSK",
                    "pool_size": 5,
                    "timer_seconds": 30,
                },
            )
            assert room_a.status_code == 200
            rid_a = room_a.json()["room_id"]
            host_tok_a = room_a.json()["session_token"]
            invite_a = room_a.json()["invite_token"]

            room_b = client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": "Chat Arena B",
                    "season": "2026",
                    "auction_type": "Mega Auction",
                    "game_mode": "HUMAN_VS_AI",
                    "host_name": host_u,
                    "host_team": "RCB",
                    "pool_size": 5,
                    "timer_seconds": 30,
                },
            )
            assert room_b.status_code == 200
            rid_b = room_b.json()["room_id"]

            joined_a = client.post(
                f"/api/v1/auction/invite/{invite_a}/join",
                headers={"Authorization": f"Bearer {tok_guest}"},
                json={"username": guest_u, "preferred_team": "MI"},
            )
            assert joined_a.status_code == 200
            guest_tok_a = joined_a.json()["session_token"]
            assert any("joined the auction room" in m["message"] for m in joined_a.json()["chat_messages"])

            # Verify all 5 categories and player stats exist on initial room state
            by_cat = joined_a.json()["category_progress"]["by_category"]
            assert {c["category"] for c in by_cat} == {
                "Batsman",
                "Wicketkeeper",
                "Fast Bowler",
                "Spin Bowler",
                "All-Rounder",
            }
            assert "runs" in joined_a.json()["category_player_pool"][0]
            assert "wickets" in joined_a.json()["category_player_pool"][0]

            # Ready & start Room A
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid_a}/ready",
                    headers={"X-Auction-Token": guest_tok_a},
                    json={"is_ready": True},
                ).status_code
                == 200
            )
            started_a = client.post(
                f"/api/v1/auction/rooms/{rid_a}/start",
                headers={"X-Auction-Token": host_tok_a},
            )
            assert started_a.status_code == 200
            assert any("New player introduced" in m["message"] for m in started_a.json()["chat_messages"])

            # Unauthorized / validation checks
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid_a}/chat",
                    json={"message": "No session"},
                ).status_code
                == 401
            )
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid_a}/chat",
                    headers={"X-Auction-Token": guest_tok_a},
                    json={"message": "Trying announcement", "message_type": "host_announcement"},
                ).status_code
                == 403
            )
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid_a}/chat",
                    headers={"X-Auction-Token": guest_tok_a},
                    json={"message": "x" * 285},
                ).status_code
                == 422
            )

            # Live communication between two WebSocket sessions (host + guest)
            with client.websocket_connect(f"/ws/auction/{rid_a}?token={host_tok_a}") as ws_host:
                assert ws_host.receive_json()["event"] == "room_state"
                with client.websocket_connect(f"/ws/auction/{rid_a}?token={guest_tok_a}") as ws_guest:
                    assert ws_guest.receive_json()["event"] == "room_state"

                    # Guest sends quick chat + emoji over HTTP POST
                    c_res = client.post(
                        f"/api/v1/auction/rooms/{rid_a}/chat",
                        headers={"X-Auction-Token": guest_tok_a},
                        json={"message": "Need a fast bowler! 🔥", "client_msg_id": f"msg-g1-{suffix}"},
                    )
                    assert c_res.status_code == 200
                    assert c_res.json()["message"]["team_code"] == "MI"

                    evt_h = ws_host.receive_json()
                    evt_g = ws_guest.receive_json()
                    assert evt_h["event"] == "chat_message"
                    assert evt_h["message"]["message"] == "Need a fast bowler! 🔥"
                    assert evt_g["event"] == "chat_message"

                    # Host sends announcement over WS chat_message action
                    ws_host.send_json(
                        {
                            "action": "chat_message",
                            "message": "Accelerated round next!",
                            "message_type": "host_announcement",
                            "client_msg_id": f"msg-h1-{suffix}",
                        }
                    )
                    ann_h = ws_host.receive_json()
                    ann_g = ws_guest.receive_json()
                    assert ann_h["event"] == "chat_message"
                    assert ann_h["message"]["message_type"] == "host_announcement"
                    assert ann_g["message"]["message"] == "Accelerated round next!"

                # Guest disconnected -> host receives chat_message / participant_update system note
                disc_evt = ws_host.receive_json()
                assert disc_evt["event"] in {"chat_message", "participant_update"}

            # Crucial invariant: chat messages MUST NOT trigger bids or change bid_sequence
            room_after_chat = client.get(
                f"/api/v1/auction/rooms/{rid_a}",
                headers={"X-Auction-Token": host_tok_a},
            ).json()
            assert room_after_chat["bid_sequence"] == 0
            assert room_after_chat["current_bid_cr"] == 0.0
            assert room_after_chat["bids"] == []

            # Room isolation: message in Room B must never appear in Room A
            msg_b = client.post(
                f"/api/v1/auction/rooms/{rid_b}/chat",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"message": "Secret Room B Message"},
            )
            assert msg_b.status_code == 200
            chat_a_list = client.get(f"/api/v1/auction/rooms/{rid_a}/chat").json()["messages"]
            chat_b_list = client.get(f"/api/v1/auction/rooms/{rid_b}/chat").json()["messages"]
            assert all("Secret Room B Message" not in m["message"] for m in chat_a_list)
            assert any(m["message"] == "Secret Room B Message" for m in chat_b_list)

            # Rate limiting check on guest (already sent 1 msg, 5 more ok, 7th -> 429)
            got_429 = False
            for i in range(8):
                r = client.post(
                    f"/api/v1/auction/rooms/{rid_a}/chat",
                    headers={"X-Auction-Token": guest_tok_a},
                    json={"message": f"Burst {i}"},
                )
                if r.status_code == 429:
                    got_429 = True
                    break
            assert got_429 is True

            # Bid + Finalize records system chat notifications & persists across reconnect
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid_a}/bids",
                    headers={"X-Auction-Token": host_tok_a},
                    json={"team_code": "CSK", "idempotency_key": f"chat-bid-{suffix}"},
                ).status_code
                == 200
            )
            assert (
                client.post(
                    f"/api/v1/auction/rooms/{rid_a}/finalize",
                    headers={"X-Auction-Token": host_tok_a},
                ).status_code
                == 200
            )
            restored_chat = client.get(f"/api/v1/auction/rooms/{rid_a}/chat").json()["messages"]
            texts = [m["message"] for m in restored_chat]
            assert any("New highest bid:" in t for t in texts)
            assert any("SOLD!" in t for t in texts)
            assert any("disconnected from the room." in t for t in texts)
        finally:
            for r_id in (rid_a, rid_b):
                if r_id:
                    client.post(f"/api/v1/auction/rooms/{r_id}/end", headers={"Authorization": f"Bearer {tok_host}"})
                    client.delete(f"/api/v1/auction/rooms/{r_id}", headers={"Authorization": f"Bearer {tok_host}"})
            with session_scope() as db:
                db.query(UserModel).filter(
                    UserModel.username.in_([host_u, guest_u])
                ).delete(synchronize_session=False)
                db.commit()


def test_strict_category_filtering_and_lot_eligibility():
    """
    Verify all 8 filtering requirements:
      1. Select only Batsman -> ONLY Batsmen enter live queue; no keepers/bowlers/all-rounders.
      2. Select only Fast Bowler -> ONLY Fast Bowlers enter queue.
      3. Select Batsman + Spin Bowler (and subcategory filter) -> ONLY matching roles appear.
      4. Select All -> all 5 categories included.
      5. Select None -> queue empty & auction start blocked (400).
      6. Refresh lobby -> selection preserved.
      7. Refresh live auction & /current-player -> filtered queue preserved & every lot eligible.
      8. All participants see exact same filtered queue sequence.
    """
    import secrets
    from app.auction.category_classifier import classify_player_categories, player_matches_selection
    from app.database.connection import session_scope
    from app.models.db_models import UserModel

    # Normalized role mapping unit checks
    assert classify_player_categories({"name": "Test A", "role": "Wicketkeeper Batter"})["primary_category"] == "Wicketkeeper"
    assert classify_player_categories({"name": "Test B", "role": "Right-arm Fast"})["primary_category"] == "Fast Bowler"
    assert classify_player_categories({"name": "Test C", "role": "Left-arm Fast"})["primary_category"] == "Fast Bowler"
    assert classify_player_categories({"name": "Test D", "role": "Leg Spinner"})["primary_category"] == "Spin Bowler"
    assert classify_player_categories({"name": "Test E", "role": "Off Spinner"})["primary_category"] == "Spin Bowler"
    assert classify_player_categories({"name": "Test F", "role": "Batting All-Rounder"})["primary_category"] == "All-Rounder"
    assert classify_player_categories({"name": "Test G", "role": "Bowling All-Rounder"})["primary_category"] == "All-Rounder"

    # Explicit multi-role metadata matches either selected category
    dual = classify_player_categories({"name": "Dual Player", "role": "Batter", "secondary_role": "Off Spinner"})
    assert player_matches_selection(dual, ["Spin Bowler"]) is True
    assert player_matches_selection(dual, ["Batsman"]) is True
    assert player_matches_selection(dual, ["Fast Bowler"]) is False

    suffix = secrets.token_hex(4)
    host_u = f"flt_host_{suffix}"
    guest_u = f"flt_guest_{suffix}"

    with TestClient(app) as client:
        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_u, "password": "FltHostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_u, "password": "FltGuestPass123"},
        ).json()["access_token"]

        rid = None
        try:
            created = client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": "Strict Filter Arena",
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

            # 1. Select ONLY Batsman -> zero Wicketkeepers/Bowlers/All-Rounders
            only_bat = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"selected_categories": ["Batsman"], "selected_subcategories": []},
            ).json()
            assert only_bat["total_players"] > 0
            assert {p["primary_category"] for p in only_bat["category_player_pool"]} == {"Batsman"}
            by_cat_map = {c["category"]: c for c in only_bat["category_progress"]["by_category"]}
            assert by_cat_map["Batsman"]["included"] is True
            for uncat in ("Wicketkeeper", "Fast Bowler", "Spin Bowler", "All-Rounder"):
                assert by_cat_map[uncat]["included"] is False
                assert by_cat_map[uncat]["total"] == 0

            # 2. Select ONLY Fast Bowler
            only_fast = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"selected_categories": ["Fast Bowler"], "selected_subcategories": []},
            ).json()
            assert {p["primary_category"] for p in only_fast["category_player_pool"]} == {"Fast Bowler"}

            # 3. Subcategory refinement: Batsman + Opening Batsman
            sub_open = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"selected_categories": ["Batsman"], "selected_subcategories": ["Opening Batsman"]},
            ).json()
            assert sub_open["total_players"] > 0
            assert {p["subcategory"] for p in sub_open["category_player_pool"]} == {"Opening Batsman"}

            # 4. Select All -> all 5 categories included
            sel_all = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "selected_categories": ["Batsman", "Wicketkeeper", "Fast Bowler", "Spin Bowler", "All-Rounder"],
                    "selected_subcategories": [],
                },
            ).json()
            assert all(c["included"] and c["total"] > 0 for c in sel_all["category_progress"]["by_category"])

            # 5. Select None -> queue empty & auction start blocked (400)
            cleared = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={"selected_categories": [], "selected_subcategories": []},
            )
            assert cleared.status_code == 200
            assert cleared.json()["total_players"] == 0
            assert cleared.json()["current_player"] is None
            blocked_start = client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert blocked_start.status_code == 400

            # 6. Configure Batsman + Spin Bowler (cap 4) & refresh lobby -> preserved identically
            bat_spin = client.post(
                f"/api/v1/auction/rooms/{rid}/categories",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "selected_categories": ["Batsman", "Spin Bowler"],
                    "selected_subcategories": [],
                    "max_pool_size": 4,
                },
            ).json()
            assert bat_spin["total_players"] == 4
            assert {p["primary_category"] for p in bat_spin["category_player_pool"]}.issubset({"Batsman", "Spin Bowler"})

            lobby_host = client.get(f"/api/v1/auction/rooms/{rid}", headers={"Authorization": f"Bearer {tok_host}"}).json()
            lobby_guest = client.get(f"/api/v1/auction/rooms/{rid}", headers={"Authorization": f"Bearer {tok_guest}"}).json()
            assert lobby_host["selected_categories"] == ["Batsman", "Spin Bowler"]
            assert [p["player_id"] for p in lobby_host["category_player_pool"]] == [
                p["player_id"] for p in lobby_guest["category_player_pool"]
            ]

            # 7 & 8. Start auction, refresh live state & current-player across participants, verify all 4 lots
            started = client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert started.status_code == 200
            seen_lots = []
            cur = started.json()
            while cur["status"] == "live" and cur.get("current_player"):
                cp_host = client.get(f"/api/v1/auction/rooms/{rid}/current-player").json()["current_player"]
                live_guest = client.get(
                    f"/api/v1/auction/rooms/{rid}",
                    headers={"Authorization": f"Bearer {tok_guest}"},
                ).json()["current_player"]
                assert cp_host["player_id"] == cur["current_player"]["player_id"] == live_guest["player_id"]
                assert cp_host["primary_category"] in {"Batsman", "Spin Bowler"}
                seen_lots.append(cp_host["player_id"])
                cur = client.post(
                    f"/api/v1/auction/rooms/{rid}/finalize",
                    headers={"Authorization": f"Bearer {tok_host}"},
                ).json()["state"]

            assert len(seen_lots) == 4
            assert len(set(seen_lots)) == 4
        finally:
            if rid:
                client.post(f"/api/v1/auction/rooms/{rid}/end", headers={"Authorization": f"Bearer {tok_host}"})
                client.delete(f"/api/v1/auction/rooms/{rid}", headers={"Authorization": f"Bearer {tok_host}"})
            with session_scope() as db:
                db.query(UserModel).filter(
                    UserModel.username.in_([host_u, guest_u])
                ).delete(synchronize_session=False)
                db.commit()


def test_live_arena_configure_player_pool_and_start_bidding():
    """
    Verify:
      1. Waiting Lobby has no CategorySelectionPanel; Live Arena has CategorySelectionModal & Configure Player Pool.
      2. Host opens arena (`open-arena`) -> keeps status == 'waiting' and category_selection_locked == False,
         broadcasts `arena_opened` to lobby participants without starting bidding.
      3. Host configures Batsman-only, Fast Bowler-only, and multi-category pools directly on the Live Arena,
         syncing filtered queue across all participants without starting bidding.
      4. Clearing categories blocks `start` (400); confirming valid pool still awaits explicit `start`,
         which locks categories and enables normal manual bidding on the filtered pool.
    """
    import secrets
    from app.database.connection import session_scope
    from app.models.db_models import UserModel

    lobby_src = (ROOT_DIR / "frontend" / "src" / "pages" / "AuctionLobby.jsx").read_text(encoding="utf-8")
    arena_src = (ROOT_DIR / "frontend" / "src" / "pages" / "LiveAuctionArena.jsx").read_text(encoding="utf-8")
    assert "CategorySelectionPanel" not in lobby_src
    assert "CategorySelectionModal" in arena_src

    suffix = secrets.token_hex(4)
    host_u = f"arena_host_{suffix}"
    guest_u = f"arena_guest_{suffix}"

    with TestClient(app) as client:
        tok_host = client.post(
            "/api/v1/auth/register",
            json={"username": host_u, "password": "ArenaHostPass123"},
        ).json()["access_token"]
        tok_guest = client.post(
            "/api/v1/auth/register",
            json={"username": guest_u, "password": "ArenaGuestPass123"},
        ).json()["access_token"]

        rid = None
        try:
            created = client.post(
                "/api/v1/auction/rooms",
                headers={"Authorization": f"Bearer {tok_host}"},
                json={
                    "title": "Live Pool Config Arena",
                    "season": "2026",
                    "auction_type": "Mega Auction",
                    "game_mode": "MULTIPLAYER",
                    "host_name": host_u,
                    "host_team": "CSK",
                    "pool_size": 8,
                    "timer_seconds": 30,
                },
            )
            assert created.status_code == 200
            rid = created.json()["room_id"]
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

            # Host opens live arena -> does NOT start bidding or lock categories
            with client.websocket_connect(f"/ws/auction/{rid}?token={guest_tok}") as ws_guest:
                assert ws_guest.receive_json()["event"] == "room_state"
                opened = client.post(
                    f"/api/v1/auction/rooms/{rid}/open-arena",
                    headers={"Authorization": f"Bearer {tok_host}"},
                )
                assert opened.status_code == 200
                assert opened.json()["status"] == "waiting"
                assert opened.json()["category_selection_locked"] is False
                evt_open = ws_guest.receive_json()
                assert evt_open["event"] == "arena_opened"

                # Bidding rejected while status == waiting (even after arena opened)
                pre_bid = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"Authorization": f"Bearer {tok_host}"},
                    json={"team_code": "CSK"},
                )
                assert pre_bid.status_code == 400

                # Host configures Batsman + Wicketkeeper in Live Arena -> stays 'waiting' (no auto-start)
                bat_wk = client.post(
                    f"/api/v1/auction/rooms/{rid}/categories",
                    headers={"Authorization": f"Bearer {tok_host}"},
                    json={
                        "selected_categories": ["Batsman", "Wicketkeeper"],
                        "selected_subcategories": [],
                        "max_pool_size": 5,
                    },
                )
                assert bat_wk.status_code == 200
                bw_state = bat_wk.json()
                assert bw_state["status"] == "waiting"
                assert bw_state["category_selection_locked"] is False
                assert bw_state["total_players"] == 5
                assert {p["primary_category"] for p in bw_state["category_player_pool"]}.issubset(
                    {"Batsman", "Wicketkeeper"}
                )

                ws_cat = ws_guest.receive_json()
                assert ws_cat["event"] == "categories_updated"
                assert [p["player_id"] for p in ws_cat["state"]["category_player_pool"]] == [
                    p["player_id"] for p in bw_state["category_player_pool"]
                ]

            # Explicit Start Bidding locks pool and enables manual bids on filtered player
            started = client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"Authorization": f"Bearer {tok_host}"},
            )
            assert started.status_code == 200
            assert started.json()["status"] == "live"
            assert started.json()["category_selection_locked"] is True
            assert started.json()["current_player"]["primary_category"] in {"Batsman", "Wicketkeeper"}

            bid_ok = client.post(
                f"/api/v1/auction/rooms/{rid}/bids",
                headers={"X-Auction-Token": guest_tok},
                json={"team_code": "MI", "idempotency_key": f"arena-bid-{suffix}"},
            )
            assert bid_ok.status_code == 200
            assert bid_ok.json()["state"]["current_highest_team"] == "MI"
        finally:
            if rid:
                client.post(f"/api/v1/auction/rooms/{rid}/end", headers={"Authorization": f"Bearer {tok_host}"})
                client.delete(f"/api/v1/auction/rooms/{rid}", headers={"Authorization": f"Bearer {tok_host}"})
            with session_scope() as db:
                db.query(UserModel).filter(
                    UserModel.username.in_([host_u, guest_u])
                ).delete(synchronize_session=False)
                db.commit()


def test_manual_bidding_permissions_and_repeated_leading_franchise_bids():
    """
    Verifies:
      1. AI_VS_AI creation enforces consistent AI-only config, blocks manual bids (403),
         and cannot be silently overridden once live (409).
      2. Misconfigured legacy AI_VS_AI rooms (ai_bidding_enabled=0) or waiting rooms can be
         switched explicitly by the host via PATCH /mode.
      3. The current highest bidder (e.g. RCB) can increase its own bid repeatedly using
         existing increment rules (+bid_increment_cr, +0.50 Cr, +1.00 Cr).
      4. Invalid lower/same bids and over-purse bids are rejected without blocking subsequent
         valid bids, counter-bids from another franchise succeed, and WS broadcasts do not
         overwrite other participants' viewer identity.
    """
    import secrets
    from app.database.connection import session_scope
    from app.models.db_models import AuctionRoomModel

    suffix = secrets.token_hex(4)

    with TestClient(app) as client:
        # 1a. Explicit AI_VS_AI with ai_bidding_enabled=False rejected as inconsistent
        bad_ai = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Bad AI Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "AI_VS_AI",
                "host_name": "SimHost",
                "ai_bidding_enabled": False,
                "pool_size": 5,
            },
        )
        assert bad_ai.status_code == 400

        # 1b. Intentional AI_VS_AI room enables AI automatically and blocks manual bids
        ai_room = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Intentional AI Sim",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "AI_VS_AI",
                "host_name": "SimHost",
                "pool_size": 5,
                "timer_seconds": 30,
            },
        ).json()
        ai_rid = ai_room["room_id"]
        ai_tok = ai_room["session_token"]
        try:
            assert ai_room["ai_bidding_enabled"] is True
            assert ai_room["ai_unassigned_enabled"] is True
            assert ai_room["viewer"]["assigned_team"] is None

            started_ai = client.post(
                f"/api/v1/auction/rooms/{ai_rid}/start",
                headers={"X-Auction-Token": ai_tok},
            )
            assert started_ai.status_code == 200

            # Cannot silently override intentional live AI-only room
            override_attempt = client.patch(
                f"/api/v1/auction/rooms/{ai_rid}/mode",
                headers={"X-Auction-Token": ai_tok},
                json={"game_mode": "HUMAN_VS_AI", "host_team": "RCB"},
            )
            assert override_attempt.status_code == 409

            # Manual bid in AI_VS_AI is rejected
            manual_in_ai = client.post(
                f"/api/v1/auction/rooms/{ai_rid}/bids",
                headers={"X-Auction-Token": ai_tok},
                json={"team_code": "RCB"},
            )
            assert manual_in_ai.status_code == 403
        finally:
            client.post(f"/api/v1/auction/rooms/{ai_rid}/end", headers={"X-Auction-Token": ai_tok})
            client.delete(f"/api/v1/auction/rooms/{ai_rid}", headers={"X-Auction-Token": ai_tok})

        # 2. Simulate legacy misconfigured AI_VS_AI (ai_bidding_enabled=0) -> host can switch to HUMAN_VS_AI
        fix_room = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Recoverable Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "AI_VS_AI",
                "host_name": "RecoverHost",
                "pool_size": 5,
                "timer_seconds": 30,
            },
        ).json()
        fix_rid = fix_room["room_id"]
        fix_tok = fix_room["session_token"]
        try:
            with session_scope() as db:
                row = db.query(AuctionRoomModel).filter(AuctionRoomModel.room_id == fix_rid).first()
                row.ai_bidding_enabled = 0
                row.ai_unassigned_enabled = 0
                row.status = "live"
                db.commit()

            switched = client.patch(
                f"/api/v1/auction/rooms/{fix_rid}/mode",
                headers={"X-Auction-Token": fix_tok},
                json={
                    "game_mode": "HUMAN_VS_AI",
                    "host_team": "RCB",
                    "ai_bidding_enabled": False,
                    "ai_unassigned_enabled": False,
                },
            )
            assert switched.status_code == 200
            assert switched.json()["game_mode"] == "HUMAN_VS_AI"
            assert switched.json()["viewer"]["assigned_team"] == "RCB"
        finally:
            client.post(f"/api/v1/auction/rooms/{fix_rid}/end", headers={"X-Auction-Token": fix_tok})
            client.delete(f"/api/v1/auction/rooms/{fix_rid}", headers={"X-Auction-Token": fix_tok})

        # 3. Repeated bids from leading franchise (RCB) + counter-bid (CSK) + invalid rejection + WS viewer isolation
        r_manual = client.post(
            "/api/v1/auction/rooms",
            json={
                "title": "Repeated Bid Test Room",
                "season": "2026",
                "auction_type": "Mega Auction",
                "game_mode": "HUMAN_VS_AI",
                "host_name": f"RCBDirector_{suffix}",
                "host_team": "RCB",
                "default_purse_cr": 15.0,
                "bid_increment_cr": 0.25,
                "timer_seconds": 30,
                "pool_size": 5,
            },
        ).json()
        rid = r_manual["room_id"]
        rcb_tok = r_manual["session_token"]
        invite_tok = r_manual["invite_token"]
        try:
            csk_join = client.post(
                f"/api/v1/auction/invite/{invite_tok}/join",
                json={"username": f"CSKDirector_{suffix}", "preferred_team": "CSK"},
            ).json()
            csk_tok = csk_join["session_token"]

            started = client.post(
                f"/api/v1/auction/rooms/{rid}/start",
                headers={"X-Auction-Token": rcb_tok},
            ).json()
            assert started["status"] == "live"
            base_cr = float(started["current_player"]["base_price_cr"])

            with client.websocket_connect(f"/ws/auction/{rid}?token={csk_tok}") as ws_csk:
                init_ws = ws_csk.receive_json()
                assert init_ws["event"] == "room_state"
                assert init_ws["state"]["viewer"]["assigned_team"] == "CSK"

                # Bid 1: RCB opens at base price
                b1 = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"X-Auction-Token": rcb_tok},
                    json={"team_code": "RCB", "expected_sequence": 0, "idempotency_key": f"r1-{suffix}"},
                )
                assert b1.status_code == 200
                s1 = b1.json()["state"]
                assert s1["current_highest_team"] == "RCB"
                assert s1["current_bid_cr"] == base_cr
                assert s1["min_next_bid_cr"] == round(base_cr + 0.25, 2)

                ws_e1 = ws_csk.receive_json()
                assert ws_e1["event"] == "bid_placed"
                # WS broadcast MUST NOT leak RCB's viewer identity to CSK
                assert ws_e1["state"]["viewer"]["participant_id"] is None

                # Bid 2: RCB (same leading franchise) raises by +0.25 Cr (default increment)
                b2 = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"X-Auction-Token": rcb_tok},
                    json={"team_code": "RCB", "expected_sequence": 1, "idempotency_key": f"r2-{suffix}"},
                )
                assert b2.status_code == 200
                s2 = b2.json()["state"]
                expected_2 = round(base_cr + 0.25, 2)
                assert s2["current_highest_team"] == "RCB"
                assert s2["current_bid_cr"] == expected_2
                assert s2["min_next_bid_cr"] == round(expected_2 + 0.25, 2)
                assert ws_csk.receive_json()["bid"]["bid_amount_cr"] == expected_2

                # Bid 3: RCB raises again by +0.50 Cr over min_next (simulating + ₹0.50 Cr button)
                plus_half_target = round(s2["min_next_bid_cr"] + 0.50, 2)
                b3 = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"X-Auction-Token": rcb_tok},
                    json={
                        "team_code": "RCB",
                        "bid_amount_cr": plus_half_target,
                        "expected_sequence": 2,
                        "idempotency_key": f"r3-{suffix}",
                    },
                )
                assert b3.status_code == 200
                s3 = b3.json()["state"]
                assert s3["current_highest_team"] == "RCB"
                assert s3["current_bid_cr"] == plus_half_target
                assert s3["min_next_bid_cr"] == round(plus_half_target + 0.25, 2)
                assert ws_csk.receive_json()["bid"]["bid_amount_cr"] == plus_half_target

                # Invalid bid (same or below min_next) rejected cleanly with 400
                bad_low = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"X-Auction-Token": rcb_tok},
                    json={
                        "team_code": "RCB",
                        "bid_amount_cr": plus_half_target,
                        "expected_sequence": 3,
                        "idempotency_key": f"r-bad-low-{suffix}",
                    },
                )
                assert bad_low.status_code == 400

                # Over-purse bid rejected cleanly with 400
                bad_purse = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"X-Auction-Token": rcb_tok},
                    json={
                        "team_code": "RCB",
                        "bid_amount_cr": 99.0,
                        "expected_sequence": 3,
                        "idempotency_key": f"r-bad-purse-{suffix}",
                    },
                )
                assert bad_purse.status_code == 400

                # Bid 4: CSK counter-bids validly after rejections
                b4 = client.post(
                    f"/api/v1/auction/rooms/{rid}/bids",
                    headers={"X-Auction-Token": csk_tok},
                    json={"team_code": "CSK", "expected_sequence": 3, "idempotency_key": f"c1-{suffix}"},
                )
                assert b4.status_code == 200
                s4 = b4.json()["state"]
                assert s4["current_highest_team"] == "CSK"
                assert s4["current_bid_cr"] == s3["min_next_bid_cr"]
                assert len(s4["bids"]) == 4
        finally:
            client.post(f"/api/v1/auction/rooms/{rid}/end", headers={"X-Auction-Token": rcb_tok})
            client.delete(f"/api/v1/auction/rooms/{rid}", headers={"X-Auction-Token": rcb_tok})






