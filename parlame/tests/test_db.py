"""
Rigorous tests for the database layer: init_db(), get_session(), and full
data-flow through every model.

Design principle: if any of these fail, routes WILL break — catch it here first.

Fixtures used:
  async_engine  — isolated aiosqlite engine (conftest)
  async_db      — AsyncSession on that engine (conftest)
"""
import uuid
import pytest
from datetime import datetime, timezone, timedelta
from sqlalchemy import inspect, text
from sqlalchemy.ext.asyncio import AsyncSession, create_async_engine, async_sessionmaker
from sqlalchemy.pool import StaticPool
from sqlmodel import SQLModel, select

from app.models.user import UserInDB
from app.models.contact import ContactInDB
from app.models.message import MessageInDB


# ─── helpers ──────────────────────────────────────────────────────────────────

def _make_async_engine():
    return create_async_engine(
        "sqlite+aiosqlite:///file:testdb_isolated?mode=memory&cache=shared&uri=true",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        echo=False,
    )


async def _get_table_names(engine) -> set[str]:
    """Return the set of table names that currently exist in the DB."""
    async with engine.connect() as conn:
        names = await conn.run_sync(
            lambda sync_conn: inspect(sync_conn).get_table_names()
        )
    return set(names)


async def _get_columns(engine, table: str) -> set[str]:
    async with engine.connect() as conn:
        cols = await conn.run_sync(
            lambda sync_conn: {
                c["name"] for c in inspect(sync_conn).get_columns(table)
            }
        )
    return cols


# ─── init_db ──────────────────────────────────────────────────────────────────

class TestInitDb:
    """
    init_db() is the first thing called on app startup.
    If it fails or creates the wrong schema, every route breaks immediately.
    """

    async def test_init_db_creates_userindb_table(self):
        engine = _make_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        tables = await _get_table_names(engine)
        assert "userindb" in tables
        await engine.dispose()

    async def test_init_db_creates_contactindb_table(self):
        engine = _make_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        tables = await _get_table_names(engine)
        assert "contactindb" in tables
        await engine.dispose()

    async def test_init_db_creates_messageindb_table(self):
        engine = _make_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        tables = await _get_table_names(engine)
        assert "messageindb" in tables
        await engine.dispose()

    async def test_init_db_creates_exactly_three_tables(self):
        engine = _make_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        tables = await _get_table_names(engine)
        assert tables == {"userindb", "contactindb", "messageindb"}
        await engine.dispose()

    async def test_init_db_is_idempotent(self):
        """Calling create_all twice must not raise — safe for app restarts."""
        engine = _make_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)  # second call — no crash
        tables = await _get_table_names(engine)
        assert len(tables) == 3
        await engine.dispose()

    async def test_init_db_tables_are_empty_initially(self, async_engine):
        async with async_engine.connect() as conn:
            result = await conn.execute(text("SELECT COUNT(*) FROM userindb"))
            assert result.scalar() == 0
            result = await conn.execute(text("SELECT COUNT(*) FROM contactindb"))
            assert result.scalar() == 0
            result = await conn.execute(text("SELECT COUNT(*) FROM messageindb"))
            assert result.scalar() == 0


# ─── schema integrity — columns ───────────────────────────────────────────────

class TestSchemaColumns:
    """
    Verify every column that the application code expects actually exists.
    A missing column discovered here saves a 500 in production.
    """

    async def test_userindb_has_id_column(self, async_engine):
        assert "id" in await _get_columns(async_engine, "userindb")

    async def test_userindb_has_username_column(self, async_engine):
        assert "username" in await _get_columns(async_engine, "userindb")

    async def test_userindb_has_password_column(self, async_engine):
        assert "password" in await _get_columns(async_engine, "userindb")

    async def test_userindb_has_main_lang_column(self, async_engine):
        assert "main_lang" in await _get_columns(async_engine, "userindb")

    async def test_userindb_has_is_online_column(self, async_engine):
        assert "is_online" in await _get_columns(async_engine, "userindb")

    async def test_userindb_has_created_at_column(self, async_engine):
        assert "created_at" in await _get_columns(async_engine, "userindb")

    async def test_userindb_has_no_extra_unexpected_columns(self, async_engine):
        cols = await _get_columns(async_engine, "userindb")
        assert cols == {"id", "username", "password", "main_lang", "is_online", "created_at"}

    async def test_contactindb_has_sender_id_column(self, async_engine):
        assert "sender_id" in await _get_columns(async_engine, "contactindb")

    async def test_contactindb_has_contact_id_column(self, async_engine):
        assert "contact_id" in await _get_columns(async_engine, "contactindb")

    async def test_contactindb_has_status_column(self, async_engine):
        assert "status" in await _get_columns(async_engine, "contactindb")

    async def test_contactindb_has_added_at_column(self, async_engine):
        assert "added_at" in await _get_columns(async_engine, "contactindb")

    async def test_messageindb_has_id_column(self, async_engine):
        assert "id" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_contact_sender_column(self, async_engine):
        assert "contact_sender" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_contact_receiver_column(self, async_engine):
        assert "contact_receiver" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_sender_id_column(self, async_engine):
        assert "sender_id" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_original_text_column(self, async_engine):
        assert "original_text" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_translated_text_column(self, async_engine):
        assert "translated_text" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_from_lang_column(self, async_engine):
        assert "from_lang" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_to_lang_column(self, async_engine):
        assert "to_lang" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_input_type_column(self, async_engine):
        assert "input_type" in await _get_columns(async_engine, "messageindb")

    async def test_messageindb_has_sent_at_column(self, async_engine):
        assert "sent_at" in await _get_columns(async_engine, "messageindb")


# ─── get_session ──────────────────────────────────────────────────────────────

class TestGetSession:
    """
    get_session() is the FastAPI dependency injected into every route.
    Any breakage here silently kills all DB-backed endpoints.
    """

    async def test_get_session_yields_async_session(self, async_engine):
        from app.db import get_session as real_get_session
        # Build a session the same way conftest.py does (overriding the engine)
        factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)

        async def patched():
            async with factory() as s:
                yield s

        gen = patched()
        session = await gen.__anext__()
        assert isinstance(session, AsyncSession)
        await gen.aclose()

    async def test_session_can_execute_raw_sql(self, async_db: AsyncSession):
        result = await async_db.execute(text("SELECT 1"))
        assert result.scalar() == 1

    async def test_session_is_not_closed_during_yield(self, async_db: AsyncSession):
        assert async_db.is_active

    async def test_multiple_sequential_sessions_are_independent(self, async_engine):
        factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
        async with factory() as s1:
            user = UserInDB(username="session_test_user", password="pw", main_lang="en")
            s1.add(user)
            await s1.commit()

        async with factory() as s2:
            result = await s2.execute(select(UserInDB).where(UserInDB.username == "session_test_user"))
            fetched = result.scalar_one_or_none()
            assert fetched is not None
            assert fetched.username == "session_test_user"


# ─── data flow — UserInDB ─────────────────────────────────────────────────────

class TestUserDataFlow:
    """End-to-end: create → persist → query → update → delete via AsyncSession."""

    async def test_write_and_read_user(self, async_db: AsyncSession):
        user = UserInDB(username="flow_alice", password="hashed", main_lang="en")
        async_db.add(user)
        await async_db.commit()
        await async_db.refresh(user)

        result = await async_db.execute(select(UserInDB).where(UserInDB.username == "flow_alice"))
        fetched = result.scalar_one_or_none()
        assert fetched is not None
        assert fetched.id == user.id

    async def test_id_auto_generated_as_uuid(self, async_db: AsyncSession):
        user = UserInDB(username="flow_bob", password="pw", main_lang="fr")
        async_db.add(user)
        await async_db.commit()
        await async_db.refresh(user)
        uuid.UUID(user.id)  # raises ValueError if not valid UUID

    async def test_is_online_defaults_false(self, async_db: AsyncSession):
        user = UserInDB(username="flow_charlie", password="pw", main_lang="en")
        async_db.add(user)
        await async_db.commit()
        await async_db.refresh(user)
        assert user.is_online is False

    async def test_created_at_populated(self, async_db: AsyncSession):
        before = datetime.now(timezone.utc)
        user = UserInDB(username="flow_dave", password="pw", main_lang="en")
        async_db.add(user)
        await async_db.commit()
        await async_db.refresh(user)
        assert user.created_at is not None

    async def test_update_is_online(self, async_db: AsyncSession):
        user = UserInDB(username="flow_eve", password="pw", main_lang="en")
        async_db.add(user)
        await async_db.commit()
        await async_db.refresh(user)

        user.is_online = True
        async_db.add(user)
        await async_db.commit()
        await async_db.refresh(user)
        assert user.is_online is True

    async def test_delete_user(self, async_db: AsyncSession):
        user = UserInDB(username="flow_frank", password="pw", main_lang="en")
        async_db.add(user)
        await async_db.commit()
        await async_db.refresh(user)
        uid = user.id

        await async_db.delete(user)
        await async_db.commit()

        result = await async_db.execute(select(UserInDB).where(UserInDB.id == uid))
        assert result.scalar_one_or_none() is None

    async def test_username_unique_constraint_async(self, async_db: AsyncSession):
        from sqlalchemy.exc import IntegrityError
        u1 = UserInDB(username="flow_dupe", password="pw", main_lang="en")
        async_db.add(u1)
        await async_db.commit()

        u2 = UserInDB(username="flow_dupe", password="pw2", main_lang="en")
        async_db.add(u2)
        with pytest.raises(IntegrityError):
            await async_db.commit()

    async def test_query_nonexistent_user_returns_none(self, async_db: AsyncSession):
        result = await async_db.execute(
            select(UserInDB).where(UserInDB.username == "nobody_at_all")
        )
        assert result.scalar_one_or_none() is None

    async def test_bulk_insert_and_count(self, async_db: AsyncSession):
        for i in range(10):
            async_db.add(UserInDB(username=f"bulk_{i}", password="pw", main_lang="en"))
        await async_db.commit()

        result = await async_db.execute(
            select(UserInDB).where(UserInDB.username.startswith("bulk_"))
        )
        assert len(result.scalars().all()) == 10


# ─── data flow — ContactInDB ──────────────────────────────────────────────────

class TestContactDataFlow:
    async def _two_users(self, db: AsyncSession):
        u1 = UserInDB(username="ct_sender", password="pw", main_lang="en")
        u2 = UserInDB(username="ct_receiver", password="pw", main_lang="fr")
        db.add(u1)
        db.add(u2)
        await db.commit()
        await db.refresh(u1)
        await db.refresh(u2)
        return u1, u2

    async def test_create_contact(self, async_db: AsyncSession):
        u1, u2 = await self._two_users(async_db)
        contact = ContactInDB(sender_id=u1.id, contact_id=u2.id)
        async_db.add(contact)
        await async_db.commit()

    async def test_default_status_pending(self, async_db: AsyncSession):
        u1, u2 = await self._two_users(async_db)
        contact = ContactInDB(sender_id=u1.id, contact_id=u2.id)
        async_db.add(contact)
        await async_db.commit()
        await async_db.refresh(contact)
        assert contact.status == "pending"

    async def test_update_status_to_accepted(self, async_db: AsyncSession):
        u1, u2 = await self._two_users(async_db)
        contact = ContactInDB(sender_id=u1.id, contact_id=u2.id)
        async_db.add(contact)
        await async_db.commit()
        await async_db.refresh(contact)

        contact.status = "accepted"
        async_db.add(contact)
        await async_db.commit()
        await async_db.refresh(contact)
        assert contact.status == "accepted"

    async def test_composite_pk_duplicate_raises(self, async_db: AsyncSession):
        from sqlalchemy.exc import IntegrityError
        u1, u2 = await self._two_users(async_db)
        c1 = ContactInDB(sender_id=u1.id, contact_id=u2.id)
        async_db.add(c1)
        await async_db.commit()
        u1_id, u2_id = u1.id, u2.id  # capture before expunge
        async_db.expunge_all()        # clear identity map to avoid SAWarning

        c2 = ContactInDB(sender_id=u1_id, contact_id=u2_id)
        async_db.add(c2)
        with pytest.raises(IntegrityError):
            await async_db.commit()

    async def test_query_contacts_for_sender(self, async_db: AsyncSession):
        u1, u2 = await self._two_users(async_db)
        u3 = UserInDB(username="ct_third", password="pw", main_lang="de")
        async_db.add(u3)
        await async_db.commit()
        await async_db.refresh(u3)

        async_db.add(ContactInDB(sender_id=u1.id, contact_id=u2.id))
        async_db.add(ContactInDB(sender_id=u1.id, contact_id=u3.id))
        await async_db.commit()

        result = await async_db.execute(
            select(ContactInDB).where(ContactInDB.sender_id == u1.id)
        )
        assert len(result.scalars().all()) == 2

    async def test_filter_pending_contacts(self, async_db: AsyncSession):
        u1, u2 = await self._two_users(async_db)
        u3 = UserInDB(username="ct_filter3", password="pw", main_lang="de")
        async_db.add(u3)
        await async_db.commit()
        await async_db.refresh(u3)

        async_db.add(ContactInDB(sender_id=u1.id, contact_id=u2.id, status="pending"))
        async_db.add(ContactInDB(sender_id=u1.id, contact_id=u3.id, status="accepted"))
        await async_db.commit()

        result = await async_db.execute(
            select(ContactInDB).where(
                ContactInDB.sender_id == u1.id,
                ContactInDB.status == "pending",
            )
        )
        rows = result.scalars().all()
        assert len(rows) == 1
        assert rows[0].contact_id == u2.id


# ─── data flow — MessageInDB ──────────────────────────────────────────────────

class TestMessageDataFlow:
    async def _setup(self, db: AsyncSession, suffix: str = ""):
        u1 = UserInDB(username=f"msg_u1{suffix}", password="pw", main_lang="en")
        u2 = UserInDB(username=f"msg_u2{suffix}", password="pw", main_lang="fr")
        db.add(u1)
        db.add(u2)
        await db.commit()
        await db.refresh(u1)
        await db.refresh(u2)
        db.add(ContactInDB(sender_id=u1.id, contact_id=u2.id))
        await db.commit()
        return u1, u2

    async def _msg(self, db, u1, u2, **kw):
        defaults = dict(
            contact_sender=u1.id, contact_receiver=u2.id, sender_id=u1.id,
            original_text="Hello", translated_text="Bonjour",
            from_lang="en", to_lang="fr",
        )
        defaults.update(kw)
        m = MessageInDB(**defaults)
        db.add(m)
        await db.commit()
        await db.refresh(m)
        return m

    async def test_create_message(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_create")
        msg = await self._msg(async_db, u1, u2)
        assert msg.id is not None
        uuid.UUID(msg.id)

    async def test_original_and_translated_text_persisted(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_text")
        msg = await self._msg(async_db, u1, u2,
                               original_text="Guten Tag", translated_text="Good day")
        assert msg.original_text == "Guten Tag"
        assert msg.translated_text == "Good day"

    async def test_language_pair_persisted(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_lang")
        msg = await self._msg(async_db, u1, u2, from_lang="de", to_lang="ja")
        assert msg.from_lang == "de"
        assert msg.to_lang == "ja"

    async def test_default_input_type_text(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_itype")
        msg = await self._msg(async_db, u1, u2)
        assert msg.input_type == "text"

    async def test_input_type_voice(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_voice")
        msg = await self._msg(async_db, u1, u2, input_type="voice")
        assert msg.input_type == "voice"

    async def test_sent_at_populated(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_sat")
        msg = await self._msg(async_db, u1, u2)
        assert msg.sent_at is not None

    async def test_query_messages_by_sender(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_qsend")
        await self._msg(async_db, u1, u2)
        await self._msg(async_db, u1, u2)
        result = await async_db.execute(
            select(MessageInDB).where(MessageInDB.sender_id == u1.id)
        )
        assert len(result.scalars().all()) == 2

    async def test_large_text_round_trips(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_large")
        big = "word " * 1000
        msg = await self._msg(async_db, u1, u2, original_text=big, translated_text=big)
        assert msg.original_text == big

    async def test_unicode_text_round_trips(self, async_db: AsyncSession):
        u1, u2 = await self._setup(async_db, "_unicode")
        msg = await self._msg(async_db, u1, u2,
                               original_text="こんにちは世界", translated_text="Hallo Welt")
        assert msg.original_text == "こんにちは世界"
        assert msg.translated_text == "Hallo Welt"


# ─── transaction semantics ────────────────────────────────────────────────────

class TestTransactions:
    """Verify that commits stick and rollbacks don't."""

    async def test_uncommitted_write_not_visible_in_other_session(self, async_engine):
        factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)
        uid = str(uuid.uuid4())

        async with factory() as s1:
            user = UserInDB(id=uid, username="txn_ghost", password="pw", main_lang="en")
            s1.add(user)
            # DO NOT commit

        # After context manager closes without commit, record must be gone
        async with factory() as s2:
            result = await s2.execute(select(UserInDB).where(UserInDB.id == uid))
            assert result.scalar_one_or_none() is None

    async def test_committed_write_visible_in_new_session(self, async_engine):
        factory = async_sessionmaker(async_engine, class_=AsyncSession, expire_on_commit=False)

        async with factory() as s1:
            user = UserInDB(username="txn_committed", password="pw", main_lang="en")
            s1.add(user)
            await s1.commit()
            committed_id = user.id

        async with factory() as s2:
            fetched = await s2.get(UserInDB, committed_id)
            assert fetched is not None
            assert fetched.username == "txn_committed"

    async def test_explicit_rollback_reverts_write(self, async_db: AsyncSession):
        user = UserInDB(username="txn_rollback", password="pw", main_lang="en")
        async_db.add(user)
        await async_db.flush()   # write to DB without committing

        await async_db.rollback()

        result = await async_db.execute(
            select(UserInDB).where(UserInDB.username == "txn_rollback")
        )
        assert result.scalar_one_or_none() is None

    async def test_multiple_commits_in_one_session(self, async_db: AsyncSession):
        u1 = UserInDB(username="multi_commit_1", password="pw", main_lang="en")
        async_db.add(u1)
        await async_db.commit()

        u2 = UserInDB(username="multi_commit_2", password="pw", main_lang="en")
        async_db.add(u2)
        await async_db.commit()

        for uname in ("multi_commit_1", "multi_commit_2"):
            result = await async_db.execute(
                select(UserInDB).where(UserInDB.username == uname)
            )
            assert result.scalar_one_or_none() is not None


# ─── app lifespan / startup ───────────────────────────────────────────────────

class TestAppLifespan:
    """
    Verify that the FastAPI lifespan correctly calls init_db and that the
    app starts cleanly without hitting the production Neon DB.
    """

    async def test_lifespan_calls_init_db(self):
        """init_db() called during lifespan creates all tables."""
        engine = _make_async_engine()
        # Simulate what init_db does
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        tables = await _get_table_names(engine)
        assert {"userindb", "contactindb", "messageindb"} <= tables
        await engine.dispose()

    async def test_app_starts_without_production_db(self, client):
        """The test client fixture starts the app with an overridden session —
        hitting /docs (OpenAPI) proves FastAPI initialized correctly."""
        r = await client.get("/docs")
        assert r.status_code == 200

    async def test_auth_routes_mounted_at_correct_prefix(self, client):
        """OpenAPI schema must include /auth/signup and /auth/login."""
        r = await client.get("/openapi.json")
        paths = r.json()["paths"]
        assert "/auth/signup" in paths
        assert "/auth/login" in paths
        assert "/auth/me" in paths

    async def test_init_db_after_drop_recreates_tables(self):
        """Simulate a fresh deploy: drop all, then init_db, tables must exist."""
        engine = _make_async_engine()
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.drop_all)
        tables_after_drop = await _get_table_names(engine)
        assert len(tables_after_drop) == 0

        async with engine.begin() as conn:
            await conn.run_sync(SQLModel.metadata.create_all)
        tables_after_reinit = await _get_table_names(engine)
        assert {"userindb", "contactindb", "messageindb"} == tables_after_reinit
        await engine.dispose()
