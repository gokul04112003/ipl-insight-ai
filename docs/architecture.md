# IPL INSIGHT AI — Architecture

## System Overview

IPL INSIGHT AI separates concerns across five cohesive layers:

1. **Frontend (`frontend/`)**: React 19 + Vite + Tailwind CSS + Framer Motion + GSAP + Recharts + Lucide React using centralized Aurora Stadium design tokens (`src/theme/tokens.css`, `src/theme/auroraTheme.js`). Includes Command Center, Player Explorer & Profile, Franchise Fit Prediction, Team Intelligence + Trade Desk, Player Comparison, Analytics Lab, Data Center, and the Interactive Multiplayer Auction Hub (`AuctionHub`, `JoinAuctionRoom`, `AuctionLobby`, `LiveAuctionArena`, `AuctionResults`).
2. **Backend API (`backend/app/`)**: FastAPI modular v1 routers (`players`, `teams`, `predictions`, `analytics`, `auction`, `data_center`, `trades`) + `/ws/auction/{room_id}` WebSocket endpoint backed by Pydantic v2 schemas, service & repository layers, and SQLAlchemy (PostgreSQL / SQLite).
3. **Data Ingestion & Live Trade Management (`backend/app/data_ingestion/`, `backend/app/services/trade_service.py`)**:
   - Downloads and parses official Cricsheet IPL ball-by-ball archives (`ipl_male_csv2.zip`) and enriches player full names, nationalities, overseas status, and ages via Cricsheet `people.csv` + Wikidata (`fetch_player_metadata.py`).
   - Maintains centralized `player_transactions` and applies confirmed trades atomically (removing from previous squad snapshot, assigning to new franchise, updating `current_team` and `auction_available` without duplicating players or overwriting historical stats).
4. **Real-Time Auction & Multiplayer Engine (`backend/app/auction/`)**:
   - `auction_schemas.py`, `auction_validator.py` (SHA-256 invite token hashes, PBKDF2 room passwords, host RBAC, purse/squad/overseas/increment validation), `ai_bidding_agent.py` (10 independent franchise AI strategies), `bidding_engine.py` (anti-sniping & transactional bid/finalization locks), `auction_repository.py`, `auction_manager.py` (WebSocket broadcasts & synchronized countdown ticker), and `auction_service.py`.
5. **Machine Learning Engine (`ml_engine/`)**:
   - Temporal leakage-free feature engineering (`Train <= 2025 / Test 2026`), Random Forest + XGBoost performance models, suitability ranking, cosine similarity, and TreeSHAP attributions.
