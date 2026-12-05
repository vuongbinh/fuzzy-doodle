import random

import pytest

from leetcode import picker
from leetcode.client import LeetCodeError, NoPythonError


@pytest.fixture
def listing(monkeypatch, make_problem):
    items = {"algorithms": [("paid", True), ("done", False), ("sql-only", False),
                            ("fresh", False)]}

    def list_page(category, difficulty, topic, skip):
        found = items.get(category, [])
        return len(found), [{"titleSlug": s, "isPaidOnly": p}
                            for s, p in found[skip:skip + 100]]

    def fetch(slug):
        if slug == "sql-only":
            raise NoPythonError("no Python")
        return make_problem(slug=slug)

    monkeypatch.setattr(picker, "list_page", list_page)
    monkeypatch.setattr(picker, "fetch_problem", fetch)
    return items


@pytest.mark.parametrize("seed", range(10))
def test_pick_skips_paid_done_and_non_python(listing, seed):
    problem = picker.pick(None, None, None, {"done"}, random.Random(seed))
    assert problem.slug == "fresh"


def test_pick_searches_later_pages(listing):
    listing["algorithms"] = [(f"p{i}", True) for i in range(250)] + [("last", False)]
    assert picker.pick(None, "algorithms", None, set()).slug == "last"


def test_nothing_left(listing):
    with pytest.raises(LeetCodeError, match="Nothing new"):
        picker.pick(None, None, None, {"done", "fresh"})


@pytest.mark.parametrize("topic", ["arrays", "dp", ""])
def test_ignored_topic_fails_after_one_fetch(listing, monkeypatch, make_problem, topic):
    fetched = []

    def fetch(slug):
        fetched.append(slug)
        return make_problem(slug=slug)

    monkeypatch.setattr(picker, "fetch_problem", fetch)
    with pytest.raises(LeetCodeError, match="Nothing new"):
        picker.pick(None, None, topic, set())
    assert len(fetched) == 1


def test_mixed_case_topic_is_accepted(listing):
    assert picker.pick(None, None, "Hash-Table", {"done"}).slug == "fresh"


def test_existing_slugs(tmp_path):
    assert picker.existing_slugs(tmp_path) == set()
    (tmp_path / "problems").mkdir()
    (tmp_path / "problems" / "0001-two-sum.ipynb").touch()
    (tmp_path / "problems" / "notes.ipynb").touch()
    assert picker.existing_slugs(tmp_path) == {"two-sum"}
