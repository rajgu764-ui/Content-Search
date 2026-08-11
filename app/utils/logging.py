"""
Structured logging and audit log support.

User-facing errors never expose stack traces, credentials, or internal
tokens. Technical details go to server logs only.
"""

from __future__ import annotations

import logging
import sys
from datetime import datetime, timezone

from app.config import LOG_LEVEL

# ---------------------------------------------------------------------------
# Application logger
# ---------------------------------------------------------------------------

logging.basicConfig(
    level=getattr(logging, LOG_LEVEL, logging.INFO),
    format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    stream=sys.stdout,
    datefmt="%Y-%m-%d %H:%M:%S",
)

logger = logging.getLogger("movie_bot")
indexer_logger = logging.getLogger("movie_bot.indexer")
broadcast_logger = logging.getLogger("movie_bot.broadcast")
web_logger = logging.getLogger("movie_bot.web")

# ---------------------------------------------------------------------------
# Audit events (stored in MongoDB admin_logs collection)
# ---------------------------------------------------------------------------

AUDIT_EVENTS = {
    "USER_BAN",
    "USER_UNBAN",
    "SUBSCRIPTION_GIVE",
    "SUBSCRIPTION_REMOVE",
    "VERIFICATION_GIVE",
    "VERIFICATION_RESET",
    "ADMIN_ADD",
    "ADMIN_REMOVE",
    "PERMISSION_UPDATE",
    "BROADCAST",
    "PIN",
    "UNPIN",
    "CONTENT_EDIT",
    "CONTENT_DELETE",
    "CHANNEL_SEARCH_ENABLE",
    "CHANNEL_SEARCH_DISABLE",
    "SETTINGS_UPDATE",
    "INDEX_START",
    "INDEX_COMPLETE",
    "MAINTENANCE_ON",
    "MAINTENANCE_OFF",
}


def build_audit_entry(
    event: str,
    admin_id: int,
    target_user_id: int | None = None,
    details: dict | None = None,
) -> dict:
    """Build a structured audit log entry for MongoDB insertion."""
    if event not in AUDIT_EVENTS:
        raise ValueError(f"Unknown audit event: {event}")
    return {
        "event": event,
        "admin_id": admin_id,
        "target_user_id": target_user_id,
        "details": details or {},
        "created_at": datetime.now(timezone.utc),
    }
