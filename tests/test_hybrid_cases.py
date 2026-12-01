import json
from datetime import date
from hashlib import sha256

import pytest

from scripts.hybrid_cases import (
    FOLDS,
    file_sha256,
    fold_of,
    read_cases,
    split_cases,
)
from scripts.train_sentencing import Case, residual_rows


ROW = {
    "doc_name": "a",
    "defendant_id": "1",
    "issued_date": "2020-03-01",
    "province": "P",
    "group": "theft",
    "offense": "trộm",
    "article": "BLHS2015:173.01",
    "months": 12,
    "text": "nội dung",
}


def case(doc, year, text=None, defendant="1"):
    return Case(
        doc,
        date(year, 3, 1),
        "P",
        "trộm",
        "BLHS2015:173.1",
        12.0,
        text or f"{doc} {defendant}",
        defendant_id=defendant,
        group="theft",
    )


def write(tmp_path, *rows):
    path = tmp_path / "rows.jsonl"
    path.write_text("\n".join(json.dumps(r, ensure_ascii=False) for r in rows), "utf-8")
    return path


def names(rows):
    return [row.doc_name for row in rows]


def test_a_clause_with_a_leading_zero_is_read_without_it(tmp_path):
    (row,) = read_cases(write(tmp_path, ROW))
    assert row.article == "BLHS2015:173.1" and row.group == "theft"


@pytest.mark.parametrize("missing", ["group", "defendant_id"])
def test_cases_need_a_group_and_a_defendant(tmp_path, missing):
    row = {key: value for key, value in ROW.items() if key != missing}
    with pytest.raises(ValueError, match="group and a defendant"):
        read_cases(write(tmp_path, row))


def test_a_repeated_defendant_is_refused(tmp_path):
    with pytest.raises(ValueError, match="repeated"):
        read_cases(write(tmp_path, ROW, ROW))


def test_years_split_into_train_validation_and_later():
    rows = [case("a", 2018), case("b", 2024), case("c", 2025), case("d", 2026)]
    train, validation, later = split_cases(rows)
    assert (names(train), names(validation), names(later)) == (["a"], ["b"], ["c", "d"])


def test_a_training_text_repeated_later_is_left_out():
    rows = [
        case("a", 2020, "same"),
        case("b", 2021),
        case("c", 2024),
        case("d", 2025, "same"),
    ]
    train, _, later = split_cases(rows)
    assert names(train) == ["b"] and names(later) == ["d"]


def test_parts_are_fixed_by_the_judgment_alone():
    assert {fold_of(f"d{i}") for i in range(60)} == set(range(FOLDS))
    assert fold_of("d1") == int(sha256(b"d1").hexdigest(), 16) % FOLDS


def test_a_file_is_identified_by_its_content(tmp_path):
    path = tmp_path / "input.jsonl"
    path.write_bytes(b"rows")
    assert file_sha256(path) == sha256(b"rows").hexdigest()


def test_residual_rows_name_the_offence_group():
    (row,) = residual_rows([case("a", 2025)], {"median": [3.0]})
    assert row["group"] == "theft"
