import pytest

from leetcode.client import Problem

TWO_SUM_STARTER = (
    "class Solution:\n"
    "    def twoSum(self, nums: List[int], target: int) -> List[int]:\n"
    "        "
)


@pytest.fixture
def make_problem():
    def make(**overrides):
        fields = {
            "number": 1, "slug": "two-sum", "title": "Two Sum", "difficulty": "Easy",
            "topics": ["Array", "Hash Table"],
            "topic_slugs": ["array", "hash-table"], "content": "<p>Given nums</p>",
            "hints": ["Try a map"], "examples": ["[2,7,11,15]\n9"],
            "meta": {"name": "twoSum",
                     "params": [{"name": "nums", "type": "integer[]"},
                                {"name": "target", "type": "integer"}],
                     "return": {"type": "integer[]"}},
            "lang": "python3", "starter": TWO_SUM_STARTER, "category": "Algorithms",
        }
        return Problem(**(fields | overrides))

    return make
