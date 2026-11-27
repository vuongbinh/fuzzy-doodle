"""Answering a question, with sources looked up by code."""

import re
from dataclasses import dataclass, field

from lightrag import LightRAG, QueryParam
from lightrag.constants import GRAPH_FIELD_SEP
from lightrag.query_validation import EmptyQueryError, RAGQueryTooShortError

from src.news.store import Article, ArticleStore

NOT_COVERED = "No indexed article covers this question."
TOO_SHORT = "The question is too short. Please add a few more words."

# LightRAG fills in the three placeholders. Do not add other braces.
ANSWER_PROMPT = """You answer questions about Vietnamese news.

Rules:
- Answer only from the context below. Never use your own knowledge.
- If the context does not cover the question, say so clearly and stop.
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


def collect_sources(data: dict, store: ArticleStore) -> list[Article]:
    """Stored articles behind the retrieved material, most direct first."""
    sources: dict[str, Article] = {}
    for kind in ("references", "entities", "relationships"):
        for record in data.get(kind, []):
            for article_id in (record.get("file_path") or "").split(GRAPH_FIELD_SEP):
                article = store.get(article_id)
                if article:
                    sources.setdefault(article_id, article)
    return list(sources.values())


async def ask(
    rag: LightRAG, store: ArticleStore, question: str, mode: str = "mix"
) -> Answer:
    param = QueryParam(mode=mode, enable_rerank=False, stream=False)
    try:
        result = await rag.aquery_llm(question, param, system_prompt=ANSWER_PROMPT)
    except (RAGQueryTooShortError, EmptyQueryError):
        return Answer(False, TOO_SHORT)
    if result.get("status") != "success":
        return Answer(False, NOT_COVERED)
    sources = collect_sources(result.get("data", {}), store)
    text = clean_answer(result.get("llm_response", {}).get("content") or "")
    if not sources or not text:
        return Answer(False, NOT_COVERED)
    return Answer(True, text, sources)
