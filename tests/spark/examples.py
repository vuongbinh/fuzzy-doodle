"""The invented inputs of the Python rules' own tests, reused as comparison cases."""

import ast
from pathlib import Path


def literals(test_file: str) -> list[str]:
    """Every distinct piece of text written in one of the existing test files."""
    source = (Path(__file__).parents[1] / test_file).read_text(encoding="utf-8")
    found = {
        node.value
        for node in ast.walk(ast.parse(source))
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
    }
    return sorted(text for text in found if text.strip())
