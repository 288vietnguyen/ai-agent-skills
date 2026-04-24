"""
Fetches the RS256 public key from AuthService and caches it for 1 hour.
Other services use this instead of calling /auth/verify on every request.
"""
from __future__ import annotations
import base64
import time

import httpx
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
from cryptography.hazmat.backends import default_backend

from app.config import settings

_cached_key: object | None = None
_cached_at: float = 0.0
_CACHE_TTL = 3600  # seconds


def _b64_to_int(value: str) -> int:
    padding = "=" * (-len(value) % 4)
    return int.from_bytes(base64.urlsafe_b64decode(value + padding), "big")


async def get_public_key() -> object:
    global _cached_key, _cached_at

    if _cached_key and (time.monotonic() - _cached_at) < _CACHE_TTL:
        return _cached_key

    url = f"{settings.auth_service_url}/auth/.well-known/jwks.json"
    async with httpx.AsyncClient(timeout=5) as client:
        resp = await client.get(url)
        resp.raise_for_status()
        jwks = resp.json()

    key_data = jwks["keys"][0]
    n = _b64_to_int(key_data["n"])
    e = _b64_to_int(key_data["e"])
    pub_key = RSAPublicNumbers(e, n).public_key(default_backend())

    _cached_key = pub_key
    _cached_at = time.monotonic()
    return pub_key


def invalidate_cache() -> None:
    global _cached_key, _cached_at
    _cached_key = None
    _cached_at = 0.0
