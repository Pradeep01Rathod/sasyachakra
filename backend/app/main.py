
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware

from sqlalchemy.exc import SQLAlchemyError

from app.core.config import settings

from app.core.database import (
    engine,
    init_db,
    test_connection
)

from app.api.farmers import router as farmers_router
from app.api.fields import router as fields_router
from app.api.resources import router as resources_router
from app.api.buyers import router as buyers_router
from app.api.satellite import router as satellite_router


@asynccontextmanager
async def lifespan(app: FastAPI):

    test_connection()
    init_db()

    print("Sasyachakra Supabase connected")
    print("Database tables initialized")
    print("Farmer management module ready")
    print("Agricultural field module ready")
    print("Machinery management module ready")
    print("Biomass buyer module ready")
    print("NASA FIRMS satellite module ready")

    try:

        yield

    finally:

        engine.dispose()


app = FastAPI(

    title=f"{settings.PROJECT_NAME} API",

    description=settings.DESCRIPTION,

    version=settings.VERSION,

    lifespan=lifespan

)


app.add_middleware(

    CORSMiddleware,

    allow_origins=settings.CORS_ORIGINS,

    allow_credentials=True,

    allow_methods=["*"],

    allow_headers=["*"]

)


app.include_router(
    farmers_router,
    prefix=settings.API_PREFIX
)

app.include_router(
    fields_router,
    prefix=settings.API_PREFIX
)

app.include_router(
    resources_router,
    prefix=settings.API_PREFIX
)

app.include_router(
    buyers_router,
    prefix=settings.API_PREFIX
)

app.include_router(
    satellite_router,
    prefix=settings.API_PREFIX
)


@app.get("/", tags=["System"])
def home():

    return {
        "project": "Sasyachakra",
        "version": settings.VERSION,
        "status": "active",
        "database": "Supabase PostgreSQL",
        "message": "Backend running successfully",
        "modules": [
            "farmers",
            "fields",
            "resources",
            "buyers",
            "satellite"
        ]
    }


@app.get("/api/health", tags=["System"])
def health_check():

    try:

        test_connection()

        return {
            "status": "healthy",
            "service": "Sasyachakra Backend",
            "database": "Supabase PostgreSQL",
            "connection": "successful"
        }

    except SQLAlchemyError:

        raise HTTPException(
            status_code=503,
            detail="Database connection failed"
        )
