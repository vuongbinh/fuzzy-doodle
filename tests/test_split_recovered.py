import json
from collections import Counter

import pytest

from scripts.split_recovered import main, split


def draft(doc, province="P"):
    return {
        "doc_name": doc,
        "defendant_id": "1",
        "approved": False,
        "province": province,
        "offense": "trộm cắp tài sản",
        "article": "BLHS?:173.1",
        "months": 12,
        "text": "Nội dung",
    }


def source(doc, day, body=None):
    return {"doc_name": doc, "issued_date": day, "markdown": body or doc}


def used_row(doc, day):
    return {
        "doc_name": doc,
        "defendant_id": "1",
        "issued_date": day,
        "province": "P",
        "offense": "trộm cắp tài sản",
        "article": "BLHS2015:173.1",
        "text": "Nội dung",
        "months": 12,
        "reviewed": False,
    }


USED = [used_row("u", "2023-01-01"), used_row("v", "2025-03-01")]
DOCUMENTS = [
    source("u", "2023-01-01", "text of u"),
    source("v", "2025-03-01"),
    source("dup", "2025-02-01", "text of u"),
    source("early", "2024-05-01", "shared"),
    source("late", "2025-05-01", "shared"),
    source("new", "2025-06-01"),
]
OLD = [draft("u"), draft("v")]
RECOVERED = [draft(doc, "unknown") for doc in ("dup", "early", "late", "new")]


def names(rows):
    return [row["doc_name"] for row in rows]


def test_split_locks_only_new_unseen_text():
    counts = Counter()
    train, locked = split(USED, OLD + RECOVERED, DOCUMENTS, counts)
    assert names(train) == ["u", "early", "v"]
    assert names(locked) == ["new"]
    assert [row for row in train if row["doc_name"] != "early"] == USED
    assert counts["duplicate_text"] == 2


def test_split_fails_when_a_used_case_disappears():
    with pytest.raises(ValueError, match="gone"):
        split([used_row("gone", "2023-01-01")], OLD + RECOVERED, DOCUMENTS, Counter())


def write(path, rows):
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), "utf-8")
    return str(path)


def test_cli_writes_both_files_and_never_overwrites_them(tmp_path):
    arguments = [
        write(tmp_path / "used.jsonl", USED),
        write(tmp_path / "old.jsonl", OLD),
        write(tmp_path / "recovered.jsonl", RECOVERED),
        write(tmp_path / "documents.jsonl", DOCUMENTS),
        str(tmp_path / "v2/train.jsonl"),
        str(tmp_path / "v2/locked.jsonl"),
        "--summary",
        str(tmp_path / "v2/split.json"),
    ]
    main(arguments)
    summary = json.loads((tmp_path / "v2/split.json").read_text("utf-8"))
    assert summary["files"]["locked"] == {"rows": 1, "trộm cắp tài sản 2025": 1}
    assert summary["files"]["train"]["rows"] == 3
    assert summary["selection"]["duplicate_text"] == 2
    before = (tmp_path / "v2/locked.jsonl").read_bytes()
    with pytest.raises(SystemExit):
        main(arguments)
    assert (tmp_path / "v2/locked.jsonl").read_bytes() == before
