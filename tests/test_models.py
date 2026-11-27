import asyncio
import time

import numpy as np
import pytest

from src.graph import models
from src.settings import ModelSettings
from src.utils.config import load_config


def call(settings):
    seen = {}

    async def complete(model, prompt, **kw):
        seen.update(kw, model=model)
        kw["token_tracker"].add_usage(
            {"prompt_tokens": 1_000_000, "completion_tokens": 200_000}
        )
        return "ok"

    tracker = models.UsageTracker()
    func = models.make_llm_func(settings, load_config(), tracker, complete)
    assert asyncio.run(func("hi", temperature=0.2, top_p=1, hashing_kv="h")) == "ok"
    assert "temperature" not in seen and "top_p" not in seen
    assert seen["hashing_kv"] == "h" and seen["model"] == settings.model
    return seen, tracker


@pytest.mark.parametrize(
    "provider,model,base,expected,absent",
    [
        (
            "anthropic",
            "claude-haiku-5-5",
            "",
            {"api_key": "k", "max_tokens": 8192, "thinking": {"type": "disabled"}},
            (),
        ),
        ("anthropic", "claude-opus-5-5", "", {"api_key": "k"}, ("thinking",)),
        (
            "openai",
            "m",
            "http://stale",
            {"api_key": "k", "base_url": None},
            ("thinking", "max_tokens"),
        ),
        ("gemini", "m", "", {"api_key": "k", "max_tokens": 8192}, ("thinking",)),
        (
            "openai_compatible",
            "m",
            "http://x/v1",
            {"api_key": "k", "base_url": "http://x/v1"},
            ("thinking",),
        ),
        (
            "ollama",
            "m",
            "http://h:1",
            {"host": "http://h:1", "options": {"num_ctx": 32768}},
            ("api_key",),
        ),
    ],
)
def test_provider_arguments(provider, model, base, expected, absent):
    seen, _ = call(ModelSettings(provider, model, "k", base))
    assert {k: seen[k] for k in expected} == expected
    assert not set(absent) & set(seen)


def test_empty_compatible_key_never_uses_openai_key(monkeypatch):
    monkeypatch.setenv("OPENAI_API_KEY", "sk-private")
    seen, _ = call(ModelSettings("openai_compatible", "m", "", "http://x/v1"))
    assert seen["api_key"] == "not-needed"


@pytest.mark.parametrize(
    "provider", ["anthropic", "openai", "openai_compatible", "gemini", "ollama"]
)
def test_every_provider_has_a_connector(provider):
    assert callable(models.load_adapter(provider))


def test_cost_only_for_priced_models():
    config = load_config()
    settings = ModelSettings("anthropic", "claude-haiku-5-5", "secret")
    _, tracker = call(settings)
    price = models.price_for(config, settings)
    assert tracker.cost(price) == pytest.approx(0.20)
    assert "$0.2000" in tracker.summary(price)
    assert models.price_for(config, ModelSettings("openai", "m")) is None
    assert tracker.summary(None).endswith("cost unknown for this model")
    assert "secret" not in repr(settings)


class Encoder:
    def __init__(self, fail):
        self.fail = fail

    def encode(self, texts, **kw):
        if self.fail:
            raise RuntimeError("CUDA out of memory")
        return np.ones((len(texts), 4))


def test_embedding_loads_once_and_falls_back_to_cpu(monkeypatch):
    monkeypatch.setattr("torch.cuda.is_available", lambda: True)
    loaded = []

    def load(name, device):
        loaded.append(device)
        return Encoder(fail=device == "cuda")

    embed = models.make_embedding_func("m", 4, 2048, 8, load)
    assert loaded == []
    for _ in range(2):
        out = asyncio.run(embed(["a", "b"]))
    assert out.shape == (2, 4) and out.dtype == np.float32
    assert loaded == ["cuda", "cpu"]


def test_concurrent_first_calls_load_one_model(monkeypatch):
    monkeypatch.setattr("torch.cuda.is_available", lambda: False)
    loaded = []

    def load(name, device):
        loaded.append(device)
        time.sleep(0.05)
        return Encoder(fail=False)

    embed = models.make_embedding_func("m", 4, 2048, 8, load)

    async def main():
        await asyncio.gather(*(embed(["a"]) for _ in range(4)))

    asyncio.run(main())
    assert loaded == ["cpu"]
