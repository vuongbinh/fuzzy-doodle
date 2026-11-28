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
