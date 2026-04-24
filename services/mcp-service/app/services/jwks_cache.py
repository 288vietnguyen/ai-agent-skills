import logging
import time
import httpx
import base64
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicNumbers
from cryptography.hazmat.backends import default_backend

from app.config import settings

logger = logging.getLogger("mcp-service.jwks_cache")

_cached_key = None
_cached_at: float = 0.0
_CACHE_TTL = 3600


def _b64_to_int(b64url: str) -> int:
    padded = b64url + "=" * (-len(b64url) % 4)
    return int.from_bytes(base64.urlsafe_b64decode(padded), "big")


async def get_public_key():
    global _cached_key, _cached_at
    if _cached_key and (time.monotonic() - _cached_at) < _CACHE_TTL:
        return _cached_key

    url = f"{settings.auth_service_url}/auth/.well-known/jwks.json"
    logger.debug("Fetching JWKS from %s", url)
    try:
        async with httpx.AsyncClient(timeout=5) as client:
            resp = await client.get(url)
            resp.raise_for_status()
            jwks = resp.json()
    except Exception:
        logger.exception("Failed to fetch JWKS from %s", url)
        raise

    key_data = jwks["keys"][0]
    pub_key = RSAPublicNumbers(
        _b64_to_int(key_data["e"]), _b64_to_int(key_data["n"])
    ).public_key(default_backend())

    _cached_key = pub_key
    _cached_at = time.monotonic()
    logger.info("JWKS key cached from %s", url)
    return pub_key
