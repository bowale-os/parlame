"""Tests for SQLModel table models: UserInDB, ContactInDB, MessageInDB."""
import uuid
import pytest
from datetime import datetime, timezone
from sqlmodel import Session, select
from sqlalchemy.exc import IntegrityError

from app.models.user import UserInDB
from app.models.contact import ContactInDB
from app.models.message import MessageInDB


# ─── helpers ──────────────────────────────────────────────────────────────────

def make_user(db: Session, username: str, lang: str = "en") -> UserInDB:
    user = UserInDB(username=username, password="hashed_pw", main_lang=lang)
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def make_contact(db: Session, sender: UserInDB, receiver: UserInDB, status: str = "pending") -> ContactInDB:
    contact = ContactInDB(sender_id=sender.id, contact_id=receiver.id, status=status)
    db.add(contact)
    db.commit()
    db.refresh(contact)
    return contact


# ─── UserInDB ─────────────────────────────────────────────────────────────────

class TestUserInDB:
    def test_create_user_persists(self, sync_db: Session):
        user = make_user(sync_db, "alice")
        fetched = sync_db.get(UserInDB, user.id)
        assert fetched is not None
        assert fetched.username == "alice"

    def test_id_is_auto_generated_uuid_string(self, sync_db: Session):
        user = make_user(sync_db, "bob")
        # Must be parseable as UUID and round-trip cleanly
        parsed = uuid.UUID(user.id)
        assert str(parsed) == user.id

    def test_two_users_get_different_ids(self, sync_db: Session):
        u1 = make_user(sync_db, "user_a")
        u2 = make_user(sync_db, "user_b")
        assert u1.id != u2.id

    def test_id_format_is_lowercase_hyphenated(self, sync_db: Session):
        user = make_user(sync_db, "fmt_user")
        # Standard UUID format: 8-4-4-4-12 hex chars separated by hyphens
        parts = user.id.split("-")
        assert [len(p) for p in parts] == [8, 4, 4, 4, 12]

    def test_manual_id_is_respected(self, sync_db: Session):
        custom_id = str(uuid.uuid4())
        user = UserInDB(id=custom_id, username="frank", password="pw", main_lang="en")
        sync_db.add(user)
        sync_db.commit()
        sync_db.refresh(user)
        assert user.id == custom_id

    def test_is_online_defaults_to_false(self, sync_db: Session):
        user = make_user(sync_db, "charlie")
        assert user.is_online is False

    def test_is_online_can_be_set_true(self, sync_db: Session):
        user = UserInDB(username="online_user", password="pw", main_lang="en", is_online=True)
        sync_db.add(user)
        sync_db.commit()
        sync_db.refresh(user)
        assert user.is_online is True

    def test_is_online_can_be_updated(self, sync_db: Session):
        user = make_user(sync_db, "updatable")
        assert user.is_online is False
        user.is_online = True
        sync_db.add(user)
        sync_db.commit()
        sync_db.refresh(user)
        assert user.is_online is True

    def test_created_at_is_populated(self, sync_db: Session):
        user = make_user(sync_db, "dave")
        assert user.created_at is not None

    def test_created_at_is_recent(self, sync_db: Session):
        before = datetime.now(timezone.utc)
        user = make_user(sync_db, "timing_user")
        # SQLite stores without tz — compare naive if needed
        ts = user.created_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=timezone.utc)
        assert ts >= before.replace(microsecond=0)

    def test_username_unique_constraint_enforced(self, sync_db: Session):
        make_user(sync_db, "same_name")
        sync_db.add(UserInDB(username="same_name", password="pw2", main_lang="en"))
        with pytest.raises(IntegrityError):
            sync_db.commit()

    def test_username_case_sensitive_constraint(self, sync_db: Session):
        """'Alice' and 'alice' are different usernames at the DB level."""
        make_user(sync_db, "alice")
        user2 = UserInDB(username="Alice", password="pw", main_lang="en")
        sync_db.add(user2)
        sync_db.commit()  # no IntegrityError — different casing = different username

    def test_query_by_username(self, sync_db: Session):
        make_user(sync_db, "eve", lang="es")
        result = sync_db.exec(select(UserInDB).where(UserInDB.username == "eve"))
        fetched = result.one()
        assert fetched.username == "eve"
        assert fetched.main_lang == "es"

    def test_query_returns_none_for_missing_username(self, sync_db: Session):
        result = sync_db.exec(select(UserInDB).where(UserInDB.username == "nobody"))
        assert result.one_or_none() is None

    def test_password_stored_verbatim(self, sync_db: Session):
        """Models must not hash — only routes do. Store raw value as given."""
        raw = "already_hashed_or_plaintext"
        user = UserInDB(username="pw_test", password=raw, main_lang="en")
        sync_db.add(user)
        sync_db.commit()
        sync_db.refresh(user)
        assert user.password == raw

    def test_main_lang_stored_verbatim(self, sync_db: Session):
        user = make_user(sync_db, "lang_user", lang="zh-TW")
        assert user.main_lang == "zh-TW"

    def test_multiple_users_all_queryable(self, sync_db: Session):
        for i in range(5):
            make_user(sync_db, f"bulk_user_{i}")
        results = sync_db.exec(select(UserInDB).where(UserInDB.username.startswith("bulk_user_")))
        assert len(results.all()) == 5


# ─── ContactInDB ──────────────────────────────────────────────────────────────

class TestContactInDB:
    def test_create_contact(self, sync_db: Session):
        u1, u2 = make_user(sync_db, "sender"), make_user(sync_db, "receiver")
        contact = make_contact(sync_db, u1, u2)
        assert contact.sender_id == u1.id
        assert contact.contact_id == u2.id

    def test_default_status_is_pending(self, sync_db: Session):
        u1, u2 = make_user(sync_db, "s1"), make_user(sync_db, "r1")
        contact = make_contact(sync_db, u1, u2)
        assert contact.status == "pending"

    def test_status_can_be_set_to_accepted_on_create(self, sync_db: Session):
        u1, u2 = make_user(sync_db, "s2"), make_user(sync_db, "r2")
        contact = make_contact(sync_db, u1, u2, status="accepted")
        assert contact.status == "accepted"

    def test_status_can_be_updated_to_accepted(self, sync_db: Session):
        u1, u2 = make_user(sync_db, "s3"), make_user(sync_db, "r3")
        contact = make_contact(sync_db, u1, u2)
        assert contact.status == "pending"
        contact.status = "accepted"
        sync_db.add(contact)
        sync_db.commit()
        sync_db.refresh(contact)
        assert contact.status == "accepted"

    def test_added_at_is_populated(self, sync_db: Session):
        u1, u2 = make_user(sync_db, "s4"), make_user(sync_db, "r4")
        contact = make_contact(sync_db, u1, u2)
        assert contact.added_at is not None

    def test_composite_primary_key_uniqueness(self, sync_db: Session):
        """Same (sender_id, contact_id) pair cannot be inserted twice."""
        u1, u2 = make_user(sync_db, "s5"), make_user(sync_db, "r5")
        make_contact(sync_db, u1, u2)
        u1_id, u2_id = u1.id, u2.id  # capture before expunge to avoid DetachedInstanceError
        sync_db.expunge_all()         # clear identity map to avoid SAWarning on duplicate
        c2 = ContactInDB(sender_id=u1_id, contact_id=u2_id)
        sync_db.add(c2)
        with pytest.raises(IntegrityError):
            sync_db.commit()

    def test_reverse_direction_is_a_different_record(self, sync_db: Session):
        """(A→B) and (B→A) are distinct rows."""
        u1, u2 = make_user(sync_db, "s6"), make_user(sync_db, "r6")
        c1 = ContactInDB(sender_id=u1.id, contact_id=u2.id)
        c2 = ContactInDB(sender_id=u2.id, contact_id=u1.id)
        sync_db.add(c1)
        sync_db.add(c2)
        sync_db.commit()  # must not raise IntegrityError

    def test_self_contact_is_technically_allowed(self, sync_db: Session):
        """DB doesn't prevent a user from adding themselves — that's business logic."""
        u = make_user(sync_db, "self_adder")
        c = ContactInDB(sender_id=u.id, contact_id=u.id)
        sync_db.add(c)
        sync_db.commit()  # no constraint violation at DB level

    def test_query_contacts_by_sender(self, sync_db: Session):
        u1 = make_user(sync_db, "big_sender")
        receivers = [make_user(sync_db, f"recv_{i}") for i in range(3)]
        for r in receivers:
            make_contact(sync_db, u1, r)
        result = sync_db.exec(select(ContactInDB).where(ContactInDB.sender_id == u1.id))
        assert len(result.all()) == 3

    def test_pending_contacts_filterable(self, sync_db: Session):
        u1 = make_user(sync_db, "filter_sender")
        r1, r2, r3 = [make_user(sync_db, f"filter_recv_{i}") for i in range(3)]
        make_contact(sync_db, u1, r1, status="pending")
        make_contact(sync_db, u1, r2, status="accepted")
        make_contact(sync_db, u1, r3, status="pending")
        result = sync_db.exec(
            select(ContactInDB).where(ContactInDB.sender_id == u1.id, ContactInDB.status == "pending")
        )
        assert len(result.all()) == 2


# ─── MessageInDB ──────────────────────────────────────────────────────────────

class TestMessageInDB:
    def _setup(self, db: Session, suffix: str = ""):
        u1 = make_user(db, f"msguser1{suffix}", lang="en")
        u2 = make_user(db, f"msguser2{suffix}", lang="fr")
        make_contact(db, u1, u2)
        return u1, u2

    def _make_msg(self, db: Session, u1: UserInDB, u2: UserInDB, **kwargs) -> MessageInDB:
        defaults = dict(
            contact_sender=u1.id,
            contact_receiver=u2.id,
            sender_id=u1.id,
            original_text="Hello",
            translated_text="Bonjour",
            from_lang="en",
            to_lang="fr",
        )
        defaults.update(kwargs)
        msg = MessageInDB(**defaults)
        db.add(msg)
        db.commit()
        db.refresh(msg)
        return msg

    def test_create_message(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_create")
        msg = self._make_msg(sync_db, u1, u2)
        assert msg.id is not None

    def test_id_is_uuid_string(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_uuid")
        msg = self._make_msg(sync_db, u1, u2)
        parsed = uuid.UUID(msg.id)
        assert str(parsed) == msg.id

    def test_two_messages_get_different_ids(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_diffid")
        m1 = self._make_msg(sync_db, u1, u2)
        m2 = self._make_msg(sync_db, u1, u2)
        assert m1.id != m2.id

    def test_default_input_type_is_text(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_deftype")
        msg = self._make_msg(sync_db, u1, u2)
        assert msg.input_type == "text"

    def test_input_type_voice(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_voice")
        msg = self._make_msg(sync_db, u1, u2, input_type="voice")
        assert msg.input_type == "voice"

    def test_sent_at_is_populated(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_sat")
        msg = self._make_msg(sync_db, u1, u2)
        assert msg.sent_at is not None

    def test_original_text_stored_verbatim(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_otxt")
        msg = self._make_msg(sync_db, u1, u2, original_text="こんにちは")
        assert msg.original_text == "こんにちは"

    def test_translated_text_stored_verbatim(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_ttxt")
        msg = self._make_msg(sync_db, u1, u2, translated_text="Hola")
        assert msg.translated_text == "Hola"

    def test_language_pair_stored(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_lang")
        msg = self._make_msg(sync_db, u1, u2, from_lang="ja", to_lang="de")
        assert msg.from_lang == "ja"
        assert msg.to_lang == "de"

    def test_sender_id_stored(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_sid")
        msg = self._make_msg(sync_db, u1, u2)
        assert msg.sender_id == u1.id

    def test_large_text_stored(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_large")
        big_text = "word " * 2000
        msg = self._make_msg(sync_db, u1, u2, original_text=big_text, translated_text=big_text)
        assert msg.original_text == big_text

    def test_query_messages_by_sender(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_qsend")
        self._make_msg(sync_db, u1, u2)
        self._make_msg(sync_db, u1, u2)
        result = sync_db.exec(select(MessageInDB).where(MessageInDB.sender_id == u1.id))
        assert len(result.all()) == 2

    def test_query_messages_by_language_pair(self, sync_db: Session):
        u1, u2 = self._setup(sync_db, "_qlang")
        self._make_msg(sync_db, u1, u2, from_lang="en", to_lang="fr")
        self._make_msg(sync_db, u1, u2, from_lang="en", to_lang="de")
        self._make_msg(sync_db, u1, u2, from_lang="ja", to_lang="en")
        result = sync_db.exec(
            select(MessageInDB).where(MessageInDB.from_lang == "en")
        )
        assert len(result.all()) == 2
