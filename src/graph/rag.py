"""Opening LightRAG and indexing the stored articles.

The retry request below uses LightRAG internals, which is why its version is
pinned.
"""

import re
from collections import Counter
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from pathlib import Path
from uuid import uuid4

from lightrag import LightRAG
from lightrag.base import DocStatus
from lightrag.kg.pipeline_ingress import PipelineIngressMessage
from lightrag.kg.shared_storage import get_pipeline_ingress
from lightrag.utils import EmbeddingFunc, Tokenizer
from lightrag.utils_pipeline import doc_status_field

from src.news.store import Article, ArticleStore

# LightRAG starts an error with the chunk it happened in.
CHUNK_PREFIX = re.compile(r"C\[\d+/\d+\]: |art-[0-9a-f]{20}-chunk-\d+: ")


@dataclass
class IndexResult:
    indexed: int = 0
    failed: int = 0
    duplicates: int = 0
    errors: list[str] = field(default_factory=list)


@asynccontextmanager
async def open_rag(
    config: dict,
    working_dir: Path,
    llm_func: Callable,
    embedding_func: EmbeddingFunc,
    tokenizer: Tokenizer | None = None,
    model_name: str = "model",
) -> AsyncIterator[LightRAG]:
    """An initialised LightRAG over file storage in `working_dir`."""
    options = {} if tokenizer is None else {"tokenizer": tokenizer}
    rag = LightRAG(
        working_dir=str(working_dir),
        llm_model_func=llm_func,
        llm_model_name=model_name,
        embedding_func=embedding_func,
        embedding_batch_num=config["embedding"]["batch_size"],
        default_embedding_timeout=config["embedding"]["timeout_seconds"],
        default_llm_timeout=config["llm"]["timeout_seconds"],
        addon_params={
            "language": config["graph"]["language"],
            "entity_types_guidance": config["graph"]["entity_types"],
        },
        # The answer cache ignores retrieved content and would go stale.
        enable_llm_cache=False,
        enable_llm_cache_for_entity_extract=True,
        **options,
    )
    await rag.initialize_storages()
    try:
        yield rag
    finally:
        await rag.finalize_storages()


def document_text(article: Article) -> str:
    """What LightRAG reads. No URL: addresses are looked up by code."""
    return (
        f"Tiêu đề: {article.title}\n"
        f"Nguồn: {article.outlet}\n"
        f"Ngày đăng: {article.published or 'không rõ'}\n\n"
        f"{article.text}"
    )


async def _request_retry(rag: LightRAG) -> None:
    """Ask LightRAG to take its failed documents again; it never does by itself."""
    request_id = uuid4().hex
    ingress = await get_pipeline_ingress(rag.workspace)
    ingress.request_manual_retry(
        request_id,
        PipelineIngressMessage(kind="rescan", retry_failed=True, request_id=request_id),
    )


async def index_pending(rag: LightRAG, store: ArticleStore) -> IndexResult:
    """Index every pending or failed article and record how each one ended."""
    result = IndexResult()
    articles = store.by_status("pending", "failed")
    if not articles:
        return result
    ids = [article.id for article in articles]
    known = await rag.aget_docs_by_ids(ids)
    new = [article for article in articles if article.id not in known]
    if new:
        new_ids = [article.id for article in new]
        await rag.apipeline_enqueue_documents(
            [document_text(article) for article in new],
            ids=new_ids,
            file_paths=new_ids,
        )
    if any(
        doc_status_field(record, "status") == DocStatus.FAILED
        for record in known.values()
    ):
        await _request_retry(rag)
    await rag.apipeline_process_enqueue_documents()

    statuses = await rag.aget_docs_by_ids(ids)
    causes: Counter[str] = Counter()
    for article_id in ids:
        record = statuses.get(article_id)
        if record is None:
            # LightRAG keeps no record under our id when the same text is
            # already indexed. Retrying would never change that.
            store.set_status(article_id, "duplicate")
            result.duplicates += 1
            continue
        if doc_status_field(record, "status") == DocStatus.PROCESSED:
            store.set_status(article_id, "indexed")
            result.indexed += 1
            continue
        store.set_status(article_id, "failed")
        result.failed += 1
        error = doc_status_field(record, "error_msg")
        if error:
            causes[CHUNK_PREFIX.sub("", error)] += 1
    result.errors = [
        cause if count == 1 else f"{cause} ({count} articles)"
        for cause, count in causes.items()
    ]
    return result
