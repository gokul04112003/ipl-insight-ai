import io
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List, Tuple

import httpx
import pandas as pd

from app.core.config import ML_ENGINE_DIR, settings
from app.utils.logger import get_logger

logger = get_logger(__name__)

RAW_DIR = ML_ENGINE_DIR / "data" / "raw"
RAW_ZIP_PATH = RAW_DIR / "ipl_male_csv2.zip"
FALLBACK_URLS = [
    settings.CRICSHEET_IPL_URL,
    "https://cricsheet.org/downloads/ipl_csv2.zip",
]

FRANCHISE_NORMALIZATION: Dict[str, str] = {
    "Chennai Super Kings": "CSK",
    "Mumbai Indians": "MI",
    "Royal Challengers Bangalore": "RCB",
    "Royal Challengers Bengaluru": "RCB",
    "Kolkata Knight Riders": "KKR",
    "Sunrisers Hyderabad": "SRH",
    "Deccan Chargers": "SRH",
    "Rajasthan Royals": "RR",
    "Delhi Daredevils": "DC",
    "Delhi Capitals": "DC",
    "Kings XI Punjab": "PBKS",
    "Punjab Kings": "PBKS",
    "Gujarat Titans": "GT",
    "Lucknow Super Giants": "LSG",
    "Gujarat Lions": "GL",
    "Rising Pune Supergiant": "RPS",
    "Rising Pune Supergiants": "RPS",
    "Pune Warriors": "PWI",
    "Kochi Tuskers Kerala": "KTK",
}

ACTIVE_FRANCHISES = {
    "CSK": "Chennai Super Kings",
    "MI": "Mumbai Indians",
    "RCB": "Royal Challengers Bengaluru",
    "KKR": "Kolkata Knight Riders",
    "SRH": "Sunrisers Hyderabad",
    "RR": "Rajasthan Royals",
    "DC": "Delhi Capitals",
    "PBKS": "Punjab Kings",
    "GT": "Gujarat Titans",
    "LSG": "Lucknow Super Giants",
}


def normalize_team_code(team_name: str) -> str:
    if not isinstance(team_name, str):
        return "IPL"
    cleaned = team_name.strip()
    return FRANCHISE_NORMALIZATION.get(cleaned, cleaned[:4].upper())


def normalize_season(raw_season: str) -> str:
    s = str(raw_season).strip()
    if "/" in s:
        # e.g., 2007/08 -> 2008, 2009/10 -> 2010, 2020/21 -> 2020
        parts = s.split("/")
        if parts[0] == "2007":
            return "2008"
        if parts[0] == "2009":
            return "2010"
        return parts[0]
    return s


def download_cricsheet_zip(force: bool = False, timeout_s: float = 60.0) -> Path:
    """Downloads the Cricsheet IPL CSV2 zip archive if missing or forced."""
    RAW_DIR.mkdir(parents=True, exist_ok=True)
    if RAW_ZIP_PATH.exists() and not force and RAW_ZIP_PATH.stat().st_size > 100_000:
        logger.info("Using cached Cricsheet archive at %s", RAW_ZIP_PATH)
        return RAW_ZIP_PATH

    last_err: Exception | None = None
    for url in FALLBACK_URLS:
        try:
            logger.info("Downloading Cricsheet IPL dataset from %s ...", url)
            with httpx.Client(follow_redirects=True, timeout=timeout_s) as client:
                resp = client.get(url)
                resp.raise_for_status()
                RAW_ZIP_PATH.write_bytes(resp.content)
                logger.info(
                    "Downloaded Cricsheet IPL archive (%.2f MB)",
                    len(resp.content) / (1024 * 1024),
                )
                return RAW_ZIP_PATH
        except Exception as exc:
            last_err = exc
            logger.warning("Failed downloading from %s: %s", url, exc)

    if RAW_ZIP_PATH.exists():
        logger.warning("Falling back to cached archive after network failure: %s", last_err)
        return RAW_ZIP_PATH

    raise RuntimeError(f"Unable to fetch Cricsheet IPL dataset: {last_err}")


def parse_cricsheet_archive(zip_path: Path) -> Tuple[pd.DataFrame, pd.DataFrame, dict]:
    """
    Parses Cricsheet CSV2 archive into (deliveries_df, roster_appearances_df, metadata).
    Detects and eliminates duplicate deliveries and normalizes franchise & season labels.
    """
    deliveries_frames: List[pd.DataFrame] = []
    roster_rows: List[dict] = []

    with zipfile.ZipFile(zip_path, "r") as zf:
        names = zf.namelist()
        has_all_matches = "all_matches.csv" in names

        if has_all_matches:
            with zf.open("all_matches.csv") as fh:
                deliveries_frames.append(pd.read_csv(fh, low_memory=False))

        for member in names:
            if member.endswith("_info.csv"):
                match_id = member.replace("_info.csv", "")
                with zf.open(member) as fh:
                    text = io.TextIOWrapper(fh, encoding="utf-8", errors="replace")
                    season_val = ""
                    date_val = ""
                    players: List[Tuple[str, str]] = []
                    for line in text:
                        parts = [p.strip().strip('"') for p in line.strip().split(",")]
                        if len(parts) >= 3 and parts[0] == "info":
                            if parts[1] == "season":
                                season_val = normalize_season(parts[2])
                            elif parts[1] == "date" and not date_val:
                                date_val = parts[2]
                            elif parts[1] == "player" and len(parts) >= 4:
                                players.append((parts[2], parts[3]))
                    for team_name, player_name in players:
                        roster_rows.append(
                            {
                                "match_id": str(match_id),
                                "season": season_val,
                                "match_date": date_val,
                                "team_code": normalize_team_code(team_name),
                                "player_name": " ".join(player_name.split()),
                            }
                        )
            elif not has_all_matches and member.endswith(".csv") and not member.endswith("_info.csv"):
                with zf.open(member) as fh:
                    deliveries_frames.append(pd.read_csv(fh, low_memory=False))

    if not deliveries_frames:
        raise ValueError("No delivery CSV data found inside Cricsheet archive.")

    raw_df = pd.concat(deliveries_frames, ignore_index=True)
    initial_rows = len(raw_df)

    # Deduplicate deliveries by match_id, innings, ball, striker, bowler
    dedup_cols = [c for c in ["match_id", "innings", "ball", "striker", "bowler"] if c in raw_df.columns]
    if dedup_cols:
        raw_df = raw_df.drop_duplicates(subset=dedup_cols, keep="first").copy()
    duplicates_removed = initial_rows - len(raw_df)

    raw_df["season"] = raw_df["season"].apply(normalize_season)
    raw_df["batting_team_code"] = raw_df["batting_team"].apply(normalize_team_code)
    raw_df["bowling_team_code"] = raw_df["bowling_team"].apply(normalize_team_code)

    for col in ["striker", "non_striker", "bowler", "player_dismissed"]:
        if col in raw_df.columns:
            raw_df[col] = raw_df[col].fillna("").astype(str).apply(lambda s: " ".join(s.split()))

    roster_df = pd.DataFrame(roster_rows)
    if not roster_df.empty:
        roster_df = roster_df.drop_duplicates(subset=["match_id", "team_code", "player_name"])

    meta = {
        "source": "Cricsheet IPL Male CSV2 (cricsheet.org)",
        "fetched_at": datetime.now(timezone.utc).isoformat(),
        "raw_deliveries": int(initial_rows),
        "clean_deliveries": int(len(raw_df)),
        "duplicates_resolved": int(duplicates_removed),
        "matches_count": int(raw_df["match_id"].nunique()),
    }
    return raw_df, roster_df, meta
