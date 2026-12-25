"""Synchronous SQLAlchemy engine and session factory configuration."""

from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import Engine, create_engine, event, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import get_settings


def create_db_engine(database_url: str | None = None) -> Engine:
    """Create a configured SQLAlchemy engine using READ COMMITTED isolation."""
    settings = get_settings()
    url = database_url or settings.database_url
    engine = create_engine(
        url,
        pool_pre_ping=True,
        pool_size=settings.db_pool_size,
        max_overflow=settings.db_max_overflow,
        pool_timeout=settings.db_pool_timeout,
        isolation_level="READ COMMITTED",
        future=True,
    )

    if url.startswith("postgresql"):
        lock_timeout_ms = int(settings.db_lock_timeout_ms)
        statement_timeout_ms = int(settings.db_statement_timeout_ms)

        @event.listens_for(engine, "connect")
        def _set_pg_timeouts(dbapi_connection, _connection_record) -> None:
            cursor = dbapi_connection.cursor()
            try:
                cursor.execute(f"SET lock_timeout = {lock_timeout_ms}")
                cursor.execute(f"SET statement_timeout = {statement_timeout_ms}")
            finally:
                cursor.close()

    return engine


_engine: Engine | None = None
_session_factory: sessionmaker[Session] | None = None


def get_engine() -> Engine:
    """Lazily create and return the global SQLAlchemy engine."""
    global _engine
    if _engine is None:
        _engine = create_db_engine()
    return _engine


def get_session_factory() -> sessionmaker[Session]:
    """Lazily create and return the global sessionmaker."""
    global _session_factory
    if _session_factory is None:
        _session_factory = sessionmaker(
            bind=get_engine(),
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
    return _session_factory


def reset_engine(database_url: str | None = None) -> None:
    """Dispose existing engine and optionally rebind (used by tests)."""
    global _engine, _session_factory
    if _engine is not None:
        _engine.dispose()
    _engine = create_db_engine(database_url) if database_url else None
    _session_factory = (
        sessionmaker(
            bind=_engine,
            autocommit=False,
            autoflush=False,
            expire_on_commit=False,
            class_=Session,
        )
        if _engine is not None
        else None
    )


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding an isolated session per request."""
    session = get_session_factory()()
    try:
        yield session
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def check_database_connection(session: Session | None = None) -> bool:
    """Execute a lightweight probe query to verify PostgreSQL readiness."""
    owns_session = session is None
    db = session or get_session_factory()()
    try:
        db.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
    finally:
        if owns_session:
            db.close()
