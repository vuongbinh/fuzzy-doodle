import pytest

from scripts.prepare_sentencing import modeling_rows


def test_prepare_keeps_only_approved_rows_and_drops_evidence():
    documents = [{"doc_name": "one", "issued_date": "2024-01-05"}]
    annotations = [
        {"approved": False},
        {
            "doc_name": "one",
            "defendant_id": " 1 ",
            "approved": True,
            "province": "A",
            "offense": "Test offense",
            "article": "1(2)",
            "text": "Approved facts.",
            "months": 18,
            "mitigating_count": 0,
            "evidence": "Not a feature.",
        },
    ]
    assert list(modeling_rows(documents, annotations)) == [
        {
            "doc_name": "one",
            "defendant_id": "1",
            "issued_date": "2024-01-05",
            "province": "A",
            "offense": "Test offense",
            "article": "1(2)",
            "text": "Approved facts.",
            "months": 18,
            "mitigating_count": 0,
            "reviewed": True,
        }
    ]


def test_prepare_rejects_an_unresolved_law_code_year():
    documents = [{"doc_name": "one", "issued_date": "2024-01-05"}]
    row = dict(
        doc_name="one",
        defendant_id="1",
        approved=True,
        province="A",
        offense="Test offense",
        article="BLHS?:173.1",
        text="Approved facts.",
        months=18,
    )
    with pytest.raises(ValueError, match="code year.*one"):
        list(modeling_rows(documents, [row]))
    assert list(modeling_rows(documents, [dict(row, approved=False)])) == []


def test_prepare_detects_duplicate_defendant():
    documents = [{"doc_name": "one", "issued_date": "2024-01-05"}]
    row = dict(
        doc_name="one",
        defendant_id="1",
        approved=True,
        province="A",
        offense="Test offense",
        article="1(2)",
        text="Approved facts.",
        months=18,
    )
    with pytest.raises(ValueError, match="Duplicate defendant"):
        list(modeling_rows(documents, [row, row]))


def test_prepare_rejects_duplicate_publications_with_separate_ids():
    documents = [
        {"doc_name": doc, "issued_date": "2024-01-05", "markdown": "Same judgment."}
        for doc in ("one", "two")
    ]
    annotations = [
        dict(
            doc_name=doc,
            defendant_id="1",
            approved=True,
            province="A",
            offense="Test offense",
            article="1(2)",
            text="Approved facts.",
            months=18,
        )
        for doc in ("one", "two")
    ]
    with pytest.raises(ValueError, match="duplicate full text"):
        list(modeling_rows(documents, annotations))
