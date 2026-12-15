import json
from dataclasses import replace

import pytest
from pydantic import BaseModel

from probe.config import Config
from probe.core.cache import Cache
from probe.llm.client import (
    AllProvidersFailed,
    DemoCacheMiss,
    LLMClient,
    Provider,
    TransientError,
    build_providers,
    is_transient,
    retry_after_seconds,
)


class Out(BaseModel):
    answer: str


A = Provider("a", "http://a", "model-a", "k")
B = Provider("b", "http://b", "model-b", "k")
GOOD = json.dumps({"answer": "ok"})


class Fake:
    """Scripted chat function: each provider name maps to a list of replies or exceptions."""

    def __init__(self, script: dict[str, list]):
        self.script = script
        self.calls: list[tuple[str, str]] = []

    def __call__(self, provider, system, user, timeout):
        self.calls.append((provider.name, user))
        step = self.script[provider.name].pop(0)
        if isinstance(step, Exception):
            raise step
        return step


def make(fake, providers=(A, B), config=None, cache=None):
    sleeps: list[float] = []
    client = LLMClient(
        config or Config(),
        cache=cache if cache is not None else Cache(),
        providers=list(providers),
        chat_fn=fake,
        sleep=sleeps.append,
    )
    return client, sleeps


def test_success_counts_call_and_tokens():
    client, _ = make(Fake({"a": [GOOD]}))
    assert client.complete_json("t", "sys", "usr", Out).answer == "ok"
    assert client.stats.calls == 1 and client.stats.tokens_in > 0 and client.stats.tokens_out > 0


def test_429_is_retried_with_backoff():
    client, sleeps = make(Fake({"a": [TransientError("429"), GOOD]}))
    assert client.complete_json("t", "s", "u", Out).answer == "ok"
    assert client.stats.calls == 2 and len(sleeps) == 1 and sleeps[0] >= 1.0


def test_exhausted_retries_fall_through_to_next_provider():
    fake = Fake({"a": [TransientError("429")] * 3, "b": [GOOD]})
    client, sleeps = make(fake)
    assert client.complete_json("t", "s", "u", Out).answer == "ok"
    assert [c[0] for c in fake.calls] == ["a", "a", "a", "b"]
    assert len(sleeps) == 2 and client.stats.fallbacks == 1


def test_malformed_json_gets_one_repair_retry():
    fake = Fake({"a": ["not json", GOOD]})
    client, _ = make(fake)
    assert client.complete_json("t", "s", "u", Out).answer == "ok"
    assert "invalid" in fake.calls[1][1]  # repair prompt carries the error


def test_malformed_twice_falls_to_next_provider():
    fake = Fake({"a": ["nope", '{"wrong": 1}'], "b": [GOOD]})
    client, _ = make(fake)
    assert client.complete_json("t", "s", "u", Out).answer == "ok"
    assert [c[0] for c in fake.calls] == ["a", "a", "b"]


def test_non_transient_error_is_not_retried():
    class Auth(Exception):
        status_code = 401

    fake = Fake({"a": [Auth()], "b": [GOOD]})
    client, sleeps = make(fake)
    client.complete_json("t", "s", "u", Out)
    assert [c[0] for c in fake.calls] == ["a", "b"] and not sleeps


def test_all_providers_failed():
    fake = Fake({"a": [TransientError("x")] * 3, "b": ["bad", "bad"]})
    client, _ = make(fake)
    with pytest.raises(AllProvidersFailed):
        client.complete_json("t", "s", "u", Out)


def test_no_providers_configured():
    client, _ = make(Fake({}), providers=())
    with pytest.raises(AllProvidersFailed):
        client.complete_json("t", "s", "u", Out)


def test_cache_hit_skips_network():
    fake = Fake({"a": [GOOD]})
    client, _ = make(fake)
    client.complete_json("t", "s", "u", Out)
    assert client.complete_json("t", "s", "u", Out).answer == "ok"
    assert len(fake.calls) == 1 and client.stats.cache_hits == 1


def test_cached_answer_survives_a_provider_outage():
    cache = Cache()
    make(Fake({"a": [GOOD]}), cache=cache)[0].complete_json("t", "s", "u", Out)
    client, _ = make(Fake({"a": [TransientError("x")] * 3}), cache=cache)
    assert client.complete_json("t", "s", "u", Out).answer == "ok"


def test_demo_mode_reads_cache_only():
    cache = Cache()
    make(Fake({"a": [GOOD]}), cache=cache)[0].complete_json("t", "s", "u", Out)
    fake = Fake({})
    client, _ = make(fake, config=replace(Config(), demo_mode=True), cache=cache)
    assert client.complete_json("t", "s", "u", Out).answer == "ok"
    with pytest.raises(DemoCacheMiss):
        client.complete_json("t", "s", "other prompt", Out)
    assert fake.calls == []


def test_build_providers_skips_cloud_without_keys_and_honors_local_only():
    cfg = replace(Config(), groq_api_key="g", gemini_api_key="")
    assert [p.name for p in build_providers(cfg)] == ["groq", "ollama"]
    assert [p.name for p in build_providers(cfg, local_only=True)] == ["ollama"]


def test_second_groq_key_is_a_separate_fallback_provider():
    cfg = replace(Config(), groq_api_key="g1", groq_api_key_2="g2")
    names = [p.name for p in build_providers(cfg)]
    assert names == ["groq", "groq2", "ollama"]
    assert build_providers(replace(cfg, groq_api_key_2=""))[1].name == "ollama"
    assert [p.name for p in build_providers(cfg, local_only=True)] == ["ollama"]


def test_is_transient():
    class E(Exception):
        def __init__(self, code):
            self.status_code = code

    assert is_transient(E(429)) and is_transient(E(503)) and not is_transient(E(400))


def test_config_repr_hides_keys():
    assert "secret" not in repr(replace(Config(), groq_api_key="secret"))


def test_retry_after_header_is_honored_and_capped():
    class Resp:
        def __init__(self, v):
            self.headers = {"retry-after": v}

    class E(TransientError):
        def __init__(self, v):
            self.response = Resp(v)

    assert retry_after_seconds(E("12")) == 12.0
    assert retry_after_seconds(E("999")) == 30.0
    assert retry_after_seconds(E("soon")) == 0.0
    assert retry_after_seconds(TransientError("x")) == 0.0
    client, sleeps = make(Fake({"a": [E("7"), GOOD]}))
    client.complete_json("t", "s", "u", Out)
    assert sleeps == [7.0] or sleeps[0] >= 7.0
