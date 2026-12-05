import contextlib
import io

import pytest

from leetcode.code import scratch_cell, solution_cell


def run(problem):
    """Run both cells as an untouched notebook would; return printed output."""
    scope = {"__name__": "__main__"}
    exec(compile(solution_cell(problem), "solution", "exec"), scope)  # noqa: S102
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        exec(compile(scratch_cell(problem), "scratch", "exec"), scope)  # noqa: S102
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
        examples=[('{"headers":{"Address":["personId","city"],"Person":["personId"]},'
                   '"rows":{"Address":[[1,null]],"Person":[[1]]}}')],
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


@pytest.mark.parametrize(
    "name, param, line",
    [
        ("f(); raise SystemExit", "nums", "1"),
        ("class", "nums", "1"),
        ("twoSum", "from", "1"),
        ("twoSum", "nums", "NaN"),
        ("twoSum", "nums", "[1e999]"),
        ("twoSum", "nums", "raise SystemExit"),
    ],
)
def test_unsafe_remote_data_becomes_comments(make_problem, name, param, line):
    p = make_problem(
        examples=[line],
        meta={"name": name, "params": [{"name": param, "type": "integer"}],
              "return": {"type": "integer"}})
    assert f"# {line}" in scratch_cell(p)
    assert run(p) == ""


@pytest.mark.parametrize(
    "init, method, build",
    [
        (("def __init__(self, val = 0, neighbors = None):\n"
         "        self.val = val\n"
         "        self.neighbors = neighbors if neighbors is not None else []"),
         "cloneGraph(self, node: Optional['Node']) -> Optional['Node']",
         "Node(7)"),
        (("def __init__(self, x: int, next: 'Node' = None, random: 'Node' = None):\n"
         "        self.val = int(x)\n"
         "        self.next = next\n"
         "        self.random = random"),
         "copyRandomList(self, head: 'Optional[Node]') -> 'Optional[Node]'",
         "Node(7)"),
    ],
)
def test_helper_class_in_a_string_becomes_code(make_problem, init, method, build):
    p = make_problem(
        starter=f'"""\n# Definition for a Node.\nclass Node:\n    {init}\n"""\n\n'
                "from typing import Optional\n"
                f"class Solution:\n    def {method}:\n        ",
        examples=["[[1]]"], meta={"manual": True})
    scope = {"__name__": "__main__"}
    exec(compile(solution_cell(p), "solution", "exec"), scope)  # noqa: S102
    assert eval(build, scope).val == 7
    assert run(p) == ""


def test_other_strings_and_commented_interfaces_are_kept(make_problem):
    interface = ('"""\nThis is the interface.\nYou should not implement it.\n"""\n'
                 "#class NestedInteger:\n#    def getList(self):\n")
    p = make_problem(starter=interface + "class Solution:\n    def f(self):\n        ")
    assert interface in solution_cell(p)
