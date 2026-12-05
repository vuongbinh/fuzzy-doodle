"""Source text for the solution and scratch cells of a practice notebook.

Everything in a Problem comes from a remote service. In the scratch cell it is
either validated first, written with repr(), or kept inside a line comment.
"""

import ast
import json
import keyword
import re

from leetcode.client import Problem

TYPING_NAMES = ("Dict", "List", "Optional", "Set", "Tuple")
SIMPLE_TYPE = re.compile(
    r"(list<)*(integer|long|double|float|string|character|boolean|void)(\[\]|>)*"
)


def _lines(source: str) -> list[str]:
    # Only the newlines Python knows; str.splitlines() would also cut at U+2028.
    return re.split(r"\r\n|\r|\n", source)


def _uncomment_definitions(lines: list[str]) -> list[str]:
    result = []
    under_definition = in_class = False
    for line in lines:
        if not line.startswith("#"):
            under_definition = in_class = False
        elif line.startswith("# Definition"):
            under_definition, in_class = True, False
        elif under_definition and re.fullmatch(r"# class (ListNode|TreeNode|Node):\s*", line):
            in_class = True
            line = line[2:]
        elif in_class and re.fullmatch(r"#(\s{2,}.*)?", line):
            line = line[2:]
        else:
            in_class = False
        result.append(line)
    return result


def _unquote_definitions(lines: list[str]) -> list[str]:
    """Drop the quotes around a helper class that the starter keeps in a string."""
    quotes = [i for i, line in enumerate(lines) if line.rstrip() == '"""']
    drop = set()
    for opening, closing in zip(quotes[::2], quotes[1::2]):
        block = "\n".join(lines[opening + 1:closing])
        if re.match(r"\s*# Definition.*\nclass (ListNode|TreeNode|Node):", block):
            drop |= {opening, closing}
    return [line for i, line in enumerate(lines) if i not in drop]


def _fill_empty_defs(lines: list[str]) -> list[str]:
    def indent(line: str) -> int:
        return len(line) - len(line.lstrip())

    def is_code(line: str) -> bool:
        return bool(line.strip()) and not line.lstrip().startswith("#")

    result = list(lines)
    # Bottom up, so that insertions do not move the lines still to be visited.
    for start in reversed(range(len(lines))):
        if not re.match(r"\s*(async\s+)?def\s", lines[start]):
            continue
        end = next(
            (i for i in range(start, len(lines))
             if lines[i].split(" #")[0].rstrip().endswith(":")),
            None,
        )
        if end is None:
            continue
        body = next((line for line in result[end + 1:] if is_code(line)), "")
        if indent(body) <= indent(lines[start]):
            result.insert(end + 1, " " * (indent(lines[start]) + 4) + "pass")
    return result


def solution_cell(problem: Problem) -> str:
    header = ["from __future__ import annotations"]
    used = [n for n in TYPING_NAMES if re.search(rf"\b{n}\b", problem.starter)]
    if used:
        header.append(f"from typing import {', '.join(used)}")
    lines = _unquote_definitions(_lines(problem.starter))
    body = _fill_empty_defs(_uncomment_definitions(lines))
    return "\n".join([*header, "", *body])


def _comment(raw: str) -> list[str]:
    return [f"# {line}" for line in raw.splitlines()]


def _commented_examples(examples: list[str]) -> str:
    lines = []
    for number, raw in enumerate(examples, 1):
        lines += [f"# Example {number}", *_comment(raw), ""]
    return "\n".join(lines)


def _literal(value: object) -> str:
    # NaN and Infinity would repr() as undefined names; raises ValueError for them.
    json.dumps(value, allow_nan=False)
    return repr(value)


def _is_name(name: object) -> bool:
    return isinstance(name, str) and name.isidentifier() and not keyword.iskeyword(name)


def _algorithm_cell(problem: Problem) -> str | None:
    """Return runnable calls, or None when the metadata cannot be trusted for that."""
    meta = problem.meta
    if meta.get("manual") or meta.get("systemdesign"):
        return None
    try:
        method = meta["name"]
        names = [param["name"] for param in meta["params"]]
        types = [param["type"] for param in meta["params"]]
        types.append(meta["return"]["type"])
        if not all(map(_is_name, [method, *names])):
            return None
        if not all(SIMPLE_TYPE.fullmatch(kind) for kind in types):
            return None
        call = f"solver.{method}({', '.join(names)})"
        if types[-1] == "void":
            index = meta["output"]["paramindex"]
            if index not in range(len(names)):
                return None
            calls = [call, f"print({names[index]})"]
        else:
            calls = [f"print({call})"]

        lines = ["solver = Solution()", ""]
        for number, raw in enumerate(problem.examples, 1):
            values = raw.split("\n")
            if len(values) != len(names):
                return None
            lines.append(f"# Example {number}")
            lines += [
                f"{name} = {_literal(json.loads(value))}"
                for name, value in zip(names, values)
            ]
            lines += [*calls, ""]
    except (KeyError, TypeError, ValueError, RecursionError):
        return None
    return "\n".join(lines)


def _pandas_cell(problem: Problem) -> str | None:
    """Return DataFrames and calls, or None when the examples do not fit the starter."""

    def key(name: str) -> str:
        return name.replace("_", "").lower()

    try:
        tree = ast.parse(solution_cell(problem))
        function = next(n for n in tree.body if isinstance(n, ast.FunctionDef))
        params = [arg.arg for arg in function.args.args]
        lines = []
        for number, raw in enumerate(problem.examples, 1):
            example = json.loads(raw)
            tables = {key(table): table for table in example["headers"]}
            lines.append(f"# Example {number}")
            for param in params:
                table = tables[key(param)]
                rows = _literal(example["rows"][table])
                columns = _literal(example["headers"][table])
                lines.append(f"{param} = pd.DataFrame({rows}, columns={columns})")
            lines += [f"print({function.name}({', '.join(params)}))", ""]
    except (
        AttributeError, KeyError, TypeError, ValueError,
        SyntaxError, StopIteration, RecursionError,
    ):
        return None
    return "\n".join(lines)


def _concurrency_cell(problem: Problem) -> str:
    found = re.search(r"^class (\w+)", problem.starter, re.MULTILINE)
    class_name = found[1] if found else "Solution"
    instance = class_name.lower()
    lines = ["import threading", ""]
    for number, raw in enumerate(problem.examples, 1):
        lines += [
            f"# Example {number}",
            *_comment(raw),
            f"# {instance} = {class_name}()",
            f"# threads = [threading.Thread(target={instance}.method, args=(...,))]",
            "# for thread in threads:",
            "#     thread.start()",
            "# for thread in threads:",
            "#     thread.join()",
            "",
        ]
    return "\n".join(lines)


def scratch_cell(problem: Problem) -> str:
    if problem.lang == "pythondata":
        cell = _pandas_cell(problem)
    elif problem.category == "Concurrency":
        cell = _concurrency_cell(problem)
    else:
        cell = _algorithm_cell(problem)
    return _commented_examples(problem.examples) if cell is None else cell
