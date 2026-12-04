"""Task 3: one JSON-mode call to each configured provider. Prints status only, never keys.

Run: python scripts/check_providers.py
Then copy the free-tier limits from each provider's console (with today's date) into
docs/AI_DISCLOSURE.md.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from pydantic import BaseModel

from probe.config import load_config
from probe.core.cache import Cache
from probe.llm.client import LLMClient, build_providers


class Ping(BaseModel):
    ok: bool


def main() -> int:
    config = load_config()
    providers = build_providers(config)
    if not providers:
        print("No providers configured. Copy .env.example to .env and add a key.")
        return 1
    failures = 0
    for provider in providers:
        client = LLMClient(config, cache=Cache(), providers=[provider])
        try:
            client.complete_json("ping", 'Reply with {"ok": true}.', "ping", Ping)
            print(f"[ok]   {provider.name:7} model={provider.model}")
        except Exception as exc:  # noqa: BLE001
            failures += 1
            detail = client.stats.errors[-1] if client.stats.errors else type(exc).__name__
            print(f"[FAIL] {provider.name:7} model={provider.model} ({detail})")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
