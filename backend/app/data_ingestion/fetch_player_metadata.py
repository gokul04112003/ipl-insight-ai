from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, List

import httpx
import pandas as pd

from app.core.config import ML_ENGINE_DIR
from app.utils.logger import get_logger

logger = get_logger(__name__)

PEOPLE_CSV_PATH = ML_ENGINE_DIR / "data" / "raw" / "people.csv"
METADATA_CSV_PATH = ML_ENGINE_DIR / "data" / "processed" / "player_metadata.csv"
PEOPLE_URL = "https://cricsheet.org/register/people.csv"
WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"


def _compute_age(dob_str: str) -> int | None:
    if not dob_str or not isinstance(dob_str, str):
        return None
    try:
        dob_year = int(dob_str[:4])
        dob_month = int(dob_str[5:7])
        dob_day = int(dob_str[8:10])
        now = datetime.now(timezone.utc)
        age = now.year - dob_year - ((now.month, now.day) < (dob_month, dob_day))
        if 14 <= age <= 65:
            return age
    except Exception:
        return None
    return None


def download_people_registry(force: bool = False) -> Path | None:
    PEOPLE_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    if PEOPLE_CSV_PATH.exists() and not force and PEOPLE_CSV_PATH.stat().st_size > 100_000:
        return PEOPLE_CSV_PATH
    try:
        logger.info("Downloading Cricsheet people registry...")
        with httpx.Client(follow_redirects=True, timeout=45.0) as client:
            resp = client.get(PEOPLE_URL)
            resp.raise_for_status()
            PEOPLE_CSV_PATH.write_bytes(resp.content)
            logger.info("Cached Cricsheet people.csv (%.2f MB)", len(resp.content) / (1024 * 1024))
            return PEOPLE_CSV_PATH
    except Exception as exc:
        logger.warning("Could not download Cricsheet people.csv: %s", exc)
        return PEOPLE_CSV_PATH if PEOPLE_CSV_PATH.exists() else None


def fetch_wikidata_batch(cricinfo_ids: List[str]) -> Dict[str, dict]:
    if not cricinfo_ids:
        return {}
    values_clause = " ".join(f'"{cid}"' for cid in cricinfo_ids)
    query = (
        "SELECT ?cid ?itemLabel ?countryLabel ?dob ?img WHERE { "
        f"VALUES ?cid {{ {values_clause} }} "
        "?item wdt:P2697 ?cid . "
        "OPTIONAL { ?item wdt:P27 ?country . } "
        "OPTIONAL { ?item wdt:P569 ?dob . } "
        "OPTIONAL { ?item wdt:P18 ?img . } "
        'SERVICE wikibase:label { bd:serviceParam wikibase:language "en". } '
        "}"
    )
    results: Dict[str, dict] = {}
    try:
        with httpx.Client(timeout=25.0) as client:
            resp = client.post(
                WIKIDATA_SPARQL_URL,
                data={"query": query},
                headers={
                    "Accept": "application/sparql-results+json",
                    "User-Agent": "IPL-Insight-AI/2.0 (cricket-analytics)",
                },
            )
            resp.raise_for_status()
            bindings = resp.json().get("results", {}).get("bindings", [])
            for b in bindings:
                cid = b.get("cid", {}).get("value", "").strip()
                if not cid:
                    continue
                label = b.get("itemLabel", {}).get("value", "").strip()
                country = b.get("countryLabel", {}).get("value", "").strip()
                dob = b.get("dob", {}).get("value", "").strip()
                img = b.get("img", {}).get("value", "").strip()
                # Prefer entries that resolve real human label rather than Q-IDs
                if label.startswith("Q") and label[1:].isdigit():
                    label = ""
                if country.startswith("Q") and country[1:].isdigit():
                    country = ""
                existing = results.get(cid, {})
                results[cid] = {
                    "full_name": label or existing.get("full_name", ""),
                    "nationality": country or existing.get("nationality", ""),
                    "dob": dob or existing.get("dob", ""),
                    "image_url": img or existing.get("image_url", ""),
                }
    except Exception as exc:
        logger.warning("Wikidata enrichment batch skipped: %s", exc)
    return results


def enrich_player_metadata(career_df: pd.DataFrame, force: bool = False) -> pd.DataFrame:
    """
    Enriches player career records with verified full names, nationalities, and ages
    using Cricsheet people.csv + Wikidata Cricinfo IDs (cached locally).
    """
    METADATA_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    if METADATA_CSV_PATH.exists() and not force:
        cached = pd.read_csv(METADATA_CSV_PATH)
        if not cached.empty and len(cached) >= len(career_df) * 0.8:
            return cached

    people_path = download_people_registry(force=force)
    cricinfo_by_name: Dict[str, str] = {}
    if people_path and people_path.exists():
        try:
            pdf = pd.read_csv(people_path, usecols=["name", "unique_name", "key_cricinfo"], low_memory=False)
            pdf = pdf.dropna(subset=["key_cricinfo"])
            for _, row in pdf.iterrows():
                cid_raw = str(row["key_cricinfo"]).strip()
                if cid_raw.endswith(".0"):
                    cid_raw = cid_raw[:-2]
                if not cid_raw.isdigit():
                    continue
                uname = str(row.get("unique_name", "")).strip()
                pname = str(row.get("name", "")).strip()
                if uname:
                    cricinfo_by_name[uname] = cid_raw
                if pname and pname not in cricinfo_by_name:
                    cricinfo_by_name[pname] = cid_raw
        except Exception as exc:
            logger.warning("Could not parse people.csv: %s", exc)

    unique_cids = list({cricinfo_by_name[n] for n in career_df["name"] if n in cricinfo_by_name})
    wikidata_map: Dict[str, dict] = {}
    chunk_size = 150
    for i in range(0, len(unique_cids), chunk_size):
        chunk = unique_cids[i : i + chunk_size]
        wikidata_map.update(fetch_wikidata_batch(chunk))

    rows = []
    for _, row in career_df.iterrows():
        pid = str(row["player_id"])
        name = str(row["name"])
        cid = cricinfo_by_name.get(name, "")
        meta = wikidata_map.get(cid, {})
        full_name = meta.get("full_name") or name
        nationality = meta.get("nationality") or "India"
        # Clean common Wikidata country strings
        if nationality == "Kingdom of the Netherlands":
            nationality = "Netherlands"
        elif nationality == "United Kingdom":
            nationality = "England"
        is_overseas = 0 if nationality.lower() in {"india", ""} else 1
        age = _compute_age(meta.get("dob", ""))

        rows.append(
            {
                "player_id": pid,
                "name": name,
                "full_name": full_name,
                "nationality": nationality,
                "is_overseas": is_overseas,
                "age": age if age is not None else "",
                "cricinfo_id": cid,
                "image_url": meta.get("image_url", ""),
            }
        )

    meta_df = pd.DataFrame(rows)
    meta_df.to_csv(METADATA_CSV_PATH, index=False)
    logger.info("Saved verified player metadata cache for %d players.", len(meta_df))
    return meta_df
