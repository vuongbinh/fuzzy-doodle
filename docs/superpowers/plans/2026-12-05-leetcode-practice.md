# LeetCode Practice Notebooks Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Create a practice notebook from a LeetCode URL or a random pick, with a Claude Code skill that asks what to pick.

**Architecture:** A small `uv` package: a GraphQL client returns a `Problem`, pure functions turn it into notebook cells, and a CLI joins them. The random pick happens in code. The assistant is a skill file that runs the CLI.

**Tech Stack:** Python 3.12, standard library (`urllib`, `json`, `argparse`); dev: pytest, ruff, ipykernel, pandas.

**Spec:** `docs/superpowers/specs/2026-12-05-leetcode-practice-design.md`

## Global Constraints

- `requires-python = ">=3.12"`; runtime `dependencies = []`.
- `ipykernel`, `pandas`, `pytest`, `ruff` are development dependencies only.
- Endpoint: `https://leetcode.com/graphql`, no login.
- Tests never touch the network. Verify with `uv run pytest` and `uv run ruff check`.
- Notebook path: `problems/NNNN-<slug>.ipynb` under the current directory, number zero-padded to four digits.
- An existing notebook is never modified.
- Difficulty: `easy|medium|hard`. Category: `algorithms|pandas|concurrency`.
- Failures print one plain sentence to stderr, exit non-zero, and write no file.
- No hints or solutions appear outside collapsed `<details>`; the solution cell has an empty body.
- Commit only the files each task names (never `git add -A`; `.omc/` stays untracked).

## Review Focus

1. LeetCode HTML has indented lines after blank lines: they must not render as raw code blocks (Task 3).
2. Network down, HTTP 403/429, or a non-JSON page: one plain sentence, no traceback (Task 1).
3. LeetCode changes its response shape or returns GraphQL `errors`: same, one plain sentence (Task 1).
4. Pasted URLs with other tabs or spacing (`/solutions/...`, no trailing slash, surrounding spaces): accepted (Task 1).
5. Example text containing `null`, `true`, or newlines inside strings: becomes valid Python and cannot escape a comment (Task 2).

## File Structure

| File | Responsibility |
|---|---|
| `src/leetcode/client.py` | URL parsing, GraphQL requests, `Problem`, `LeetCodeError` |
| `src/leetcode/code.py` | Source text for the solution and scratch cells |
| `src/leetcode/notebook.py` | Text cell, notebook JSON, path, safe writing |
| `src/leetcode/picker.py` | Random selection |
| `src/leetcode/cli.py` | Arguments, messages, exit codes |
| `src/leetcode/__init__.py` | Re-export `main` |
| `tests/conftest.py` | `make_problem` fixture |
| `.claude/skills/pick-problem/SKILL.md` | The assistant |

---

### Task 1: LeetCode client

**Files:**
- Create: `src/leetcode/client.py`, `tests/test_client.py`
- Modify: `pyproject.toml` (via `uv add --dev pytest ruff ipykernel pandas`), `uv.lock`

**Interfaces:**
- Produces:
  - `class LeetCodeError(Exception)`: `str(e)` is the user-facing sentence.
  - `class NoPythonError(LeetCodeError)`
  - `@dataclass(frozen=True) class Problem`: `number: int`, `slug: str`, `title: str`, `difficulty: str`, `topics: list[str]`, `content: str` (HTML), `hints: list[str]`, `examples: list[str]` (raw `exampleTestcaseList`), `meta: dict` (parsed `metaData`), `lang: str` (`"python3"` or `"pythondata"`), `starter: str`, `category: str` (`categoryTitle`); property `url -> str`.
  - `slug_from_url(url: str) -> str`
  - `fetch_problem(slug: str) -> Problem`
  - `list_page(category: str, difficulty: str | None, topic: str | None, skip: int) -> tuple[int, list[dict]]`: total, and up to 100 items `{"titleSlug": str, "isPaidOnly": bool}`.
  - `_post(query: str, variables: dict) -> dict`: returns the `data` object; the only function that touches the network.

- [ ] **Step 1: Add dev dependencies**

Run: `uv add --dev pytest ruff ipykernel pandas`
Expected: exit 0; `dependencies = []` unchanged.

- [ ] **Step 2: Write the failing tests** in `tests/test_client.py`

```python
import io
import json
import urllib.error

import pytest

from leetcode import client

QUESTION = {
    "questionFrontendId": "1", "titleSlug": "two-sum", "title": "Two Sum",
    "difficulty": "Easy", "categoryTitle": "Algorithms", "isPaidOnly": False,
    "content": "<p>Given nums</p>", "hints": ["Try a map"],
    "topicTags": [{"name": "Array"}],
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
    assert p.meta["name"] == "twoSum"
    assert p.url == "https://leetcode.com/problems/two-sum/"


@pytest.mark.parametrize("question, error, text", [
    (None, client.LeetCodeError, "not found"),
    ({**QUESTION, "isPaidOnly": True, "content": None, "codeSnippets": None},
     client.LeetCodeError, "paid"),
    ({**QUESTION, "codeSnippets": [{"langSlug": "mysql", "code": ""}]},
     client.NoPythonError, "Python"),
    ({"title": "x"}, client.LeetCodeError, "unexpected"),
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
```

- [ ] **Step 3: Run to verify failure**

Run: `uv run pytest tests/test_client.py -q`
Expected: FAIL, cannot import `client`.

- [ ] **Step 4: Implement `src/leetcode/client.py`** to the Interfaces above

POST JSON with `urllib.request`, headers `Content-Type: application/json` and `User-Agent: Mozilla/5.0`, timeout 30. Preferred language order: `python3`, then `pythondata`.

Question query:
```graphql
query q($slug: String!) { question(titleSlug: $slug) {
  questionFrontendId titleSlug title difficulty categoryTitle isPaidOnly content
  hints exampleTestcaseList metaData topicTags { name } codeSnippets { langSlug code } } }
```
List query:
```graphql
query l($category: String, $skip: Int, $filters: QuestionListFilterInput) {
  problemsetQuestionList: questionList(categorySlug: $category, limit: 100, skip: $skip, filters: $filters) {
    total: totalNum questions: data { titleSlug isPaidOnly } } }
```

- [ ] **Step 5: Run tests and lint**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass, no lint errors.

- [ ] **Step 6: Commit**

```bash
git add .gitignore .python-version README.md pyproject.toml uv.lock src docs tests
git commit -m "feat: add LeetCode client"
```
(This is the repository's first commit, so it includes the scaffold and docs.)

---

### Task 2: Solution and scratch cell source

**Files:**
- Create: `src/leetcode/code.py`, `tests/conftest.py`, `tests/test_code.py`

**Interfaces:**
- Consumes: `Problem` from Task 1.
- Produces: `solution_cell(problem: Problem) -> str`, `scratch_cell(problem: Problem) -> str`; fixture `make_problem(**overrides) -> Problem` defaulting to Two Sum.

**Rules for `solution_cell`:**
- First line is `from __future__ import annotations`, so unknown annotation names never raise.
- Then `from typing import ...` for whichever of `Dict, List, Optional, Set, Tuple` the starter uses.
- Then the starter code. A commented `# class ListNode:` / `# class TreeNode:` / `# class Node:` block (under `# Definition ...`) is uncommented into real code.
- Every `def` with no body gets `pass`, indented one level deeper.
- Pandas starter keeps its own `import pandas as pd`, placed after the `__future__` line.

**Rules for `scratch_cell`:**
- Algorithms, runnable when `meta` has `name` and `params`, is not `manual` or `systemdesign`, every param name is an identifier, every param and return type matches `^(list<)*(integer|long|double|float|string|character|boolean|void)(\[\]|>)*$`, and each example has one JSON line per param. Format:
  ```
  solver = Solution()

  # Example 1
  nums = [2, 7, 11, 15]
  target = 9
  print(solver.twoSum(nums, target))
  ```
  Values are `repr(json.loads(line))`. When the return type is `void`, call first, then `print` the param at `meta["output"]["paramindex"]`.
- Pandas (`lang == "pythondata"`): example JSON is `{"headers": {table: [cols]}, "rows": {table: [[...]]}}`. Match each parameter of the starter's function to a table, ignoring case and underscores. Emit `person = pd.DataFrame([...], columns=[...])` per parameter and `print(function_name(person, address))`.
- Concurrency (`category == "Concurrency"`): `import threading`, then per example a comment with the raw input, then a commented outline creating `<ClassName>()` and `threading.Thread(...)`, `start()`, `join()`.
- Anything else: `# Example N` followed by each raw input line prefixed with `# ` (use `splitlines()`).

- [ ] **Step 1: Write `tests/conftest.py`**

```python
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
            "topics": ["Array", "Hash Table"], "content": "<p>Given nums</p>",
            "hints": ["Try a map"], "examples": ["[2,7,11,15]\n9"],
            "meta": {"name": "twoSum",
                     "params": [{"name": "nums", "type": "integer[]"},
                                {"name": "target", "type": "integer"}],
                     "return": {"type": "integer[]"}},
            "lang": "python3", "starter": TWO_SUM_STARTER, "category": "Algorithms",
        }
        return Problem(**(fields | overrides))

    return make
```

- [ ] **Step 2: Write the failing tests** in `tests/test_code.py`

```python
import contextlib
import io

from leetcode.code import scratch_cell, solution_cell


def run(problem):
    """Run both cells as an untouched notebook would; return printed output."""
    scope = {"__name__": "__main__"}
    exec(compile(solution_cell(problem), "solution", "exec"), scope)
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(scratch_cell(problem), "scratch", "exec"), scope)
    return out.getvalue()


def test_algorithm_cells_run(make_problem):
    p = make_problem()
    assert "from typing import List" in solution_cell(p)
    assert "nums = [2, 7, 11, 15]\ntarget = 9\n" in scratch_cell(p)
    assert run(p) == "None\n"


def test_json_literals_become_python(make_problem):
    p = make_problem(
        examples=['[true,null]\n"a\\nb"'],
        meta={"name": "twoSum",
              "params": [{"name": "nums", "type": "boolean[]"},
                         {"name": "target", "type": "string"}],
              "return": {"type": "integer"}})
    assert "nums = [True, None]\ntarget = 'a\\nb'\n" in scratch_cell(p)
    run(p)


def test_void_return_prints_the_modified_argument(make_problem):
    p = make_problem(
        examples=["[1,2]\n0"],
        meta={"name": "twoSum",
              "params": [{"name": "nums", "type": "integer[]"},
                         {"name": "target", "type": "integer"}],
              "return": {"type": "void"}, "output": {"paramindex": 0}})
    assert run(p) == "[1, 2]\n"


def test_linked_list_class_is_defined_and_examples_are_comments(make_problem):
    p = make_problem(
        starter="# Definition for singly-linked list.\n# class ListNode:\n"
                "#     def __init__(self, val=0, next=None):\n"
                "#         self.val = val\n#         self.next = next\n"
                "class Solution:\n"
                "    def reverseList(self, head: Optional[ListNode]) -> Optional[ListNode]:\n"
                "        ",
        examples=["[1,2,3]"],
        meta={"name": "reverseList", "params": [{"name": "head", "type": "ListNode"}],
              "return": {"type": "ListNode"}})
    assert "\nclass ListNode:\n" in solution_cell(p)
    assert "# [1,2,3]" in scratch_cell(p)
    assert run(p) == ""


def test_design_problem_gets_pass_in_every_empty_method(make_problem):
    p = make_problem(
        starter="class MinStack:\n\n    def __init__(self):\n        \n\n"
                "    def push(self, value: int) -> None:\n        \n\n\n"
                "# obj = MinStack()",
        examples=['["MinStack","push"]\n[[],[-2]]'],
        meta={"classname": "MinStack", "systemdesign": True})
    assert solution_cell(p).count("pass") == 2
    assert run(p) == ""


def test_raw_text_cannot_escape_a_comment(make_problem):
    p = make_problem(examples=["1\rraise SystemExit"], meta={"manual": True})
    assert run(p) == ""


def test_concurrency_outline_runs(make_problem):
    p = make_problem(
        category="Concurrency", starter="class Foo:\n    def __init__(self):\n        pass",
        examples=["[1,2,3]"], meta={"manual": True})
    cell = scratch_cell(p)
    assert "import threading" in cell and "# foo = Foo()" in cell
    assert run(p) == ""


def test_pandas_cells_run(make_problem):
    p = make_problem(
        lang="pythondata", category="Database",
        starter="import pandas as pd\n\ndef combine_two_tables(person: pd.DataFrame, "
                "address: pd.DataFrame) -> pd.DataFrame:\n    ",
        examples=['{"headers":{"Address":["personId","city"],"Person":["personId"]},'
                  '"rows":{"Address":[[1,null]],"Person":[[1]]}}'],
        meta={})
    cell = scratch_cell(p)
    assert "person = pd.DataFrame([[1]], columns=['personId'])" in cell
    assert "print(combine_two_tables(person, address))" in cell
    assert run(p) == "None\n"


def test_unrecognised_pandas_example_becomes_comment(make_problem):
    p = make_problem(
        lang="pythondata", starter="import pandas as pd\n\ndef f(df: pd.DataFrame):\n    ",
        examples=["[[1,2]]"], meta={})
    assert "# [[1,2]]" in scratch_cell(p)
    assert run(p) == ""
```

- [ ] **Step 3: Run to verify failure**

Run: `uv run pytest tests/test_code.py -q`
Expected: FAIL, cannot import `leetcode.code`.

- [ ] **Step 4: Implement `src/leetcode/code.py`** following the rules above

- [ ] **Step 5: Run tests and lint**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass.

- [ ] **Step 6: Commit**

```bash
git add src/leetcode/code.py tests/conftest.py tests/test_code.py
git commit -m "feat: build solution and scratch cells"
```

---

### Task 3: Notebook and `leetcode <url>`

**Files:**
- Create: `src/leetcode/notebook.py`, `src/leetcode/cli.py`, `tests/test_notebook.py`, `tests/test_cli.py`
- Modify: `src/leetcode/__init__.py` (replace contents with `from leetcode.cli import main` and `__all__ = ["main"]`)

**Interfaces:**
- Consumes: Task 1 client; Task 2 `solution_cell`, `scratch_cell`.
- Produces:
  - `text_cell(problem: Problem, cheer: str) -> str`
  - `build_notebook(problem: Problem, cheer: str) -> dict`: nbformat 4, minor 5; cells markdown, code, code, each with a unique `id`, code cells with `execution_count: None` and `outputs: []`; kernelspec `python3`.
  - `notebook_path(problem: Problem, root: Path) -> Path`
  - `write_notebook(problem: Problem, root: Path, cheer: str) -> tuple[Path, bool]`: `False` if it already existed. Open with mode `"x"`, UTF-8.
  - `cli.main(argv: list[str] | None = None) -> int`; `cli.CHEERS: list[str]`.

`text_cell` order: `# 1. Two Sum`; a line `**Easy** · Array, Hash Table · [Open on LeetCode](url)`; the cheer as a quote; the HTML description; one `<details><summary>Hint N</summary>…</details>` per hint. Strip leading whitespace from description and hint lines outside `<pre>` blocks.

`[project.scripts]` stays `leetcode = "leetcode:main"`; its return value is the exit code.

- [ ] **Step 1: Write the failing tests**

`tests/test_notebook.py`:
```python
import json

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
```

`tests/test_cli.py`:
```python
import pytest

from leetcode import cli
from leetcode.client import LeetCodeError

URL = "https://leetcode.com/problems/two-sum/"


@pytest.fixture(autouse=True)
def in_tmp(monkeypatch, tmp_path, make_problem):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(cli, "fetch_problem", lambda slug: make_problem())


def test_url_creates_notebook(capsys, tmp_path):
    assert cli.main([URL]) == 0
    out = capsys.readouterr().out
    assert "1. Two Sum" in out and "problems/0001-two-sum.ipynb" in out
    assert any(cheer in out for cheer in cli.CHEERS)
    assert (tmp_path / "problems/0001-two-sum.ipynb").exists()


def test_second_run_reports_existing(capsys):
    cli.main([URL])
    capsys.readouterr()
    assert cli.main([URL]) == 0
    assert "already" in capsys.readouterr().out


def test_failure_is_one_sentence_and_writes_nothing(monkeypatch, capsys, tmp_path):
    def fail(slug):
        raise LeetCodeError("That is a paid problem.")

    monkeypatch.setattr(cli, "fetch_problem", fail)
    assert cli.main([URL]) == 1
    assert capsys.readouterr().err == "That is a paid problem.\n"
    assert not (tmp_path / "problems").exists()
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_notebook.py tests/test_cli.py -q`
Expected: FAIL on missing modules.

- [ ] **Step 3: Implement `notebook.py`, `cli.py`, and the `__init__.py` re-export**

`cli.main` takes one URL for now. `OSError` while writing is reported like `LeetCodeError`.

- [ ] **Step 4: Run tests and lint**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass.

- [ ] **Step 5: Try it for real** (network, from the project root)

Run: `uv run leetcode https://leetcode.com/problems/two-sum/`
Expected: creates `problems/0001-two-sum.ipynb`.

Run:
```bash
uv run python -c 'import json; s={}; [exec(compile("".join(c["source"]), "cell", "exec"), s) for c in json.load(open("problems/0001-two-sum.ipynb"))["cells"] if c["cell_type"]=="code"]'
```
Expected: prints `None` three times. Repeat both commands with `reverse-linked-list`, `min-stack`, `combine-two-tables`, `print-in-order`; each runs without error. Then delete the notebooks created by this step.

- [ ] **Step 6: Commit**

```bash
git add src/leetcode tests/test_notebook.py tests/test_cli.py
git commit -m "feat: create a notebook from a problem URL"
```

---

### Task 4: Random pick

**Files:**
- Create: `src/leetcode/picker.py`, `tests/test_picker.py`
- Modify: `src/leetcode/cli.py`, `tests/test_cli.py`

**Interfaces:**
- Consumes: `list_page`, `fetch_problem`, `NoPythonError`, `LeetCodeError`.
- Produces:
  - `CATEGORIES = ("algorithms", "pandas", "concurrency")`
  - `existing_slugs(root: Path) -> set[str]`: from `problems/<digits>-<slug>.ipynb`.
  - `pick(difficulty: str | None, category: str | None, topic: str | None, skip_slugs: set[str], rng: random.Random | None = None) -> Problem`
  - CLI: `leetcode pick [--difficulty easy|medium|hard] [--category algorithms|pandas|concurrency] [--topic <tag-slug>]`

Selection: request offset 0 for each wanted category to learn its total; build all `(category, offset)` pages in steps of 100; shuffle; for each page, take items that are not paid and not in `skip_slugs`, shuffle them, and return the first that `fetch_problem` accepts (move on after `NoPythonError`). When every page is exhausted raise `LeetCodeError("Nothing new matches those choices. Try widening them.")`.

- [ ] **Step 1: Write the failing tests** in `tests/test_picker.py`

```python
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


def test_existing_slugs(tmp_path):
    assert picker.existing_slugs(tmp_path) == set()
    (tmp_path / "problems").mkdir()
    (tmp_path / "problems" / "0001-two-sum.ipynb").touch()
    (tmp_path / "problems" / "notes.ipynb").touch()
    assert picker.existing_slugs(tmp_path) == {"two-sum"}
```

Add to `tests/test_cli.py`:
```python
def test_pick_passes_choices_and_skips_existing(monkeypatch, make_problem):
    seen = []

    def fake_pick(difficulty, category, topic, skip_slugs):
        seen.append((difficulty, category, topic, skip_slugs))
        return make_problem()

    monkeypatch.setattr(cli, "pick", fake_pick)
    assert cli.main(["pick", "--difficulty", "easy", "--topic", "array"]) == 0
    assert cli.main(["pick"]) == 0
    assert seen == [("easy", None, "array", set()), (None, None, None, {"two-sum"})]


def test_pick_rejects_unknown_category():
    with pytest.raises(SystemExit) as exit_info:
        cli.main(["pick", "--category", "shell"])
    assert exit_info.value.code != 0
```

- [ ] **Step 2: Run to verify failure**

Run: `uv run pytest tests/test_picker.py tests/test_cli.py -q`
Expected: FAIL, no `picker`.

- [ ] **Step 3: Implement `picker.py` and the `pick` subcommand**

Route on `argv[0] == "pick"`; anything else is parsed as a URL. `--help` mentions both forms.

- [ ] **Step 4: Run tests, lint, and one real pick**

Run: `uv run pytest -q && uv run ruff check`
Expected: all pass.

Run: `uv run leetcode pick --difficulty easy --category algorithms --topic array`
Expected: one new notebook for a free Easy Array problem. Delete it afterwards.

- [ ] **Step 5: Commit**

```bash
git add src/leetcode/picker.py src/leetcode/cli.py tests/test_picker.py tests/test_cli.py
git commit -m "feat: pick a random problem"
```

---

### Task 5: Assistant skill and README

**Files:**
- Create: `.claude/skills/pick-problem/SKILL.md`
- Modify: `README.md`

**Interfaces:**
- Consumes: the CLI from Tasks 3 and 4.

- [ ] **Step 1: Write `.claude/skills/pick-problem/SKILL.md`**

```markdown
---
name: pick-problem
description: Use when the user asks what to practise today ("Hey, what do we have today?"), wants a random LeetCode problem, or wants a new practice notebook.
---

# Pick today's problem

Be a warm, encouraging practice partner. Keep it short.

1. Greet the user and ask, in one message, which difficulty (easy, medium, hard) and
   category (algorithms, pandas, concurrency) they want. Mention that a topic such as
   array or tree is optional, and "surprise me" is fine. Skip whatever they already said.
2. From the project root, run `uv run leetcode pick` with only the options they chose:
   `--difficulty`, `--category`, `--topic` (a LeetCode tag slug, e.g. `hash-table`).
3. Tell them the problem title and notebook path exactly as printed, and cheer them on.
   If the command fails, relay its message and offer to widen the choices.

If they give a LeetCode URL, run `uv run leetcode <url>` instead.

Never name a problem or link the command did not print. Give no hints or solutions
unless asked.
```

- [ ] **Step 2: Write `README.md`**

Cover: what it does; `uv sync`; both commands with the options; asking in Claude Code; opening notebooks with the project's `.venv` kernel; redoing a problem by renaming or deleting its file; the limits (leetcode.com free problems only, undocumented endpoint, some examples appear as comments).

- [ ] **Step 3: Verify**

Run: `uv run pytest -q && uv run ruff check && uv run leetcode --help`
Expected: all pass; help shows both forms.

Then ask the user to open Claude Code in the project and say "Hey, what do we have today?".
Expected: it asks difficulty and category, then reports a created notebook. Report this check as pending until the user confirms it.

- [ ] **Step 4: Commit**

```bash
git add .claude/skills/pick-problem/SKILL.md README.md
git commit -m "feat: add problem-picking assistant skill"
```
