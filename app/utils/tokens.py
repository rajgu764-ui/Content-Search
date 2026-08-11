"""
Cryptographically secure verification token generation and validation.

Tokens are random bytes (secrets.token_urlsafe), never derived from
predictable values such as user IDs. Tokens are stored with an expiration
timestamp, user association, and single-use state.
"""

from __future__ import annotations

import secrets
import time


def generate_secure_token(length_bytes: int = 32) -> str:
    """Generate a cryptographically secure random token string."""
    return secrets.token_urlsafe(length_bytes)


class TokenRecord:
    """In-memory / Redis-backed record for a verification token."""

    __slots__ = ("token", "user_id", "created_at", "expires_at", "used", "payload")

    def __init__(
        self,
        token: str,
        user_id: int,
        ttl_seconds: int,
        payload: dict | None = None,
    ) -> None:
        self.token = token
        self.user_id = user_id
        self.created_at = time.time()
        self.expires_at = self.created_at + ttl_seconds
        self.used = False
        self.payload = payload or {}

    @property
    def is_expired(self) -> bool:
        return time.time() > self.expires_at

    @property
    def is_valid(self) -> bool:
        return not self.used and not self.is_expired

    def mark_used(self) -> None:
        self.used = True
