import logging

import httpx
import pytest

from src.news.collect import collect, extract_article
from src.news.fetch import download, is_allowed_url, parse_feed
from src.news.store import ArticleStore

DOMAINS = ("vnexpress.net",)


def public(host, port, *args, **kwargs):
    return [(2, 1, 6, "", ("93.184.216.34", 0))]


def private(host, port, *args, **kwargs):
    return [(2, 1, 6, "", ("192.168.1.5", 0))]


def rss(*slugs, host="vnexpress.net"):
    items = "".join(
        f"<item><title>{s}</title><link>https://{host}/{s}.html</link>"
        "<pubDate>Fri, 27 Nov 2026 08:00:00 +0700</pubDate></item>"
        for s in slugs
    )
    return f"<rss><channel>{items}</channel></rss>".encode()


def mock_client(handler):
    return httpx.Client(transport=httpx.MockTransport(handler))


def test_parse_feed_and_broken_xml():
    item = parse_feed(rss("a"), "VnExpress", DOMAINS)[0]
    assert (item.url, item.published) == ("https://vnexpress.net/a.html", "2026-11-27")
    assert parse_feed(b"<html>oops", "VnExpress", DOMAINS) == []


def test_unreadable_date_is_empty():
    xml = (
        b"<rss><item><title>t</title><link>https://vnexpress.net/a</link>"
        b"<pubDate>yesterday</pubDate></item></rss>"
    )
    assert parse_feed(xml, "VnExpress", DOMAINS)[0].published == ""


@pytest.mark.parametrize(
    "url,resolve,ok",
    [
        ("https://vnexpress.net/a", public, True),
        ("https://e.vnexpress.net/a", public, True),
        ("https://evilvnexpress.net/a", public, False),
        ("ftp://vnexpress.net/a", public, False),
        ("https://vnexpress.net/a", private, False),
    ],
)
def test_is_allowed_url(url, resolve, ok):
    assert is_allowed_url(url, DOMAINS, resolve) is ok


def test_redirect_off_domain_is_refused():
    seen = []

    def handler(request):
        seen.append(str(request.url))
        return httpx.Response(302, headers={"location": "https://evil.example/x"})

    client = mock_client(handler)
    assert download("https://vnexpress.net/a", DOMAINS, client, 100, public) is None
    assert seen == ["https://vnexpress.net/a"]


@pytest.mark.parametrize(
    "status,body,expected",
    [(200, b"ok", b"ok"), (404, b"ok", None), (200, b"x" * 101, None)],
)
def test_download_status_and_size(status, body, expected):
    client = mock_client(lambda request: httpx.Response(status, content=body))
    url = "https://vnexpress.net/a"
    assert download(url, DOMAINS, client, 100, public) == expected


def test_download_follows_redirect_on_the_same_site():
    def handler(request):
        if request.url.path == "/a":
            return httpx.Response(301, headers={"location": "/b"})
        return httpx.Response(200, content=b"moved")

    client = mock_client(handler)
    assert download("https://vnexpress.net/a", DOMAINS, client, 100, public) == b"moved"


def test_extract_article_keeps_the_original_text():
    sentence = "Chính phủ Việt Nam công bố Kế hoạch mới vào sáng nay tại Hà Nội. "
    html = (
        "<html><head><title>Kế hoạch mới</title></head><body><article>"
        f"<h1>Kế hoạch mới</h1><p>{sentence * 5}</p></article></body></html>"
    )
    text, title, _ = extract_article(html.encode("utf-8"))
    assert sentence.strip() in text
    assert title == "Kế hoạch mới"
    assert extract_article(b"<html><body></body></html>") is None


def test_collect_limit_round_robin_failures_and_rerun(tmp_path):
    feeds = [
        {"outlet": "A", "url": "https://vnexpress.net/rss", "domains": DOMAINS},
        {"outlet": "B", "url": "https://tuoitre.vn/rss", "domains": ["tuoitre.vn"]},
    ]
    pages = {
        feeds[0]["url"]: rss("bad", "short", "a1", "a2"),
        feeds[1]["url"]: rss("b1", "b2", host="tuoitre.vn"),
    }

    def get(url, domains):
        if url in pages:
            return pages[url]
        return None if "bad" in url else url.encode()

    def extract(html):
        return ("short" if b"short" in html else "x" * 300), "t", ""

    store, waits = ArticleStore(tmp_path / "a.db"), []

    def run(limit):
        return collect(feeds, limit, store, get, 200, 1.0, waits.append, extract)

    # Order: bad (fails), b1, short (skipped), b2, a1, a2
    first = run(2)
    assert (first.added, first.failed, first.skipped) == (2, 1, 1)
    assert [a.title for a in store.by_status("pending")] == ["b1", "b2"]
    assert waits == [1.0] * 5
    waits.clear()
    second = run(10)
    # The short page is remembered and not downloaded again.
    assert (second.added, second.failed, second.skipped) == (2, 1, 0)
    assert len(waits) == 4
    assert run(10).added == 0 and store.count() == 4


def test_broken_feed_does_not_stop_the_others(tmp_path):
    feeds = [
        {"outlet": n, "url": f"https://vnexpress.net/{n}", "domains": DOMAINS}
        for n in ("broken", "ok")
    ]

    def get(url, domains):
        if url.endswith("broken"):
            return b"<html"
        return rss("a") if url.endswith("ok") else b"page"

    result = collect(
        feeds,
        5,
        ArticleStore(tmp_path / "a.db"),
        get,
        1,
        0,
        lambda seconds: None,
        lambda html: None,
    )
    assert (result.added, result.skipped, result.failed) == (0, 1, 1)


def unreachable(host, port, *args, **kwargs):
    raise OSError("no network")


@pytest.mark.parametrize(
    "url,resolve,message",
    [
        ("https://vnexpress.net/a", unreachable, "Could not resolve"),
        ("https://evil.example/a", public, "Refused address"),
        ("https://vnexpress.net/a", private, "Refused address"),
    ],
)
def test_download_says_why_it_did_not_fetch(url, resolve, message, caplog):
    logger = logging.getLogger("news.fetch")
    logger.addHandler(caplog.handler)
    try:
        client = mock_client(lambda request: httpx.Response(200))
        assert download(url, DOMAINS, client, 100, resolve) is None
    finally:
        logger.removeHandler(caplog.handler)
    assert message in caplog.text
