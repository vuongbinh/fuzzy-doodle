import json
from collections import Counter

import pytest

from scripts.select_unreviewed import main, select


def draft(doc, offense="trộm cắp tài sản", article="BLHS?:173.1"):
    return {
        "doc_name": doc,
        "defendant_id": "1",
        "approved": False,
        "province": "P",
        "offense": offense,
        "article": article,
        "months": 12,
        "text": "Nội dung",
    }


def source(doc, day="2020-01-01", body=None):
    return {"doc_name": doc, "issued_date": day, "markdown": body or doc}


def test_select_normalizes_and_marks_unreviewed():
    counts = Counter()
    rows = select(
        [draft("a", "tội t àng trữ trái phép chất ma tuý", "BLHS?:249.1")],
        [source("a")],
        counts,
    )
    assert rows[0]["offense"] == "tàng trữ trái phép chất ma túy"
    assert rows[0]["article"] == "BLHS2015:249.1"
    assert rows[0]["reviewed"] is False and "approved" not in rows[0]
    assert counts == Counter(selected=1, code_year_filled=1)


def test_select_counts_every_drop():
    drafts = [
        draft("a", article="BLHS?:134.1"),
        draft("b", article="BLHS1999:173.1"),
        draft("c", "tổ chức đánh bạc", "BLHS?:249.1"),
        draft("d", "trộm cắp tài sản (chưa đạt)"),
        draft("f", article="BLHS2015:173"),
        draft("e", article="BLHS2015:173"),
    ]
    docs = [source(name) for name in "abcd"] + [
        source("f", "2021-01-01", "same"),
        source("e", "2020-01-01", "same"),
    ]
    counts = Counter()
    assert [row["doc_name"] for row in select(drafts, docs, counts)] == ["e"]
    assert counts == Counter(
        other_article=1,
        other_code_year=1,
        offence_mismatch=2,
        duplicate_text=1,
        selected=1,
    )


@pytest.mark.parametrize(
    "drafts, docs",
    [
        ([draft("a"), draft("a")], [source("a")]),
        ([draft("a")], []),
    ],
)
def test_select_rejects_repeated_or_unknown_judgments(drafts, docs):
    with pytest.raises(ValueError, match="judgment a"):
        select(drafts, docs, Counter())


def test_cli_writes_rows_and_counts(tmp_path):
    drafts, documents = tmp_path / "drafts.jsonl", tmp_path / "documents.jsonl"
    drafts.write_text(json.dumps(draft("a")) + "\n", encoding="utf-8")
    documents.write_text(json.dumps(source("a")) + "\n", encoding="utf-8")
    output, summary = tmp_path / "out" / "rows.jsonl", tmp_path / "out" / "s.json"
    main([str(drafts), str(documents), str(output), "--summary", str(summary)])
    row = json.loads(output.read_text(encoding="utf-8"))
    assert row["article"] == "BLHS2015:173.1"
    assert json.loads(summary.read_text(encoding="utf-8")) == {
        "selected": 1,
        "code_year_filled": 1,
    }


def test_a_preferred_duplicate_wins_over_an_earlier_one():
    drafts = [draft("a"), draft("b")]
    docs = [source("a", "2020-01-01", "same"), source("b", "2025-01-01", "same")]
    assert [r["doc_name"] for r in select(drafts, docs, Counter())] == ["a"]
    rows = select(drafts, docs, Counter(), preferred={"b"})
    assert [r["doc_name"] for r in rows] == ["b"]
