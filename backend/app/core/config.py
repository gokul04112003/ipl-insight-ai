from pathlib import Path
from typing import List
from pydantic_settings import BaseSettings, SettingsConfigDict


ROOT_DIR = Path(__file__).resolve().parents[3]
ML_ENGINE_DIR = ROOT_DIR / "ml_engine"
DATABASE_SCHEMA_PATH = ROOT_DIR / "database" / "schema.sql"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(ROOT_DIR / "backend" / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "IPL INSIGHT AI"
    APP_ENV: str = "development"
    LOG_LEVEL: str = "INFO"
    DATABASE_URL: str = f"sqlite:///{(ROOT_DIR / 'ipl_insight.db').as_posix()}"
    CORS_ORIGINS: str = "http://localhost:5173,http://127.0.0.1:5173"
    CORS_ORIGIN_REGEX: str = ""
    CRICKET_API_KEY: str = ""
    CRICKET_API_BASE_URL: str = "https://api.cricapi.com/v1"
    CRICSHEET_IPL_URL: str = "https://cricsheet.org/downloads/ipl_male_csv2.zip"
    CRICKET_DATA_PROVIDER: str = "cricsheet"
    AUTO_SYNC_INTERVAL_HOURS: int = 24
    API_AUTH_TOKEN: str = ""
    ADMIN_USERNAME: str = ""
    ADMIN_PASSWORD: str = ""

    @property
    def normalized_database_url(self) -> str:
        raw = (self.DATABASE_URL or "").strip()
        if raw.startswith("postgres://"):
            return "postgresql+psycopg2://" + raw[len("postgres://") :]
        if raw.startswith("postgresql://"):
            return "postgresql+psycopg2://" + raw[len("postgresql://") :]
        return raw

    @property
    def cors_origin_list(self) -> List[str]:
        return [
            origin.strip().rstrip("/")
            for origin in self.CORS_ORIGINS.split(",")
            if origin.strip()
        ]


settings = Settings()
