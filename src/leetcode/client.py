"""Talk to LeetCode's public GraphQL endpoint."""

import http.client
import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from urllib.parse import urlsplit

ENDPOINT = "https://leetcode.com/graphql"
HOSTS = {"leetcode.com", "www.leetcode.com"}
LANGS = ("python3", "pythondata")
UNEXPECTED = "LeetCode sent an unexpected response; its API may have changed."

QUESTION_QUERY = """
query q($slug: String!) { question(titleSlug: $slug) {
  questionFrontendId titleSlug title difficulty categoryTitle isPaidOnly content
  hints exampleTestcaseList metaData topicTags { name slug } codeSnippets { langSlug code } } }
"""

LIST_QUERY = """
query l($category: String, $skip: Int, $filters: QuestionListFilterInput) {
  problemsetQuestionList: questionList(categorySlug: $category, limit: 100, skip: $skip, filters: $filters) {
    total: totalNum questions: data { titleSlug isPaidOnly } } }
"""


class LeetCodeError(Exception):
    """A failure whose message is one sentence fit to show the user."""


class NoPythonError(LeetCodeError):
    """The problem offers no Python starter code."""


@dataclass(frozen=True)
class Problem:
    number: int
    slug: str
    title: str
    difficulty: str
    topics: list[str]
    topic_slugs: list[str]
    content: str
    hints: list[str]
    examples: list[str]
    meta: dict
    lang: str
    starter: str
    category: str

    @property
    def url(self) -> str:
        return f"https://leetcode.com/problems/{self.slug}/"


def slug_from_url(url: str) -> str:
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        parts = urlsplit("")
    match = re.match(r"/problems/([a-z0-9-]+)(?:/|$)", parts.path)
    if parts.scheme not in ("http", "https") or parts.hostname not in HOSTS or not match:
        raise LeetCodeError(
            "That is not a supported link; use https://leetcode.com/problems/<name>/."
        )
    return match[1]


def _post(query: str, variables: dict) -> dict:
    request = urllib.request.Request(
        ENDPOINT,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Content-Type": "application/json", "User-Agent": "Mozilla/5.0"},
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            body = json.load(response)
    except urllib.error.HTTPError as error:
        raise LeetCodeError(
            f"LeetCode refused the request (HTTP {error.code}); try again later."
        ) from error
    except (OSError, http.client.HTTPException) as error:
        raise LeetCodeError(
            "Could not reach LeetCode; check your connection and try again."
        ) from error
    except ValueError as error:
        raise LeetCodeError(UNEXPECTED) from error
    if (
        not isinstance(body, dict)
        or body.get("errors")
        or not isinstance(body.get("data"), dict)
    ):
        raise LeetCodeError(UNEXPECTED)
    return body["data"]


def _is_strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def fetch_problem(slug: str) -> Problem:
    data = _post(QUESTION_QUERY, {"slug": slug})
    try:
        question = data["question"]
        if question is None:
            raise LeetCodeError(f"Problem '{slug}' was not found on LeetCode.")
        if question["isPaidOnly"]:
            raise LeetCodeError(f"Problem '{slug}' is for paid LeetCode members only.")
        snippets = {s["langSlug"]: s["code"] for s in question["codeSnippets"]}
        lang = next((name for name in LANGS if name in snippets), None)
        if lang is None:
            raise NoPythonError(f"Problem '{slug}' has no Python version.")
        meta = json.loads(question["metaData"])
        content = question["content"]
        title = question["title"]
        title_slug = question["titleSlug"]
        difficulty = question["difficulty"]
        category = question["categoryTitle"]
        starter = snippets[lang]
        topics = [tag["name"] for tag in question["topicTags"]]
        topic_slugs = [tag["slug"] for tag in question["topicTags"]]
        hints = question["hints"]
        examples = question["exampleTestcaseList"]
        texts = [content, title, title_slug, difficulty, category, starter]
        if (
            not isinstance(meta, dict)
            or not _is_strings(texts)
            or not all(map(_is_strings, [topics, topic_slugs, hints, examples]))
        ):
            raise LeetCodeError(UNEXPECTED)
        return Problem(
            number=int(question["questionFrontendId"]),
            slug=title_slug,
            title=title,
            difficulty=difficulty,
            topics=topics,
            topic_slugs=topic_slugs,
            content=content,
            hints=hints,
            examples=examples,
            meta=meta,
            lang=lang,
            starter=starter,
            category=category,
        )
    except (KeyError, TypeError, ValueError) as error:
        raise LeetCodeError(UNEXPECTED) from error


def list_page(
    category: str, difficulty: str | None, topic: str | None, skip: int
) -> tuple[int, list[dict]]:
    filters = {}
    if difficulty:
        filters["difficulty"] = difficulty.upper()
    if topic:
        filters["tags"] = [topic]
    data = _post(LIST_QUERY, {"category": category, "skip": skip, "filters": filters})
    try:
        page = data["problemsetQuestionList"]
        items = [
            {"titleSlug": q["titleSlug"], "isPaidOnly": q["isPaidOnly"]}
            for q in page["questions"]
        ]
        return int(page["total"]), items
    except (KeyError, TypeError, ValueError) as error:
        raise LeetCodeError(UNEXPECTED) from error
