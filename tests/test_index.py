from src.graph.rag import document_text, index_pending
from src.news.store import Article, ArticleStore, article_id
from src.utils.config import load_config
from tests.fakes import FakeLLM, add_article, run_rag


def test_document_text_has_metadata_but_no_url():
    article = Article("art-1", "https://vnexpress.net/x", "T", "VnExpress", "", "Body")
    assert document_text(article) == (
        "Tiêu đề: T\nNguồn: VnExpress\nNgày đăng: không rõ\n\nBody"
    )


def test_index_then_rerun_is_free(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM()
    doc = add_article(store, "one", "PAIR Alpha -- Beta. Alpha ký với Beta.")

    async def body(rag):
        first = await index_pending(rag, store)
        calls = len(llm.calls)
        second = await index_pending(rag, store)
        edges = await rag.chunk_entity_relation_graph.get_all_edges()
        return first, second, calls == len(llm.calls), edges

    first, second, no_new_calls, edges = run_rag(config, tmp_path, llm, body)
    assert (first.indexed, first.failed) == (1, 0)
    assert (second.indexed, second.failed) == (0, 0) and no_new_calls
    assert edges[0]["file_path"] == doc
    assert store.get(doc).status == "indexed"


def test_auth_failure_is_reported_then_retried(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM()
    doc = add_article(store, "one", "PAIR Alpha -- Beta.")

    async def body(rag):
        llm.fail = True
        broken = await index_pending(rag, store)
        status = store.get(doc).status
        llm.fail = False
        return broken, status, await index_pending(rag, store)

    broken, status, fixed = run_rag(config, tmp_path, llm, body)
    assert (broken.indexed, broken.failed, status) == (0, 1, "failed")
    assert any("401" in error for error in broken.errors)
    assert (fixed.indexed, fixed.failed) == (1, 0)


def test_failed_article_is_retried_in_a_later_run(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM()
    add_article(store, "one", "PAIR Alpha -- Beta.")
    llm.fail = True
    broken = run_rag(config, tmp_path, llm, lambda rag: index_pending(rag, store))
    llm.fail = False
    add_article(store, "two", "PAIR Gamma -- Delta.")
    fixed = run_rag(config, tmp_path, llm, lambda rag: index_pending(rag, store))
    assert broken.failed == 1
    assert (fixed.indexed, fixed.failed) == (2, 0)


def test_embedding_timeout_comes_from_config(config, tmp_path):
    config["embedding"]["timeout_seconds"] = 123

    async def body(rag):
        return rag.default_embedding_timeout

    assert run_rag(config, tmp_path, FakeLLM(), body) == 123
    assert load_config()["embedding"]["timeout_seconds"] >= 120


def test_same_story_under_two_addresses_is_not_a_failure(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM()
    for slug in ("one", "one-amp"):
        url = f"https://vnexpress.net/{slug}.html"
        store.add(
            Article(
                article_id(url),
                url,
                "Same",
                "VnExpress",
                "2026-11-27",
                "PAIR Alpha -- Beta.",
            )
        )

    async def body(rag):
        return await index_pending(rag, store), await index_pending(rag, store)

    first, second = run_rag(config, tmp_path, llm, body)
    assert (first.indexed, first.failed, first.duplicates) == (1, 0, 1)
    assert (second.indexed, second.failed, second.duplicates) == (0, 0, 0)
    assert store.count("duplicate") == 1


def test_one_failure_cause_is_reported_once(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM()
    for number in range(3):
        add_article(store, f"n{number}", f"PAIR Alpha -- Beta{number}.")
    llm.fail = True
    result = run_rag(config, tmp_path, llm, lambda rag: index_pending(rag, store))
    assert result.failed == 3
    assert len(result.errors) == 1, result.errors
    assert "401" in result.errors[0] and "3 articles" in result.errors[0]
    assert "chunk-" not in result.errors[0]


def test_model_timeout_comes_from_config(config, tmp_path):
    config["llm"]["timeout_seconds"] = 77

    async def body(rag):
        return rag.default_llm_timeout

    assert run_rag(config, tmp_path, FakeLLM(), body) == 77
