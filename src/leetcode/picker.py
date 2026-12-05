"""Draw a random problem that does not have a notebook yet."""

import random
import re
from pathlib import Path

from leetcode.client import (
    LeetCodeError,
    NoPythonError,
    Problem,
    fetch_problem,
    list_page,
)

CATEGORIES = ("algorithms", "pandas", "concurrency")
PAGE_SIZE = 100  # the limit in client.LIST_QUERY
NOTHING_NEW = "Nothing new matches those choices. Try widening them."


def existing_slugs(root: Path) -> set[str]:
    names = (path.name for path in (root / "problems").glob("*.ipynb"))
    matches = (re.fullmatch(r"\d+-([a-z0-9-]+)\.ipynb", name) for name in names)
    return {match[1] for match in matches if match}


def pick(
    difficulty: str | None,
    category: str | None,
    topic: str | None,
    skip_slugs: set[str],
    rng: random.Random | None = None,
) -> Problem:
    rng = rng or random.Random()
    first_pages = {}
    pages = []
    for name in (category,) if category else CATEGORIES:
        total, first_pages[name] = list_page(name, difficulty, topic, 0)
        pages += [(name, offset) for offset in range(0, total, PAGE_SIZE)]
    rng.shuffle(pages)
    for name, offset in pages:
        if offset:
            items = list_page(name, difficulty, topic, offset)[1]
        else:
            items = first_pages[name]
        slugs = [
            item["titleSlug"]
            for item in items
            if not item["isPaidOnly"] and item["titleSlug"] not in skip_slugs
        ]
        rng.shuffle(slugs)
        for slug in slugs:
            try:
                problem = fetch_problem(slug)
            except NoPythonError:
                continue
            # LeetCode ignores a topic it does not know, so check the answer.
            if topic is not None and topic.lower() not in problem.topic_slugs:
                raise LeetCodeError(NOTHING_NEW)
            return problem
    raise LeetCodeError(NOTHING_NEW)
