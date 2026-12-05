"""Build a practice notebook and save it without touching existing work."""

import json
import re
from pathlib import Path

from leetcode.client import UNEXPECTED, LeetCodeError, Problem
from leetcode.code import scratch_cell, solution_cell


def _flatten(html: str) -> str:
    """Strip indentation outside <pre>, which Markdown would show as raw code."""
    lines = []
    in_pre = False
    for line in html.split("\n"):
        lines.append(line if in_pre else line.lstrip())
        for closing in re.findall(r"<(/?)pre\b", line, re.IGNORECASE):
            in_pre = not closing
    return "\n".join(lines)


def _no_maths(html: str) -> str:
    """JupyterLab typesets text between dollar signs; the entity still shows one."""
    return html.replace("$", "&#36;")


def text_cell(problem: Problem, cheer: str) -> str:
    facts = [
        f"**{problem.difficulty}**",
        ", ".join(problem.topics),
        f"[Open on LeetCode]({problem.url})",
    ]
    blocks = [
        f"# {problem.number}. {problem.title}",
        " · ".join(filter(None, facts)),
        f"> {cheer}",
        _no_maths(_flatten(problem.content)),
    ]
    blocks += [
        f"<details><summary>Hint {number}</summary>\n{_no_maths(_flatten(hint))}\n</details>"
        for number, hint in enumerate(problem.hints, 1)
    ]
    return "\n\n".join(blocks)


def _cell(kind: str, cell_id: str, source: str) -> dict:
    cell = {
        "cell_type": kind,
        "id": cell_id,
        "metadata": {},
        "source": source.splitlines(keepends=True),
    }
    if kind == "code":
        cell |= {"execution_count": None, "outputs": []}
    return cell


def build_notebook(problem: Problem, cheer: str) -> dict:
    return {
        "cells": [
            _cell("markdown", "description", text_cell(problem, cheer)),
            _cell("code", "solution", solution_cell(problem)),
            _cell("code", "scratch", scratch_cell(problem)),
        ],
        "metadata": {
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }


def notebook_path(problem: Problem, root: Path) -> Path:
    # The slug comes from a remote service: never let it name another folder.
    if not re.fullmatch(r"[a-z0-9-]+", problem.slug):
        raise LeetCodeError(UNEXPECTED)
    return root / "problems" / f"{problem.number:04d}-{problem.slug}.ipynb"


def write_notebook(problem: Problem, root: Path, cheer: str) -> tuple[Path, bool]:
    """Save the notebook; the flag is False when one was already there."""
    path = notebook_path(problem, root)
    text = json.dumps(build_notebook(problem, cheer), ensure_ascii=False, indent=1) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        file = path.open("x", encoding="utf-8")
    except FileExistsError:
        return path, False
    try:
        with file:
            file.write(text)
    except BaseException:
        path.unlink()  # a partial notebook would block every later run
        raise
    return path, True
