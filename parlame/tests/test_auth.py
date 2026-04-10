"""
Integration tests for /auth endpoints — POST /signup, POST /login, POST /me.

Each test gets a fresh async SQLite database via the `client` fixture in conftest.py.
"""
import uuid
import pytest
import httpx
from datetime import timedelta

from app.core.security import create_access_token, decode_token, hash_password


SIGNUP_URL = "/auth/signup"
LOGIN_URL  = "/auth/login"
ME_URL     = "/auth/me"

VALID_USER = {
    "username": "testuser",
    "password": "securepass123",
    "main_lang": "en",
}


async def signup(client: httpx.AsyncClient, **overrides) -> httpx.Response:
    return await client.post(SIGNUP_URL, json={**VALID_USER, **overrides})


async def login(client: httpx.AsyncClient, username="testuser", password="securepass123") -> httpx.Response:
    return await client.post(LOGIN_URL, json={"username": username, "password": password})


# ─── POST /auth/signup ────────────────────────────────────────────────────────

class TestSignup:
    # ── happy path ────────────────────────────────────────────────────────────

    async def test_returns_200(self, client):
        assert (await signup(client)).status_code == 200

    async def test_response_contains_access_token(self, client):
        assert "access_token" in (await signup(client)).json()

    async def test_response_contains_user_id(self, client):
        assert "user_id" in (await signup(client)).json()

    async def test_token_type_is_bearer(self, client):
        assert (await signup(client)).json()["token_type"] == "bearer"

    async def test_access_token_is_valid_jwt(self, client):
        token = (await signup(client)).json()["access_token"]
        payload = decode_token(token)
        assert "sub" in payload

    async def test_token_sub_matches_user_id(self, client):
        data = (await signup(client)).json()
        assert decode_token(data["access_token"])["sub"] == data["user_id"]

    async def test_user_id_is_valid_uuid(self, client):
        user_id = (await signup(client)).json()["user_id"]
        parsed = uuid.UUID(user_id)
        assert str(parsed) == user_id

    async def test_username_stored_lowercase(self, client):
        """Signup with mixed case; second signup with lowercase should conflict."""
        r1 = await signup(client, username="TestUser")
        assert r1.status_code == 200
        r2 = await signup(client, username="testuser")
        assert r2.status_code == 400

    async def test_different_users_get_different_ids(self, client):
        id1 = (await signup(client, username="user_one")).json()["user_id"]
        id2 = (await signup(client, username="user_two")).json()["user_id"]
        assert id1 != id2

    async def test_different_users_get_different_tokens(self, client):
        t1 = (await signup(client, username="user_one")).json()["access_token"]
        t2 = (await signup(client, username="user_two")).json()["access_token"]
        assert t1 != t2

    async def test_token_not_expired_immediately(self, client):
        import time
        token = (await signup(client)).json()["access_token"]
        payload = decode_token(token)
        assert payload["exp"] > int(time.time())

    # ── duplicate / conflict ──────────────────────────────────────────────────

    async def test_duplicate_username_returns_400(self, client):
        await signup(client)
        r2 = await signup(client)
        assert r2.status_code == 400

    async def test_duplicate_error_message_mentions_username(self, client):
        await signup(client)
        detail = (await signup(client)).json()["detail"].lower()
        assert "username" in detail

    async def test_case_variant_treated_as_duplicate(self, client):
        await signup(client, username="myuser")
        r = await signup(client, username="MyUser")
        assert r.status_code == 400

    # ── validation failures ───────────────────────────────────────────────────

    async def test_short_password_returns_422(self, client):
        assert (await signup(client, password="short")).status_code == 422

    async def test_7_char_password_returns_422(self, client):
        assert (await signup(client, password="1234567")).status_code == 422

    async def test_short_username_returns_422(self, client):
        assert (await signup(client, username="ab")).status_code == 422

    async def test_username_with_hyphen_returns_422(self, client):
        assert (await signup(client, username="bad-name")).status_code == 422

    async def test_username_with_space_returns_422(self, client):
        assert (await signup(client, username="bad name")).status_code == 422

    async def test_username_with_at_sign_returns_422(self, client):
        assert (await signup(client, username="user@host")).status_code == 422

    async def test_username_21_chars_returns_422(self, client):
        assert (await signup(client, username="a" * 21)).status_code == 422

    async def test_missing_main_lang_returns_422(self, client):
        r = await client.post(SIGNUP_URL, json={"username": "validuser", "password": "password123"})
        assert r.status_code == 422

    async def test_missing_password_returns_422(self, client):
        r = await client.post(SIGNUP_URL, json={"username": "validuser", "main_lang": "en"})
        assert r.status_code == 422

    async def test_missing_username_returns_422(self, client):
        r = await client.post(SIGNUP_URL, json={"password": "password123", "main_lang": "en"})
        assert r.status_code == 422

    async def test_empty_body_returns_422(self, client):
        assert (await client.post(SIGNUP_URL, json={})).status_code == 422

    async def test_non_json_body_returns_422(self, client):
        r = await client.post(SIGNUP_URL, content="not json", headers={"Content-Type": "application/json"})
        assert r.status_code == 422

    async def test_get_method_returns_405(self, client):
        assert (await client.get(SIGNUP_URL)).status_code == 405

    async def test_put_method_returns_405(self, client):
        assert (await client.put(SIGNUP_URL, json=VALID_USER)).status_code == 405

    async def test_delete_method_returns_405(self, client):
        assert (await client.delete(SIGNUP_URL)).status_code == 405

    # ── security properties ───────────────────────────────────────────────────

    async def test_password_is_not_returned_in_response(self, client):
        data = (await signup(client)).json()
        assert "password" not in data

    async def test_sql_injection_in_username_rejected(self, client):
        """SQL injection in username is blocked by the alphanumeric regex."""
        r = await signup(client, username="'; DROP TABLE users; --")
        assert r.status_code == 422

    async def test_xss_in_username_rejected(self, client):
        r = await signup(client, username="<script>alert(1)</script>")
        assert r.status_code == 422


# ─── POST /auth/login ─────────────────────────────────────────────────────────

class TestLogin:
    async def _register(self, client):
        await signup(client)

    # ── happy path ────────────────────────────────────────────────────────────

    async def test_returns_200(self, client):
        await self._register(client)
        assert (await login(client)).status_code == 200

    async def test_response_has_access_token(self, client):
        await self._register(client)
        assert "access_token" in (await login(client)).json()

    async def test_response_has_user_id(self, client):
        await self._register(client)
        assert "user_id" in (await login(client)).json()

    async def test_token_type_is_bearer(self, client):
        await self._register(client)
        assert (await login(client)).json()["token_type"] == "bearer"

    async def test_token_is_valid_jwt(self, client):
        await self._register(client)
        token = (await login(client)).json()["access_token"]
        payload = decode_token(token)
        assert "sub" in payload

    async def test_login_token_sub_matches_user_id(self, client):
        await self._register(client)
        data = (await login(client)).json()
        assert decode_token(data["access_token"])["sub"] == data["user_id"]

    async def test_login_and_signup_return_same_user_id(self, client):
        signup_id = (await signup(client)).json()["user_id"]
        login_id = (await login(client)).json()["user_id"]
        assert signup_id == login_id

    async def test_token_not_expired_immediately(self, client):
        import time
        await self._register(client)
        token = (await login(client)).json()["access_token"]
        assert decode_token(token)["exp"] > int(time.time())

    # ── credential failures ───────────────────────────────────────────────────

    async def test_wrong_password_returns_401(self, client):
        await self._register(client)
        assert (await login(client, password="wrongpassword")).status_code == 401

    async def test_nonexistent_user_returns_401(self, client):
        assert (await login(client, username="ghost")).status_code == 401

    async def test_empty_password_returns_401(self, client):
        await self._register(client)
        assert (await login(client, password="")).status_code == 401

    async def test_wrong_case_username_returns_401(self, client):
        """Username stored as lowercase; login with mixed case must fail."""
        await self._register(client)
        assert (await login(client, username="TestUser")).status_code == 401

    async def test_uppercase_username_returns_401(self, client):
        await self._register(client)
        assert (await login(client, username="TESTUSER")).status_code == 401

    async def test_password_one_char_off_returns_401(self, client):
        await self._register(client)
        assert (await login(client, password="securepass124")).status_code == 401

    async def test_password_with_extra_space_returns_401(self, client):
        await self._register(client)
        assert (await login(client, password="securepass123 ")).status_code == 401

    async def test_error_message_does_not_reveal_which_field_is_wrong(self, client):
        """Security: detail should be the same for bad user vs bad password."""
        await self._register(client)
        bad_user_detail = (await login(client, username="nobody")).json()["detail"]
        bad_pass_detail = (await login(client, password="wrongpass")).json()["detail"]
        assert bad_user_detail == bad_pass_detail

    async def test_401_includes_www_authenticate_header(self, client):
        r = await login(client, username="nobody")
        assert "www-authenticate" in {k.lower() for k in r.headers}

    # ── validation failures ───────────────────────────────────────────────────

    async def test_missing_password_returns_422(self, client):
        r = await client.post(LOGIN_URL, json={"username": "testuser"})
        assert r.status_code == 422

    async def test_missing_username_returns_422(self, client):
        r = await client.post(LOGIN_URL, json={"password": "securepass123"})
        assert r.status_code == 422

    async def test_empty_body_returns_422(self, client):
        assert (await client.post(LOGIN_URL, json={})).status_code == 422

    async def test_get_method_returns_405(self, client):
        assert (await client.get(LOGIN_URL)).status_code == 405

    # ── security ──────────────────────────────────────────────────────────────

    async def test_password_not_returned_in_response(self, client):
        await self._register(client)
        data = (await login(client)).json()
        assert "password" not in data

    async def test_sql_injection_in_password_returns_401_not_500(self, client):
        await self._register(client)
        r = await login(client, password="' OR '1'='1")
        assert r.status_code == 401


# ─── POST /auth/me ────────────────────────────────────────────────────────────

class TestMe:
    async def _signed_up(self, client) -> dict:
        return (await signup(client)).json()

    # ── happy path ────────────────────────────────────────────────────────────

    async def test_returns_200_with_valid_token(self, client):
        data = await self._signed_up(client)
        r = await client.post(ME_URL, json={"access_token": data["access_token"]})
        assert r.status_code == 200

    async def test_returns_user_id(self, client):
        data = await self._signed_up(client)
        r = await client.post(ME_URL, json={"access_token": data["access_token"]})
        assert r.json()["id"] == data["user_id"]

    async def test_returns_username(self, client):
        await signup(client, username="knownuser")
        token = (await signup(client, username="knownuser2")).json()["access_token"]
        r = await client.post(ME_URL, json={"access_token": token})
        assert r.json()["username"] == "knownuser2"

    async def test_returns_main_lang(self, client):
        token = (await signup(client, main_lang="fr")).json()["access_token"]
        r = await client.post(ME_URL, json={"access_token": token})
        assert r.json()["main_lang"] == "fr"

    async def test_login_token_also_works_for_me(self, client):
        """Token issued at login must be accepted by /me."""
        await signup(client)
        token = (await login(client)).json()["access_token"]
        r = await client.post(ME_URL, json={"access_token": token})
        assert r.status_code == 200

    async def test_me_id_matches_login_user_id(self, client):
        await signup(client)
        login_data = (await login(client)).json()
        me_data = (await client.post(ME_URL, json={"access_token": login_data["access_token"]})).json()
        assert me_data["id"] == login_data["user_id"]

    async def test_password_not_returned(self, client):
        data = await self._signed_up(client)
        r = await client.post(ME_URL, json={"access_token": data["access_token"]})
        assert "password" not in r.json()

    # ── token failures ────────────────────────────────────────────────────────

    async def test_invalid_token_returns_401(self, client):
        r = await client.post(ME_URL, json={"access_token": "bad.token.here"})
        assert r.status_code == 401

    async def test_empty_token_returns_401(self, client):
        r = await client.post(ME_URL, json={"access_token": ""})
        assert r.status_code == 401

    async def test_garbage_string_returns_401(self, client):
        r = await client.post(ME_URL, json={"access_token": "notjwtatall"})
        assert r.status_code == 401

    async def test_expired_token_returns_401(self, client):
        expired = create_access_token("some-id", expires_delta=timedelta(seconds=-1))
        r = await client.post(ME_URL, json={"access_token": expired})
        assert r.status_code == 401

    async def test_tampered_signature_returns_401(self, client):
        data = await self._signed_up(client)
        token = data["access_token"]
        header, payload, _ = token.split(".")
        tampered = f"{header}.{payload}.INVALIDSIG"
        r = await client.post(ME_URL, json={"access_token": tampered})
        assert r.status_code == 401

    async def test_token_for_nonexistent_user_returns_401(self, client):
        fake_id = str(uuid.uuid4())
        token = create_access_token(subject=fake_id)
        r = await client.post(ME_URL, json={"access_token": token})
        assert r.status_code == 401

    async def test_token_with_missing_sub_claim_returns_401(self, client):
        """Manually craft a token with no 'sub' field."""
        import time
        from jose import jwt as jose_jwt
        from app.core.config import settings
        payload = {"iat": int(time.time()), "exp": int(time.time()) + 3600}  # no sub
        token = jose_jwt.encode(payload, settings.JWT_SECRET, algorithm="HS256")
        r = await client.post(ME_URL, json={"access_token": token})
        assert r.status_code == 401

    async def test_missing_token_field_returns_422(self, client):
        assert (await client.post(ME_URL, json={})).status_code == 422

    async def test_empty_body_returns_422(self, client):
        r = await client.post(ME_URL, content="", headers={"Content-Type": "application/json"})
        assert r.status_code in (422, 400)

    async def test_get_method_returns_405(self, client):
        assert (await client.get(ME_URL)).status_code == 405
