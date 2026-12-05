"""The `leetcode` command: arguments, messages and exit codes."""

import random
import sys
from pathlib import Path

from leetcode.client import LeetCodeError, fetch_problem, slug_from_url
from leetcode.notebook import write_notebook

CHEERS = [
    "You've got this!",
    "One problem at a time. You're building something great.",
    "Stuck is just the step before the click. Enjoy it!",
    "Showing up is the hard part, and you already did.",
    "Start simple, then make it better. Happy solving!",
]


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 1:
        print("Usage: leetcode <problem-url>", file=sys.stderr)
        return 2
    cheer = random.choice(CHEERS)
    try:
        problem = fetch_problem(slug_from_url(argv[0]))
        path, created = write_notebook(problem, Path(), cheer)
    except LeetCodeError as error:
        print(error, file=sys.stderr)
        return 1
    except (OSError, UnicodeError) as error:
        reason = getattr(error, "strerror", None) or "unreadable text from LeetCode"
        print(f"Could not write the notebook: {reason}.", file=sys.stderr)
        return 1
    name = f"{problem.number}. {problem.title}"
    if created:
        print(f"Created {name}: {path}\n{cheer}")
    else:
        print(f"{name} already has a notebook, left untouched: {path}\n{cheer}")
    return 0
