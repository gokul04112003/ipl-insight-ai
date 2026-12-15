from datetime import datetime, timezone
from typing import Any, Dict, List, Tuple

from sqlalchemy.orm import Session

from app.data_ingestion.fetch_ipl_data import ACTIVE_FRANCHISES
from app.models.db_models import (
    PlayerModel,
    PlayerTransactionModel,
    SquadSnapshotModel,
)
from app.services.trade_service import TradeService
from app.utils.logger import get_logger

logger = get_logger(__name__)

IPL_2027_SOURCE = "Official IPL 2027 Trade & Retention Window"
IPL_2027_TX_DATE = "2026-12-15"

# Players involved in IPL 2027 trades or releases who have not yet appeared in Cricsheet IPL matches
IPL_2027_MISSING_PLAYERS: List[Dict[str, Any]] = [
    {"name": "Jack Edwards", "role": "All-Rounder", "nationality": "Australia", "base_price_cr": 1.5, "init_team": "SRH"},
    {"name": "Dian Forrester", "role": "All-Rounder", "nationality": "South Africa", "base_price_cr": 0.5, "init_team": "CSK"},
    {"name": "Zak Foulkes", "role": "All-Rounder", "nationality": "New Zealand", "base_price_cr": 0.75, "init_team": "CSK"},
    {"name": "Macneil Noronha", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "CSK"},
    {"name": "Atharva Ankolekar", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "MI"},
    {"name": "Mohammed Izhar", "role": "Bowler", "nationality": "India", "base_price_cr": 0.5, "init_team": "MI"},
    {"name": "Mayank Rawat", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "MI"},
    {"name": "Ruchit Ahir", "role": "Batter", "nationality": "India", "base_price_cr": 0.5, "init_team": "MI"},
    {"name": "Vihaan Malhotra", "role": "Batter", "nationality": "India", "base_price_cr": 0.5, "init_team": "RCB"},
    {"name": "Satvik Deswal", "role": "Bowler", "nationality": "India", "base_price_cr": 0.5, "init_team": "RCB"},
    {"name": "Mangesh Yadav", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "RCB"},
    {"name": "Daksh Kamra", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "KKR"},
    {"name": "Luvnith Sisodia", "role": "Batter", "nationality": "India", "base_price_cr": 0.5, "init_team": "KKR"},
    {"name": "Amit Kumar", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "SRH"},
    {"name": "Onkar Tarmale", "role": "Bowler", "nationality": "India", "base_price_cr": 0.5, "init_team": "SRH"},
    {"name": "RS Ambrish", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "SRH"},
    {"name": "Ajay Mandal", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "DC"},
    {"name": "Rehan Ahmed", "role": "All-Rounder", "nationality": "England", "base_price_cr": 1.0, "init_team": "DC"},
    {"name": "Emanjot Chahal", "role": "All-Rounder", "nationality": "India", "base_price_cr": 0.5, "init_team": "RR"},
    {"name": "Pyla Avinash", "role": "Batter", "nationality": "India", "base_price_cr": 0.5, "init_team": "PBKS"},
    {"name": "Vishal Nishad", "role": "Bowler", "nationality": "India", "base_price_cr": 0.5, "init_team": "PBKS"},
    {"name": "Connor Esterhuizen", "role": "Batter", "nationality": "South Africa", "base_price_cr": 0.5, "init_team": "GT"},
    {"name": "Prithviraj Yarra", "role": "Bowler", "nationality": "India", "base_price_cr": 0.5, "init_team": "GT"},
    {"name": "Naman Tiwari", "role": "Bowler", "nationality": "India", "base_price_cr": 0.5, "init_team": "LSG"},
]

# Retained squad members already in Cricsheet DB who had 0 matches in IPL 2026
IPL_2027_SQUAD_ADDITIONS: List[Tuple[str, str]] = [
    ("s-gopal", "CSK"),
    ("pp-shaw", "DC"),
    ("t-banton", "GT"),
    ("j-yadav", "GT"),
]

# Complete IPL 2027 pre-auction player trades: (player_id, display_name, prev_team, new_team, notes)
IPL_2027_TRADES: List[Tuple[str, str, str, str, str]] = [
    ("hh-pandya", "Hardik Pandya", "MI", "PBKS", "IPL 2027 Trade: MI -> PBKS (₹18.00 Cr)"),
    ("arshdeep-singh", "Arshdeep Singh", "PBKS", "MI", "IPL 2027 Trade: PBKS -> MI (₹18.00 Cr)"),
    ("rr-pant", "Rishabh Pant", "LSG", "DC", "IPL 2027 Trade: LSG -> DC (₹15.00 Cr)"),
    ("kuldeep-yadav", "Kuldeep Yadav", "DC", "LSG", "IPL 2027 Trade: DC -> LSG (₹13.50 Cr)"),
    ("ls-livingstone", "Liam Livingstone", "SRH", "CSK", "IPL 2027 Trade: SRH -> CSK (₹6.00 Cr)"),
    ("jack-edwards", "Jack Edwards", "SRH", "CSK", "IPL 2027 Trade: SRH -> CSK (₹3.00 Cr)"),
    ("kk-ahmed", "Khaleel Ahmed", "CSK", "SRH", "IPL 2027 Trade: CSK -> SRH (₹4.80 Cr)"),
    ("nt-ellis", "Nathan Ellis", "CSK", "SRH", "IPL 2027 Trade: CSK -> SRH (₹2.00 Cr)"),
    ("t-natarajan", "Thangarasu Natarajan", "DC", "SRH", "IPL 2027 Trade: DC -> SRH (₹5.00 Cr)"),
    ("zeeshan-ansari", "Zeeshan Ansari", "SRH", "DC", "IPL 2027 Trade: SRH -> DC (₹0.40 Cr)"),
    ("hv-patel", "Harshal Patel", "SRH", "GT", "IPL 2027 Trade: SRH -> GT (₹4.00 Cr)"),
    ("mohammed-shami", "Mohammed Shami", "LSG", "RR", "IPL 2027 Trade: LSG -> RR (₹8.00 Cr)"),
    ("m-siddharth", "M Siddharth", "LSG", "RR", "IPL 2027 Trade: LSG -> RR"),
    ("sm-curran", "Sam Curran", "RR", "LSG", "IPL 2027 Trade: RR -> LSG (₹2.40 Cr)"),
    ("suryansh-shedge", "Suryansh Shedge", "PBKS", "GT", "IPL 2027 Trade: PBKS -> GT (₹1.00 Cr)"),
    ("gurnoor-brar", "Gurnoor Brar", "GT", "PBKS", "IPL 2027 Trade: GT -> PBKS (₹1.30 Cr)"),
]

# Complete IPL 2027 official released players (89 across 10 franchises):
# (player_id, display_name, releasing_team, notes)
IPL_2027_RELEASES: List[Tuple[str, str, str, str]] = [
    # CSK (11)
    ("ms-dhoni", "MS Dhoni", "CSK", "Retired from IPL playing squad ahead of IPL 2027; transitioned to CSK mentor."),
    ("pr-veer", "Prashant Veer", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("sh-johnson", "Spencer Johnson", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("mj-henry", "Matt Henry", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("mw-short", "Matthew Short", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("akash-madhwal", "Akash Madhwal", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("aman-hakim-khan", "Aman Khan", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("k-yadav", "Kuldip Yadav", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("zak-foulkes", "Zak Foulkes", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("macneil-noronha", "Macneil Noronha", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    ("dian-forrester", "Dian Forrester", "CSK", "Released by CSK ahead of IPL 2027 mini-auction."),
    # MI (13)
    ("ta-boult", "Trent Boult", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("dl-chahar", "Deepak Chahar", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("am-ghazanfar", "Allah Mohammad Ghazanfar", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("mk-lomror", "Mahipal Lomror", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("m-markande", "Mayank Markande", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("ka-maharaj", "Keshav Maharaj", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("atharva-ankolekar", "Atharva Ankolekar", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("r-minz", "Robin Minz", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("dv-malewar", "Danish Malewar", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("mayank-rawat", "Mayank Rawat", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("krish-bhagat", "Krish Bhagat", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("mohammed-izhar", "Mohammed Izhar", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    ("ruchit-ahir", "Ruchit Ahir", "MI", "Released by MI ahead of IPL 2027 mini-auction."),
    # RCB (6)
    ("jg-bethell", "Jacob Bethell", "RCB", "Released by RCB ahead of IPL 2027 mini-auction."),
    ("mangesh-yadav", "Mangesh Yadav", "RCB", "Released by RCB ahead of IPL 2027 mini-auction."),
    ("rj-gleeson", "Richard Gleeson", "RCB", "Released by RCB ahead of IPL 2027 mini-auction."),
    ("swapnil-singh", "Swapnil Singh", "RCB", "Released by RCB ahead of IPL 2027 mini-auction."),
    ("vihaan-malhotra", "Vihaan Malhotra", "RCB", "Released by RCB ahead of IPL 2027 mini-auction."),
    ("satvik-deswal", "Satvik Deswal", "RCB", "Released by RCB ahead of IPL 2027 mini-auction."),
    # KKR (12)
    ("am-rahane", "Ajinkya Rahane", "KKR", "Retired / released by KKR ahead of IPL 2027 mini-auction."),
    ("akash-deep", "Akash Deep", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("b-muzarabani", "Blessing Muzarabani", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("daksh-kamra", "Daksh Kamra", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("luvnith-sisodia", "Luvnith Sisodia", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("m-pathirana", "Matheesha Pathirana", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("mustafizur-rahman", "Mustafizur Rahman", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("navdeep-saini", "Navdeep Saini", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("r-ravindra", "Rachin Ravindra", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("ra-tripathi", "Rahul Tripathi", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("t-dahiya", "Tejasvi Singh", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    ("umran-malik", "Umran Malik", "KKR", "Released by KKR ahead of IPL 2027 mini-auction."),
    # SRH (10)
    ("tm-head", "Travis Head", "SRH", "Released by SRH (skipping IPL 2027 season)."),
    ("jd-unadkat", "Jaydev Unadkat", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("g-coetzee", "Gerald Coetzee", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("d-madushanka", "Dilshan Madushanka", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("da-payne", "David Payne", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("amit-kumar", "Amit Kumar", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("phkd-mendis", "Kamindu Mendis", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("onkar-tarmale", "Onkar Tarmale", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("rs-ambrish", "RS Ambrish", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    ("shivam-mavi", "Shivam Mavi", "SRH", "Released by SRH ahead of IPL 2027 mini-auction."),
    # DC (9)
    ("ma-starc", "Mitchell Starc", "DC", "Released by DC (skipping IPL 2027 season)."),
    ("n-rana", "Nitish Rana", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    ("abishek-porel", "Abishek Porel", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    ("p-nissanka", "Pathum Nissanka", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    ("kk-nair", "Karun Nair", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    ("pvd-chameera", "Dushmantha Chameera", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    ("ajay-mandal", "Ajay Mandal", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    ("su-parakh", "Sahil Parakh", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    ("rehan-ahmed", "Rehan Ahmed", "DC", "Released by DC ahead of IPL 2027 mini-auction."),
    # RR (9)
    ("so-hetmyer", "Shimron Hetmyer", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("af-milne", "Adam Milne", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("emanjot-chahal", "Emanjot Chahal", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("kr-sen", "Kuldeep Sen", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("kt-maphaka", "Kwena Maphaka", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("ravi-singh", "Ravi Singh", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("tu-deshpande", "Tushar Deshpande", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("v-puthur", "Vignesh Puthur", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    ("yudhvir-singh", "Yudhvir Singh Charak", "RR", "Released by RR ahead of IPL 2027 mini-auction."),
    # PBKS (6)
    ("n-wadhera", "Nehal Wadhera", "PBKS", "Released by PBKS ahead of IPL 2027 mini-auction."),
    ("lh-ferguson", "Lockie Ferguson", "PBKS", "Released by PBKS ahead of IPL 2027 mini-auction."),
    ("pyla-avinash", "Pyla Avinash", "PBKS", "Released by PBKS ahead of IPL 2027 mini-auction."),
    ("mj-owen", "Mitchell Owen", "PBKS", "Released by PBKS ahead of IPL 2027 mini-auction."),
    ("p-dubey", "Praveen Dubey", "PBKS", "Released by PBKS ahead of IPL 2027 mini-auction."),
    ("vishal-nishad", "Vishal Nishad", "PBKS", "Released by PBKS ahead of IPL 2027 mini-auction."),
    # GT (6)
    ("m-shahrukh-khan", "Shahrukh Khan", "GT", "Released by GT ahead of IPL 2027 mini-auction."),
    ("i-sharma", "Ishant Sharma", "GT", "Released by GT ahead of IPL 2027 mini-auction."),
    ("l-wood", "Luke Wood", "GT", "Released by GT ahead of IPL 2027 mini-auction."),
    ("k-khejroliya", "Kulwant Khejroliya", "GT", "Released by GT ahead of IPL 2027 mini-auction."),
    ("connor-esterhuizen", "Connor Esterhuizen", "GT", "Released by GT ahead of IPL 2027 mini-auction."),
    ("prithviraj-yarra", "Prithviraj Yarra", "GT", "Released by GT ahead of IPL 2027 mini-auction."),
    # LSG (7)
    ("avesh-khan", "Avesh Khan", "LSG", "Released by LSG ahead of IPL 2027 mini-auction."),
    ("pwh-de-silva", "Wanindu Hasaranga", "LSG", "Released by LSG ahead of IPL 2027 mini-auction."),
    ("a-nortje", "Anrich Nortje", "LSG", "Released by LSG ahead of IPL 2027 mini-auction."),
    ("mp-breetzke", "Matthew Breetzke", "LSG", "Released by LSG ahead of IPL 2027 mini-auction."),
    ("gf-linde", "George Linde", "LSG", "Released by LSG ahead of IPL 2027 mini-auction."),
    ("naman-tiwari", "Naman Tiwari", "LSG", "Released by LSG ahead of IPL 2027 mini-auction."),
    ("himmat-singh", "Himmat Singh", "LSG", "Released by LSG ahead of IPL 2027 mini-auction."),
]


def _upsert_tx(
    db: Session,
    svc: TradeService,
    player: PlayerModel,
    display_name: str,
    prev_team: str,
    new_team: str,
    tx_type: str,
    notes: str,
    now_iso: str,
) -> bool:
    """
    Ensures a confirmed transaction row exists and matches current IPL 2027 state,
    applying the atomic squad transfer without creating duplicate rows.
    """
    if display_name and (not player.full_name or player.full_name == player.name):
        if len(display_name) > len(player.full_name or ""):
            player.full_name = display_name
            combined_norm = f"{player.name} {display_name}".strip().lower()
            player.normalized_name = combined_norm

    existing = (
        db.query(PlayerTransactionModel)
        .filter(
            PlayerTransactionModel.player_id == player.player_id,
            PlayerTransactionModel.transaction_date == IPL_2027_TX_DATE,
            PlayerTransactionModel.transaction_type == tx_type,
            PlayerTransactionModel.new_team == new_team,
            PlayerTransactionModel.transaction_status == "confirmed",
        )
        .order_by(PlayerTransactionModel.id.asc())
        .all()
    )

    created_new = False
    if existing:
        primary = existing[0]
        if primary.previous_team != prev_team:
            primary.previous_team = prev_team
        if display_name and primary.player_name != display_name:
            primary.player_name = display_name
        primary.source = IPL_2027_SOURCE
        primary.notes = notes
        for extra in existing[1:]:
            db.delete(extra)
    else:
        db.add(
            PlayerTransactionModel(
                player_id=player.player_id,
                player_name=display_name or player.full_name or player.name,
                previous_team=prev_team,
                new_team=new_team,
                transaction_type=tx_type,
                transaction_date=IPL_2027_TX_DATE,
                transaction_status="confirmed",
                source=IPL_2027_SOURCE,
                notes=notes,
                created_at=now_iso,
            )
        )
        created_new = True

    svc._apply_transfer_atomic(
        player=player,
        new_team=new_team,
        transaction_type=tx_type,
        source=IPL_2027_SOURCE,
    )
    return created_new


def apply_ipl_2027_updates(db: Session) -> Dict[str, Any]:
    """
    Idempotently registers missing IPL 2027 players and synchronizes all official
    IPL 2027 trades and releases into Team Intelligence and player rosters.
    """
    svc = TradeService(db)
    now_iso = datetime.now(timezone.utc).isoformat()

    # Remove accidental same-team self-release artifact from prior manual entry if present
    self_release = (
        db.query(PlayerTransactionModel)
        .filter(
            PlayerTransactionModel.transaction_date == IPL_2027_TX_DATE,
            PlayerTransactionModel.previous_team == PlayerTransactionModel.new_team,
        )
        .all()
    )
    for bad in self_release:
        db.delete(bad)

    players_added = 0
    for spec in IPL_2027_MISSING_PLAYERS:
        res = svc.register_player(
            name=spec["name"],
            role=spec["role"],
            nationality=spec["nationality"],
            team_code=spec["init_team"],
            transaction_type="Retained",
            base_price_cr=spec["base_price_cr"],
            source=IPL_2027_SOURCE,
            notes=f"Added for IPL 2027 squad & trade/release tracking ({spec['init_team']}).",
        )
        if res["created"]:
            players_added += 1

    squads_added = 0
    for pid, team_code in IPL_2027_SQUAD_ADDITIONS:
        p = db.query(PlayerModel).filter(PlayerModel.player_id == pid).first()
        if p and team_code in ACTIVE_FRANCHISES:
            has_snap = (
                db.query(SquadSnapshotModel)
                .filter(
                    SquadSnapshotModel.player_id == pid,
                    SquadSnapshotModel.team_code == team_code,
                )
                .first()
            )
            if not has_snap:
                svc._apply_transfer_atomic(
                    player=p,
                    new_team=team_code,
                    transaction_type="Retained",
                    source=IPL_2027_SOURCE,
                )
                squads_added += 1

    trades_recorded = 0
    for pid, display_name, prev_team, new_team, notes in IPL_2027_TRADES:
        p = db.query(PlayerModel).filter(PlayerModel.player_id == pid).first()
        if p and _upsert_tx(db, svc, p, display_name, prev_team, new_team, "Trade", notes, now_iso):
            trades_recorded += 1

    releases_recorded = 0
    for pid, display_name, prev_team, notes in IPL_2027_RELEASES:
        p = db.query(PlayerModel).filter(PlayerModel.player_id == pid).first()
        if p and _upsert_tx(db, svc, p, display_name, prev_team, "FREE_AGENT", "Release", notes, now_iso):
            releases_recorded += 1

    db.commit()
    return {
        "players_added": players_added,
        "squads_added": squads_added,
        "trades_added": trades_recorded,
        "releases_added": releases_recorded,
        "total_trades_catalog": len(IPL_2027_TRADES),
        "total_releases_catalog": len(IPL_2027_RELEASES),
        "timestamp": now_iso,
    }
