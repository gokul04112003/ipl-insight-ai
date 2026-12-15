# IPL INSIGHT AI

IPL player performance forecasting, live squad trade management, 10-franchise suitability recommendation, and real-time multiplayer auction platform built on verified Cricsheet ball-by-ball IPL data.

## Tech Stack
- **Frontend**: React 19, Vite, Tailwind CSS (Aurora Stadium theme), Framer Motion, GSAP, Recharts, Lucide React
- **Backend**: Python FastAPI, WebSockets, SQLAlchemy (PostgreSQL / SQLite), Pydantic v2, Uvicorn
- **Machine Learning**: Scikit-learn (Random Forest), XGBoost, TreeSHAP, Pandas, NumPy

## Key Modules
- `frontend/`: Aurora Stadium UI with Dashboard, Player Explorer/Profile, Franchise Fit Prediction, Team Intelligence + Trade Desk, Player Comparison, Analytics Lab, Data Center, and Multiplayer Auction Arena (`/auction`, `/auction/join/:inviteToken`, `/auction/room/:roomId/lobby|live|results`).
- `backend/app/auction/`: Modular auction & multiplayer engine (`auction_service.py`, `bidding_engine.py`, `ai_bidding_agent.py`, `auction_manager.py`, `auction_validator.py`, `auction_repository.py`, `auction_schemas.py`).
- `backend/app/services/trade_service.py` & `backend/app/data_ingestion/`: Atomic player trade ledger, Cricsheet ingestion, and `people.csv` + Wikidata player enrichment.
- `database/`: Baseline schema (`schema.sql`) and PostgreSQL migrations (`001_initial.sql`, `002_trades_and_auction.sql`).
- `ml_engine/`: Leakage-free temporal training (`Train <= 2025 / Test 2026`), TreeSHAP explainability, and 10-franchise compatibility engine.

## Setup Instructions

### 1. Environment Configuration
Copy `backend/.env.example` to `backend/.env` and configure `DATABASE_URL` (PostgreSQL or SQLite) and optional `CRICKET_API_KEY`.

### 2. Backend & ML Pipeline
```powershell
python ml_engine/train.py
uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

### 3. Frontend
```powershell
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` (Vite proxies `/api` and `/ws` to `http://127.0.0.1:8000`).

### 4. Tests & Build
```powershell
pytest tests/ -v
cd frontend && npm run build
```
