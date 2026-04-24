from __future__ import annotations
import uuid
import base64
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from app.config import settings


def _load_private_key():
    return serialization.load_pem_private_key(
        settings.private_key.encode(), password=None
    )


def _load_public_key():
    return serialization.load_pem_public_key(settings.public_key.encode())


def create_access_token(user_id: str, username: str, role: str) -> tuple[str, str]:
    """Returns (token, jti)."""
    jti = str(uuid.uuid4())
    now = datetime.now(tz=timezone.utc)
    payload: dict[str, Any] = {
        "sub": user_id,
        "username": username,
        "role": role,
        "jti": jti,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_access_expiry_minutes),
        "iss": settings.jwt_issuer,
    }
    token = jwt.encode(payload, settings.private_key, algorithm="RS256")
    return token, jti


def decode_access_token(token: str) -> dict[str, Any]:
    """Raises jwt.InvalidTokenError on any validation failure."""
    return jwt.decode(
        token,
        settings.public_key,
        algorithms=["RS256"],
        issuer=settings.jwt_issuer,
    )


def create_refresh_token() -> str:
    return str(uuid.uuid4())


def get_jwks() -> dict:
    """Return the public key as a JWK Set for other services to consume."""
    pub_key = _load_public_key()
    pub_numbers = pub_key.public_key().public_numbers() if hasattr(pub_key, "public_key") else pub_key.public_numbers()  # type: ignore[union-attr]

    def _b64(n: int, length: int = 0) -> str:
        byte_length = (n.bit_length() + 7) // 8
        if length:
            byte_length = max(byte_length, length)
        raw = n.to_bytes(byte_length, "big")
        return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()

    return {
        "keys": [
            {
                "kty": "RSA",
                "use": "sig",
                "alg": "RS256",
                "kid": "dso-auth-key-1",
                "n": _b64(pub_numbers.n),
                "e": _b64(pub_numbers.e),
            }
        ]
    }
