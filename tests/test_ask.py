import unicodedata

import pytest

from src.graph.ask import NOT_COVERED, TOO_SHORT, ask, clean_answer
from src.graph.rag import index_pending
from src.news.store import ArticleStore
from tests.fakes import FakeLLM, add_article, run_rag, topic_embedding


def test_clean_answer_removes_model_citations():
    raw = (
        "Alpha ký hợp đồng [1]. Xem https://fake.example/x (art-"
        + "a" * 20
        + ")\n\n### References\n- [1] bịa"
    )
    cleaned = clean_answer(raw)
    assert cleaned.startswith("Alpha ký hợp đồng.")
    for bad in ("http", "[1]", "art-", "References", "bịa", "()"):
        assert bad not in cleaned


def test_clean_answer_keeps_ordinary_text():
    text = "- Alpha (thành lập 2001) tăng 5%.\n- Beta không đổi."
    assert clean_answer(text) == text


def test_answer_has_sources_from_store(config, tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    llm = FakeLLM("Alpha hợp tác với Beta [1] http://made.up")
    doc = add_article(store, "one", "PAIR Alpha -- Beta.")

    async def body(rag):
        await index_pending(rag, store)
        return await ask(rag, store, "Alpha hợp tác với ai?")

    answer = run_rag(config, tmp_path, llm, body)
    assert answer.found and [a.id for a in answer.sources] == [doc]
    assert "made.up" not in answer.text
    assert "write no references" in llm.calls[-1].lower()


def test_empty_index_does_not_ask_the_model_to_answer(config, tmp_path):
    store, llm = ArticleStore(tmp_path / "a.db"), FakeLLM("SHOULD NOT APPEAR")
    answer = run_rag(
        config, tmp_path, llm, lambda rag: ask(rag, store, "Alpha là gì vậy?")
    )
    assert (answer.found, answer.text, answer.sources) == (False, NOT_COVERED, [])
    assert all("high_level_keywords" in call for call in llm.calls)


def test_answer_without_a_stored_article_is_not_shown(config, tmp_path):
    indexed = ArticleStore(tmp_path / "a.db")
    other = ArticleStore(tmp_path / "other.db")
    add_article(indexed, "one", "PAIR Alpha -- Beta.")

    async def body(rag):
        await index_pending(rag, indexed)
        return await ask(rag, other, "Alpha hợp tác với ai?")

    answer = run_rag(config, tmp_path, FakeLLM("Không nguồn"), body)
    assert (answer.found, answer.text) == (False, NOT_COVERED)


def test_too_short_question(config, tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    answer = run_rag(config, tmp_path, FakeLLM(), lambda rag: ask(rag, store, "AI"))
    assert (answer.found, answer.text) == (False, TOO_SHORT)


def ask_two_topics(config, tmp_path, llm, question, **options):
    store = ArticleStore(tmp_path / "a.db")
    ids = [
        add_article(store, "one", "PAIR Alpha -- Beta."),
        add_article(store, "two", "PAIR Gamma -- Delta."),
    ]

    async def body(rag):
        await index_pending(rag, store)
        llm.calls.clear()
        return await ask(rag, store, question, **options)

    return ids, run_rag(config, tmp_path, llm, body, topic_embedding)


def test_unrelated_question_is_not_sent_to_the_model(config, tmp_path):
    llm = FakeLLM("SHOULD NOT APPEAR")
    _, answer = ask_two_topics(config, tmp_path, llm, "Fermat là ai vậy?")
    assert (answer.found, answer.text, answer.sources) == (False, NOT_COVERED, [])
    assert llm.calls == []


def test_only_relevant_articles_are_listed(config, tmp_path):
    ids, answer = ask_two_topics(config, tmp_path, FakeLLM(), "Gamma làm gì?")
    assert answer.found and [a.id for a in answer.sources] == [ids[1]]


def test_source_list_is_limited(config, tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    for number in range(8):
        add_article(store, f"n{number}", f"PAIR Alpha -- Beta{number}.")

    async def body(rag):
        await index_pending(rag, store)
        return await ask(rag, store, "Alpha làm gì?", max_sources=3)

    answer = run_rag(config, tmp_path, FakeLLM(), body, topic_embedding)
    assert len(answer.sources) == 3


@pytest.mark.parametrize(
    "reply", ["NOT_COVERED", "**NOT_COVERED**", "NOT_COVERED. Không có bài nào."]
)
def test_model_saying_not_covered_shows_no_sources(config, tmp_path, reply):
    llm = FakeLLM(reply)
    _, answer = ask_two_topics(config, tmp_path, llm, "Alpha làm gì?")
    assert (answer.found, answer.text, answer.sources) == (False, NOT_COVERED, [])


def test_question_is_composed_before_it_is_used(config, tmp_path):
    llm = FakeLLM()
    decomposed = unicodedata.normalize("NFD", "Alpha làm gì?")
    ask_two_topics(config, tmp_path, llm, decomposed)
    assert any("Alpha làm gì?" in call for call in llm.calls)


def test_decomposed_two_letter_question_is_too_short(config, tmp_path):
    store = ArticleStore(tmp_path / "a.db")
    short = unicodedata.normalize("NFD", "Hà")
    answer = run_rag(config, tmp_path, FakeLLM(), lambda rag: ask(rag, store, short))
    assert answer.text == TOO_SHORT
