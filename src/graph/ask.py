"""Answering a question, with sources looked up by code."""

import re
import unicodedata
from dataclasses import dataclass, field

from lightrag import LightRAG, QueryParam
from lightrag.query_validation import (
    EmptyQueryError,
    RAGQueryTooShortError,
    validate_rag_query,
)

from src.news.store import Article, ArticleStore

NOT_COVERED = (
    "No indexed article covers this question. Try naming a person, place or topic."
)
# What the model is told to reply when the articles do not answer.
DECLINED = "NOT_COVERED"
CANDIDATE_CHUNKS = 40
TOO_SHORT = "The question is too short. Please add a few more words."

# LightRAG fills in the three placeholders. Do not add other braces.
ANSWER_PROMPT = """You answer questions about Vietnamese news.

Rules:
- Answer only from the context below. Never use your own knowledge.
- If the context does not answer the question, reply with exactly NOT_COVERED
  and nothing else.
- Reply in the language of the question.
- Use the publication dates in the articles to put events in order.
- Write no references section, links or citation numbers.

Format: {response_type}
Additional instructions: {user_prompt}

Context:
{context_data}
"""

REFERENCES_HEADING = re.compile(
    r"^[ \t]*(?:#{1,6}[ \t]*)?\**[ \t]*"
    r"(?:references|tài liệu tham khảo|nguồn tham khảo)"
    r"[ \t]*:?[ \t]*\**[ \t]*:?[ \t]*$",
    re.IGNORECASE | re.MULTILINE,
)
MODEL_CITATIONS = (
    re.compile(r"(?:https?://|www\.)[^\s)\]>]+"),
    re.compile(r"art-[0-9a-f]{20}"),
    re.compile(r"[ \t]*\[\d+(?:[ \t]*,[ \t]*\d+)*\]"),
    re.compile(r"[ \t]*\([ \t]*\)"),
)


@dataclass
class Answer:
    found: bool
    text: str
    sources: list[Article] = field(default_factory=list)


def clean_answer(text: str) -> str:
    """Remove any source list, link or citation the model wrote itself."""
    heading = REFERENCES_HEADING.search(text)
    if heading:
        text = text[: heading.start()]
    for pattern in MODEL_CITATIONS:
        text = pattern.sub("", text)
    return text.strip()


async def relevant_sources(
    rag: LightRAG,
    store: ArticleStore,
    question: str,
    min_relevance: float,
    max_sources: int,
) -> list[Article]:
    """Stored articles whose text is close to the question, closest first.

    The graph matches almost any question to something, so it cannot tell
    whether the articles cover it. The article text can.
    """
    hits = await rag.chunks_vdb.query(question, top_k=CANDIDATE_CHUNKS)
    sources: dict[str, Article] = {}
    for hit in sorted(hits, key=lambda hit: hit["distance"], reverse=True):
        if hit["distance"] < min_relevance or len(sources) == max_sources:
            break
        article = store.get(hit.get("file_path") or "")
        if article:
            sources.setdefault(article.id, article)
    return list(sources.values())


async def ask(
    rag: LightRAG,
    store: ArticleStore,
    question: str,
    mode: str = "mix",
    min_relevance: float = 0.3,
    max_sources: int = 5,
) -> Answer:
    question = unicodedata.normalize("NFC", question)
    try:
        validate_rag_query(question)
    except (RAGQueryTooShortError, EmptyQueryError):
        return Answer(False, TOO_SHORT)
    sources = await relevant_sources(rag, store, question, min_relevance, max_sources)
    if not sources:
        return Answer(False, NOT_COVERED)
    param = QueryParam(mode=mode, enable_rerank=False, stream=False)
    result = await rag.aquery_llm(question, param, system_prompt=ANSWER_PROMPT)
    if result.get("status") != "success":
        return Answer(False, NOT_COVERED)
    content = result.get("llm_response", {}).get("content") or ""
    if content.lstrip(" \t\r\n*#`\"'_>-").startswith(DECLINED):
        return Answer(False, NOT_COVERED)
    text = clean_answer(content)
    if not text:
        return Answer(False, NOT_COVERED)
    return Answer(True, text, sources)
