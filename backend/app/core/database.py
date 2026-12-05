from sqlalchemy import create_engine, text
from sqlalchemy.orm import DeclarativeBase, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import settings


def create_app_engine(database_url=None):
    url = database_url or settings.DATABASE_URL
    url_str = str(url)

    if url_str.startswith("sqlite"):
        kwargs = {
            "connect_args": {"check_same_thread": False},
        }
        if ":memory:" in url_str or url_str == "sqlite://":
            kwargs["poolclass"] = StaticPool
        return create_engine(url, **kwargs)

    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=3,
        max_overflow=2,
        pool_recycle=300,
        connect_args={"connect_timeout": 10},
    )


engine = create_app_engine()

SessionLocal = sessionmaker(
    bind=engine,
    autoflush=False,
    expire_on_commit=False,
)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_connection(target_engine=None):
    eng = target_engine or engine
    with eng.connect() as connection:
        connection.execute(text("SELECT 1"))
    return True


def init_db(target_engine=None):
    """Ensure ORM metadata tables exist without dropping or altering existing columns."""
    import app.models  # noqa: F401

    eng = target_engine or engine
    with eng.begin() as connection:
        Base.metadata.create_all(bind=connection)
        if eng.dialect.name == "postgresql":
            for table in Base.metadata.sorted_tables:
                rls_enabled = connection.execute(
                    text(
                        "SELECT c.relrowsecurity FROM pg_class c "
                        "JOIN pg_namespace n ON n.oid = c.relnamespace "
                        "WHERE n.nspname = 'public' AND c.relname = :tname"
                    ),
                    {"tname": table.name},
                ).scalar()
                if not rls_enabled:
                    table_name = eng.dialect.identifier_preparer.format_table(table)
                    connection.execute(
                        text(f"ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY")
                    )
