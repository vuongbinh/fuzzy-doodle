"""The language model of the chosen provider, token use, and local embeddings."""

import asyncio
import threading
from collections.abc import Callable, Sequence
from importlib import import_module
from typing import Any

import numpy as np
import torch
from lightrag.utils import EmbeddingFunc

from src.settings import ModelSettings
from src.utils.helpers import setup_logger

ADAPTERS = {
    "anthropic": ("lightrag.llm.anthropic", "anthropic_complete_if_cache"),
    "openai": ("lightrag.llm.openai", "openai_complete_if_cache"),
    "openai_compatible": ("lightrag.llm.openai", "openai_complete_if_cache"),
    "gemini": ("lightrag.llm.gemini", "gemini_complete_if_cache"),
    "ollama": ("lightrag.llm.ollama", "_ollama_model_if_cache"),
}
DROPPED_ARGUMENTS = ("temperature", "top_p", "top_k", "token_tracker")
MAX_SEQUENCE_LENGTH = 2048

logger = setup_logger("graph.models")


class UsageTracker:
    """Token counts reported by the provider connectors."""

    def __init__(self) -> None:
        self.prompt_tokens = 0
        self.completion_tokens = 0
        self.calls = 0

    def add_usage(self, counts: dict) -> None:
        self.prompt_tokens += counts.get("prompt_tokens") or 0
        self.completion_tokens += counts.get("completion_tokens") or 0
        self.calls += 1

    def cost(self, price: Sequence[float] | None) -> float | None:
        """Cost in USD for prices per million input and output tokens."""
        if price is None:
            return None
        per_input, per_output = price
        total = self.prompt_tokens * per_input + self.completion_tokens * per_output
        return total / 1_000_000

    def summary(self, price: Sequence[float] | None) -> str:
        counts = (
            f"{self.calls} calls, {self.prompt_tokens} input + "
            f"{self.completion_tokens} output tokens"
        )
        cost = self.cost(price)
        if cost is None:
            return f"{counts}, cost unknown for this model"
        return f"{counts}, about ${cost:.4f}"


def price_for(config: dict, settings: ModelSettings) -> list[float] | None:
    return config["llm"]["prices"].get(f"{settings.provider}/{settings.model}")


def load_adapter(provider: str) -> Callable:
    """Import LightRAG's connector for a provider, only when it is used."""
    module, name = ADAPTERS[provider]
    return getattr(import_module(module), name)


def _provider_arguments(settings: ModelSettings, config: dict) -> dict[str, Any]:
    max_tokens = config["llm"]["max_tokens"]
    if settings.provider == "anthropic":
        arguments = {"api_key": settings.api_key, "max_tokens": max_tokens}
        if settings.model.startswith("claude-haiku"):
            arguments["thinking"] = {"type": "disabled"}
        return arguments
    if settings.provider == "openai":
        return {"api_key": settings.api_key, "base_url": None}
    if settings.provider == "openai_compatible":
        # An empty key would make the connector send OPENAI_API_KEY instead.
        return {
            "api_key": settings.api_key or "not-needed",
            "base_url": settings.base_url,
        }
    if settings.provider == "gemini":
        return {"api_key": settings.api_key, "max_tokens": max_tokens}
    return {
        "host": settings.base_url,
        "options": {"num_ctx": config["llm"]["ollama_num_ctx"]},
    }


def make_llm_func(
    settings: ModelSettings,
    config: dict,
    tracker: UsageTracker,
    complete: Callable | None = None,
) -> Callable:
    """Return the model function LightRAG calls."""
    complete = complete or load_adapter(settings.provider)
    arguments = _provider_arguments(settings, config)

    async def llm(
        prompt: str,
        system_prompt: str | None = None,
        history_messages: list | None = None,
        **kwargs: Any,
    ) -> str:
        for name in DROPPED_ARGUMENTS:
            kwargs.pop(name, None)
        return await complete(
            settings.model,
            prompt,
            system_prompt=system_prompt,
            history_messages=history_messages or [],
            token_tracker=tracker,
            **{**kwargs, **arguments},
        )

    return llm


def load_encoder(model_name: str, device: str) -> Any:
    from sentence_transformers import SentenceTransformer

    encoder = SentenceTransformer(model_name, device=device)
    if device == "cuda":
        encoder.half()
    encoder.max_seq_length = MAX_SEQUENCE_LENGTH
    return encoder


def make_embedding_func(
    model_name: str,
    dim: int,
    max_tokens: int,
    batch_size: int,
    load: Callable[[str, str], Any] = load_encoder,
) -> EmbeddingFunc:
    """Local embeddings, loaded on first use, on the GPU when it has room."""
    state: dict[str, Any] = {"encoder": None, "device": None}
    # One model and one batch at a time: the GPU is small.
    lock = threading.Lock()

    def encode_on_device(texts: list[str]) -> np.ndarray:
        if state["encoder"] is None:
            state["encoder"] = load(model_name, state["device"])
        vectors = state["encoder"].encode(
            texts, batch_size=batch_size, normalize_embeddings=True
        )
        return np.asarray(vectors, dtype=np.float32)

    def encode(texts: list[str]) -> np.ndarray:
        with lock:
            if state["device"] is None:
                state["device"] = "cuda" if torch.cuda.is_available() else "cpu"
            try:
                return encode_on_device(texts)
            except RuntimeError as error:
                if state["device"] != "cuda" or "out of memory" not in str(error):
                    raise
                logger.warning("GPU out of memory, using the CPU for embeddings")
                state["encoder"], state["device"] = None, "cpu"
            # Outside the except block, so the failed GPU tensors can be freed.
            torch.cuda.empty_cache()
            return encode_on_device(texts)

    async def embed(texts: list[str]) -> np.ndarray:
        return await asyncio.to_thread(encode, texts)

    return EmbeddingFunc(
        embedding_dim=dim,
        max_token_size=max_tokens,
        model_name=model_name,
        func=embed,
    )
