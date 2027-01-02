"""Model provider adapter interface and OpenAI-compatible implementation.

Separates provider configuration, request construction, response parsing,
and error handling from FastAPI route handlers and local static analyzers.
"""

from __future__ import annotations

import os
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any, Optional

import httpx

DEFAULT_SYSTEM_PROMPT = (
    "You are DevFabric, a concise, accurate software engineering assistant. "
    "Respond in clear markdown."
)


class ProviderError(Exception):
    """Normalized error raised when a model provider call fails."""

    def __init__(
        self,
        message: str,
        *,
        provider: str = "unknown",
        cause: Optional[Exception] = None,
    ) -> None:
        super().__init__(message)
        self.provider = provider
        self.cause = cause


@dataclass(frozen=True)
class ProviderConfig:
    """Runtime configuration for an OpenAI-compatible model provider."""

    api_key: str = ""
    base_url: str = "https://api.openai.com/v1"
    model: str = "gpt-4o-mini"
    timeout_seconds: float = 20.0
    max_tokens: int = 700
    temperature: float = 0.2

    @classmethod
    def from_env(cls) -> "ProviderConfig":
        """Load provider configuration from environment variables."""
        raw_timeout = os.getenv("OPENAI_TIMEOUT", "20.0").strip()
        try:
            timeout_seconds = float(raw_timeout)
        except ValueError:
            timeout_seconds = 20.0

        return cls(
            api_key=os.getenv("OPENAI_API_KEY", "").strip(),
            base_url=os.getenv("OPENAI_BASE_URL", "https://api.openai.com/v1").strip().rstrip("/"),
            model=os.getenv("OPENAI_MODEL", "gpt-4o-mini").strip() or "gpt-4o-mini",
            timeout_seconds=timeout_seconds,
        )

    def is_configured(self) -> bool:
        """Return True when required credentials are present."""
        return bool(self.api_key.strip())


@dataclass(frozen=True)
class ProviderResponse:
    """Normalized completion result returned by a model provider."""

    content: str
    provider: str
    model: str


class ModelProvider(ABC):
    """Abstract adapter interface for optional LLM providers."""

    provider_name: str = "custom"

    @abstractmethod
    def is_configured(self) -> bool:
        """Return True if the provider has the configuration needed to run."""

    @property
    @abstractmethod
    def model_name(self) -> str:
        """Return the active model identifier for metadata reporting."""

    @abstractmethod
    def build_request(self, prompt: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT) -> dict[str, Any]:
        """Construct the provider-specific request payload."""

    @abstractmethod
    def parse_response(self, payload: Any) -> str:
        """Extract and validate completion text from a raw provider payload."""

    @abstractmethod
    def complete(self, prompt: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT) -> ProviderResponse:
        """Execute a completion request or raise ProviderError on failure."""

    def try_complete(
        self,
        prompt: str,
        system_prompt: str = DEFAULT_SYSTEM_PROMPT,
    ) -> tuple[Optional[ProviderResponse], Optional[str]]:
        """Invoke the provider safely for optional fallback workflows.

        Returns ``(ProviderResponse, None)`` on success, ``(None, None)`` when
        the provider is not configured, or ``(None, error_message)`` on failure.
        """
        if not self.is_configured():
            return None, None

        try:
            return self.complete(prompt, system_prompt=system_prompt), None
        except ProviderError as exc:
            return None, str(exc)


class OpenAICompatibleProvider(ModelProvider):
    """Adapter for OpenAI Chat Completions API and compatible services."""

    provider_name = "openai-compatible"

    def __init__(self, config: Optional[ProviderConfig] = None) -> None:
        self.config = config if config is not None else ProviderConfig.from_env()

    def is_configured(self) -> bool:
        return self.config.is_configured()

    @property
    def model_name(self) -> str:
        return self.config.model

    def build_endpoint(self) -> str:
        """Return the chat completions endpoint URL."""
        base = self.config.base_url.rstrip("/")
        return f"{base}/chat/completions"

    def build_headers(self) -> dict[str, str]:
        """Construct HTTP headers for the request."""
        return {
            "Authorization": f"Bearer {self.config.api_key}",
            "Content-Type": "application/json",
        }

    def build_request(self, prompt: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT) -> dict[str, Any]:
        """Construct an OpenAI-compatible chat completions request body."""
        return {
            "model": self.config.model,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": prompt},
            ],
            "max_tokens": self.config.max_tokens,
            "temperature": self.config.temperature,
        }

    def parse_response(self, payload: Any) -> str:
        """Extract assistant message content or raise ProviderError on malformed output."""
        if not isinstance(payload, dict):
            raise ProviderError(
                "Malformed provider response: expected a JSON object.",
                provider=self.provider_name,
            )

        choices = payload.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError(
                "Malformed provider response: missing non-empty 'choices' list.",
                provider=self.provider_name,
            )

        first_choice = choices[0]
        if not isinstance(first_choice, dict):
            raise ProviderError(
                "Malformed provider response: choice entry must be an object.",
                provider=self.provider_name,
            )

        message = first_choice.get("message")
        if not isinstance(message, dict):
            raise ProviderError(
                "Malformed provider response: missing 'message' object.",
                provider=self.provider_name,
            )

        content = message.get("content")
        if not isinstance(content, str) or not content.strip():
            raise ProviderError(
                "Malformed provider response: missing non-empty message 'content'.",
                provider=self.provider_name,
            )

        return content.strip()

    def complete(self, prompt: str, system_prompt: str = DEFAULT_SYSTEM_PROMPT) -> ProviderResponse:
        """Send a chat completion request to the configured OpenAI-compatible endpoint."""
        if not self.is_configured():
            raise ProviderError(
                "Provider is not configured: missing API key.",
                provider=self.provider_name,
            )

        try:
            response = httpx.post(
                self.build_endpoint(),
                headers=self.build_headers(),
                json=self.build_request(prompt, system_prompt=system_prompt),
                timeout=self.config.timeout_seconds,
            )
            response.raise_for_status()
            payload = response.json()
        except httpx.TimeoutException as exc:
            raise ProviderError(
                f"Provider request timed out after {self.config.timeout_seconds}s.",
                provider=self.provider_name,
                cause=exc,
            ) from exc
        except httpx.HTTPStatusError as exc:
            status = exc.response.status_code if exc.response is not None else "unknown"
            raise ProviderError(
                f"Provider returned HTTP {status}.",
                provider=self.provider_name,
                cause=exc,
            ) from exc
        except httpx.HTTPError as exc:
            raise ProviderError(
                f"Provider transport error: {exc}",
                provider=self.provider_name,
                cause=exc,
            ) from exc
        except ValueError as exc:
            raise ProviderError(
                f"Provider returned invalid JSON: {exc}",
                provider=self.provider_name,
                cause=exc,
            ) from exc

        content = self.parse_response(payload)
        return ProviderResponse(
            content=content,
            provider=self.provider_name,
            model=self.model_name,
        )


_PROVIDER_REGISTRY: dict[str, Callable[[], ModelProvider]] = {
    "openai-compatible": OpenAICompatibleProvider,
}


def register_provider(name: str, factory: Callable[[], ModelProvider]) -> None:
    """Register a ModelProvider factory under a normalized name."""
    normalized = name.strip().lower()
    if not normalized:
        raise ValueError("Provider name must not be empty.")
    _PROVIDER_REGISTRY[normalized] = factory


def get_model_provider(provider_name: Optional[str] = None) -> ModelProvider:
    """Resolve the active ModelProvider from an explicit name or DEVFABRIC_PROVIDER."""
    selected = (provider_name or os.getenv("DEVFABRIC_PROVIDER", "openai-compatible")).strip().lower()
    factory = _PROVIDER_REGISTRY.get(selected)
    if factory is None:
        supported = ", ".join(sorted(_PROVIDER_REGISTRY))
        raise ProviderError(
            f"Unsupported model provider '{selected}'. Registered providers: {supported}.",
            provider=selected or "unknown",
        )
    return factory()
