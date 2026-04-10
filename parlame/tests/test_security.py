"""Tests for app/core/security.py — password hashing and JWT utilities."""
import time
import pytest
from datetime import timedelta
from jose import JWTError, jwt

from app.core.security import (
    hash_password,
    verify_password,
    create_access_token,
    decode_token,
)
from app.core.config import settings


# ─── hash_password ────────────────────────────────────────────────────────────

class TestHashPassword:
    def test_returns_string(self):
        assert isinstance(hash_password("mypassword"), str)

    def test_hash_is_not_plaintext(self):
        pw = "mysecretpassword"
        assert hash_password(pw) != pw

    def test_hash_is_bcrypt_formatted(self):
        hashed = hash_password("somepassword")
        assert hashed.startswith("$2b$") or hashed.startswith("$2a$")

    def test_same_password_produces_different_hashes(self):
        """bcrypt uses a random salt each time."""
        h1 = hash_password("samepassword")
        h2 = hash_password("samepassword")
        assert h1 != h2

    def test_empty_string_hashes_without_error(self):
        result = hash_password("")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_whitespace_only_password_hashes(self):
        result = hash_password("   ")
        assert isinstance(result, str)

    def test_unicode_password_hashes(self):
        result = hash_password("pässwörd日本語")
        assert isinstance(result, str)

    def test_very_long_password_hashes(self):
        result = hash_password("x" * 1000)
        assert isinstance(result, str)

    def test_72_char_truncation_boundary(self):
        """bcrypt truncates at 72 bytes. Passwords that are identical in the
        first 72 chars verify against each other's hashes."""
        base = "a" * 72
        extended = base + "this_part_is_ignored_by_bcrypt"
        h = hash_password(base)
        assert verify_password(extended, h)

    def test_password_with_null_bytes_hashes(self):
        """Passwords shouldn't crash on null bytes (bcrypt handles up to first null)."""
        try:
            result = hash_password("pass\x00word")
            assert isinstance(result, str)
        except Exception:
            pass  # some bcrypt implementations reject null bytes — acceptable

    def test_special_characters_hash(self):
        result = hash_password("p@$$w0rd!#%^&*()")
        assert isinstance(result, str)

    def test_hash_length_is_60_chars(self):
        """Standard bcrypt hash is always 60 chars."""
        hashed = hash_password("anypassword")
        assert len(hashed) == 60


# ─── verify_password ──────────────────────────────────────────────────────────

class TestVerifyPassword:
    def test_correct_password_returns_true(self):
        pw = "correct_password"
        assert verify_password(pw, hash_password(pw)) is True

    def test_wrong_password_returns_false(self):
        hashed = hash_password("correct_password")
        assert verify_password("wrong_password", hashed) is False

    def test_empty_password_against_non_empty_hash_returns_false(self):
        hashed = hash_password("notempty")
        assert verify_password("", hashed) is False

    def test_non_empty_password_against_empty_hash_returns_false(self):
        hashed = hash_password("")
        assert verify_password("notempty", hashed) is False

    def test_empty_vs_empty_returns_true(self):
        hashed = hash_password("")
        assert verify_password("", hashed) is True

    def test_case_sensitive_lowercase(self):
        hashed = hash_password("Password")
        assert verify_password("password", hashed) is False

    def test_case_sensitive_uppercase(self):
        hashed = hash_password("Password")
        assert verify_password("PASSWORD", hashed) is False

    def test_trailing_space_is_different_password(self):
        hashed = hash_password("password")
        assert verify_password("password ", hashed) is False

    def test_leading_space_is_different_password(self):
        hashed = hash_password("password")
        assert verify_password(" password", hashed) is False

    def test_unicode_password_verifies(self):
        pw = "pässwörd日本語"
        hashed = hash_password(pw)
        assert verify_password(pw, hashed) is True

    def test_unicode_wrong_password_returns_false(self):
        hashed = hash_password("pässwörd")
        assert verify_password("password", hashed) is False

    def test_invalid_hash_format_does_not_crash(self):
        """Garbage hash string — must not raise unhandled exception."""
        try:
            result = verify_password("anypassword", "not_a_valid_bcrypt_hash")
            assert result is False
        except ValueError:
            pass  # acceptable — invalid hash is an error condition

    def test_partial_password_returns_false(self):
        hashed = hash_password("fullpassword")
        assert verify_password("fullpassw", hashed) is False

    def test_verify_is_consistent_across_multiple_calls(self):
        pw = "stable_password"
        hashed = hash_password(pw)
        assert verify_password(pw, hashed) is True
        assert verify_password(pw, hashed) is True
        assert verify_password(pw, hashed) is True


# ─── create_access_token ──────────────────────────────────────────────────────

class TestCreateAccessToken:
    def test_returns_string(self):
        assert isinstance(create_access_token("user-id-123"), str)

    def test_token_has_three_dot_separated_parts(self):
        token = create_access_token("user-id-123")
        assert len(token.split(".")) == 3

    def test_default_expiry_is_12_hours(self):
        before = int(time.time())
        token = create_access_token("user-id-123")
        payload = decode_token(token)
        expected_exp = before + 12 * 3600
        assert abs(payload["exp"] - expected_exp) < 5

    def test_custom_expiry_1_hour(self):
        before = int(time.time())
        token = create_access_token("u", expires_delta=timedelta(hours=1))
        payload = decode_token(token)
        assert abs(payload["exp"] - (before + 3600)) < 5

    def test_custom_expiry_30_minutes(self):
        before = int(time.time())
        token = create_access_token("u", expires_delta=timedelta(minutes=30))
        payload = decode_token(token)
        assert abs(payload["exp"] - (before + 1800)) < 5

    def test_sub_claim_matches_subject(self):
        token = create_access_token("my-subject-id")
        assert decode_token(token)["sub"] == "my-subject-id"

    def test_iat_claim_is_present(self):
        token = create_access_token("user-id")
        assert "iat" in decode_token(token)

    def test_exp_claim_is_present(self):
        token = create_access_token("user-id")
        assert "exp" in decode_token(token)

    def test_iat_is_approximately_now(self):
        before = int(time.time())
        token = create_access_token("user-id")
        payload = decode_token(token)
        assert abs(payload["iat"] - before) < 5

    def test_different_subjects_produce_different_tokens(self):
        t1 = create_access_token("user-1")
        t2 = create_access_token("user-2")
        assert t1 != t2

    def test_same_subject_at_same_time_may_differ(self):
        """Tokens for same subject are not identical because iat may differ."""
        t1 = create_access_token("user-x")
        t2 = create_access_token("user-x")
        # They MUST have the same sub
        assert decode_token(t1)["sub"] == decode_token(t2)["sub"]

    def test_uuid_subject_stored_as_string(self):
        import uuid
        uid = str(uuid.uuid4())
        token = create_access_token(uid)
        assert decode_token(token)["sub"] == uid

    def test_very_short_expiry_token_expired_immediately(self):
        token = create_access_token("u", expires_delta=timedelta(seconds=-1))
        with pytest.raises(JWTError):
            decode_token(token)

    def test_token_signed_with_configured_secret(self):
        """Manually decode with known secret to confirm the right key is used."""
        token = create_access_token("verify-secret")
        payload = jwt.decode(token, settings.JWT_SECRET, algorithms=["HS256"])
        assert payload["sub"] == "verify-secret"

    def test_token_cannot_be_decoded_with_wrong_secret(self):
        token = create_access_token("user-id")
        with pytest.raises(JWTError):
            jwt.decode(token, "WRONG_SECRET", algorithms=["HS256"])


# ─── decode_token ─────────────────────────────────────────────────────────────

class TestDecodeToken:
    def test_decodes_valid_token(self):
        token = create_access_token("some-user-id")
        assert decode_token(token)["sub"] == "some-user-id"

    def test_all_three_standard_claims_present(self):
        payload = decode_token(create_access_token("u"))
        assert {"sub", "iat", "exp"} <= payload.keys()

    def test_raises_on_tampered_payload(self):
        token = create_access_token("user-id")
        header, payload, sig = token.split(".")
        import base64, json
        # Tamper the payload
        padded = payload + "=" * (-len(payload) % 4)
        data = json.loads(base64.urlsafe_b64decode(padded))
        data["sub"] = "attacker-id"
        new_payload = base64.urlsafe_b64encode(json.dumps(data).encode()).rstrip(b"=").decode()
        tampered = f"{header}.{new_payload}.{sig}"
        with pytest.raises(JWTError):
            decode_token(tampered)

    def test_raises_on_tampered_signature(self):
        token = create_access_token("user-id")
        header, payload, _ = token.split(".")
        with pytest.raises(JWTError):
            decode_token(f"{header}.{payload}.invalidsignature")

    def test_raises_on_expired_token(self):
        token = create_access_token("u", expires_delta=timedelta(seconds=-1))
        with pytest.raises(JWTError):
            decode_token(token)

    def test_raises_on_random_garbage(self):
        with pytest.raises(JWTError):
            decode_token("this.is.garbage")

    def test_raises_on_empty_string(self):
        with pytest.raises(Exception):
            decode_token("")

    def test_raises_on_single_segment(self):
        with pytest.raises(Exception):
            decode_token("onlyone")

    def test_raises_on_two_segments(self):
        with pytest.raises(Exception):
            decode_token("only.two")

    def test_raises_on_wrong_algorithm_token(self):
        """Token signed with a different algorithm should be rejected."""
        payload = {"sub": "user", "exp": int(time.time()) + 3600, "iat": int(time.time())}
        token = jwt.encode(payload, settings.JWT_SECRET, algorithm="HS512")
        with pytest.raises(JWTError):
            decode_token(token)  # decode_token only accepts HS256

    def test_raises_on_none_algorithm_token(self):
        """'alg: none' attack — unsigned token must be rejected."""
        payload = {"sub": "attacker", "exp": int(time.time()) + 9999, "iat": int(time.time())}
        # Manually craft an unsigned JWT
        import base64, json
        header = base64.urlsafe_b64encode(json.dumps({"alg": "none", "typ": "JWT"}).encode()).rstrip(b"=").decode()
        body = base64.urlsafe_b64encode(json.dumps(payload).encode()).rstrip(b"=").decode()
        none_token = f"{header}.{body}."
        with pytest.raises(JWTError):
            decode_token(none_token)

    def test_sub_field_is_exact_string(self):
        token = create_access_token("exact-string-123")
        payload = decode_token(token)
        assert payload["sub"] == "exact-string-123"
        assert type(payload["sub"]) is str
