import pytest

from scripts.audit_sentencing_labels import score


def test_score_counts_missed_and_wrong_duration_terms():
    found = [
        {"doc_name": "a", "suggestions": [{"defendant": "NGUYỄN A", "months": 12}]},
        {"doc_name": "b", "suggestions": [{"defendant": "B", "months": 24}]},
        {"doc_name": "c", "suggestions": []},
    ]
    gold = [
        {"doc_name": "a", "expected_terms": [{"defendant": "Nguyễn A", "months": 12}]},
        {"doc_name": "b", "expected_terms": [{"defendant": "B", "months": 36}]},
        {"doc_name": "c", "expected_terms": [{"defendant": "C", "months": 18}]},
    ]
    result = score(found, gold)
    assert result["exact_judgments"] == 1
    assert result["precision"] == 0.5
    assert result["recall"] == 1 / 3


def test_score_rejects_unfilled_gold():
    with pytest.raises(ValueError, match="Unreviewed gold judgment a"):
        score(
            [{"doc_name": "a", "suggestions": []}],
            [{"doc_name": "a", "expected_terms": None}],
        )
