"""
Integration tests for /contact endpoints.

Routes under test:
  POST   /contact/add/{recipient_id}  — send a contact invite
  PATCH  /contact/accept/{sender_id}  — accept a pending invite
  GET    /contact/pending             — list invites directed at the current user

Every test gets a fresh DB via the `client` fixture (conftest.py).
Auth is handled by signing up users and passing Bearer tokens.
"""
import pytest
import httpx

from app.core.security import create_access_token

SIGNUP = "/auth/signup"
ADD    = "/contact/add"
ACCEPT = "/contact/accept"
PENDING = "/contact/pending"


# ─── helpers ──────────────────────────────────────────────────────────────────

async def register(client: httpx.AsyncClient, username: str, lang: str = "en") -> dict:
    r = await client.post(SIGNUP, json={"username": username, "password": "password123", "main_lang": lang})
    assert r.status_code == 200, r.text
    return r.json()          # {"access_token": ..., "user_id": ..., "token_type": ...}


def auth(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


async def add(client, token, recipient_id):
    return await client.post(f"{ADD}/{recipient_id}", headers=auth(token))


async def accept(client, token, sender_id):
    return await client.patch(f"{ACCEPT}/{sender_id}", headers=auth(token))


async def pending(client, token):
    return await client.get(PENDING, headers=auth(token))


# ─── POST /contact/add/{recipient_id} ─────────────────────────────────────────

class TestSendContactInvite:
    # ── happy path ────────────────────────────────────────────────────────────

    async def test_returns_200_on_success(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        r = await add(client, a["access_token"], b["user_id"])
        assert r.status_code == 200

    async def test_response_message(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        r = await add(client, a["access_token"], b["user_id"])
        assert r.json()["message"] == "Contact invite sent"

    async def test_invite_appears_in_recipients_pending(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await pending(client, b["access_token"])
        assert r.status_code == 200
        rows = r.json()
        assert len(rows) == 1
        assert rows[0]["sender_id"] == a["user_id"]

    async def test_invite_does_not_appear_in_senders_pending(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await pending(client, a["access_token"])
        assert r.json() == []

    async def test_multiple_users_can_invite_same_recipient(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        c = await register(client, "carol")
        await add(client, a["access_token"], c["user_id"])
        await add(client, b["access_token"], c["user_id"])
        r = await pending(client, c["access_token"])
        assert len(r.json()) == 2

    # ── self-invite ───────────────────────────────────────────────────────────

    async def test_self_invite_returns_400(self, client):
        a = await register(client, "alice")
        r = await add(client, a["access_token"], a["user_id"])
        assert r.status_code == 400

    async def test_self_invite_error_message(self, client):
        a = await register(client, "alice")
        r = await add(client, a["access_token"], a["user_id"])
        assert "yourself" in r.json()["detail"].lower()

    # ── non-existent recipient ────────────────────────────────────────────────

    async def test_nonexistent_recipient_returns_404(self, client):
        import uuid
        a = await register(client, "alice")
        r = await add(client, a["access_token"], str(uuid.uuid4()))
        assert r.status_code == 404

    async def test_nonexistent_recipient_error_message(self, client):
        import uuid
        a = await register(client, "alice")
        r = await add(client, a["access_token"], str(uuid.uuid4()))
        assert "account" in r.json()["detail"].lower()

    # ── duplicate detection (both directions) ─────────────────────────────────

    async def test_duplicate_invite_same_direction_returns_400(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await add(client, a["access_token"], b["user_id"])
        assert r.status_code == 400

    async def test_reverse_invite_also_blocked(self, client):
        """A→B exists; B tries to add A — must be blocked (same relationship)."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await add(client, b["access_token"], a["user_id"])
        assert r.status_code == 400

    async def test_reverse_invite_error_mentions_existing_request(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await add(client, b["access_token"], a["user_id"])
        assert "already exists" in r.json()["detail"].lower()

    async def test_accepted_contact_blocks_new_invite(self, client):
        """After A→B is accepted, neither A nor B can send a new invite."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        await accept(client, b["access_token"], a["user_id"])
        r = await add(client, a["access_token"], b["user_id"])
        assert r.status_code == 400

    # ── authentication ────────────────────────────────────────────────────────

    async def test_no_token_returns_403(self, client):
        b = await register(client, "bob")
        r = await client.post(f"{ADD}/{b['user_id']}")
        assert r.status_code == 401

    async def test_invalid_token_returns_403(self, client):
        b = await register(client, "bob")
        r = await client.post(f"{ADD}/{b['user_id']}", headers=auth("bad.token.here"))
        assert r.status_code == 401

    async def test_expired_token_returns_403(self, client):
        from datetime import timedelta
        a = await register(client, "alice")
        b = await register(client, "bob")
        expired = create_access_token(a["user_id"], expires_delta=timedelta(seconds=-1))
        r = await client.post(f"{ADD}/{b['user_id']}", headers=auth(expired))
        assert r.status_code == 401

    async def test_token_for_deleted_user_returns_403(self, client):
        import uuid
        b = await register(client, "bob")
        ghost_token = create_access_token(str(uuid.uuid4()))
        r = await client.post(f"{ADD}/{b['user_id']}", headers=auth(ghost_token))
        assert r.status_code == 401


# ─── PATCH /contact/accept/{sender_id} ────────────────────────────────────────

class TestAcceptContactInvite:
    # ── happy path ────────────────────────────────────────────────────────────

    async def test_returns_200_on_success(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await accept(client, b["access_token"], a["user_id"])
        assert r.status_code == 200

    async def test_response_message(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await accept(client, b["access_token"], a["user_id"])
        assert "accepted" in r.json()["message"].lower()

    async def test_accepted_invite_disappears_from_pending(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        await accept(client, b["access_token"], a["user_id"])
        r = await pending(client, b["access_token"])
        assert r.json() == []

    async def test_only_correct_invite_is_accepted(self, client):
        """Accepting A→B must not affect C→B."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        c = await register(client, "carol")
        await add(client, a["access_token"], b["user_id"])
        await add(client, c["access_token"], b["user_id"])
        await accept(client, b["access_token"], a["user_id"])
        r = await pending(client, b["access_token"])
        rows = r.json()
        assert len(rows) == 1
        assert rows[0]["sender_id"] == c["user_id"]

    # ── wrong recipient ───────────────────────────────────────────────────────

    async def test_wrong_recipient_cannot_accept(self, client):
        """C tries to accept an invite sent to B — must be blocked."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        c = await register(client, "carol")
        await add(client, a["access_token"], b["user_id"])
        # C tries to accept A's invite to B (A→B row doesn't have contact_id=C)
        r = await accept(client, c["access_token"], a["user_id"])
        assert r.status_code == 404  # row (sender=A, contact=C) does not exist

    async def test_sender_cannot_accept_own_invite(self, client):
        """A sent invite to B; A tries to accept it — row (sender=A, contact=A) doesn't exist."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await accept(client, a["access_token"], a["user_id"])
        assert r.status_code == 404

    # ── non-existent invite ───────────────────────────────────────────────────

    async def test_nonexistent_invite_returns_404(self, client):
        import uuid
        b = await register(client, "bob")
        r = await accept(client, b["access_token"], str(uuid.uuid4()))
        assert r.status_code == 404

    async def test_no_invite_ever_sent_returns_404(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        # B tries to accept but A never sent an invite
        r = await accept(client, b["access_token"], a["user_id"])
        assert r.status_code == 404

    # ── already accepted ──────────────────────────────────────────────────────

    async def test_accepting_already_accepted_returns_400(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        await accept(client, b["access_token"], a["user_id"])
        r = await accept(client, b["access_token"], a["user_id"])
        assert r.status_code == 400

    async def test_already_accepted_error_message(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        await accept(client, b["access_token"], a["user_id"])
        r = await accept(client, b["access_token"], a["user_id"])
        assert "already" in r.json()["detail"].lower()

    # ── method enforcement ────────────────────────────────────────────────────

    async def test_get_method_returns_405(self, client):
        """Endpoint is PATCH — GET must be rejected."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await client.get(f"{ACCEPT}/{a['user_id']}", headers=auth(b["access_token"]))
        assert r.status_code == 405

    async def test_post_method_returns_405(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await client.post(f"{ACCEPT}/{a['user_id']}", headers=auth(b["access_token"]))
        assert r.status_code == 405

    # ── authentication ────────────────────────────────────────────────────────

    async def test_no_token_returns_403(self, client):
        import uuid
        r = await client.patch(f"{ACCEPT}/{uuid.uuid4()}")
        assert r.status_code == 401

    async def test_invalid_token_returns_403(self, client):
        import uuid
        r = await client.patch(f"{ACCEPT}/{uuid.uuid4()}", headers=auth("garbage"))
        assert r.status_code == 401


# ─── GET /contact/pending ─────────────────────────────────────────────────────

class TestGetPendingContacts:
    # ── happy path ────────────────────────────────────────────────────────────

    async def test_returns_200(self, client):
        a = await register(client, "alice")
        r = await pending(client, a["access_token"])
        assert r.status_code == 200

    async def test_empty_list_when_no_invites(self, client):
        a = await register(client, "alice")
        r = await pending(client, a["access_token"])
        assert r.json() == []

    async def test_returns_one_pending_invite(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        r = await pending(client, b["access_token"])
        assert len(r.json()) == 1

    async def test_pending_row_has_correct_fields(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        row = (await pending(client, b["access_token"])).json()[0]
        assert row["sender_id"] == a["user_id"]
        assert row["status"] == "pending"
        assert "added_at" in row

    async def test_only_invites_to_me_appear(self, client):
        """Invites sent BY me (not TO me) must not show up."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        c = await register(client, "carol")
        await add(client, a["access_token"], b["user_id"])  # A→B
        await add(client, a["access_token"], c["user_id"])  # A→C
        # B's pending: only A→B
        b_pending = (await pending(client, b["access_token"])).json()
        assert len(b_pending) == 1
        assert b_pending[0]["sender_id"] == a["user_id"]

    async def test_accepted_invites_not_in_pending(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        await add(client, a["access_token"], b["user_id"])
        await accept(client, b["access_token"], a["user_id"])
        r = await pending(client, b["access_token"])
        assert r.json() == []

    async def test_multiple_pending_all_returned(self, client):
        a = await register(client, "alice")
        b = await register(client, "bob")
        c = await register(client, "carol")
        target = await register(client, "target")
        await add(client, a["access_token"], target["user_id"])
        await add(client, b["access_token"], target["user_id"])
        await add(client, c["access_token"], target["user_id"])
        r = await pending(client, target["access_token"])
        assert len(r.json()) == 3

    async def test_pending_only_shows_status_pending(self, client):
        """Mix of pending and accepted: only pending rows returned."""
        a = await register(client, "alice")
        b = await register(client, "bob")
        c = await register(client, "carol")
        await add(client, a["access_token"], b["user_id"])   # pending
        await add(client, c["access_token"], b["user_id"])   # will be accepted
        await accept(client, b["access_token"], c["user_id"])
        r = await pending(client, b["access_token"])
        rows = r.json()
        assert len(rows) == 1
        assert rows[0]["sender_id"] == a["user_id"]
        assert all(row["status"] == "pending" for row in rows)

    # ── authentication ────────────────────────────────────────────────────────

    async def test_no_token_returns_403(self, client):
        r = await client.get(PENDING)
        assert r.status_code == 401

    async def test_invalid_token_returns_403(self, client):
        r = await client.get(PENDING, headers=auth("not.a.token"))
        assert r.status_code == 401

    async def test_expired_token_returns_403(self, client):
        from datetime import timedelta
        a = await register(client, "alice")
        expired = create_access_token(a["user_id"], expires_delta=timedelta(seconds=-1))
        r = await client.get(PENDING, headers=auth(expired))
        assert r.status_code == 401

    async def test_token_for_nonexistent_user_returns_403(self, client):
        import uuid
        ghost_token = create_access_token(str(uuid.uuid4()))
        r = await client.get(PENDING, headers=auth(ghost_token))
        assert r.status_code == 401
