
from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.core.config import settings


# Supabase PostgreSQL connection
engine = create_engine(
    settings.DATABASE_URL,
    pool_pre_ping=True,
    pool_size=3,
    max_overflow=2,
    pool_recycle=300,
    connect_args={
        "connect_timeout": 10
    }
)


# Database session configuration
SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False
)


# Base class for database models
class Base(DeclarativeBase):
    pass


# Database dependency
def get_db():
    db = SessionLocal()

    try:
        yield db

    finally:
        db.close()


# Test Supabase connection
def test_connection():

    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))

    return True


# Initialize database tables
def init_db():

    import app.models

    with engine.begin() as connection:

        Base.metadata.create_all(bind=connection)

        for table in Base.metadata.sorted_tables:

            table_name = (
                engine.dialect.identifier_preparer
                .format_table(table)
            )

            connection.execute(
                text(
                    f"ALTER TABLE {table_name} "
                    "ENABLE ROW LEVEL SECURITY"
                )
            )
