import asyncio
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import httpx

from app.core.config import settings
from app.database.connection import session_scope
from app.utils.logger import get_logger

logger = get_logger(__name__)


class CricketDataAdapter:
    """
    Configurable online cricket data provider adapter.
    Supports Cricsheet IPL archives + Wikidata registry and optional CricAPI/REST providers
    configured via environment variables (`CRICKET_DATA_PROVIDER`, `CRICKET_API_KEY`).
    Never fabricates player statistics or scraps restricted pages.
    """

    def __init__(
        self,
        provider_name: Optional[str] = None,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
    ):
        self.provider_name = (provider_name or settings.CRICKET_DATA_PROVIDER or "cricsheet").strip().lower()
        self.api_key = (api_key if api_key is not None else settings.CRICKET_API_KEY).strip()
        self.base_url = (base_url or settings.CRICKET_API_BASE_URL).strip().rstrip("/")

    def get_provider_info(self) -> Dict[str, Any]:
        return {
            "provider": self.provider_name,
            "external_api_configured": bool(self.api_key),
            "cricsheet_source": settings.CRICSHEET_IPL_URL,
        }

    async def fetch_external_series_squads(self) -> Optional[Dict[str, Any]]:
        if not self.api_key:
            logger.info("CRICKET_API_KEY not configured; using verified Cricsheet + Wikidata sources.")
            return None
        try:
            async with httpx.AsyncClient(timeout=15.0) as client:
                resp = await client.get(
                    f"{self.base_url}/series",
                    params={"apikey": self.api_key, "search": "Indian Premier League"},
                )
                resp.raise_for_status()
                payload = resp.json()
                data = payload.get("data", [])
                if not isinstance(data, list):
                    logger.warning("Unexpected external Cricket API payload shape; ignoring.")
                    return None
                return {
                    "source": f"External Cricket API ({self.provider_name})",
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "data": data,
                }
        except Exception as exc:
            logger.warning("External Cricket API request failed cleanly: %s", exc)
            return None

    def fetch_external_player_availability(self) -> Dict[str, Dict[str, Any]]:
        """
        Optional synchronous availability check from configured external cricket API.
        Returns empty dict cleanly when unavailable or unconfigured.
        """
        if not self.api_key:
            return {}
        try:
            with httpx.Client(timeout=12.0) as client:
                resp = client.get(
                    f"{self.base_url}/players",
                    params={"apikey": self.api_key, "offset": 0},
                )
                resp.raise_for_status()
                payload = resp.json()
                items = payload.get("data", [])
                out: Dict[str, Dict[str, Any]] = {}
                for item in items:
                    name = str(item.get("name") or "").strip().lower()
                    if not name:
                        continue
                    out[name] = {
                        "country": item.get("country"),
                        "source": f"External Cricket API ({self.provider_name})",
                    }
                return out
        except Exception as exc:
            logger.warning("External player availability lookup skipped: %s", exc)
            return {}


async def fetch_external_cricket_squads() -> Optional[Dict[str, Any]]:
    return await CricketDataAdapter().fetch_external_series_squads()


class ScheduledSyncManager:
    """Manages optional periodic background synchronization without blocking API requests."""

    def __init__(self):
        self._task: Optional[asyncio.Task] = None
        self._next_run_at: Optional[str] = None
        self._last_error: Optional[str] = None

    def start(self) -> None:
        hours = int(getattr(settings, "AUTO_SYNC_INTERVAL_HOURS", 0) or 0)
        if hours <= 0:
            return
        if self._task and not self._task.done():
            return
        try:
            loop = asyncio.get_running_loop()
            self._next_run_at = (datetime.now(timezone.utc) + timedelta(hours=hours)).isoformat()
            self._task = loop.create_task(self._loop(hours))
        except RuntimeError:
            pass

    def stop(self) -> None:
        if self._task and not self._task.done():
            self._task.cancel()
        self._task = None

    def status_snapshot(self) -> Dict[str, Any]:
        hours = int(getattr(settings, "AUTO_SYNC_INTERVAL_HOURS", 0) or 0)
        return {
            "scheduled_sync_enabled": hours > 0,
            "scheduled_interval_hours": hours,
            "next_scheduled_sync": self._next_run_at,
            "last_scheduler_error": self._last_error,
        }

    async def _loop(self, hours: int) -> None:
        from app.data_ingestion.sync_manager import sync_dataset_to_database

        interval_sec = max(3600, hours * 3600)
        try:
            while True:
                await asyncio.sleep(interval_sec)
                try:
                    with session_scope() as db:
                        sync_dataset_to_database(db, download_latest=False, retrain_if_needed=False)
                    self._last_error = None
                except Exception as exc:
                    self._last_error = str(exc)
                    logger.warning("Scheduled sync run encountered error: %s", exc)
                self._next_run_at = (
                    datetime.now(timezone.utc) + timedelta(hours=hours)
                ).isoformat()
        except asyncio.CancelledError:
            pass


scheduled_sync_manager = ScheduledSyncManager()
