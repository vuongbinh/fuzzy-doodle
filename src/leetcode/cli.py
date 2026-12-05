"""The `leetcode` command: arguments, messages and exit codes."""

import argparse
import random
import sys
from pathlib import Path

from leetcode.client import LeetCodeError, fetch_problem, slug_from_url
from leetcode.notebook import write_notebook
from leetcode.picker import CATEGORIES, existing_slugs, pick

CHEERS = [
    "You've got this!",
    "One problem at a time. You're building something great.",
    "Stuck is just the step before the click. Enjoy it!",
    "Showing up is the hard part, and you already did.",
    "Start simple, then make it better. Happy solving!",
]

HELP = """Usage:
  leetcode <problem-url>   make a notebook for that problem
  leetcode pick [options]  make a notebook for a random new problem

See leetcode pick --help for the options."""


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"Could not understand that: {message}; see {self.prog} --help.\n")


def _pick_choices(argv: list[str]) -> argparse.Namespace:
    parser = _Parser(
        prog="leetcode pick",
        description="Make a notebook for a random free problem you do not have yet.",
        allow_abbrev=False,
    )
    parser.add_argument("--difficulty", choices=("easy", "medium", "hard"))
    parser.add_argument("--category", choices=CATEGORIES)
    parser.add_argument("--topic", metavar="TAG", help="a LeetCode tag slug, such as array")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    argv = sys.argv[1:] if argv is None else argv
    if argv in (["-h"], ["--help"]):
        print(HELP)
        return 0
    choices = None
    if argv[:1] == ["pick"]:
        choices = _pick_choices(argv[1:])
    elif len(argv) != 1:
        print("Usage: leetcode <problem-url>", file=sys.stderr)
        return 2
    cheer = random.choice(CHEERS)
    try:
        if choices:
            problem = pick(
                choices.difficulty, choices.category, choices.topic, existing_slugs(Path())
            )
        else:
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
