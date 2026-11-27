from src.news.store import Article, ArticleStore, article_id, canonical_url

URL = "https://vnexpress.net/bai-1.html"


def make(url=URL, **kw):
    return Article(
        id=article_id(url),
        url=canonical_url(url),
        title="T",
        outlet="VnExpress",
        published="2026-11-27",
        text="Nội dung",
        **kw,
    )


def test_tracking_parameters_do_not_change_identity():
    noisy = "HTTPS://VnExpress.net/bai-1.html?utm_source=x&fbclid=y#top"
    assert canonical_url(noisy) == URL
    assert article_id(noisy) == article_id(URL)
    assert canonical_url(URL + "?id=7") == URL + "?id=7"


def test_add_is_idempotent_and_persists(tmp_path):
    path = tmp_path / "sub" / "articles.db"
    store = ArticleStore(path)
    assert store.add(make()) is True
    assert store.add(make()) is False
    store.set_status(article_id(URL), "failed")
    store.close()
    again = ArticleStore(path)
    assert again.has_url(URL + "?utm_medium=a")
    assert again.get(article_id(URL)).text == "Nội dung"
    assert [a.status for a in again.by_status("pending", "failed")] == ["failed"]
    assert again.count() == 1 and again.count("indexed") == 0
