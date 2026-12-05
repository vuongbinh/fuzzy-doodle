import json
from pathlib import Path

import pytest

from leetcode.client import LeetCodeError
from leetcode.notebook import build_notebook, text_cell, write_notebook


def test_text_cell(make_problem):
    text = text_cell(make_problem(), "You've got this!")
    assert text.startswith("# 1. Two Sum\n")
    assert "**Easy** · Array, Hash Table · [Open on LeetCode]" in text
    assert "You've got this!" in text
    assert "<details><summary>Hint 1</summary>" in text and "Try a map" in text


def test_indented_html_is_flattened_except_in_pre(make_problem):
    html = "<ul>\n\n\t<li>one</li>\n</ul>\n<pre>\n    keep\n</pre>"
    text = text_cell(make_problem(content=html), "Go")
    assert "\n<li>one</li>" in text
    assert "\n    keep\n" in text


def test_dollar_signs_are_not_read_as_maths(make_problem):
    problem = make_problem(content="<p>pay $5 or $6</p>", hints=["save $1 of $2"])
    text = text_cell(problem, "Go")
    assert "$" not in text
    assert "pay &#36;5 or &#36;6" in text
    assert "save &#36;1 of &#36;2" in text


def test_notebook_shape(make_problem):
    nb = build_notebook(make_problem(), "Go")
    assert (nb["nbformat"], nb["nbformat_minor"]) == (4, 5)
    assert [c["cell_type"] for c in nb["cells"]] == ["markdown", "code", "code"]
    assert len({c["id"] for c in nb["cells"]}) == 3


def test_write_never_overwrites(make_problem, tmp_path):
    path, created = write_notebook(make_problem(), tmp_path, "Go")
    assert (path, created) == (tmp_path / "problems" / "0001-two-sum.ipynb", True)
    json.loads(path.read_text(encoding="utf-8"))
    path.write_text("my work")
    assert write_notebook(make_problem(), tmp_path, "Go") == (path, False)
    assert path.read_text() == "my work"


@pytest.mark.parametrize("slug", ["../../escape", "/tmp/escape", "a/b", ""])
def test_remote_slug_cannot_choose_the_location(make_problem, tmp_path, slug):
    with pytest.raises(LeetCodeError):
        write_notebook(make_problem(slug=slug), tmp_path, "Go")
    assert list(tmp_path.iterdir()) == []


def test_failed_write_leaves_no_partial_file(make_problem, tmp_path):
    with pytest.raises(UnicodeError):
        write_notebook(make_problem(content="\ud800"), tmp_path, "Go")
    assert list(Path(tmp_path / "problems").iterdir()) == []
