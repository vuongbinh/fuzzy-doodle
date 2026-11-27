"""Offline stand-ins for the language model, embeddings and tokenizer."""

import asyncio
import json
import re

import numpy as np
from lightrag.utils import EmbeddingFunc, Tokenizer

from src.graph.rag import open_rag
from src.news.store import Article, article_id

D, END = "<|#|>", "<|COMPLETE|>"


class FakeLLM:
    """Extracts every 'PAIR A -- B' in the text and answers with a fixed string."""

    def __init__(self, answer="Câu trả lời."):
        self.answer, self.fail, self.calls = answer, False, []

    async def __call__(
        self, prompt, system_prompt=None, history_messages=None, **kwargs
    ):
        full = f"{system_prompt or ''}\n{prompt}"
        self.calls.append(full)
        if self.fail:
            raise RuntimeError("401 invalid x-api-key")
        if "high_level_keywords" in full:
            return json.dumps(
                {"high_level_keywords": ["tin"], "low_level_keywords": ["Alpha"]}
            )
        if D in full:
            rows = []
            for a, b in re.findall(r"PAIR (\w+) -- (\w+)", full):
                rows += [
                    f"entity{D}{n}{D}Organization{D}{n} is a group." for n in (a, b)
                ]
                rows.append(f"relation{D}{a}{D}{b}{D}link{D}{a} works with {b}.")
            return "\n".join([*rows, END])
        return self.answer


async def _embed(texts):
    return np.array(
        [[1.0] * 31 + [(len(t) % 7) / 100] for t in texts], dtype=np.float32
    )


fake_embedding = EmbeddingFunc(
    embedding_dim=32, max_token_size=8192, func=_embed, model_name="fake"
)


class _Characters:
    def encode(self, content):
        return [ord(c) for c in content]

    def decode(self, tokens):
        return "".join(map(chr, tokens))


def fake_tokenizer():
    return Tokenizer(model_name="fake", tokenizer=_Characters())


def add_article(store, slug, text):
    url = f"https://vnexpress.net/{slug}.html"
    store.add(Article(article_id(url), url, slug, "VnExpress", "2026-11-27", text))
    return article_id(url)


def run_rag(config, tmp_path, llm, body, embedding=fake_embedding):
    async def main():
        async with open_rag(
            config, tmp_path / "rag", llm, embedding, fake_tokenizer()
        ) as rag:
            return await body(rag)

    return asyncio.run(main())


TOPICS = ("alpha", "gamma", "fermat")


async def _embed_topics(texts):
    """Texts are similar only when they mention the same topic."""
    rows = [
        [float(topic in text.lower()) for topic in TOPICS]
        + [0.0] * (31 - len(TOPICS))
        + [0.05]
        for text in texts
    ]
    return np.array(rows, dtype=np.float32)


topic_embedding = EmbeddingFunc(
    embedding_dim=32, max_token_size=8192, func=_embed_topics, model_name="topics"
)
