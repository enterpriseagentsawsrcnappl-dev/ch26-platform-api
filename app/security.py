"""Authentication, authorization, masking and rate limiting primitives.

Passwords use PBKDF2-SHA256. Tokens are HS256 JWTs checked for issuer, audience, expiry and subject.
Roles are read from the user record on every request, so a role change or a deleted user takes effect
at once. Permissions and data clearance are derived from roles; they are never read from a token.
"""

from __future__ import annotations

import hashlib
import hmac
import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

import jwt

from app.config import Settings

PASSWORD_ITERATIONS = 210_000

RESOURCES = ("agents", "tools", "knowledge", "runs", "users")
ACTIONS = ("read", "write", "delete")
ALL_PERMISSIONS: frozenset[str] = frozenset(f"{r}:{a}" for r in RESOURCES for a in ACTIONS)

ROLE_PERMISSIONS: dict[str, frozenset[str]] = {
    "platform_admin": ALL_PERMISSIONS,
    "agent_developer": frozenset({
        "agents:read", "agents:write", "agents:delete", "tools:read", "tools:write",
        "knowledge:read", "knowledge:write", "runs:read", "runs:write",
    }),
    "security_admin": frozenset({
        "agents:read", "tools:read", "tools:write", "knowledge:read", "knowledge:write", "runs:read",
    }),
    "business_user": frozenset({"agents:read", "tools:read", "knowledge:read", "runs:read", "runs:write"}),
    "sre": frozenset({"agents:read", "tools:read", "knowledge:read", "runs:read"}),
}

CLASSIFICATIONS = ("public", "internal", "confidential", "restricted")
_RANK = {name: i for i, name in enumerate(CLASSIFICATIONS)}
ROLE_CLEARANCE: dict[str, str] = {
    "platform_admin": "restricted",
    "security_admin": "restricted",
    "agent_developer": "confidential",
    "business_user": "internal",
    "sre": "internal",
}


@dataclass(frozen=True)
class Principal:
    user_id: str
    username: str
    tenant_id: str
    roles: tuple[str, ...]
    permissions: frozenset[str]
    clearance: tuple[str, ...]

    def has(self, permission: str) -> bool:
        return permission in self.permissions


def permissions_for(roles: tuple[str, ...] | list[str]) -> frozenset[str]:
    out: set[str] = set()
    for role in roles:
        out |= ROLE_PERMISSIONS.get(role, frozenset())
    return frozenset(out)


def allowed_classifications(roles: tuple[str, ...] | list[str]) -> tuple[str, ...]:
    """Classifications a principal may read, from the most privileged role held (deny by default)."""
    best = max((_RANK[ROLE_CLEARANCE[r]] for r in roles if r in ROLE_CLEARANCE), default=-1)
    return tuple(name for name in CLASSIFICATIONS if _RANK[name] <= best)


# ---- passwords -----------------------------------------------------------------
def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or os.urandom(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, PASSWORD_ITERATIONS)
    return f"pbkdf2_sha256${PASSWORD_ITERATIONS}${salt.hex()}${digest.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        scheme, iterations, salt_hex, digest_hex = stored.split("$")
        if scheme != "pbkdf2_sha256":
            return False
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt_hex), int(iterations))
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(candidate.hex(), digest_hex)


# ---- tokens --------------------------------------------------------------------
class TokenError(Exception):
    """The token is missing a claim, expired, or was signed by another key."""


def issue_token(settings: Settings, *, user_id: str, tenant_id: str, now: int | None = None) -> tuple[str, int]:
    issued = int(time.time()) if now is None else now
    claims = {
        "iss": settings.jwt_issuer,
        "aud": settings.jwt_audience,
        "sub": user_id,
        "tid": tenant_id,
        "iat": issued,
        "exp": issued + settings.jwt_ttl_seconds,
    }
    token = jwt.encode(claims, settings.jwt_secret.get_secret_value(), algorithm="HS256")
    return token, settings.jwt_ttl_seconds


def decode_token(settings: Settings, token: str) -> dict[str, Any]:
    try:
        return jwt.decode(
            token,
            settings.jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            audience=settings.jwt_audience,
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "iat", "sub", "iss", "aud", "tid"]},
        )
    except jwt.PyJWTError as exc:
        raise TokenError(str(exc)) from exc


# ---- masking -------------------------------------------------------------------
_EMAIL = re.compile(r"\b([A-Za-z0-9._%+-])[A-Za-z0-9._%+-]*@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_PHONE = re.compile(r"\+\d{1,3}[ -]?\(?\d{2,4}\)?[ -]?\d{3,4}[ -]?\d{3,4}\b")
_CARD = re.compile(r"\b(?:\d[ -]?){12,18}\d\b")


def mask_email(value: str | None) -> str | None:
    if value is None:
        return None
    return _EMAIL.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", value)


def mask_text(text: str) -> str:
    """Mask emails, phone numbers and card-like numbers. Keeps the last four digits of a card."""
    text = _EMAIL.sub(lambda m: f"{m.group(1)}***@{m.group(2)}", text)
    text = _PHONE.sub("[phone masked]", text)
    return _CARD.sub(lambda m: "[card ****" + re.sub(r"\D", "", m.group(0))[-4:] + "]", text)


def mask_payload(value: Any) -> Any:
    """Apply mask_text to every string inside a JSON-like value."""
    if isinstance(value, str):
        return mask_text(value)
    if isinstance(value, dict):
        return {k: mask_payload(v) for k, v in value.items()}
    if isinstance(value, list):
        return [mask_payload(v) for v in value]
    return value


# ---- rate limiting -------------------------------------------------------------
class RateLimiter:
    """Fixed-window counter per key (the API uses one key per tenant). Single process only."""

    def __init__(self, window_seconds: float = 60.0, clock: Callable[[], float] = time.monotonic) -> None:
        self._window = window_seconds
        self._clock = clock
        self._lock = threading.Lock()
        self._windows: dict[str, tuple[float, int]] = {}

    def hit(self, key: str, limit: int) -> tuple[bool, int]:
        now = self._clock()
        with self._lock:
            start, count = self._windows.get(key, (now, 0))
            if now - start >= self._window:
                start, count = now, 0
            count += 1
            self._windows[key] = (start, count)
        return count <= limit, max(0, limit - count)
