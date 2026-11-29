from collections import Counter, defaultdict
from types import SimpleNamespace

import pytest

from scripts import prefill_sentencing


def test_prefill_keeps_draft_unapproved_and_dates_grouped(monkeypatch):
    source = {
        "doc_name": "one",
        "issued_date": "2025-08-01",
        "court": "Court",
        "markdown": "Facts",
    }
    verdict = {
        "doc_name": "one",
        "suggestions": [
            {"defendant": "A", "months": 12, "evidence": "Official sentence"}
        ],
    }
    monkeypatch.setattr(
        prefill_sentencing,
        "resolve",
        lambda *args: SimpleNamespace(
            province_at_issue="A", province_2025="B", method="alias"
        ),
    )
    monkeypatch.setattr(
        prefill_sentencing,
        "extract_charge",
        lambda *args: {"article": "X", "offense": "Y"},
    )
    monkeypatch.setattr(
        prefill_sentencing, "prefill_facts", lambda *args, **kwargs: "Facts"
    )
    counts = defaultdict(Counter)

    (annotation,) = prefill_sentencing.prefill([source], [verdict], counts)
    assert annotation["approved"] is False
    assert annotation["province"] == "B"
    assert annotation["province_at_issue"] == "A"
    assert counts[2025] == {"documents": 1, "draft_annotations": 1}


def test_prefill_requires_matching_documents():
    with pytest.raises(ValueError, match="must match"):
        list(prefill_sentencing.prefill([{"doc_name": "a"}], [{"doc_name": "b"}], {}))


def test_prefill_can_keep_only_unmapped_courts(monkeypatch):
    documents = [
        {"doc_name": doc, "issued_date": "2025-08-01", "court": doc, "markdown": "F"}
        for doc in ("one", "two")
    ]
    verdicts = [
        {
            "doc_name": doc,
            "suggestions": [{"defendant": "A", "months": 12, "evidence": "E"}],
        }
        for doc in ("one", "two")
    ]
    monkeypatch.setattr(
        prefill_sentencing,
        "resolve",
        lambda court, *args: (
            SimpleNamespace(province_at_issue="A", province_2025="B", method="alias")
            if court == "one"
            else None
        ),
    )
    monkeypatch.setattr(
        prefill_sentencing,
        "extract_charge",
        lambda *args: {"article": "X", "offense": "Y"},
    )
    localities = []

    def facts(markdown, **options):
        localities.append(options["localities"])
        return "Facts"

    monkeypatch.setattr(prefill_sentencing, "prefill_facts", facts)
    counts = defaultdict(Counter)

    (row,) = prefill_sentencing.prefill(documents, verdicts, counts, unmapped=True)
    assert row["doc_name"] == "two"
    assert row["province"] == "unknown" and row["province_at_issue"] is None
    assert row["province_method"] == "unmapped"
    assert localities == [tuple(prefill_sentencing.TO_2025)]
    assert counts[2025]["draft_annotations"] == 1
