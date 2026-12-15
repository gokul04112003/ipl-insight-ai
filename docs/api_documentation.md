# IPL INSIGHT AI — REST & WebSocket API Documentation

Base URL: `/api/v1` (interactive OpenAPI docs at `/docs`).

## Health
- `GET /health` — Service health check.

## Players & Trades
- `GET /api/v1/players` — Search (supports scorecard names and full names such as `Khaleel Ahmed`), filter (`role`, `team`), sort, and paginate verified IPL players.
- `GET /api/v1/players/compare?player_a=<id>&player_b=<id>` — Head-to-head radar, career delta, and similarity comparison.
- `GET /api/v1/players/{player_id}` — Detailed scouting profile, season history, phase splits, and verified trade history.
- `GET /api/v1/trades` — Centralized player transaction ledger (filterable by `player_id`, `team`, `status`).
- `POST /api/v1/trades` — Record and atomically apply a confirmed player trade/transfer without altering historical stats.
- `PATCH /api/v1/trades/{tx_id}/correct` — Admin correction or revert for an existing transaction.
- `POST /api/v1/trades/sync` — Verify season-to-season transfers from Cricsheet and optional external Cricket API.

## Teams & Predictions
- `GET /api/v1/teams` & `GET /api/v1/teams/{team_code}` — Verified franchise squad balance, roster, and recent trades.
- `POST /api/v1/predictions/predict` & `GET /api/v1/predictions/history` — RF + XGBoost forecast, TreeSHAP attributions, and 10-franchise suitability ranking.

## Auction Strategy & Multiplayer Rooms
- `GET /api/v1/auction/pool` & `POST /api/v1/auction/simulate` — Purse strategy simulator endpoints.
- `GET /api/v1/auction/rooms` & `POST /api/v1/auction/rooms` — List and create auction rooms (`AI_VS_AI`, `HUMAN_VS_AI`, `FULL_SIMULATOR`, `MULTIPLAYER`) with invite token, optional password, budgets, squad/overseas limits, and player pool.
- `GET /api/v1/auction/invite/{invite_token}` & `POST /api/v1/auction/invite/{invite_token}/join` — Validate invite token/expiry/password and join waiting lobby.
- `GET /api/v1/auction/rooms/{room_id}` — Synchronized room state, teams, participants, bids, and results.
- `POST /api/v1/auction/rooms/{room_id}/select-team` & `/ready` — Franchise claim and ready toggle.
- `POST /api/v1/auction/rooms/{room_id}/host/assign-team`, `DELETE .../participants/{participant_id}`, `POST .../invite/revoke` — Host management controls (`X-Auction-Token` authenticated).
- `POST /api/v1/auction/rooms/{room_id}/start`, `/pause`, `/resume`, `/end`, `/reset` — Host auction lifecycle controls.
- `POST /api/v1/auction/rooms/{room_id}/bids`, `/ai-step`, `/finalize`, `/mark-unsold` — Real-time bidding and lot finalization.
- `GET /api/v1/auction/rooms/{room_id}/bids`, `/purse`, `/squads`, `/results`, `/current-player` — Room telemetry endpoints.
- `WS /ws/auction/{room_id}?token=<session_token>` — Live WebSocket broadcasts (`room_state`, `timer_tick`, `bid_placed`, `player_finalized`, `participant_update`, `auction_completed`).

## Analytics & Data Center
- `GET /api/v1/analytics/overview`, `/seasons`, `/venues`
- `GET /api/v1/data/status`, `POST /api/v1/data/sync`
