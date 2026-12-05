import io
import json
import urllib.error

import pytest

from leetcode import client

QUESTION = {
    "questionFrontendId": "1", "titleSlug": "two-sum", "title": "Two Sum",
    "difficulty": "Easy", "categoryTitle": "Algorithms", "isPaidOnly": False,
    "content": "<p>Given nums</p>", "hints": ["Try a map"],
    "topicTags": [{"name": "Array", "slug": "array"}],
    "exampleTestcaseList": ["[2,7,11,15]\n9"],
    "metaData": json.dumps({"name": "twoSum", "params": []}),
    "codeSnippets": [{"langSlug": "java", "code": "x"},
                     {"langSlug": "python3", "code": "class Solution:\n    pass"}],
}


def answer(monkeypatch, question):
    monkeypatch.setattr(client, "_post", lambda q, v: {"question": question})


@pytest.mark.parametrize("url", [
    "https://leetcode.com/problems/two-sum/",
    "https://leetcode.com/problems/two-sum",
    "https://leetcode.com/problems/two-sum/description/?envType=daily",
    "https://leetcode.com/problems/two-sum/solutions/123/x/",
    "  https://www.leetcode.com/problems/two-sum/  ",
])
def test_slug_from_url(url):
    assert client.slug_from_url(url) == "two-sum"


@pytest.mark.parametrize("url", [
    "https://leetcode.cn/problems/two-sum/",
    "https://example.com/problems/two-sum/",
    "https://leetcode.com/contest/",
    "two-sum",
])
def test_unsupported_url(url):
    with pytest.raises(client.LeetCodeError):
        client.slug_from_url(url)


def test_fetch_problem(monkeypatch):
    answer(monkeypatch, QUESTION)
    p = client.fetch_problem("two-sum")
    assert (p.number, p.title, p.lang, p.topics) == (1, "Two Sum", "python3", ["Array"])
    assert p.topic_slugs == ["array"]
    assert p.meta["name"] == "twoSum"
    assert p.url == "https://leetcode.com/problems/two-sum/"


@pytest.mark.parametrize("question, error, text", [
    (None, client.LeetCodeError, "not found"),
    ({**QUESTION, "isPaidOnly": True, "content": None, "codeSnippets": None},
     client.LeetCodeError, "paid"),
    ({**QUESTION, "codeSnippets": [{"langSlug": "mysql", "code": ""}]},
     client.NoPythonError, "Python"),
    ({"title": "x"}, client.LeetCodeError, "unexpected"),
    *[({**QUESTION, **change}, client.LeetCodeError, "unexpected") for change in (
        {"title": None},
        {"titleSlug": None},
        {"difficulty": None},
        {"categoryTitle": None},
        {"codeSnippets": [{"langSlug": "python3", "code": None}]},
        {"topicTags": [{"name": None, "slug": "array"}]},
        {"topicTags": [{"name": "Array", "slug": None}]},
        {"hints": [None]},
        {"hints": "abc"},
        {"exampleTestcaseList": [1]},
        {"exampleTestcaseList": "abc"},
    )],
])
def test_fetch_problem_failures(monkeypatch, question, error, text):
    answer(monkeypatch, question)
    with pytest.raises(error, match=text):
        client.fetch_problem("two-sum")


@pytest.mark.parametrize("response", [
    urllib.error.URLError("down"),
    urllib.error.HTTPError("u", 429, "slow", {}, None),
    TimeoutError(),
    io.BytesIO(b"<html>blocked</html>"),
    io.BytesIO(b'{"errors": [{"message": "bad field"}]}'),
])
def test_post_failures_are_plain_errors(monkeypatch, response):
    def fake_urlopen(*args, **kwargs):
        if isinstance(response, Exception):
            raise response
        return response

    monkeypatch.setattr(client.urllib.request, "urlopen", fake_urlopen)
    with pytest.raises(client.LeetCodeError):
        client._post("query", {})


def test_list_page(monkeypatch):
    seen = {}

    def fake_post(query, variables):
        seen.update(variables)
        return {"problemsetQuestionList": {"total": 7, "questions": [
            {"titleSlug": "a", "isPaidOnly": False}]}}

    monkeypatch.setattr(client, "_post", fake_post)
    total, items = client.list_page("algorithms", "easy", "array", 100)
    assert (total, items[0]["titleSlug"]) == (7, "a")
    assert seen == {"category": "algorithms", "skip": 100,
                    "filters": {"difficulty": "EASY", "tags": ["array"]}}
