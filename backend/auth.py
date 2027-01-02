"""Optional API key authentication for shared DevFabric deployments.

When neither ``DEVFABRIC_API_KEYS`` nor ``DEVFABRIC_API_KEY`` is configured,
authentication is disabled so local development remains frictionless.
When one or more keys are configured, protected endpoints require a matching
credential via ``Authorization: Bearer <token>`` or ``X-API-Key: <token>``.
"""

from __future__ import annotations

import os
import secrets
from typing import Optional

from fastapi import HTTPException, Request, Security, status
from fastapi.security import APIKeyHeader, HTTPAuthorizationCredentials, HTTPBearer

bearer_scheme = HTTPBearer(
    auto_error=False,
    description="Bearer API token (Authorization: Bearer <token>)",
)
api_key_header_scheme = APIKeyHeader(
    name="X-API-Key",
    auto_error=False,
    description="API key passed in the X-API-Key header",
)


def get_configured_api_keys() -> tuple[str, ...]:
    """Return configured API keys from ``DEVFABRIC_API_KEYS`` / ``DEVFABRIC_API_KEY``."""
    raw_keys = os.getenv("DEVFABRIC_API_KEYS", "")
    single_key = os.getenv("DEVFABRIC_API_KEY", "")
    candidates = [item.strip() for item in raw_keys.split(",") if item.strip()]
    if single_key.strip():
        candidates.append(single_key.strip())
    return tuple(dict.fromkeys(candidates))


def is_auth_enabled() -> bool:
    """Return True when at least one API key is configured."""
    return len(get_configured_api_keys()) > 0


def _constant_time_match(presented: str, configured_keys: tuple[str, ...]) -> bool:
    """Check whether *presented* matches any configured key in constant time."""
    presented_bytes = presented.encode("utf-8")
    matched = False
    for key in configured_keys:
        if secrets.compare_digest(presented_bytes, key.encode("utf-8")):
            matched = True
    return matched


async def require_api_key(
    request: Request,
    bearer_creds: Optional[HTTPAuthorizationCredentials] = Security(bearer_scheme),
    api_key_header: Optional[str] = Security(api_key_header_scheme),
) -> None:
    """FastAPI dependency that enforces API key auth when configured.

    In public mode (no keys configured), all requests are allowed through.
    In protected mode, rejects missing, malformed, or invalid credentials with
    HTTP 401 and ``WWW-Authenticate: Bearer``.
    """
    configured_keys = get_configured_api_keys()
    if not configured_keys:
        return None

    token: Optional[str] = None
    if bearer_creds is not None and bearer_creds.credentials.strip():
        token = bearer_creds.credentials.strip()
    elif api_key_header is not None and api_key_header.strip():
        token = api_key_header.strip()

    if not token:
        auth_header = request.headers.get("authorization", "").strip()
        if auth_header:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail=(
                    "Invalid authorization header. Use 'Authorization: Bearer <token>' "
                    "or 'X-API-Key: <token>'."
                ),
                headers={"WWW-Authenticate": "Bearer"},
            )
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required. Provide a valid Bearer token or X-API-Key header.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    if not _constant_time_match(token, configured_keys):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid API key.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    return None
