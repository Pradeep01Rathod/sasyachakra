
import os
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy.engine import URL


# Backend root directory
BASE_DIR = Path(__file__).resolve().parents[2]

# Load environment variables
load_dotenv(BASE_DIR / ".env")


class Settings:

    # Project configuration
    PROJECT_NAME = "Sasyachakra"
    VERSION = "1.0.0"

    DESCRIPTION = (
        "Intelligent Crop Residue Management "
        "and Deadline Rescue System"
    )

    API_PREFIX = "/api"

    # Supabase PostgreSQL configuration
    DB_HOST = os.getenv("DB_HOST", "")
    DB_PORT = int(os.getenv("DB_PORT", "5432"))
    DB_NAME = os.getenv("DB_NAME", "postgres")
    DB_USER = os.getenv("DB_USER", "")
    DB_PASSWORD = os.getenv("DB_PASSWORD", "")

    # NASA satellite API configuration
    NASA_API_KEY = os.getenv("NASA_API_KEY", "")

    # React frontend connection
    CORS_ORIGINS = [
        "http://localhost:5173",
        "http://127.0.0.1:5173"
    ]

    # Generate PostgreSQL connection URL
    @property
    def DATABASE_URL(self):

        if not all([
            self.DB_HOST,
            self.DB_USER,
            self.DB_PASSWORD
        ]):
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
            query={
                "sslmode": "require"
            }
        )


settings = Settings()
