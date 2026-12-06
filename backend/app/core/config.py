import logging
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL


BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def configure_logging() -> None:
    logging.basicConfig(
        level=os.getenv("LOG_LEVEL", "INFO").upper(),
        format="%(asctime)s %(levelname)s [%(name)s] %(message)s",
    )


class Settings:
    PROJECT_NAME = "Sasyachakra"
    VERSION = "1.1.0"
    DESCRIPTION = (
        "Intelligent Crop Residue Management "
        "and Automatic Deadline Rescue System"
    )
    API_PREFIX = "/api"

    # Optional direct override (used for isolated automated tests)
    DATABASE_URL_OVERRIDE = os.getenv("DATABASE_URL", "").strip()

    # Supabase PostgreSQL configuration
    DB_HOST = os.getenv("DB_HOST", "")
    DB_PORT = int(os.getenv("DB_PORT", "5432"))
    DB_NAME = os.getenv("DB_NAME", "postgres")
    DB_USER = os.getenv("DB_USER", "")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")

    # External intelligence providers
    NASA_API_KEY = os.getenv("NASA_API_KEY", "")
    OPEN_METEO_BASE_URL = os.getenv(
        "OPEN_METEO_BASE_URL",
        "https://api.open-meteo.com/v1",
    ).rstrip("/")
    OSRM_BASE_URL = os.getenv(
        "OSRM_BASE_URL",
        "https://router.project-osrm.org",
    ).rstrip("/")
    SENTINEL_CLIENT_ID = os.getenv("SENTINEL_CLIENT_ID", "")
    SENTINEL_CLIENT_SECRET = os.getenv("SENTINEL_CLIENT_SECRET", "")

    # Scheduling / optimization defaults
    DEFAULT_HORIZON_HOURS = 24
    DEFAULT_SLOT_MINUTES = 30
    WEATHER_CACHE_TTL_MINUTES = 30

    # React frontend CORS origins
    CORS_ORIGINS = [
    "http://localhost:5173",
    "http://127.0.0.1:5173",
    "https://sasyachakra.vercel.app",
] + [
    origin.strip().rstrip("/")
    for origin in os.getenv("CORS_ORIGINS", "").split(",")
    if origin.strip()
]

    @property
    def DATABASE_URL(self):
        if self.DATABASE_URL_OVERRIDE:
            return self.DATABASE_URL_OVERRIDE

        if not all([self.DB_HOST, self.DB_USER, self.DB_PASSWORD]):
            raise ValueError(
                "Supabase credentials missing. Check .env file."
            )

        return URL.create(
            drivername="postgresql+psycopg",
            username=self.DB_USER,
            password=self.DB_PASSWORD,
            host=self.DB_HOST,
            port=self.DB_PORT,
            database=self.DB_NAME,
            query={"sslmode": "require"},
        )


settings = Settings()
configure_logging()
