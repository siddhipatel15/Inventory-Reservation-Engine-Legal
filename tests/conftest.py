"""Pytest configuration and shared fixtures using an isolated PostgreSQL database."""

from __future__ import annotations

import os
import uuid
from collections.abc import Generator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parent.parent

DEFAULT_TEST_DB_URL = (
    "postgresql+psycopg://inventory_user:test_password@localhost:5433/inventory_test_db"
)

os.environ.setdefault("DATABASE_URL", os.getenv("TEST_DATABASE_URL", DEFAULT_TEST_DB_URL))
os.environ.setdefault("REDIS_URL", os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1"))
os.environ.setdefault(
    "CELERY_BROKER_URL",
    os.getenv("TEST_CELERY_BROKER_URL", os.getenv("TEST_REDIS_URL", "redis://localhost:6379/1")),
)
os.environ.setdefault("RATE_LIMIT_ENABLED", "false")
os.environ.setdefault("CACHE_ENABLED", "false")


def _get_test_database_url() -> str:
    url = os.getenv("TEST_DATABASE_URL") or os.getenv("DATABASE_URL")
    if not url:
        pytest.fail("TEST_DATABASE_URL must be configured for PostgreSQL integration tests.")
    if url.startswith("sqlite"):
        pytest.fail("SQLite is prohibited for tests. Configure a PostgreSQL TEST_DATABASE_URL.")
    return url


@pytest.fixture(scope="session")
def test_database_url() -> str:
    return _get_test_database_url()


@pytest.fixture(scope="session")
def migrated_engine(test_database_url: str):
    """Apply Alembic migrations once per session against the test PostgreSQL database."""
    from app.core.database import get_engine, reset_engine

    os.environ["DATABASE_URL"] = test_database_url
    alembic_cfg = Config(str(PROJECT_ROOT / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(PROJECT_ROOT / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_database_url)
    command.upgrade(alembic_cfg, "head")

    reset_engine(test_database_url)
    engine = get_engine()
    yield engine
    engine.dispose()


@pytest.fixture(scope="session")
def session_factory(migrated_engine) -> sessionmaker[Session]:
    return sessionmaker(
        bind=migrated_engine,
        autocommit=False,
        autoflush=False,
        expire_on_commit=False,
        class_=Session,
    )


@pytest.fixture(autouse=True)
def clean_database(request: pytest.FixtureRequest) -> Generator[None, None, None]:
    """Truncate all tables before each integration/concurrency/e2e/security DB test."""
    path_str = str(request.node.fspath)
    needs_db = any(
        marker in path_str for marker in ("integration", "concurrency", "e2e")
    )
    if not needs_db:
        yield
        return

    engine = request.getfixturevalue("migrated_engine")
    with engine.begin() as conn:
        conn.execute(
            text(
                "TRUNCATE TABLE outbox_events, notifications, audit_logs, "
                "idempotency_records, inventory_transactions, order_items, "
                "refresh_tokens, reservations, orders, inventory, "
                "suppliers, categories, users RESTART IDENTITY CASCADE"
            )
        )
    yield


@pytest.fixture
def db_session(session_factory: sessionmaker[Session]) -> Generator[Session, None, None]:
    session = session_factory()
    try:
        yield session
    finally:
        session.rollback()
        session.close()


def _create_user_and_headers(session_factory: sessionmaker[Session], role: str) -> dict[str, str]:
    from app.models.user import User
    from app.security.authentication import create_access_token
    from app.security.password_hashing import hash_password

    session = session_factory()
    try:
        user = User(
            full_name=f"Test {role.title()}",
            email=f"{role.lower()}-{uuid.uuid4().hex[:8]}@example.test",
            password_hash=hash_password("TestPass123!"),
            role=role,
            preferred_language="en",
            is_active=True,
        )
        session.add(user)
        session.commit()
        token, _ = create_access_token(user_id=user.id, role=user.role, email=user.email)
        return {"Authorization": f"Bearer {token}"}
    finally:
        session.close()


@pytest.fixture
def client(migrated_engine, session_factory: sessionmaker[Session]) -> Generator[TestClient, None, None]:
    """Authenticated ADMIN TestClient preserving backward compatibility for baseline tests."""
    from app.main import create_app

    app = create_app()
    headers = _create_user_and_headers(session_factory, "ADMIN")
    with TestClient(app, headers=headers) as test_client:
        yield test_client


@pytest.fixture
def anon_client(migrated_engine) -> Generator[TestClient, None, None]:
    """Unauthenticated TestClient for auth and RBAC verification."""
    from app.main import create_app

    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def staff_client(
    migrated_engine, session_factory: sessionmaker[Session]
) -> Generator[TestClient, None, None]:
    from app.main import create_app

    headers = _create_user_and_headers(session_factory, "STAFF")
    with TestClient(create_app(), headers=headers) as test_client:
        yield test_client
