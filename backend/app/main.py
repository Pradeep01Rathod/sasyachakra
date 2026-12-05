import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.exc import SQLAlchemyError

from app.api.analytics import router as analytics_router
from app.api.buyers import router as buyers_router
from app.api.dashboard import router as dashboard_router
from app.api.farmers import router as farmers_router
from app.api.fields import router as fields_router
from app.api.harvest import router as harvest_router
from app.api.operations import router as operations_router
from app.api.optimization import router as optimization_router
from app.api.rescue import router as rescue_router
from app.api.resources import router as resources_router
from app.api.risk import router as risk_router
from app.api.routing import router as routing_router
from app.api.satellite import router as satellite_router
from app.api.weather import router as weather_router
from app.core.config import settings
from app.core.database import engine, init_db, test_connection

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    test_connection()
    init_db()
    logger.info("Sasyachakra database connection verified and ORM tables ready")
    try:
        yield
    finally:
        engine.dispose()


app = FastAPI(
    title=f"{settings.PROJECT_NAME} API",
    description=settings.DESCRIPTION,
    version=settings.VERSION,
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for router in (
    farmers_router,
    fields_router,
    resources_router,
    buyers_router,
    satellite_router,
    weather_router,
    routing_router,
    harvest_router,
    operations_router,
    risk_router,
    optimization_router,
    rescue_router,
    analytics_router,
    dashboard_router,
):
    app.include_router(router, prefix=settings.API_PREFIX)


@app.get("/", tags=["System"])
def home():
    return {
        "project": "Sasyachakra",
        "tagline": "Every field has a deadline. Every residue has a destination.",
        "version": settings.VERSION,
        "status": "active",
        "database": "Supabase PostgreSQL" if not settings.DATABASE_URL_OVERRIDE else "Configured Database",
        "message": "Backend running successfully",
        "modules": [
            "farmers",
            "fields",
            "resources",
            "buyers",
            "satellite",
            "weather",
            "routing",
            "harvest",
            "operations",
            "risk",
            "optimization",
            "rescue",
            "analytics",
            "dashboard",
        ],
    }


@app.get("/api/health", tags=["System"])
def health_check():
    try:
        test_connection()
        return {
            "status": "healthy",
            "service": "Sasyachakra Backend",
            "database": "Supabase PostgreSQL" if not settings.DATABASE_URL_OVERRIDE else "Configured Database",
            "connection": "successful",
        }
    except SQLAlchemyError:
        raise HTTPException(
            status_code=503,
            detail="Database connection failed",
        ) from None
