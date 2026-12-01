"""The cases of the hybrid model: loading, splits by year and the three parts."""

from hashlib import file_digest, sha256
from pathlib import Path

from scripts.train_sentencing import (
    TEST_START,
    VALIDATION_START,
    Case,
    load_cases,
    temporal_split,
)


# Each copy of the text model leaves one part of the training judgments out.
FOLDS = 3


def fold_of(doc_name: str) -> int:
    """The part of a judgment; the same on every computer and for every defendant."""
    return int(sha256(doc_name.encode()).hexdigest(), 16) % FOLDS


def case_key(row: Case) -> tuple[str, str]:
    return row.doc_name, row.defendant_id


def read_cases(path: Path) -> list[Case]:
    cases = load_cases(path)
    if any(row.group is None or row.defendant_id is None for row in cases):
        raise ValueError("Every case needs a group and a defendant ID")
    if len({case_key(row) for row in cases}) != len(cases):
        raise ValueError("The input holds a repeated defendant")
    return cases


def split_cases(cases: list[Case]) -> tuple[list[Case], list[Case], list[Case]]:
    """Training, validation and later cases, by year.

    A training case whose text appears again in a later split is left out.
    """
    train, rest = temporal_split(cases, VALIDATION_START)
    validation, later = temporal_split(rest, TEST_START)
    seen = {row.text for row in rest}
    return [row for row in train if row.text not in seen], validation, later


def file_sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return file_digest(stream, "sha256").hexdigest()
