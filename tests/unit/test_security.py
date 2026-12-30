import time

import jwt
import pytest

from app.config import Settings
from app.security import (
    ALL_PERMISSIONS,
    RateLimiter,
    TokenError,
    allowed_classifications,
    decode_token,
    hash_password,
    issue_token,
    mask_email,
    mask_payload,
    mask_text,
    permissions_for,
    verify_password,
)


def test_password_hash_round_trip_and_rejects_wrong_password():
    stored = hash_password("correct-horse-1")
    assert verify_password("correct-horse-1", stored)
    assert not verify_password("wrong-horse-1", stored)


@pytest.mark.parametrize("stored", ["", "pbkdf2_sha256$x$y$z", "md5$1$aa$bb", "no-dollars"])
def test_malformed_stored_hash_never_verifies(stored):
    assert verify_password("anything", stored) is False


def test_token_round_trip(settings: Settings):
    token, ttl = issue_token(settings, user_id="u-1", tenant_id="t-1")
    claims = decode_token(settings, token)
    assert claims["sub"] == "u-1" and claims["tid"] == "t-1"
    assert ttl == settings.jwt_ttl_seconds


def test_expired_token_is_rejected(settings: Settings):
    old = int(time.time()) - settings.jwt_ttl_seconds - 600
    token, _ = issue_token(settings, user_id="u", tenant_id="t", now=old)
    with pytest.raises(TokenError):
        decode_token(settings, token)


def test_token_for_another_audience_is_rejected(settings: Settings):
    other = Settings(environment="test", jwt_audience="someone-else")
    token, _ = issue_token(other, user_id="u", tenant_id="t")
    with pytest.raises(TokenError):
        decode_token(settings, token)


def test_token_without_tenant_claim_is_rejected(settings: Settings):
    now = int(time.time())
    claims = {"iss": settings.jwt_issuer, "aud": settings.jwt_audience, "sub": "u", "iat": now, "exp": now + 60}
    token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    with pytest.raises(TokenError):
        decode_token(settings, token)


def test_token_signed_with_another_key_is_rejected(settings: Settings):
    now = int(time.time())
    claims = {"iss": settings.jwt_issuer, "aud": settings.jwt_audience, "sub": "u", "tid": "t",
              "iat": now, "exp": now + 60}
    forged = jwt.encode(claims, "x" * 40, algorithm="HS256")
    with pytest.raises(TokenError):
        decode_token(settings, forged)


def test_permissions_follow_roles():
    assert permissions_for(["platform_admin"]) == ALL_PERMISSIONS
    business = permissions_for(["business_user"])
    assert "runs:write" in business and "agents:write" not in business
    assert permissions_for(["no_such_role"]) == frozenset()


def test_clearance_comes_from_the_most_privileged_role():
    assert allowed_classifications(["business_user"]) == ("public", "internal")
    assert allowed_classifications(["agent_developer"]) == ("public", "internal", "confidential")
    assert allowed_classifications(["security_admin"]) == ("public", "internal", "confidential", "restricted")
    assert allowed_classifications(["unknown"]) == ()


def test_mask_text_hides_emails_cards_and_phones():
    text = "mail alice@acme.example card 4111 1111 1111 1234 phone +1 555 123 4567"
    masked = mask_text(text)
    assert "alice@acme.example" not in masked and "a***@acme.example" in masked
    assert "4111 1111 1111 1234" not in masked and "[card ****1234]" in masked
    assert "555 123 4567" not in masked and "[phone masked]" in masked


def test_mask_email_handles_none():
    assert mask_email(None) is None
    assert mask_email("dana@acme.example") == "d***@acme.example"


def test_mask_payload_recurses_into_nested_values():
    payload = {"notes": ["write to bea@acme.example"], "count": 3, "nested": {"ok": True}}
    masked = mask_payload(payload)
    assert masked["notes"] == ["write to b***@acme.example"]
    assert masked["count"] == 3 and masked["nested"] == {"ok": True}


def test_rate_limiter_blocks_after_limit_and_resets_after_window():
    now = [0.0]
    limiter = RateLimiter(window_seconds=60, clock=lambda: now[0])
    assert limiter.hit("t", 2) == (True, 1)
    assert limiter.hit("t", 2) == (True, 0)
    assert limiter.hit("t", 2) == (False, 0)
    now[0] = 61.0
    assert limiter.hit("t", 2) == (True, 1)
