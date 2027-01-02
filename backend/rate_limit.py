"""Configurable in-memory rate limiting for public FastAPI analysis endpoints."""

from __future__ import annotations

import math
import os
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Optional

from fastapi import HTTPException, Request, Response

UnknownClientPolicy = Literal["shared", "allow", "reject"]


@dataclass(frozen=True)
class RateLimitConfig:
    """Configuration for sliding-window request rate limiting."""

    enabled: bool = True
    max_requests: int = 60
    window_seconds: int = 60
    trust_proxy: bool = False
    unknown_client_policy: UnknownClientPolicy = "shared"

    @classmethod
    def from_env(cls) -> "RateLimitConfig":
        """Load rate-limit settings from environment variables."""
        enabled = os.getenv("DEVFABRIC_RATE_LIMIT_ENABLED", "true").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        max_requests = _parse_positive_int(
            os.getenv("DEVFABRIC_RATE_LIMIT_REQUESTS", "60"),
            default=60,
        )
        window_seconds = _parse_positive_int(
            os.getenv("DEVFABRIC_RATE_LIMIT_WINDOW_SECONDS", "60"),
            default=60,
        )
        trust_proxy = os.getenv("DEVFABRIC_RATE_LIMIT_TRUST_PROXY", "false").strip().lower() in {
            "1",
            "true",
            "yes",
            "on",
        }
        raw_policy = os.getenv("DEVFABRIC_RATE_LIMIT_UNKNOWN_CLIENT_POLICY", "shared").strip().lower()
        policy: UnknownClientPolicy = raw_policy if raw_policy in {"shared", "allow", "reject"} else "shared"

        return cls(
            enabled=enabled,
            max_requests=max_requests,
            window_seconds=window_seconds,
            trust_proxy=trust_proxy,
            unknown_client_policy=policy,
        )


def _parse_positive_int(raw_value: str, *, default: int) -> int:
    """Parse a positive integer string, falling back to default on invalid input."""
    try:
        parsed = int(raw_value.strip())
        return parsed if parsed > 0 else default
    except ValueError:
        return default


@dataclass(frozen=True)
class RateLimitDecision:
    """Outcome of evaluating a single request against the rate limiter."""

    allowed: bool
    limit: int
    remaining: int
    reset_seconds: int
    retry_after: int = 0


class SlidingWindowRateLimiter:
    """Thread-safe in-memory sliding-window rate limiter."""

    def __init__(self, time_fn: Callable[[], float] = time.monotonic) -> None:
        self._time_fn = time_fn
        self._lock = threading.Lock()
        self._buckets: dict[str, deque[float]] = {}

    def reset(self) -> None:
        """Clear all tracked client request timestamps."""
        with self._lock:
            self._buckets.clear()

    def check(self, key: str, config: RateLimitConfig) -> RateLimitDecision:
        """Record a request for ``key`` if allowed, or return a 429-ready decision."""
        now = self._time_fn()
        cutoff = now - config.window_seconds

        with self._lock:
            timestamps = self._buckets.setdefault(key, deque())
            while timestamps and timestamps[0] <= cutoff:
                timestamps.popleft()

            if len(timestamps) >= config.max_requests:
                oldest = timestamps[0]
                wait_seconds = max(1, math.ceil((oldest + config.window_seconds) - now))
                return RateLimitDecision(
                    allowed=False,
                    limit=config.max_requests,
                    remaining=0,
                    reset_seconds=wait_seconds,
                    retry_after=wait_seconds,
                )

            timestamps.append(now)
            remaining = max(0, config.max_requests - len(timestamps))
            oldest = timestamps[0]
            reset_seconds = max(1, math.ceil((oldest + config.window_seconds) - now))
            return RateLimitDecision(
                allowed=True,
                limit=config.max_requests,
                remaining=remaining,
                reset_seconds=reset_seconds,
                retry_after=0,
            )


def resolve_client_identity(request: Request, *, trust_proxy: bool = False) -> Optional[str]:
    """Extract a stable client identifier from the incoming request, if available."""
    if trust_proxy:
        forwarded_for = request.headers.get("x-forwarded-for", "").strip()
        if forwarded_for:
            first_ip = forwarded_for.split(",")[0].strip()
            if first_ip:
                return f"ip:{first_ip}"
        real_ip = request.headers.get("x-real-ip", "").strip()
        if real_ip:
            return f"ip:{real_ip}"

    if request.client and request.client.host and request.client.host.strip():
        return f"ip:{request.client.host.strip()}"

    return None


_default_limiter = SlidingWindowRateLimiter()


def get_rate_limiter() -> SlidingWindowRateLimiter:
    """Return the shared SlidingWindowRateLimiter instance."""
    return _default_limiter


def reset_rate_limiter() -> None:
    """Reset the shared rate limiter state (useful in tests)."""
    _default_limiter.reset()


def enforce_rate_limit(request: Request, response: Response) -> None:
    """FastAPI dependency enforcing configurable rate limits on analysis endpoints."""
    config = RateLimitConfig.from_env()
    if not config.enabled:
        return

    client_key = resolve_client_identity(request, trust_proxy=config.trust_proxy)
    if client_key is None:
        if config.unknown_client_policy == "allow":
            return
        if config.unknown_client_policy == "reject":
            raise HTTPException(
                status_code=429,
                detail="Client identity could not be determined; request rejected by rate-limit policy.",
                headers={"Retry-After": str(config.window_seconds)},
            )
        client_key = "anonymous"

    decision = _default_limiter.check(client_key, config)
    rate_headers = {
        "X-RateLimit-Limit": str(decision.limit),
        "X-RateLimit-Remaining": str(decision.remaining),
        "X-RateLimit-Reset": str(decision.reset_seconds),
    }

    if not decision.allowed:
        raise HTTPException(
            status_code=429,
            detail=f"Rate limit exceeded. Retry after {decision.retry_after} seconds.",
            headers={**rate_headers, "Retry-After": str(decision.retry_after)},
        )

    for header_name, header_value in rate_headers.items():
        response.headers[header_name] = header_value
