"""Tests for Pydantic schemas defined in app/routers/auth.py."""
import pytest
from pydantic import ValidationError

from app.routers.auth import (
    SignupRequest,
    LogInRequest,
    TokenResponse,
    UserVerificationRequest,
)


# ─── SignupRequest ─────────────────────────────────────────────────────────────

class TestSignupRequestValid:
    def test_all_fields_accepted(self):
        req = SignupRequest(username="valid_user", password="password123", main_lang="en")
        assert req.username == "valid_user"
        assert req.password == "password123"
        assert req.main_lang == "en"

    def test_username_lowercased(self):
        assert SignupRequest(username="TestUser", password="password123", main_lang="en").username == "testuser"

    def test_username_all_uppercase_lowercased(self):
        assert SignupRequest(username="UPPERCASE", password="password123", main_lang="en").username == "uppercase"

    def test_username_mixed_case_lowercased(self):
        assert SignupRequest(username="MiXeD_CaSe", password="password123", main_lang="en").username == "mixed_case"

    def test_username_underscore_accepted(self):
        req = SignupRequest(username="good_user", password="password123", main_lang="en")
        assert req.username == "good_user"

    def test_username_alphanumeric_accepted(self):
        req = SignupRequest(username="abc123", password="password123", main_lang="en")
        assert req.username == "abc123"

    def test_username_numbers_only_accepted(self):
        req = SignupRequest(username="12345", password="password123", main_lang="en")
        assert req.username == "12345"

    def test_username_underscores_only_accepted(self):
        req = SignupRequest(username="___", password="password123", main_lang="en")
        assert req.username == "___"

    def test_username_exactly_3_chars(self):
        req = SignupRequest(username="abc", password="password123", main_lang="en")
        assert len(req.username) == 3

    def test_username_exactly_20_chars(self):
        req = SignupRequest(username="a" * 20, password="password123", main_lang="en")
        assert len(req.username) == 20

    def test_password_exactly_8_chars(self):
        req = SignupRequest(username="validuser", password="12345678", main_lang="en")
        assert req.password == "12345678"

    def test_password_very_long_accepted(self):
        req = SignupRequest(username="validuser", password="x" * 500, main_lang="en")
        assert len(req.password) == 500

    def test_password_with_spaces_accepted(self):
        req = SignupRequest(username="validuser", password="pass word1", main_lang="en")
        assert req.password == "pass word1"

    def test_password_with_special_chars_accepted(self):
        req = SignupRequest(username="validuser", password="p@$$w0rd!", main_lang="en")
        assert req.password == "p@$$w0rd!"

    def test_password_not_modified_by_validator(self):
        """Schema must NOT hash or transform the password — that's the route's job."""
        pw = "rawpassword123"
        req = SignupRequest(username="validuser", password=pw, main_lang="fr")
        assert req.password == pw

    def test_main_lang_arbitrary_string_accepted(self):
        req = SignupRequest(username="validuser", password="password123", main_lang="zh-CN")
        assert req.main_lang == "zh-CN"

    def test_extra_fields_ignored(self):
        req = SignupRequest(username="validuser", password="password123", main_lang="en", extra_field="ignored")
        assert not hasattr(req, "extra_field")


class TestSignupRequestInvalid:
    def test_username_2_chars_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="ab", password="password123", main_lang="en")

    def test_username_1_char_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="a", password="password123", main_lang="en")

    def test_username_empty_string_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="", password="password123", main_lang="en")

    def test_username_21_chars_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="a" * 21, password="password123", main_lang="en")

    def test_username_50_chars_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="a" * 50, password="password123", main_lang="en")

    def test_username_with_space_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="bad user", password="password123", main_lang="en")

    def test_username_with_hyphen_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="bad-user", password="password123", main_lang="en")

    def test_username_with_dot_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="bad.user", password="password123", main_lang="en")

    def test_username_with_at_sign_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="bad@user", password="password123", main_lang="en")

    def test_username_with_exclamation_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="bad!user", password="password123", main_lang="en")

    def test_username_unicode_raises(self):
        """Non-ASCII characters must be rejected by the regex."""
        with pytest.raises(ValidationError):
            SignupRequest(username="üser123", password="password123", main_lang="en")

    def test_username_emoji_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="user😀", password="password123", main_lang="en")

    def test_username_leading_space_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username=" user", password="password123", main_lang="en")

    def test_username_trailing_space_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="user ", password="password123", main_lang="en")

    def test_password_7_chars_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="validuser", password="1234567", main_lang="en")

    def test_password_empty_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="validuser", password="", main_lang="en")

    def test_username_missing_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(password="password123", main_lang="en")

    def test_password_missing_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="validuser", main_lang="en")

    def test_main_lang_missing_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="validuser", password="password123")

    def test_completely_empty_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest()

    def test_none_username_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username=None, password="password123", main_lang="en")

    def test_none_password_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="validuser", password=None, main_lang="en")

    def test_integer_username_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username=12345, password="password123", main_lang="en")

    def test_sql_injection_in_username_raises(self):
        """SQL injection via username is blocked by the alphanumeric regex."""
        with pytest.raises(ValidationError):
            SignupRequest(username="'; DROP TABLE users; --", password="password123", main_lang="en")

    def test_newline_in_username_raises(self):
        with pytest.raises(ValidationError):
            SignupRequest(username="user\nname", password="password123", main_lang="en")


# ─── LogInRequest ─────────────────────────────────────────────────────────────

class TestLogInRequest:
    def test_valid_data(self):
        req = LogInRequest(username="someuser", password="somepass")
        assert req.username == "someuser"
        assert req.password == "somepass"

    def test_username_not_lowercased(self):
        """LogInRequest has no validator — MixedCase is preserved."""
        req = LogInRequest(username="MixedCase", password="pass")
        assert req.username == "MixedCase"

    def test_empty_string_username_accepted(self):
        """LogInRequest has no min_length — routes return 401 for bad credentials."""
        req = LogInRequest(username="", password="pass")
        assert req.username == ""

    def test_empty_string_password_accepted(self):
        req = LogInRequest(username="user", password="")
        assert req.password == ""

    def test_password_with_spaces_accepted(self):
        req = LogInRequest(username="user", password="pass word")
        assert req.password == "pass word"

    def test_very_long_inputs_accepted(self):
        req = LogInRequest(username="u" * 1000, password="p" * 1000)
        assert len(req.username) == 1000

    def test_username_required(self):
        with pytest.raises(ValidationError):
            LogInRequest(password="somepass")

    def test_password_required(self):
        with pytest.raises(ValidationError):
            LogInRequest(username="someuser")

    def test_empty_body_raises(self):
        with pytest.raises(ValidationError):
            LogInRequest()

    def test_none_username_raises(self):
        with pytest.raises(ValidationError):
            LogInRequest(username=None, password="pass")

    def test_none_password_raises(self):
        with pytest.raises(ValidationError):
            LogInRequest(username="user", password=None)

    def test_special_chars_in_credentials_accepted(self):
        req = LogInRequest(username="user@domain.com", password="p@$$w0rd!")
        assert req.username == "user@domain.com"


# ─── TokenResponse ────────────────────────────────────────────────────────────

class TestTokenResponse:
    def test_valid_response(self):
        resp = TokenResponse(access_token="abc.def.ghi", user_id="user-123")
        assert resp.access_token == "abc.def.ghi"
        assert resp.token_type == "bearer"
        assert resp.user_id == "user-123"

    def test_default_token_type_is_bearer(self):
        assert TokenResponse(access_token="token", user_id="id").token_type == "bearer"

    def test_token_type_can_be_overridden(self):
        resp = TokenResponse(access_token="token", token_type="custom", user_id="id")
        assert resp.token_type == "custom"

    def test_access_token_required(self):
        with pytest.raises(ValidationError):
            TokenResponse(user_id="id")

    def test_user_id_required(self):
        with pytest.raises(ValidationError):
            TokenResponse(access_token="token")

    def test_both_required_fields_missing(self):
        with pytest.raises(ValidationError):
            TokenResponse()

    def test_access_token_is_string(self):
        resp = TokenResponse(access_token="tok", user_id="uid")
        assert type(resp.access_token) is str

    def test_user_id_is_string(self):
        resp = TokenResponse(access_token="tok", user_id="uid")
        assert type(resp.user_id) is str

    def test_uuid_user_id_accepted(self):
        import uuid
        uid = str(uuid.uuid4())
        resp = TokenResponse(access_token="tok", user_id=uid)
        assert resp.user_id == uid


# ─── UserVerificationRequest ──────────────────────────────────────────────────

class TestUserVerificationRequest:
    def test_valid_request(self):
        req = UserVerificationRequest(access_token="abc.def.ghi")
        assert req.access_token == "abc.def.ghi"
        assert req.token_type == "bearer"

    def test_default_token_type_is_bearer(self):
        assert UserVerificationRequest(access_token="tok").token_type == "bearer"

    def test_token_type_overridable(self):
        req = UserVerificationRequest(access_token="tok", token_type="other")
        assert req.token_type == "other"

    def test_access_token_required(self):
        with pytest.raises(ValidationError):
            UserVerificationRequest()

    def test_empty_string_access_token_accepted(self):
        """Schema accepts empty string — route validates and returns 401."""
        req = UserVerificationRequest(access_token="")
        assert req.access_token == ""

    def test_none_access_token_raises(self):
        with pytest.raises(ValidationError):
            UserVerificationRequest(access_token=None)

    def test_garbage_token_string_accepted_by_schema(self):
        """Schema doesn't validate JWT format — that's the route's responsibility."""
        req = UserVerificationRequest(access_token="not.a.real.jwt.at.all")
        assert req.access_token == "not.a.real.jwt.at.all"

    def test_extra_fields_ignored(self):
        req = UserVerificationRequest(access_token="tok", username="sneaky", password="evil")
        assert not hasattr(req, "username")
        assert not hasattr(req, "password")
