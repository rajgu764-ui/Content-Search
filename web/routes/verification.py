"""
Verification route: validates the secure token from the shortener/landing
page and completes the verification via a signature-protected callback.

Flow:
  User completes external verification -> landing page calls:
  POST /verify/callback/{token}?signature=HMAC-SHA256(WEBHOOK_SECRET, token)
"""

from __future__ import annotations

import hmac
import hashlib

from fastapi import APIRouter, HTTPException, Request

from app.config import WEBHOOK_SECRET
from app.database.mongodb import get_db
from app.services.verification import complete_verification
from app.utils.logging import web_logger

router = APIRouter()


@router.get("/{token}")
async def verify_page(token: str) -> dict:
    """Landing page shown after user completes external verification."""
    from app.database.mongodb import get_db
    from app.services.redis_service import get_verification_token

    data = await get_verification_token(token)
    if data is None:
        raise HTTPException(status_code=404, detail="Token not found or expired")

    signature = hmac.new(WEBHOOK_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()
    # In production, the landing page auto-submits this callback.
    return {
        "status": "verification_complete",
        "message": "✅ Verification successful. You can return to Telegram.",
        "token": token,
        "signature": signature,
    }


@router.post("/callback/{token}")
async def verify_callback(token: str, request: Request) -> dict:
    """
    Complete verification. Requires HMAC-SHA256 signature so that only
    our own server can mark a verification complete.
    """
    signature = request.query_params.get("signature", "")
    if not signature:
        raise HTTPException(status_code=401, detail="Missing signature")

    result = await complete_verification(token, signature)
    if not result["ok"]:
        raise HTTPException(status_code=400, detail=result.get("reason", "Verification failed"))

    web_logger.info("Verification completed for token %s", token[:8])
    return {"ok": True, "message": "Verification completed. Return to Telegram."}
