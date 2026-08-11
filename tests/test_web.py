"""FastAPI web route tests."""

import hmac
from unittest.mock import MagicMock
import hashlib
from unittest.mock import AsyncMock, patch

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def client():
    from web.main import app
    app.state.bot = None
    app.state.dp = None
    return TestClient(app)


def test_health(client):
    assert client.get("/health").json() == {"status": "ok"}


@patch("app.services.redis_service.get_verification_token", new_callable=AsyncMock, return_value=None)
def test_verify_landing_page_missing_token(_mock, client):
    resp = client.get("/verify/does-not-exist")
    assert resp.status_code == 404


@patch("app.services.redis_service.get_verification_token", new_callable=AsyncMock,
       return_value={"user_id": 123})
def test_verify_landing_page_valid_token(_mock, client):
    token = "valid-token-123"
    resp = client.get(f"/verify/{token}")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "verification_complete"
    # Signature must be HMAC-SHA256 of the token with WEBHOOK_SECRET
    from app.config import WEBHOOK_SECRET
    expected = hmac.new(WEBHOOK_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()
    assert data["signature"] == expected


@patch("app.services.verification.complete_verification", new_callable=AsyncMock,
       return_value={"ok": False, "reason": "invalid"})
def test_verify_callback_missing_signature(_mock, client):
    resp = client.post("/verify/callback/token-x")
    assert resp.status_code == 401


@patch("app.services.verification.complete_verification", new_callable=AsyncMock,
       return_value={"ok": True})
def test_verify_callback_success(_mock, client):
    token = "token-y"
    from app.config import WEBHOOK_SECRET
    signature = hmac.new(WEBHOOK_SECRET.encode(), token.encode(), hashlib.sha256).hexdigest()
    with patch("app.services.verification.get_db") as mock_get_db, \
         patch("app.services.redis_service.get_redis") as mock_redis, \
         patch("app.services.verification.grant_verification", new_callable=AsyncMock):
        mock_redis_instance = MagicMock()
        mock_pipe = MagicMock()
        mock_pipe.execute = AsyncMock(return_value=['{"user_id": 123}', 1])
        mock_redis_instance.pipeline.return_value = mock_pipe
        mock_redis.return_value = mock_redis_instance
        mock_get_db.return_value = MagicMock()
        resp = client.post(f"/verify/callback/{token}", params={"signature": signature})
    assert resp.status_code == 200
    assert resp.json()["ok"] is True


@patch("app.services.verification.complete_verification", new_callable=AsyncMock,
       return_value={"ok": False, "reason": "bad sig"})
def test_verify_callback_invalid_signature(_mock, client):
    resp = client.post("/verify/callback/token-z", params={"signature": "bad"})
    assert resp.status_code == 400
