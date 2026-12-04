"""Environment-based configuration with safe defaults. Keys are never printed."""

import os
from dataclasses import dataclass, field

from dotenv import load_dotenv

DEFAULT_GROQ_MODEL = "openai/gpt-oss-120b"
DEFAULT_GEMINI_MODEL = "gemini-2.0-flash"
DEFAULT_OLLAMA_MODEL = "qwen2.5:7b"
DEFAULT_ORDER = ("groq", "groq2", "gemini", "ollama")


@dataclass(frozen=True)
class Config:
    """Runtime settings. API keys are excluded from repr so they cannot leak into logs."""

    groq_api_key: str = field(default="", repr=False)
    groq_api_key_2: str = field(default="", repr=False)
    gemini_api_key: str = field(default="", repr=False)
    ollama_base_url: str = "http://localhost:11434/v1"
    provider_order: tuple[str, ...] = DEFAULT_ORDER
    groq_model: str = DEFAULT_GROQ_MODEL
    gemini_model: str = DEFAULT_GEMINI_MODEL
    ollama_model: str = DEFAULT_OLLAMA_MODEL
    demo_mode: bool = False
    local_only: bool = False
    cache_path: str = ".cache/probe.sqlite"
    demo_cache_path: str = "data/sample/demo_cache.json"
    request_timeout: float = 60.0


def load_config() -> Config:
    """Load configuration from the environment (and .env if present)."""
    load_dotenv()
    env = os.environ.get
    order = (
        tuple(p.strip().lower() for p in env("PROVIDER_ORDER", "").split(",") if p.strip())
        or DEFAULT_ORDER
    )
    return Config(
        groq_api_key=env("GROQ_API_KEY", ""),
        groq_api_key_2=env("GROQ_API_KEY_2", ""),
        gemini_api_key=env("GEMINI_API_KEY", ""),
        ollama_base_url=env("OLLAMA_BASE_URL") or "http://localhost:11434/v1",
        provider_order=order,
        groq_model=env("GROQ_MODEL") or DEFAULT_GROQ_MODEL,
        gemini_model=env("GEMINI_MODEL") or DEFAULT_GEMINI_MODEL,
        ollama_model=env("OLLAMA_MODEL") or DEFAULT_OLLAMA_MODEL,
        demo_mode=env("DEMO_MODE", "false").strip().lower() in ("1", "true", "yes"),
    )
