"""
Shared fixtures for all tests.

Path setup (from pytest.ini pythonpath):
  parlame/         → "from app.X import Y" works
  parlame/app/     → available for legacy bare imports if needed

Engine setup:
  Sync  engine (StaticPool, in-memory SQLite) for model/unit tests.
  Async engine (in-memory aiosqlite)          for endpoint and DB tests.

The production db.py uses asyncpg + Neon (PostgreSQL). All tests
override `get_session` and use a dedicated aiosqlite engine so:
  - No network calls are made during testing
  - Each test gets a clean isolated schema
"""
import os

# ─── Test environment vars — MUST be set before any app imports ───────────────
os.environ["DB_URL"]                   = "sqlite+aiosqlite://"
os.environ["JWT_SECRET"]               = "test-secret-key-for-testing-purposes-only!!"
os.environ["JWT_ALGORITHM"]            = "HS256"
os.environ["ACCESS_TOKEN_EXPIRE_HOURS"] = "24"
os.environ["GEMINI_API_KEY"]           = "fake-gemini-key"
os.environ["HF_API_KEY"]               = "fake-hf-key"

import pytest
import pytest_asyncio
import httpx
from sqlalchemy.pool import StaticPool
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
from sqlmodel import SQLModel, Session, create_engine
from fastapi import FastAPI

# Register all models with SQLModel.metadata
from app.models.user import UserInDB       # noqa: F401
from app.models.contact import ContactInDB # noqa: F401
from app.models.message import MessageInDB # noqa: F401

from app.routers.auth import router as auth_router
from app.routers.contact import router as contact_router
from app.db import get_session


# ─── Sync engine — model / unit tests (no async overhead) ────────────────────

_sync_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)

@pytest.fixture
def sync_db():
    """Fresh sync in-memory SQLite session per test."""
    SQLModel.metadata.create_all(_sync_engine)
    with Session(_sync_engine) as session:
        yield session
    SQLModel.metadata.drop_all(_sync_engine)


# ─── Async engine — endpoint / DB tests ──────────────────────────────────────

def make_async_engine():
    """New in-memory aiosqlite engine with a shared cache so the same DB is
    visible across multiple connections in the same test."""
    return create_async_engine(
        "sqlite+aiosqlite:///file:testdb?mode=memory&cache=shared&uri=true",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )


@pytest_asyncio.fixture
async def async_engine():
    """Isolated async engine; schema created before yield, dropped after."""
    engine = make_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)
    yield engine
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
    await engine.dispose()


@pytest_asyncio.fixture
async def async_db(async_engine):
    """AsyncSession bound to the isolated engine."""
    factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session


# ─── HTTP client fixture — full endpoint integration ─────────────────────────

_test_app = FastAPI(title="test-parlame")
_test_app.include_router(auth_router, prefix="/auth", tags=["auth"])
_test_app.include_router(contact_router, prefix="/contact", tags=["contact"])


@pytest_asyncio.fixture
async def client():
    """AsyncClient wired to test_app with a clean async DB per test."""
    engine = make_async_engine()
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.create_all)

    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def _override():
        async with factory() as session:
            yield session

    _test_app.dependency_overrides[get_session] = _override

    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=_test_app),
        base_url="http://test",
    ) as ac:
        yield ac

    _test_app.dependency_overrides.clear()
    async with engine.begin() as conn:
        await conn.run_sync(SQLModel.metadata.drop_all)
    await engine.dispose()
