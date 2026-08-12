"""
Pluggable API-based URL shortener provider abstraction.

ShortenerProvider
├── create_short_url()
├── validate_response()
└── get_destination()

Adding a new provider does not require rewriting the verification system.
"""

from __future__ import annotations

import json
from abc import ABC, abstractmethod

import aiohttp

from app.config import SHORTENER_API_KEY, SHORTENER_API_URL, SHORTENER_TIMEOUT_SECONDS
from app.utils.logging import logger


class ShortenerProvider(ABC):
    """Base provider abstraction."""

    @abstractmethod
    async def create_short_url(self, long_url: str) -> str | None:
        ...

    def validate_response(self, data) -> bool:
        return isinstance(data, dict) and bool(data.get("short_url") or data.get("shortenedUrl"))

    def get_destination(self, data) -> str | None:
        return data.get("short_url") or data.get("shortenedUrl")


class GenericApiProvider(ShortenerProvider):
    """Generic JSON API shortener: POST {api_url}?key={key}&url={url}."""

    def __init__(self, api_url: str, api_key: str) -> None:
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    async def create_short_url(self, long_url: str) -> str | None:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    self.api_url,
                    params={"key": self.api_key, "url": long_url},
                    timeout=aiohttp.ClientTimeout(total=SHORTENER_TIMEOUT_SECONDS),
                ) as response:
                    if response.status >= 400:
                        logger.warning("Shortener API error status %s", response.status)
                        return None
                    data = await response.json(content_type=None)
                    if self.validate_response(data):
                        return self.get_destination(data)
                    logger.warning("Shortener API unexpected response: %s", data)
                    return None
        except Exception:  # noqa: BLE001
            logger.exception("Shortener API request failed")
            return None


class GplinksProvider(ShortenerProvider):
    """gplinks shortener: GET https://api.gplinks.com/api?api={key}&url={url}"""

    def __init__(self, api_url: str, api_key: str) -> None:
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    async def create_short_url(self, long_url: str) -> str | None:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    self.api_url,
                    params={"api": self.api_key, "url": long_url},
                    timeout=aiohttp.ClientTimeout(total=SHORTENER_TIMEOUT_SECONDS),
                ) as response:
                    if response.status >= 400:
                        logger.warning("Shortener API error status %s", response.status)
                        return None
                    data = await response.json(content_type=None)
                    if self.validate_response(data):
                        return self.get_destination(data)
                    # Some providers return plain text URL
                    text = (await response.text()).strip()
                    if text.startswith("http"):
                        return text
                    logger.warning("Shortener API unexpected response: %s", data)
                    return None
        except Exception:  # noqa: BLE001
            logger.exception("Shortener API request failed")
            return None

    def validate_response(self, data) -> bool:
        if not isinstance(data, dict):
            return False
        value = data.get("shortenedurl") or data.get("shortenedUrl") or data.get("short_url") or data.get("shortUrl")
        return isinstance(value, str) and value.startswith("http")

    def get_destination(self, data) -> str | None:
        return data.get("shortenedurl") or data.get("shortenedUrl") or data.get("short_url") or data.get("shortUrl")


class CutyProvider(ShortenerProvider):
    """cuty.io-style shortener."""

    def __init__(self, api_url: str, api_key: str) -> None:
        self.api_url = api_url.rstrip("/")
        self.api_key = api_key

    async def create_short_url(self, long_url: str) -> str | None:
        try:
            async with aiohttp.ClientSession() as session:
                async with session.get(
                    self.api_url,
                    params={"token": self.api_key, "url": long_url},
                    timeout=aiohttp.ClientTimeout(total=SHORTENER_TIMEOUT_SECONDS),
                ) as response:
                    data = await response.json(content_type=None)
                    if self.validate_response(data):
                        return self.get_destination(data)
                    # Some providers return plain text URL
                    text = (await response.text()).strip()
                    if text.startswith("http"):
                        return text
                    return None
        except Exception:  # noqa: BLE001
            logger.exception("Shortener API request failed")
            return None


PROVIDERS: dict[str, type] = {
    "generic": GenericApiProvider,
    "gplinks": GplinksProvider,
    "cuty": CutyProvider,
}


def get_provider() -> ShortenerProvider | None:
    if not SHORTENER_API_URL or not SHORTENER_API_KEY:
        return None
    provider_cls = PROVIDERS.get(SHORTENER_PROVIDER, GenericApiProvider)
    return provider_cls(SHORTENER_API_URL, SHORTENER_API_KEY)


async def create_short_url(long_url: str) -> str | None:
    """Create a shortened URL using the configured provider (None if unconfigured)."""
    provider = get_provider()
    if provider is None:
        return None
    try:
        return await provider.create_short_url(long_url)
    except Exception:  # noqa: BLE001
        logger.exception("Shortener provider failed")
        return None


async def validate_response(data) -> bool:
    provider = get_provider()
    if provider is None:
        return False
    return provider.validate_response(data)


async def get_destination(data) -> str | None:
    provider = get_provider()
    if provider is None:
        return None
    return provider.get_destination(data)
