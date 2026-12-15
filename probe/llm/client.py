"""One OpenAI-compatible client with provider fallback, retries, repair and caching.

Prompts and transcripts are never logged; only provider names and error class names are kept.
"""

import json
import random
import re
import time
from collections.abc import Callable
from dataclasses import dataclass, field

import openai
from pydantic import BaseModel, ValidationError

from probe.config import Config
from probe.core.cache import Cache, cache_key, prompt_key

MAX_TRIES = 3
BACKOFF_BASE = 1.0
MAX_RETRY_AFTER = 30.0
GROQ_URL = "https://api.groq.com/openai/v1"
GEMINI_URL = "https://generativelanguage.googleapis.com/v1beta/openai/"


class LLMError(Exception):
    """Base class for LLM layer failures."""


class AllProvidersFailed(LLMError):
    """Every provider failed after retries; callers mark the item needs_manual_review."""


class DemoCacheMiss(AllProvidersFailed):
    """Demo mode never calls a network; this prompt is not in the demo cache."""


class TransientError(Exception):
    """Retryable failure (rate limit, 5xx, timeout). Also used by fake providers in tests."""


@dataclass(frozen=True)
class Provider:
    """One OpenAI-compatible endpoint."""

    name: str
    base_url: str
    model: str
    api_key: str = field(default="", repr=False)


@dataclass
class RunStats:
    """Calls and approximate tokens for one run (4 characters is about 1 token)."""

    calls: int = 0
    cache_hits: int = 0
    tokens_in: int = 0
    tokens_out: int = 0
    fallbacks: int = 0
    errors: list[str] = field(default_factory=list)

    @property
    def total_tokens(self) -> int:
        return self.tokens_in + self.tokens_out

    def as_dict(self) -> dict:
        return {
            "calls": self.calls,
            "cache_hits": self.cache_hits,
            "tokens_in": self.tokens_in,
            "tokens_out": self.tokens_out,
            "total_tokens": self.total_tokens,
            "fallbacks": self.fallbacks,
            "errors": list(self.errors),
        }


ChatFn = Callable[[Provider, str, str, float], str]


def approx_tokens(text: str) -> int:
    """Rough token estimate: len(text) / 4."""
    return max(1, len(text) // 4)


def build_providers(config: Config, local_only: bool | None = None) -> list[Provider]:
    """Providers in PROVIDER_ORDER that are usable (cloud ones need a key)."""
    local = config.local_only if local_only is None else local_only
    providers: list[Provider] = []
    for name in config.provider_order:
        if name == "groq" and config.groq_api_key and not local:
            providers.append(Provider("groq", GROQ_URL, config.groq_model, config.groq_api_key))
        elif name == "groq2" and config.groq_api_key_2 and not local:
            providers.append(Provider("groq2", GROQ_URL, config.groq_model, config.groq_api_key_2))
        elif name == "gemini" and config.gemini_api_key and not local:
            providers.append(
                Provider("gemini", GEMINI_URL, config.gemini_model, config.gemini_api_key)
            )
        elif name == "ollama":
            providers.append(
                Provider("ollama", config.ollama_base_url, config.ollama_model, "ollama")
            )
    return providers


def retry_after_seconds(exc: BaseException) -> float:
    """Seconds the server asked us to wait (Retry-After header), capped; 0 if absent."""
    headers = getattr(getattr(exc, "response", None), "headers", None)
    try:
        value = float(headers.get("retry-after")) if headers else 0.0
    except (TypeError, ValueError):
        value = 0.0
    return min(max(value, 0.0), MAX_RETRY_AFTER)


def is_transient(exc: BaseException) -> bool:
    """True for rate limits, 5xx errors and timeouts, which are worth retrying."""
    if isinstance(
        exc,
        (
            TransientError,
            openai.RateLimitError,
            openai.APIConnectionError,
            openai.InternalServerError,
        ),
    ):
        return True
    status = getattr(exc, "status_code", None)
    return isinstance(status, int) and (status == 429 or status >= 500)


def openai_chat(provider: Provider, system: str, user: str, timeout: float) -> str:
    """Default chat function: one JSON-mode completion at temperature 0."""
    client = openai.OpenAI(
        base_url=provider.base_url,
        api_key=provider.api_key or "none",
        timeout=timeout,
        max_retries=0,
    )
    resp = client.chat.completions.create(
        model=provider.model,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": user}],
        temperature=0,
        response_format={"type": "json_object"},
    )
    return resp.choices[0].message.content or ""


def _parse(text: str, schema: type[BaseModel]) -> BaseModel:
    """Strip code fences and validate the reply against the schema."""
    cleaned = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text.strip())
    return schema.model_validate_json(cleaned)


class LLMClient:
    """Typed JSON completions over a chain of OpenAI-compatible providers."""

    def __init__(
        self,
        config: Config,
        cache: Cache | None = None,
        providers: list[Provider] | None = None,
        chat_fn: ChatFn = openai_chat,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self.config = config
        self.cache = cache if cache is not None else Cache(config.cache_path)
        self.providers = providers if providers is not None else build_providers(config)
        self.stats = RunStats()
        self._chat = chat_fn
        self._sleep = sleep

    def reset_stats(self) -> None:
        """Start counting a new run."""
        self.stats = RunStats()

    def complete_json(
        self, task_name: str, system: str, user: str, schema: type[BaseModel]
    ) -> BaseModel:
        """Return a validated `schema` instance, or raise AllProvidersFailed."""
        cached = self._from_cache(task_name, system, user, schema)
        if cached is not None:
            self.stats.cache_hits += 1
            return cached
        if self.config.demo_mode:
            raise DemoCacheMiss(f"{task_name}: not in demo cache")
        if not self.providers:
            raise AllProvidersFailed("no providers configured (add a key or start Ollama)")

        schema_text = json.dumps(schema.model_json_schema(), separators=(",", ":"))
        full_system = (
            f"{system}\n\nReply with ONLY a JSON object matching this JSON schema:\n{schema_text}"
        )
        for i, provider in enumerate(self.providers):
            if i:
                self.stats.fallbacks += 1
            result = self._try_provider(provider, task_name, system, full_system, user, schema)
            if result is not None:
                return result
        raise AllProvidersFailed(f"{task_name}: all providers failed")

    def _from_cache(
        self, task_name: str, system: str, user: str, schema: type[BaseModel]
    ) -> BaseModel | None:
        if self.config.demo_mode:
            hits = [self.cache.get_by_prompt(prompt_key(task_name, system, user))]
        else:
            hits = [
                self.cache.get(cache_key(task_name, system, user, p.model)) for p in self.providers
            ]
        for text in hits:
            if text:
                try:
                    return _parse(text, schema)
                except ValidationError:
                    continue
        return None

    def _try_provider(
        self,
        provider: Provider,
        task_name: str,
        system: str,
        full_system: str,
        user: str,
        schema: type[BaseModel],
    ) -> BaseModel | None:
        """One provider: retry transient errors, then one repair retry on invalid JSON."""
        prompt = user
        for attempt in range(2):  # attempt 1 is the single repair retry
            try:
                text = self._call_with_backoff(provider, full_system, prompt)
            except Exception as exc:  # noqa: BLE001 - any provider failure means move on
                self.stats.errors.append(f"{provider.name}: {type(exc).__name__}")
                return None
            try:
                parsed = _parse(text, schema)
            except ValidationError as exc:
                self.stats.errors.append(f"{provider.name}: invalid JSON")
                if attempt == 0:
                    prompt = (
                        f"{user}\n\nYour previous reply was invalid: {str(exc)[:400]}\n"
                        "Reply again with ONLY valid JSON matching the schema."
                    )
                    continue
                return None
            self.cache.put(
                cache_key(task_name, system, user, provider.model),
                prompt_key(task_name, system, user),
                provider.model,
                text,
            )
            return parsed
        return None

    def _call_with_backoff(self, provider: Provider, system: str, user: str) -> str:
        """Call a provider; retry transient errors with exponential backoff and jitter."""
        for attempt in range(MAX_TRIES):
            self.stats.calls += 1
            self.stats.tokens_in += approx_tokens(system + user)
            try:
                text = self._chat(provider, system, user, self.config.request_timeout)
            except Exception as exc:
                if not is_transient(exc) or attempt == MAX_TRIES - 1:
                    raise
                delay = BACKOFF_BASE * 2**attempt + random.uniform(0, 0.5)
                self._sleep(max(delay, retry_after_seconds(exc)))
                continue
            self.stats.tokens_out += approx_tokens(text)
            return text
        raise AllProvidersFailed("unreachable")  # pragma: no cover
